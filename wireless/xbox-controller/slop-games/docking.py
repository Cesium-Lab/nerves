"""ORBITAL RENDEZVOUS: a Clohessy-Wiltshire docking minigame for an Xbox controller.

Fly a small spacecraft from ~200 m out to a soft capture on a rolling station's
docking port, using real linearised relative orbital dynamics in the Hill/LVLH
frame of a 400 km circular orbit.

    .venv/bin/python wireless/xbox-controller/slop-games/docking.py
    .venv/bin/python wireless/xbox-controller/slop-games/docking.py --selftest
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, List, Optional, Sequence, Tuple

import numpy as np
import pygame

# --- Frame and sign conventions -------------------------------------------------
# Hill / LVLH frame centred on the target station, in-plane only:
#   x  = R-bar, radial, POSITIVE POINTS AWAY FROM EARTH ("up", higher orbit).
#   y  = V-bar, along-track, POSITIVE POINTS ALONG THE ORBITAL VELOCITY ("ahead").
# Clohessy-Wiltshire equations with mean motion n:
#   x_ddot =  3*n**2*x + 2*n*y_dot + ax
#   y_ddot = -2*n*x_dot           + ay
# The Coriolis cross-coupling is the whole game:
#   * A prograde (+y) burn raises the orbit: x grows and the -3*n*t term in the
#     along-track solution drags you BACKWARDS and away. Burning at the target
#     makes you fall behind it.
#   * A pure radial (+x) push curves into a loop and returns, net along-track.
#   * Sitting at x != 0 is not station-keeping: you drift along-track at
#     -1.5*n*x per second, forever.
# On screen: +V-bar is to the RIGHT, +R-bar is UP, so Earth is at the bottom.
MU_EARTH = 3.986004418e14
ORBIT_ALT = 400e3
EARTH_R = 6371e3
N_MEAN = math.sqrt(MU_EARTH / (EARTH_R + ORBIT_ALT) ** 3)  # ~0.0011304 rad/s

TIME_SCALE = 30.0  # simulated seconds per wall-clock second
PHYS_DT = 0.05  # fixed integrator step, in simulated seconds
MISSION_SIM_SECONDS = 5400.0  # 180 s of wall clock at 30x

SCREEN_W, SCREEN_H = 1280, 800
FPS = 60

# Station geometry, metres. The station is deliberately asymmetric: the docking
# boom sticks out one side of the core and the truss and radiators out the other,
# so as it rolls the port sweeps past you and, half a turn later, so does a wall
# of hardware. There is a safe place to loiter on the port side; there is not one
# on the truss side.
HULL_R = 7.0
PORT_ARM = 14.0
PORT_DRAW_R = 1.5
TRUSS_IN, TRUSS_OUT, TRUSS_HALF = 7.0, 30.0, 1.6
PANEL_CTR, PANEL_LEN, PANEL_B0, PANEL_B1 = 22.0, 3.5, 4.0, 16.0
STATION_ROLL_DEG_S = 0.12  # simulated deg/s -> 3.6 deg/s of wall clock, 100 s/rev
CORRIDOR_HALF_DEG = 10.0
CORRIDOR_LEN = 70.0

# Ship.
SHIP_HALF_LEN = 1.2
THRUST_LEVELS = (0.0010, 0.0035, 0.0100)  # m/s^2 of RCS translation authority
THRUST_NAMES = ("FINE", "MED", "COARSE")
# Attitude is integrated on the simulated clock like everything else, so an
# angular acceleration in deg/s^2 of simulated time is TIME_SCALE**2 times
# larger in wall-clock terms. These are picked so COARSE flips 180 deg in about
# 4 real seconds and FINE can trim onto the station's roll rate in a fraction
# of a real second.
ROT_ACCEL = 0.05  # deg/s^2, simulated, at COARSE authority
ROT_AUTH_SCALE = (0.25, 0.55, 1.0)  # attitude authority follows the RCS setting
MAX_RATE = 1.5  # deg/s, simulated (45 deg/s of wall clock)
ROT_FUEL_COEF = 0.03  # m/s of budget per (deg/s^2 * s) of attitude command
FUEL_DV = 3.0  # total RCS budget, m/s of delta-v
BRAKE_PENALTY = 2.0  # the panic brake is wasteful on purpose

# Capture gate.
CONTACT_RANGE = 1.0
CAPTURE_SPEED = 0.10
CAPTURE_LATERAL = 0.70
CAPTURE_ATT_DEG = 5.0

DEADZONE = 0.15
TRIGGER_SETTLE_FRAMES = 10

BEST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".docking_best.json")

# Palette.
C_BG = (6, 8, 14)
C_HUD = (150, 230, 205)
C_DIM = (90, 120, 120)
C_WARN = (255, 170, 60)
C_BAD = (255, 90, 80)
C_GOOD = (120, 255, 150)
C_SHIP = (235, 240, 255)
C_TRAIL = (70, 130, 170)
C_STATION = (120, 130, 145)


# --- Physics --------------------------------------------------------------------
State = Tuple[float, float, float, float]  # x, y, x_dot, y_dot


def cw_deriv(s: State, ax: float, ay: float) -> State:
    x, _y, vx, vy = s
    return (vx, vy, 3.0 * N_MEAN * N_MEAN * x + 2.0 * N_MEAN * vy + ax, -2.0 * N_MEAN * vx + ay)


def rk4_step(s: State, dt: float, ax: float, ay: float) -> State:
    k1 = cw_deriv(s, ax, ay)
    s2 = (s[0] + 0.5 * dt * k1[0], s[1] + 0.5 * dt * k1[1], s[2] + 0.5 * dt * k1[2], s[3] + 0.5 * dt * k1[3])
    k2 = cw_deriv(s2, ax, ay)
    s3 = (s[0] + 0.5 * dt * k2[0], s[1] + 0.5 * dt * k2[1], s[2] + 0.5 * dt * k2[2], s[3] + 0.5 * dt * k2[3])
    k3 = cw_deriv(s3, ax, ay)
    s4 = (s[0] + dt * k3[0], s[1] + dt * k3[1], s[2] + dt * k3[2], s[3] + dt * k3[3])
    k4 = cw_deriv(s4, ax, ay)
    return (
        s[0] + dt / 6.0 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]),
        s[1] + dt / 6.0 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]),
        s[2] + dt / 6.0 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2]),
        s[3] + dt / 6.0 * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3]),
    )


def cw_analytic(s0: State, t: float) -> State:
    """Closed-form unforced CW solution, used to validate the integrator."""
    x0, y0, vx0, vy0 = s0
    nt = N_MEAN * t
    c, sn = math.cos(nt), math.sin(nt)
    x = (4.0 - 3.0 * c) * x0 + sn / N_MEAN * vx0 + 2.0 / N_MEAN * (1.0 - c) * vy0
    y = 6.0 * (sn - nt) * x0 + y0 - 2.0 / N_MEAN * (1.0 - c) * vx0 + (4.0 * sn - 3.0 * nt) / N_MEAN * vy0
    vx = 3.0 * N_MEAN * sn * x0 + c * vx0 + 2.0 * sn * vy0
    vy = -6.0 * N_MEAN * (1.0 - c) * x0 - 2.0 * sn * vx0 + (4.0 * c - 3.0) * vy0
    return (x, y, vx, vy)


def wrap_pi(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


# --- State ----------------------------------------------------------------------
@dataclass
class Ship:
    x: float = 0.0
    y: float = -200.0
    vx: float = 0.0
    vy: float = 0.0
    theta: float = 0.0  # rad, CCW on screen from +V-bar; nose = (sin t, cos t) in (x, y)
    omega: float = 0.0  # rad/s, simulated
    fuel: float = FUEL_DV
    authority: int = 1
    cmd_ax: float = 0.0
    cmd_ay: float = 0.0
    cmd_tq: float = 0.0

    def state(self) -> State:
        return (self.x, self.y, self.vx, self.vy)

    def set_state(self, s: State) -> None:
        self.x, self.y, self.vx, self.vy = s

    def nose(self) -> Tuple[float, float]:
        return (math.sin(self.theta), math.cos(self.theta))


@dataclass
class Station:
    phi: float = 0.0  # port bearing, same angle convention as Ship.theta
    roll: float = math.radians(STATION_ROLL_DEG_S)

    def port_dir(self) -> Tuple[float, float]:
        return (math.sin(self.phi), math.cos(self.phi))

    def port_pos(self) -> Tuple[float, float]:
        d = self.port_dir()
        return (PORT_ARM * d[0], PORT_ARM * d[1])

    def port_vel(self) -> Tuple[float, float]:
        # d/dphi of (sin phi, cos phi) is (cos phi, -sin phi).
        return (PORT_ARM * self.roll * math.cos(self.phi), -PORT_ARM * self.roll * math.sin(self.phi))


@dataclass
class Gate:
    """Everything the capture predicate needs, recomputed every physics step."""

    rng: float
    speed: float
    lateral: float
    att_err: float  # rad
    axial: float
    rdot: float


@dataclass
class Inputs:
    vbar: float = 0.0
    rbar: float = 0.0
    yaw: float = 0.0
    fwd: float = 0.0
    aft: float = 0.0
    kill_rot: bool = False
    brake: bool = False
    pressed: Tuple[str, ...] = ()


def capture_ok(g: Gate) -> bool:
    return (
        g.rng < CONTACT_RANGE
        and g.speed < CAPTURE_SPEED
        and g.lateral < CAPTURE_LATERAL
        and abs(g.att_err) < math.radians(CAPTURE_ATT_DEG)
        and g.axial > -0.3
    )


def gate_of(ship: Ship, st: Station) -> Gate:
    px, py = st.port_pos()
    pvx, pvy = st.port_vel()
    rx, ry = ship.x - px, ship.y - py
    rvx, rvy = ship.vx - pvx, ship.vy - pvy
    rng = math.hypot(rx, ry)
    speed = math.hypot(rvx, rvy)
    nx, ny = st.port_dir()
    axial = rx * nx + ry * ny
    lateral = abs(rx * ny - ry * nx)
    att_err = wrap_pi(ship.theta - (st.phi + math.pi))
    rdot = (rx * rvx + ry * rvy) / rng if rng > 1e-9 else 0.0
    return Gate(rng, speed, lateral, att_err, axial, rdot)


def hits_structure(x: float, y: float, phi: float) -> bool:
    """Collision in station body axes: u = port direction, v = perpendicular."""
    if math.hypot(x, y) < HULL_R:
        return True
    ux, uy = math.sin(phi), math.cos(phi)
    vx, vy = math.cos(phi), -math.sin(phi)
    a = x * ux + y * uy
    b = x * vx + y * vy
    if -TRUSS_OUT <= a <= -TRUSS_IN and abs(b) <= TRUSS_HALF:
        return True
    return abs(a + PANEL_CTR) <= PANEL_LEN and PANEL_B0 <= abs(b) <= PANEL_B1


# --- Controller -----------------------------------------------------------------
class Pad:
    """Joystick wrapper: deadzones, defensive trigger normalisation, safe rumble."""

    def __init__(self) -> None:
        self.js: Optional[pygame.joystick.Joystick] = None
        self.name = ""
        # SDL reports Xbox triggers resting either at -1.0 or at 0.0 depending on the
        # driver and the pairing. Track the lowest value each trigger axis has ever
        # produced and rescale (raw - lo) / (1 - lo) into 0..1, holding off for the
        # first few frames so a late-arriving resting value of -1 cannot be read as
        # full throttle on startup.
        self._trig_lo = [0.0, 0.0]
        self._frames = 0
        self._rumble_cooldown = 0.0

    def attach(self, index: int = 0) -> bool:
        try:
            if pygame.joystick.get_count() <= index:
                return False
            js = pygame.joystick.Joystick(index)
            js.init()
        except pygame.error:
            return False
        self.js = js
        self.name = js.get_name()
        self._trig_lo = [0.0, 0.0]
        self._frames = 0
        return True

    def detach(self) -> None:
        self.js = None
        self.name = ""

    def connected(self) -> bool:
        return self.js is not None

    def _axis(self, i: int) -> float:
        js = self.js
        if js is None or i >= js.get_numaxes():
            return 0.0
        try:
            return float(js.get_axis(i))
        except pygame.error:
            return 0.0

    def stick(self, i: int) -> float:
        v = self._axis(i)
        if abs(v) < DEADZONE:
            return 0.0
        return clamp(math.copysign((abs(v) - DEADZONE) / (1.0 - DEADZONE), v), -1.0, 1.0)

    def trigger(self, which: int) -> float:
        raw = self._axis(4 + which)
        if raw < self._trig_lo[which]:
            self._trig_lo[which] = raw
        if self._frames < TRIGGER_SETTLE_FRAMES:
            return 0.0
        lo = self._trig_lo[which]
        span = 1.0 - lo
        v = (raw - lo) / span if span > 1e-6 else 0.0
        v = clamp(v, 0.0, 1.0)
        return 0.0 if v < 0.06 else v

    def tick(self, dt: float) -> None:
        self._frames += 1
        self._rumble_cooldown = max(0.0, self._rumble_cooldown - dt)

    def rumble(self, low: float, high: float, ms: int, force: bool = False) -> None:
        """Bluetooth rumble on macOS is frequently a silent no-op. Never let it raise."""
        js = self.js
        if js is None:
            return
        if not force and self._rumble_cooldown > 0.0:
            return
        self._rumble_cooldown = 0.0 if force else 0.1
        try:
            js.rumble(clamp(low, 0.0, 1.0), clamp(high, 0.0, 1.0), int(ms))
        except Exception:
            pass

    def stop_rumble(self) -> None:
        js = self.js
        if js is None:
            return
        try:
            js.stop_rumble()
        except Exception:
            pass


# --- Audio ----------------------------------------------------------------------
class Audio:
    """Everything synthesised with numpy. A dead mixer degrades to silence."""

    def __init__(self, enabled: bool = True) -> None:
        self.ok = False
        self.rate = 44100
        self.channels = 2
        self.dtype = np.int16
        self.hiss: Optional[pygame.mixer.Sound] = None
        self.chan: Optional[pygame.mixer.Channel] = None
        self.sounds: dict = {}
        if not enabled:
            return
        try:
            init = pygame.mixer.get_init()
            if init is None:
                return
            self.rate, size, self.channels = init
            self.dtype = {8: np.uint8, -8: np.int8, 16: np.uint16, -16: np.int16, 32: np.int32}.get(size, np.int16)
            self._build()
            self.ok = True
        except Exception:
            self.ok = False

    def _make(self, mono: np.ndarray) -> pygame.mixer.Sound:
        mono = np.clip(mono, -1.0, 1.0)
        peak = float(np.iinfo(self.dtype).max)
        if np.issubdtype(self.dtype, np.unsignedinteger):
            data = ((mono * 0.5 + 0.5) * peak).astype(self.dtype)
        else:
            data = (mono * peak * 0.85).astype(self.dtype)
        if self.channels > 1:
            data = np.repeat(data[:, None], self.channels, axis=1)
        return pygame.sndarray.make_sound(np.ascontiguousarray(data))

    def _t(self, dur: float) -> np.ndarray:
        return np.arange(int(self.rate * dur), dtype=np.float64) / self.rate

    def _build(self) -> None:
        rng = np.random.default_rng(1729)
        # Looping thruster hiss: band-limited noise with a slow rumble under it.
        t = self._t(1.0)
        noise = rng.standard_normal(t.size)
        kern = np.hanning(41)
        noise = np.convolve(noise, kern / kern.sum(), mode="same")
        noise /= np.max(np.abs(noise)) + 1e-9
        hiss = 0.75 * noise + 0.25 * np.sin(2 * math.pi * 70.0 * t)
        fade = np.minimum(1.0, np.minimum(t, t[-1] - t) / 0.02)
        self.hiss = self._make(hiss * fade * 0.9)

        t = self._t(0.18)
        env = np.exp(-t * 22.0)
        self.sounds["chime"] = self._make(0.6 * env * (np.sin(2 * math.pi * 880 * t) + 0.5 * np.sin(2 * math.pi * 1320 * t)))

        t = self._t(0.7)
        env = np.exp(-t * 7.0)
        crash = rng.standard_normal(t.size) * np.exp(-t * 16.0)
        self.sounds["thud"] = self._make(0.9 * env * (np.sin(2 * math.pi * 52 * t) + 0.6 * np.sin(2 * math.pi * 31 * t)) + 0.5 * crash)

        for name, f in (("blip", 660.0), ("deny", 180.0)):
            t = self._t(0.07)
            self.sounds[name] = self._make(0.4 * np.exp(-t * 35.0) * np.sin(2 * math.pi * f * t))

        try:
            self.chan = pygame.mixer.Channel(0)
        except Exception:
            self.chan = None

    def throttle(self, level: float) -> None:
        if not self.ok or self.chan is None or self.hiss is None:
            return
        try:
            if level <= 0.01:
                if self.chan.get_busy():
                    self.chan.stop()
                return
            if not self.chan.get_busy():
                self.chan.play(self.hiss, loops=-1)
            self.chan.set_volume(clamp(0.06 + 0.5 * level, 0.0, 1.0))
        except Exception:
            self.ok = False

    def play(self, name: str, volume: float = 1.0) -> None:
        if not self.ok:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        try:
            snd.set_volume(clamp(volume, 0.0, 1.0))
            snd.play()
        except Exception:
            self.ok = False

    def stop(self) -> None:
        if self.ok and self.chan is not None:
            try:
                self.chan.stop()
            except Exception:
                pass


# --- Best score -----------------------------------------------------------------
def load_best() -> int:
    try:
        with open(BEST_PATH, "r") as fh:
            return int(json.load(fh).get("best", 0))
    except Exception:
        return 0


def save_best(score: int) -> None:
    try:
        with open(BEST_PATH, "w") as fh:
            json.dump({"best": int(score)}, fh)
    except Exception:
        pass


# --- Game -----------------------------------------------------------------------
TITLE, FLYING, PAUSED, OVER = "title", "flying", "paused", "over"


@dataclass
class Session:
    mode: str = TITLE
    outcome: str = ""
    detail: str = ""
    score: int = 0
    new_best: bool = False
    elapsed: float = 0.0  # simulated seconds
    trail: Deque[Tuple[float, float]] = field(default_factory=lambda: deque(maxlen=900))
    trail_acc: float = 0.0
    scale: float = 3.0
    flash: float = 0.0


class Game:
    def __init__(self, mute: bool = False, smoke: int = 0) -> None:
        try:
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init()
        except Exception:
            pass
        pygame.init()
        pygame.joystick.init()
        pygame.display.set_caption("Orbital Rendezvous")
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        self.clock = pygame.time.Clock()
        self.audio = Audio(enabled=not mute)
        self.pad = Pad()
        self.pad.attach()
        self.smoke = smoke
        self.frame = 0
        self.f_big = self._font(34, True)
        self.f_mid = self._font(21, True)
        self.f_hud = self._font(17, True)
        self.f_small = self._font(14, True)
        self.stars = self._make_stars()
        self.earth = self._make_earth()
        self.best = load_best()
        self.ship = Ship()
        self.station = Station()
        self.sess = Session()
        self.reset()
        self.sess.mode = TITLE

    @staticmethod
    def _font(size: int, mono: bool) -> pygame.font.Font:
        try:
            return pygame.font.SysFont("menlo,dejavusansmono,consolas,couriernew", size, bold=False)
        except Exception:
            return pygame.font.Font(None, size)

    def _make_stars(self) -> pygame.Surface:
        surf = pygame.Surface((SCREEN_W, SCREEN_H))
        surf.fill(C_BG)
        rng = random.Random(4242)
        for _ in range(420):
            x, y = rng.randrange(SCREEN_W), rng.randrange(SCREEN_H)
            v = rng.randint(60, 230)
            r = 1 if v < 190 else 2
            pygame.draw.circle(surf, (v, v, min(255, v + 18)), (x, y), r)
        return surf

    def _make_earth(self) -> pygame.Surface:
        surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        cx, cy, r = SCREEN_W // 2, SCREEN_H + 1250, 1500
        for i in range(14, 0, -1):
            a = int(10 + 70 / i)
            pygame.draw.circle(surf, (40, 110, 200, a), (cx, cy), r + i * 7)
        pygame.draw.circle(surf, (14, 38, 72, 255), (cx, cy), r)
        rng = random.Random(7)
        for _ in range(60):
            a = rng.uniform(-0.9, 0.9)
            rr = rng.uniform(r * 0.90, r * 0.999)
            px, py = cx + math.sin(a) * rr, cy - math.cos(a) * rr
            pygame.draw.circle(surf, (28, 66, 104, 190), (int(px), int(py)), rng.randint(6, 26))
        pygame.draw.circle(surf, (120, 200, 255, 150), (cx, cy), r, 3)
        return surf

    # --- lifecycle --------------------------------------------------------------
    def reset(self) -> None:
        rng = random.Random()
        self.ship = Ship(
            x=rng.uniform(-8.0, 8.0),
            y=-rng.uniform(195.0, 208.0),
            vx=rng.uniform(-0.004, 0.004),
            vy=rng.uniform(0.016, 0.030),
            theta=math.pi * 0.5,
        )
        self.station = Station(phi=rng.uniform(0.0, 2.0 * math.pi))
        self.sess = Session(mode=FLYING, scale=3.0)
        self.sess.trail.append((self.ship.x, self.ship.y))
        self.audio.stop()
        self.pad.stop_rumble()

    def finish(self, outcome: str, detail: str, g: Gate) -> None:
        s = self.sess
        s.mode = OVER
        s.outcome = outcome
        s.detail = detail
        self.audio.stop()
        if outcome == "DOCKED":
            fuel_f = clamp(self.ship.fuel / FUEL_DV, 0.0, 1.0)
            soft_f = clamp(1.0 - g.speed / CAPTURE_SPEED, 0.0, 1.0)
            algn_f = clamp(1.0 - abs(math.degrees(g.att_err)) / CAPTURE_ATT_DEG, 0.0, 1.0)
            time_f = clamp(1.0 - s.elapsed / MISSION_SIM_SECONDS, 0.0, 1.0)
            s.score = int(1000 + 600 * fuel_f + 400 * soft_f + 300 * algn_f + 400 * time_f)
            self.audio.play("chime", 0.9)
            self.pad.rumble(0.4, 0.8, 130, force=True)
            pygame.time.set_timer(pygame.USEREVENT + 1, 220, loops=1)
            if s.score > self.best:
                self.best = s.score
                s.new_best = True
                save_best(s.score)
        else:
            s.score = 0
            self.audio.play("thud", 1.0)
            self.pad.rumble(1.0, 1.0, 600, force=True)

    # --- input ------------------------------------------------------------------
    def poll(self, dt: float) -> Tuple[Inputs, bool]:
        pressed: List[str] = []
        running = True
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.USEREVENT + 1:
                self.audio.play("chime", 0.7)
            elif ev.type == pygame.JOYDEVICEADDED:
                self.pad.attach(ev.device_index if hasattr(ev, "device_index") else 0)
            elif ev.type == pygame.JOYDEVICEREMOVED:
                self.pad.detach()
            elif ev.type == pygame.JOYBUTTONDOWN:
                pressed.append({0: "start", 1: "brake", 6: "pause", 4: "restart", 9: "auth_dn", 10: "auth_up"}.get(ev.button, ""))
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                pressed.append(
                    {
                        pygame.K_RETURN: "start",
                        pygame.K_SPACE: "start",
                        pygame.K_p: "pause",
                        pygame.K_r: "restart",
                        pygame.K_LEFTBRACKET: "auth_dn",
                        pygame.K_RIGHTBRACKET: "auth_up",
                    }.get(ev.key, "")
                )
        self.pad.tick(dt)

        inp = Inputs()
        if self.smoke:
            inp = self._smoke_inputs()
            return inp, running

        keys = pygame.key.get_pressed()
        kx = (1.0 if keys[pygame.K_d] else 0.0) - (1.0 if keys[pygame.K_a] else 0.0)
        ky = (1.0 if keys[pygame.K_w] else 0.0) - (1.0 if keys[pygame.K_s] else 0.0)
        kyaw = (1.0 if keys[pygame.K_e] else 0.0) - (1.0 if keys[pygame.K_q] else 0.0)

        inp.vbar = clamp(self.pad.stick(0) + kx, -1.0, 1.0)
        inp.rbar = clamp(-self.pad.stick(1) + ky, -1.0, 1.0)  # SDL stick-up is negative
        inp.yaw = clamp(-self.pad.stick(2) - kyaw, -1.0, 1.0)  # stick-right yaws clockwise
        inp.fwd = clamp(self.pad.trigger(1) + (1.0 if keys[pygame.K_f] else 0.0), 0.0, 1.0)
        inp.aft = clamp(self.pad.trigger(0) + (1.0 if keys[pygame.K_v] else 0.0), 0.0, 1.0)
        js = self.pad.js
        held = (lambda b: bool(js.get_button(b)) if js is not None and b < js.get_numbuttons() else False)
        inp.kill_rot = held(0) or keys[pygame.K_k]
        inp.brake = held(1) or keys[pygame.K_j]
        inp.pressed = tuple(p for p in pressed if p)
        return inp, running

    def _smoke_inputs(self) -> Inputs:
        """Scripted input for the headless smoke run: no controller, no hands."""
        f = self.frame
        inp = Inputs()
        inp.vbar = math.sin(f * 0.031)
        inp.rbar = math.cos(f * 0.019) * 0.6
        inp.yaw = math.sin(f * 0.011)
        inp.fwd = 0.5 + 0.5 * math.sin(f * 0.007)
        inp.aft = 0.0
        inp.kill_rot = (f // 90) % 4 == 1
        inp.brake = (f // 90) % 4 == 3
        tags: List[str] = []
        if f == 5:
            tags.append("start")
        if f % 137 == 0:
            tags.append("auth_up")
        if f % 311 == 0:
            tags.append("pause")
        if f == 420:
            tags.append("restart")
        inp.pressed = tuple(tags)
        return inp

    # --- simulation -------------------------------------------------------------
    def command(self, inp: Inputs) -> Tuple[float, float, float, float]:
        """Return (ax, ay, angular_accel, fuel_multiplier) in simulated units."""
        a = THRUST_LEVELS[self.ship.authority]
        mult = 1.0
        if inp.brake:
            sp = math.hypot(self.ship.vx, self.ship.vy)
            if sp > 1e-4:
                k = min(1.0, sp / (a * 2.0))
                ax, ay = -self.ship.vx / sp * a * k, -self.ship.vy / sp * a * k
            else:
                ax, ay = 0.0, 0.0
            mult = BRAKE_PENALTY
        else:
            nx, ny = self.ship.nose()
            axial = inp.fwd - inp.aft
            ax = a * (inp.rbar + axial * nx)
            ay = a * (inp.vbar + axial * ny)
            mag = math.hypot(ax, ay)
            if mag > a:
                ax, ay = ax / mag * a, ay / mag * a

        tq_max = math.radians(ROT_ACCEL) * ROT_AUTH_SCALE[self.ship.authority]
        if inp.kill_rot:
            tq = clamp(-self.ship.omega / PHYS_DT, -tq_max, tq_max)
        else:
            tq = tq_max * inp.yaw
        return ax, ay, tq, mult

    def step(self, inp: Inputs) -> None:
        sh, st, s = self.ship, self.station, self.sess
        ax, ay, tq, mult = self.command(inp)

        if sh.fuel <= 0.0:
            ax = ay = tq = 0.0
            sh.fuel = 0.0
        sh.cmd_ax, sh.cmd_ay, sh.cmd_tq = ax, ay, tq

        burn = math.hypot(ax, ay) * PHYS_DT * mult + ROT_FUEL_COEF * abs(math.degrees(tq)) * PHYS_DT
        sh.fuel = max(0.0, sh.fuel - burn)

        sh.set_state(rk4_step(sh.state(), PHYS_DT, ax, ay))
        sh.omega = clamp(sh.omega + tq * PHYS_DT, -math.radians(MAX_RATE), math.radians(MAX_RATE))
        sh.theta = wrap_pi(sh.theta + sh.omega * PHYS_DT)
        st.phi = (st.phi + st.roll * PHYS_DT) % (2.0 * math.pi)
        s.elapsed += PHYS_DT

        s.trail_acc += PHYS_DT
        if s.trail_acc >= 2.0:
            s.trail_acc = 0.0
            s.trail.append((sh.x, sh.y))

        g = gate_of(sh, st)
        if hits_structure(sh.x, sh.y, st.phi):
            self.finish("COLLISION", "Struck station structure.", g)
        elif g.rng < CONTACT_RANGE:
            if capture_ok(g):
                self.finish("DOCKED", "Soft capture confirmed.", g)
            elif g.speed >= CAPTURE_SPEED:
                self.finish("CRASH", "Contact at %.3f m/s -- limit %.2f m/s." % (g.speed, CAPTURE_SPEED), g)
        elif s.elapsed >= MISSION_SIM_SECONDS:
            self.finish("TIME OUT", "Mission clock expired.", g)
        elif math.hypot(sh.x, sh.y) > 1500.0:
            self.finish("LOST", "Drifted out of the control box.", g)

    # --- projection -------------------------------------------------------------
    def camera(self) -> Tuple[float, float, float]:
        g = gate_of(self.ship, self.station)
        want = clamp(0.42 * SCREEN_H / (g.rng * 0.5 + 6.0), 0.9, 45.0)
        self.sess.scale += (want - self.sess.scale) * 0.06
        px, py = self.station.port_pos()
        return ((self.ship.x + px) * 0.5, (self.ship.y + py) * 0.5, self.sess.scale)

    @staticmethod
    def project(x: float, y: float, cx: float, cy: float, sc: float) -> Tuple[int, int]:
        return (int(SCREEN_W * 0.5 + (y - cy) * sc), int(SCREEN_H * 0.5 - (x - cx) * sc))

    # --- drawing ----------------------------------------------------------------
    def text(self, s: str, x: int, y: int, col: Tuple[int, int, int], font: pygame.font.Font, right: bool = False) -> None:
        img = font.render(s, True, col)
        self.screen.blit(img, (x - img.get_width() if right else x, y))

    def draw_station(self, cx: float, cy: float, sc: float, g: Gate) -> None:
        phi = self.station.phi
        ux, uy = math.sin(phi), math.cos(phi)
        vx, vy = math.cos(phi), -math.sin(phi)
        P = lambda a, b: self.project(a * ux + b * vx, a * uy + b * vy, cx, cy, sc)

        truss = [P(-TRUSS_IN, TRUSS_HALF), P(-TRUSS_OUT, TRUSS_HALF), P(-TRUSS_OUT, -TRUSS_HALF), P(-TRUSS_IN, -TRUSS_HALF)]
        pygame.draw.polygon(self.screen, (38, 42, 50), truss)
        pygame.draw.polygon(self.screen, C_STATION, truss, max(1, int(sc * 0.14)))
        for k in range(1, 8):
            f = TRUSS_IN + (TRUSS_OUT - TRUSS_IN) * k / 8.0
            pygame.draw.line(self.screen, (80, 88, 100), P(-f, TRUSS_HALF), P(-f + 2.0, -TRUSS_HALF), 1)
        for sgn in (1.0, -1.0):
            quad = [P(-PANEL_CTR + PANEL_LEN, sgn * PANEL_B0), P(-PANEL_CTR - PANEL_LEN, sgn * PANEL_B0),
                    P(-PANEL_CTR - PANEL_LEN, sgn * PANEL_B1), P(-PANEL_CTR + PANEL_LEN, sgn * PANEL_B1)]
            pygame.draw.polygon(self.screen, (24, 36, 70), quad)
            pygame.draw.polygon(self.screen, (70, 100, 160), quad, max(1, int(sc * 0.12)))
            for k in range(1, 6):
                f = PANEL_B0 + (PANEL_B1 - PANEL_B0) * k / 6.0
                pygame.draw.line(self.screen, (50, 78, 130), P(-PANEL_CTR + PANEL_LEN, sgn * f), P(-PANEL_CTR - PANEL_LEN, sgn * f), 1)
            pygame.draw.line(self.screen, C_STATION, P(-PANEL_CTR, sgn * TRUSS_HALF), P(-PANEL_CTR, sgn * PANEL_B0), max(1, int(sc * 0.2)))

        hull = [self.project(HULL_R * math.sin(phi + k * math.pi / 4), HULL_R * math.cos(phi + k * math.pi / 4), cx, cy, sc) for k in range(8)]
        pygame.draw.polygon(self.screen, (44, 48, 58), hull)
        pygame.draw.polygon(self.screen, C_STATION, hull, max(1, int(sc * 0.18)))
        pygame.draw.line(self.screen, (170, 180, 195), P(HULL_R - 1.0, 0.0), P(PORT_ARM - PORT_DRAW_R, 0.0), max(2, int(sc * 0.7)))

        # Approach corridor: dashed cone out from the port along its normal.
        for s_ang in (-1.0, 0.0, 1.0):
            ang = phi + s_ang * math.radians(CORRIDOR_HALF_DEG)
            for k in range(0, 16, 2):
                r0 = PORT_ARM + CORRIDOR_LEN * k / 16.0
                r1 = PORT_ARM + CORRIDOR_LEN * (k + 1) / 16.0
                p0 = self.project(r0 * math.sin(ang), r0 * math.cos(ang), cx, cy, sc)
                p1 = self.project(r1 * math.sin(ang), r1 * math.cos(ang), cx, cy, sc)
                pygame.draw.line(self.screen, (40, 90, 80) if s_ang else (55, 120, 100), p0, p1, 1)

        pc = self.project(PORT_ARM * ux, PORT_ARM * uy, cx, cy, sc)
        good = capture_ok(g)
        col = C_GOOD if good else (C_WARN if g.rng < 25.0 else (90, 160, 140))
        for k, f in enumerate((1.0, 0.66, 0.33)):
            pygame.draw.circle(self.screen, col, pc, max(2, int(PORT_DRAW_R * f * sc)), max(1, int(sc * 0.12)))
        tip = self.project((PORT_ARM + 2.2) * ux, (PORT_ARM + 2.2) * uy, cx, cy, sc)
        pygame.draw.line(self.screen, col, pc, tip, max(1, int(sc * 0.12)))

    def draw_ship(self, cx: float, cy: float, sc: float) -> None:
        sh = self.ship
        th = sh.theta
        bx, by = math.sin(th), math.cos(th)  # nose, in (x, y)
        sx, sy = math.cos(th), -math.sin(th)  # starboard, in (x, y)
        B = lambda f, s: self.project(sh.x + f * bx + s * sx, sh.y + f * by + s * sy, cx, cy, sc)

        amag = math.hypot(sh.cmd_ax, sh.cmd_ay)
        if amag > 1e-7:
            L = SHIP_HALF_LEN * (1.0 + 2.6 * amag / THRUST_LEVELS[-1])
            dx, dy = -sh.cmd_ax / amag, -sh.cmd_ay / amag
            px, py = -dy, dx
            tipp = self.project(sh.x + dx * L, sh.y + dy * L, cx, cy, sc)
            w = SHIP_HALF_LEN * 0.45
            a = self.project(sh.x + px * w, sh.y + py * w, cx, cy, sc)
            b = self.project(sh.x - px * w, sh.y - py * w, cx, cy, sc)
            pygame.draw.polygon(self.screen, (255, 190, 90), [a, b, tipp])
            pygame.draw.polygon(self.screen, (255, 245, 210), [a, b, self.project(sh.x + dx * L * 0.45, sh.y + dy * L * 0.45, cx, cy, sc)])
        if abs(sh.cmd_tq) > 1e-6:
            f = clamp(abs(sh.cmd_tq) / (math.radians(ROT_ACCEL) * ROT_AUTH_SCALE[sh.authority]), 0.0, 1.0)
            sgn = 1.0 if sh.cmd_tq > 0 else -1.0
            for nose_side, lat in ((1.0, -sgn), (-1.0, sgn)):
                root = B(nose_side * SHIP_HALF_LEN * 0.8, lat * 0.5)
                tipq = B(nose_side * SHIP_HALF_LEN * 0.8, lat * (0.5 + 1.1 * f))
                pygame.draw.line(self.screen, (255, 200, 120), root, tipq, max(1, int(sc * 0.12)))

        body = [B(SHIP_HALF_LEN, 0.0), B(-SHIP_HALF_LEN * 0.7, 0.62), B(-SHIP_HALF_LEN, 0.0), B(-SHIP_HALF_LEN * 0.7, -0.62)]
        pygame.draw.polygon(self.screen, (30, 40, 55), body)
        pygame.draw.polygon(self.screen, C_SHIP, body, max(1, int(sc * 0.09)))
        pygame.draw.line(self.screen, (120, 220, 255), B(SHIP_HALF_LEN * 0.2, 0.0), B(SHIP_HALF_LEN, 0.0), max(1, int(sc * 0.09)))
        if sc < 6.0:
            here = self.project(sh.x, sh.y, cx, cy, sc)
            pygame.draw.circle(self.screen, C_SHIP, here, 6, 1)
            pygame.draw.line(self.screen, (120, 220, 255), here, (here[0] + int(math.cos(th) * 14), here[1] - int(math.sin(th) * 14)), 1)

    def draw_trail(self, cx: float, cy: float, sc: float) -> None:
        pts = list(self.sess.trail)
        if len(pts) < 2:
            return
        n = len(pts)
        for i in range(1, n):
            p0 = self.project(pts[i - 1][0], pts[i - 1][1], cx, cy, sc)
            p1 = self.project(pts[i][0], pts[i][1], cx, cy, sc)
            if abs(p1[0] - p0[0]) > 900 or abs(p1[1] - p0[1]) > 900:
                continue
            if max(abs(p0[0]), abs(p1[0])) > 9000 or max(abs(p0[1]), abs(p1[1])) > 9000:
                continue
            f = i / n
            pygame.draw.line(self.screen, (int(C_TRAIL[0] * f), int(C_TRAIL[1] * f), int(C_TRAIL[2] * f)), p0, p1, 1)

    def draw_inset(self) -> None:
        w, h = 250, 250
        ox, oy = SCREEN_W - w - 18, SCREEN_H - h - 18
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        panel.fill((8, 16, 20, 190))
        self.screen.blit(panel, (ox, oy))
        pygame.draw.rect(self.screen, (40, 90, 80), (ox, oy, w, h), 1)
        span = max(60.0, math.hypot(self.ship.x, self.ship.y) * 1.25, *(abs(v) for p in self.sess.trail for v in p))
        k = (min(w, h) * 0.5 - 14) / span
        cx, cy = ox + w // 2, oy + h // 2
        pygame.draw.line(self.screen, (34, 70, 66), (ox + 6, cy), (ox + w - 6, cy), 1)
        pygame.draw.line(self.screen, (34, 70, 66), (cx, oy + 6), (cx, oy + h - 6), 1)
        self.text("+V", ox + w - 24, cy - 18, C_DIM, self.f_small)
        self.text("+R", cx + 5, oy + 6, C_DIM, self.f_small)
        pts = [(cx + int(p[1] * k), cy - int(p[0] * k)) for p in self.sess.trail]
        if len(pts) > 1:
            pygame.draw.lines(self.screen, (60, 120, 150), False, pts, 1)
        pygame.draw.circle(self.screen, (160, 170, 185), (cx, cy), max(2, int(HULL_R * k)), 1)
        px, py = self.station.port_pos()
        pygame.draw.circle(self.screen, C_GOOD, (cx + int(py * k), cy - int(px * k)), 3)
        pygame.draw.circle(self.screen, C_SHIP, (cx + int(self.ship.y * k), cy - int(self.ship.x * k)), 3)
        self.text("HILL FRAME  %.0f m" % span, ox + 8, oy + h - 20, C_DIM, self.f_small)

    def draw_hud(self, g: Gate) -> None:
        sh, s = self.ship, self.sess
        remain = max(0.0, MISSION_SIM_SECONDS - s.elapsed)
        rows: Sequence[Tuple[str, str, Tuple[int, int, int]]] = (
            ("RANGE", "%8.2f m" % g.rng, C_HUD),
            ("R-DOT", "%+8.4f m/s" % g.rdot, C_GOOD if g.rdot < 0 else C_WARN),
            ("SPEED", "%8.4f m/s" % g.speed, C_HUD),
            ("R-BAR dx", "%+8.2f m" % sh.x, C_HUD),
            ("V-BAR dy", "%+8.2f m" % sh.y, C_HUD),
            ("LATERAL", "%8.2f m" % g.lateral, C_HUD),
            ("ATT ERR", "%+8.2f deg" % math.degrees(g.att_err), C_HUD),
            ("YAW RATE", "%+8.3f deg/s" % math.degrees(sh.omega), C_DIM),
        )
        back = pygame.Surface((252, 24 + 22 * len(rows)), pygame.SRCALPHA)
        back.fill((4, 10, 14, 140))
        self.screen.blit(back, (8, 12))
        for i, (k, v, c) in enumerate(rows):
            y = 20 + i * 22
            self.text(k, 20, y, C_DIM, self.f_hud)
            self.text(v, 230, y, c, self.f_hud, right=True)

        self.text("TIME  x%g" % TIME_SCALE, SCREEN_W - 20, 20, C_DIM, self.f_hud, right=True)
        tcol = C_BAD if remain < 600 else (C_WARN if remain < 1500 else C_HUD)
        self.text("T-%05.0f s sim  (%4.0f s real)" % (remain, remain / TIME_SCALE), SCREEN_W - 20, 42, tcol, self.f_hud, right=True)
        self.text("RCS  %s" % THRUST_NAMES[sh.authority], SCREEN_W - 20, 64, C_HUD, self.f_hud, right=True)
        fcol = C_BAD if sh.fuel <= 0.0 else (C_WARN if sh.fuel < FUEL_DV * 0.25 else C_GOOD)
        self.text("FUEL %5.3f m/s dv" % sh.fuel, SCREEN_W - 20, 86, fcol, self.f_hud, right=True)
        bw = 240
        pygame.draw.rect(self.screen, (40, 60, 60), (SCREEN_W - 20 - bw, 110, bw, 10), 1)
        pygame.draw.rect(self.screen, fcol, (SCREEN_W - 19 - bw, 111, int((bw - 2) * clamp(sh.fuel / FUEL_DV, 0, 1)), 8))

        # Time until the rolling port sweeps past the ship's current bearing.
        bearing = math.atan2(sh.x, sh.y)
        dphi = (bearing - self.station.phi) % (2.0 * math.pi)
        eta = dphi / self.station.roll
        self.text("PORT ETA %5.0f s sim" % eta, SCREEN_W - 20, 132, C_DIM, self.f_hud, right=True)

        gates = (
            ("RANGE   < %.2f m" % CONTACT_RANGE, g.rng < CONTACT_RANGE),
            ("SPEED   < %.2f m/s" % CAPTURE_SPEED, g.speed < CAPTURE_SPEED),
            ("LATERAL < %.2f m" % CAPTURE_LATERAL, g.lateral < CAPTURE_LATERAL),
            ("ATTITUDE< %.1f deg" % CAPTURE_ATT_DEG, abs(math.degrees(g.att_err)) < CAPTURE_ATT_DEG),
        )
        back = pygame.Surface((252, 132), pygame.SRCALPHA)
        back.fill((4, 10, 14, 140))
        self.screen.blit(back, (8, SCREEN_H - 170))
        self.text("CAPTURE GATE", 20, SCREEN_H - 162, C_DIM, self.f_hud)
        for i, (label, ok) in enumerate(gates):
            y = SCREEN_H - 136 + i * 22
            self.text("OK " if ok else " . ", 20, y, C_GOOD if ok else C_DIM, self.f_hud)
            self.text(label, 56, y, C_GOOD if ok else C_DIM, self.f_hud)

        if sh.fuel <= 0.0:
            self.text("PROPELLANT EXHAUSTED -- BALLISTIC", 300, 20, C_BAD, self.f_mid)
        self.text("<- -V-BAR      EARTH / NADIR IS DOWN      +V-BAR ->", SCREEN_W // 2 - 290, SCREEN_H - 26, (66, 98, 108), self.f_small)

    def draw_title(self) -> None:
        self.screen.blit(self.stars, (0, 0))
        self.screen.blit(self.earth, (0, 0))
        cx = SCREEN_W // 2
        self.text("ORBITAL RENDEZVOUS", cx - 200, 70, C_HUD, self.f_big)
        self.text("Clohessy-Wiltshire docking, 400 km circular LEO, n = %.6f rad/s" % N_MEAN, cx - 300, 118, C_DIM, self.f_hud)
        lines = (
            ("LEFT STICK", "translate  X = V-bar (along-track), Y = R-bar (radial)"),
            ("RIGHT STICK X", "yaw torque"),
            ("RT / LT", "translate along / against the nose"),
            ("LB / RB", "RCS authority  FINE / MED / COARSE"),
            ("A", "kill rotation"),
            ("B", "kill relative velocity (panic brake, 2x fuel)"),
            ("MENU / VIEW", "pause / restart"),
            ("", ""),
            ("OBJECTIVE", "range < %.1f m, speed < %.2f m/s, lateral < %.2f m, attitude < %.0f deg" % (CONTACT_RANGE, CAPTURE_SPEED, CAPTURE_LATERAL, CAPTURE_ATT_DEG)),
            ("WATCH OUT", "burning prograde raises your orbit and drops you BEHIND the station"),
            ("", "the station rolls -- the port sweeps past you, so time the contact"),
        )
        for i, (k, v) in enumerate(lines):
            self.text(k, cx - 300, 180 + i * 28, C_GOOD, self.f_hud)
            self.text(v, cx - 130, 180 + i * 28, C_HUD if k else C_DIM, self.f_hud)
        if self.best:
            self.text("PERSONAL BEST  %d" % self.best, cx - 300, 520, C_WARN, self.f_mid)
        if self.pad.connected():
            msg, col = "%s  --  press A to launch" % self.pad.name, C_GOOD
        else:
            msg, col = "Waiting for a controller...", C_WARN
        self.text(msg, cx - 300, 566, col, self.f_mid)
        self.text("Keyboard fallback: ENTER launch, WASD translate, Q/E yaw, F/V nose thrust,", cx - 300, 604, C_DIM, self.f_small)
        self.text("K kill rotation, J brake, [ ] authority, P pause, R restart, ESC quit.", cx - 300, 622, C_DIM, self.f_small)

    def draw_over(self) -> None:
        s = self.sess
        panel = pygame.Surface((760, 330), pygame.SRCALPHA)
        panel.fill((6, 14, 18, 247))
        self.screen.blit(panel, (SCREEN_W // 2 - 380, SCREEN_H // 2 - 165))
        pygame.draw.rect(self.screen, C_DIM, (SCREEN_W // 2 - 380, SCREEN_H // 2 - 165, 760, 330), 1)
        x0 = SCREEN_W // 2 - 340
        col = C_GOOD if s.outcome == "DOCKED" else C_BAD
        self.text(s.outcome, x0, SCREEN_H // 2 - 140, col, self.f_big)
        self.text(s.detail, x0, SCREEN_H // 2 - 96, C_HUD, self.f_hud)
        self.text("SCORE  %d" % s.score, x0, SCREEN_H // 2 - 56, C_HUD, self.f_mid)
        if s.new_best:
            self.text("NEW BEST", x0 + 230, SCREEN_H // 2 - 54, C_WARN, self.f_mid)
        self.text("BEST   %d" % self.best, x0, SCREEN_H // 2 - 24, C_DIM, self.f_hud)
        self.text("FUEL LEFT  %.3f m/s dv of %.1f" % (self.ship.fuel, FUEL_DV), x0, SCREEN_H // 2 + 10, C_DIM, self.f_hud)
        self.text("ELAPSED    %.0f s sim  (%.0f s real)" % (s.elapsed, s.elapsed / TIME_SCALE), x0, SCREEN_H // 2 + 34, C_DIM, self.f_hud)
        self.text("A / ENTER to fly again      VIEW / R to restart      ESC to quit", x0, SCREEN_H // 2 + 100, C_HUD, self.f_hud)

    def draw(self, g: Gate) -> None:
        if self.sess.mode == TITLE:
            self.draw_title()
            return
        self.screen.blit(self.stars, (0, 0))
        self.screen.blit(self.earth, (0, 0))
        cx, cy, sc = self.camera()
        self.draw_trail(cx, cy, sc)
        self.draw_station(cx, cy, sc, g)
        self.draw_ship(cx, cy, sc)
        self.draw_hud(g)
        self.draw_inset()
        if self.sess.mode == PAUSED:
            self.text("PAUSED", SCREEN_W // 2 - 70, SCREEN_H // 2 - 20, C_WARN, self.f_big)
        elif self.sess.mode == OVER:
            self.draw_over()

    # --- loop -------------------------------------------------------------------
    def run(self) -> int:
        running = True
        acc = 0.0
        while running:
            dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            inp, running = self.poll(dt)
            s = self.sess

            if "restart" in inp.pressed:
                self.audio.play("blip")
                self.reset()
            if s.mode == TITLE:
                if "start" in inp.pressed:
                    self.audio.play("blip")
                    self.reset()
            elif s.mode == OVER:
                if "start" in inp.pressed:
                    self.audio.play("blip")
                    self.reset()
            else:
                if "pause" in inp.pressed:
                    s.mode = PAUSED if s.mode == FLYING else FLYING
                    self.audio.play("blip")
                if "auth_up" in inp.pressed or "auth_dn" in inp.pressed:
                    d = 1 if "auth_up" in inp.pressed else -1
                    self.ship.authority = int(clamp(self.ship.authority + d, 0, len(THRUST_LEVELS) - 1))
                    self.audio.play("blip" if d > 0 else "deny")

            if s.mode == FLYING:
                acc += dt * TIME_SCALE
                guard = 0
                while acc >= PHYS_DT and s.mode == FLYING and guard < 400:
                    self.step(inp)
                    acc -= PHYS_DT
                    guard += 1
                if s.mode != FLYING:
                    acc = 0.0
                lvl = math.hypot(self.ship.cmd_ax, self.ship.cmd_ay) / THRUST_LEVELS[-1]
                self.audio.throttle(clamp(lvl, 0.0, 1.0))
                if lvl > 0.02:
                    self.pad.rumble(0.08 + 0.35 * clamp(lvl, 0.0, 1.0), 0.0, 120)
            else:
                self.ship.cmd_ax = self.ship.cmd_ay = self.ship.cmd_tq = 0.0
                self.audio.throttle(0.0)

            self.draw(gate_of(self.ship, self.station))
            pygame.display.flip()
            self.frame += 1
            if self.smoke and self.frame >= self.smoke:
                running = False

        self.audio.stop()
        self.pad.stop_rumble()
        pygame.quit()
        return 0


# --- Self test ------------------------------------------------------------------
def selftest() -> int:
    fails: List[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        print("  %-52s %s%s" % (name, "PASS" if cond else "FAIL", ("  " + note) if note else ""))
        if not cond:
            fails.append(name)

    print("mean motion n = %.8f rad/s   orbit period = %.1f s" % (N_MEAN, 2 * math.pi / N_MEAN))

    print("\n(a) RK4 vs closed-form CW solution")
    cases: Sequence[State] = ((0.0, -150.0, 0.0, 0.0), (0.0, -150.0, 0.004, 0.0), (30.0, -195.0, -0.01, 0.05), (10.0, 5.0, 0.0, -2 * N_MEAN * 10.0))
    worst = 0.0
    for s0 in cases:
        s = s0
        for _ in range(int(3000.0 / PHYS_DT)):
            s = rk4_step(s, PHYS_DT, 0.0, 0.0)
        a = cw_analytic(s0, 3000.0)
        worst = max(worst, max(abs(s[i] - a[i]) for i in range(2)))
    check("position error after 3000 s < 1e-6 m", worst < 1e-6, "worst %.2e m" % worst)
    s = (0.0, -150.0, 0.0, 0.0)
    for _ in range(int(3000.0 / PHYS_DT)):
        s = rk4_step(s, PHYS_DT, 0.0, 0.0)
    check("pure V-bar offset is a free equilibrium", abs(s[1] + 150.0) < 1e-9 and abs(s[0]) < 1e-9, "y = %.12f" % s[1])

    print("\n(b) prograde burn drives you backwards and away (Coriolis)")
    s = (0.0, -200.0, 0.0, 0.0)
    for _ in range(int(60.0 / PHYS_DT)):
        s = rk4_step(s, PHYS_DT, 0.0, 0.001)  # +V-bar burn, dv = 0.06 m/s
    for _ in range(int(2940.0 / PHYS_DT)):
        s = rk4_step(s, PHYS_DT, 0.0, 0.0)
    check("along-track separation grew", abs(s[1]) > 200.0, "y %.1f -> %.1f m" % (-200.0, s[1]))
    check("ended further BEHIND, not ahead", s[1] < -200.0)
    check("prograde burn raised the orbit (x > 0)", s[0] > 0.0, "x = %+.1f m" % s[0])
    sr = (0.0, -200.0, 0.0, 0.0)
    for _ in range(int(60.0 / PHYS_DT)):
        sr = rk4_step(sr, PHYS_DT, 0.001, 0.0)  # pure radial (+R-bar) push
    burn_end = sr
    period = 2.0 * math.pi / N_MEAN
    for _ in range(int(0.5 * period / PHYS_DT)):
        sr = rk4_step(sr, PHYS_DT, 0.0, 0.0)
    half = sr
    for _ in range(int(0.5 * period / PHYS_DT)):
        sr = rk4_step(sr, PHYS_DT, 0.0, 0.0)
    check("radial push swings far backwards at half an orbit", half[1] - burn_end[1] < -50.0, "dy = %+.1f m" % (half[1] - burn_end[1]))
    check("...mirroring the radial offset about zero", abs(half[0] + burn_end[0]) < 0.01, "x %+.3f -> %+.3f m" % (burn_end[0], half[0]))
    check("...and the whole loop closes after a full orbit", abs(sr[0] - burn_end[0]) < 0.02 and abs(sr[1] - burn_end[1]) < 0.5, "x %+.3f m, dy %+.3f m" % (sr[0], sr[1] - burn_end[1]))

    print("\n(c) RK4 stability over many steps")
    amp = 25.0
    s0 = (amp, 0.0, 0.0, -2.0 * N_MEAN * amp)  # closed 2:1 natural-motion ellipse
    s = s0
    steps = 400000  # ~3.6 orbits at PHYS_DT
    peak = 0.0
    for _ in range(steps):
        s = rk4_step(s, PHYS_DT, 0.0, 0.0)
        peak = max(peak, abs(s[0]))
    ref = cw_analytic(s0, steps * PHYS_DT)
    err = max(abs(s[i] - ref[i]) for i in range(2))
    check("%d steps track the closed form" % steps, err < 1e-6, "error %.2e m" % err)
    check("radial amplitude neither grows nor decays", abs(peak - amp) < 1e-6, "peak %.9f m of %.1f" % (peak, amp))
    sv = (0.0, -40.0, 0.0, 0.0)
    for _ in range(400000):
        sv = rk4_step(sv, PHYS_DT, 0.0, 0.0)
    check("400000 steps on V-bar stay bounded", abs(sv[1] + 40.0) < 1e-6 and abs(sv[0]) < 1e-6)

    print("\n(d) capture predicate")
    st = Station(phi=0.0)  # port at (x, y) = (0, 12), outward normal +V-bar
    px, py = st.port_pos()
    pvx, pvy = st.port_vel()

    def mk(dr: float, closing: float, lat: float, att_deg: float) -> Gate:
        sh = Ship(x=px + lat, y=py + dr, vx=pvx, vy=pvy - closing, theta=math.pi + math.radians(att_deg))
        return gate_of(sh, st)

    check("good contact accepted", capture_ok(mk(0.6, 0.04, 0.1, 2.0)))
    check("too fast rejected", not capture_ok(mk(0.6, 0.35, 0.1, 2.0)))
    check("misaligned attitude rejected", not capture_ok(mk(0.6, 0.04, 0.1, 25.0)))
    check("lateral miss rejected", not capture_ok(mk(0.2, 0.04, 1.4, 2.0)))
    check("out of range rejected", not capture_ok(mk(4.0, 0.04, 0.1, 2.0)))
    check("port's own motion is not counted as closing speed", capture_ok(mk(0.5, 0.0, 0.0, 0.0)), "port tip %.4f m/s" % math.hypot(pvx, pvy))
    check("hull collision detected", hits_structure(0.0, 0.0, 0.0) and hits_structure(0.0, 6.0, 0.0))
    check("truss collision detected", hits_structure(0.0, -20.0, 0.0))
    check("radiator panel collision detected", hits_structure(10.0, -22.0, 0.0) and hits_structure(-10.0, -22.0, 0.0))
    check("port side is clear structure out to the port", all(not hits_structure(r * math.sin(0.0), r * math.cos(0.0), 0.0) for r in (8.0, 12.0, PORT_ARM, 20.0, 40.0)))
    check("a loiter point just outside the port is safe", not hits_structure(0.0, PORT_ARM + 2.0, 0.0))

    print("\n(e) trigger normalisation, both SDL conventions")

    class _FakeJS:
        def __init__(self, vals: Sequence[float]) -> None:
            self.vals = list(vals)

        def get_numaxes(self) -> int:
            return 6

        def get_axis(self, i: int) -> float:
            return self.vals[i]

    for label, rest, full in (("resting at -1", -1.0, 1.0), ("resting at 0", 0.0, 1.0)):
        pad = Pad()
        pad.js = _FakeJS([0.0] * 4 + [rest, rest])  # type: ignore[assignment]
        startup = max(pad.trigger(1) for _ in range(TRIGGER_SETTLE_FRAMES + 5) if not pad.tick(0.016))
        pad.js.vals[5] = full  # type: ignore[union-attr]
        pressed = pad.trigger(1)
        pad.js.vals[5] = rest  # type: ignore[union-attr]
        released = pad.trigger(1)
        check("%s: no thrust at rest" % label, startup == 0.0, "%.3f" % startup)
        check("%s: full deflection = 1.0" % label, abs(pressed - 1.0) < 1e-6, "%.3f" % pressed)
        check("%s: returns to 0" % label, released == 0.0, "%.3f" % released)

    print("\n(f) fuel and thrust budget sanity")
    dv_per_wall_second = THRUST_LEVELS[-1] * TIME_SCALE
    check("coarse burn spends <15% of budget per wall second", dv_per_wall_second < FUEL_DV * 0.15, "%.3f m/s per s" % dv_per_wall_second)
    check("fine authority is at least 5x finer than coarse", THRUST_LEVELS[-1] / THRUST_LEVELS[0] >= 5.0)
    port_tip = PORT_ARM * math.radians(STATION_ROLL_DEG_S)
    check("rolling port tip speed is inside the capture limit", port_tip < CAPTURE_SPEED * 0.6, "%.4f m/s" % port_tip)
    trim = STATION_ROLL_DEG_S / (ROT_ACCEL * ROT_AUTH_SCALE[0]) / TIME_SCALE
    check("FINE attitude trims onto the station roll rate", 0.1 < trim < 3.0, "%.2f real s of full stick" % trim)
    turn = 2.0 * math.sqrt(180.0 / (ROT_ACCEL * ROT_AUTH_SCALE[-1])) / TIME_SCALE
    check("COARSE flips 180 deg in a usable time", 1.5 < turn < 12.0, "%.1f real s" % turn)
    check("max yaw rate is comfortable in wall-clock terms", 20.0 < MAX_RATE * TIME_SCALE < 120.0, "%.0f deg/s real" % (MAX_RATE * TIME_SCALE))
    spin_up = 0.10 / (THRUST_LEVELS[-1] * TIME_SCALE)
    check("COARSE reaches a 0.10 m/s closing rate in a tap", 0.1 < spin_up < 2.0, "%.2f real s" % spin_up)
    rot_cost = ROT_FUEL_COEF * ROT_ACCEL * TIME_SCALE
    check("a real second of full torque is a small fuel bite", rot_cost < FUEL_DV * 0.05, "%.4f m/s per real s" % rot_cost)

    print("\n%s  (%d checks failed)" % ("ALL CHECKS PASSED" if not fails else "FAILURES: " + ", ".join(fails), len(fails)))
    return 1 if fails else 0


def main(argv: Sequence[str]) -> int:
    if "--selftest" in argv:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        return selftest()
    smoke = 0
    if "--smoke" in argv:
        i = list(argv).index("--smoke")
        smoke = int(argv[i + 1]) if i + 1 < len(argv) else 300
    return Game(mute="--mute" in argv, smoke=smoke).run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
