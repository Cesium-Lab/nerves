# Orbital Rendezvous

A docking minigame built on real Clohessy-Wiltshire relative orbital dynamics,
flown with a Bluetooth Xbox controller.

You start ~200 m behind a station in a 400 km circular orbit, with a drift rate
you have to null, and a finite RCS budget. The station rolls, so the docking
port sweeps past you once every ~100 real seconds and the contact has to be
timed. The truss and radiators come round half a turn later.

## Run

```sh
cd /Users/cskin/cesium/nerves
.venv/bin/python wireless/xbox-controller/slop-games/docking.py
```

Flags:

| flag | effect |
| --- | --- |
| `--selftest` | headless physics/predicate assertions, prints a report, exits nonzero on failure |
| `--mute` | skip all audio |
| `--smoke N` | headless run of N frames with scripted input (no controller needed) |

Requires only `pygame` and `numpy`, both already in the repo venv. No asset
files: every shape is a pygame primitive and every sound is synthesised with
numpy at startup.

## Controls

| Xbox | action |
| --- | --- |
| Left stick | translate. X = V-bar (along-track), Y = R-bar (radial, up = away from Earth) |
| Right stick X | yaw torque (right = clockwise on screen) |
| RT | translate along the nose |
| LT | translate against the nose |
| LB / RB | step RCS authority down / up: FINE, MED, COARSE (also scales attitude authority) |
| A | kill rotation (null the yaw rate) |
| B | kill relative velocity -- panic brake, burns 2x fuel |
| Menu | pause |
| View | restart |

Every analog axis is deadzoned at 0.15. Triggers are normalised defensively: SDL
reports Xbox triggers resting either at `-1.0` or at `0.0` depending on the
driver, so the game tracks the lowest value each trigger axis has produced and
rescales into 0..1, ignoring the first few frames so a late-arriving resting
value cannot read as full throttle on startup.

Keyboard fallback (the whole game is playable without a pad):
`ENTER` launch, `WASD` translate, `Q`/`E` yaw, `F`/`V` nose thrust,
`K` kill rotation, `J` brake, `[` / `]` authority, `P` pause, `R` restart,
`ESC` quit.

Rumble is attempted for thruster firing, capture and crash. Over Bluetooth on
macOS it frequently does nothing; the call is wrapped so it can never raise and
the game plays identically when it silently no-ops.

## Frame and sign conventions

Hill / LVLH frame centred on the station, in-plane only:

- `x` = R-bar, radial, **positive away from Earth** (higher orbit).
- `y` = V-bar, along-track, **positive along the orbital velocity** (ahead).

```
x_ddot =  3*n**2*x + 2*n*y_dot + ax
y_ddot = -2*n*x_dot           + ay
```

with `n = 0.0011332 rad/s` (400 km circular LEO). Integrated with RK4 at a fixed
0.05 s step, decoupled from the render rate by an accumulator. On screen +V-bar
is right and +R-bar is up, so Earth is at the bottom.

The counterintuitive behaviour is real, not scripted:

- A prograde (+V-bar) burn raises your orbit and drops you **backwards** -- the
  selftest shows -200 m becoming -780 m after one burn and a coast.
- A pure radial push curves into a closed loop: maximum backwards excursion at
  half an orbit, back where it started after a full one, net zero.
- Sitting at a non-zero R-bar offset is not station-keeping. You drift
  along-track at `-1.5*n*x` forever.

Time runs at **30x** real time (`TIME_SCALE`) so the orbital drift is visible in
a two-minute run. All displayed numbers are honest SI: metres, m/s, and
simulated seconds (with the real-time equivalent in brackets).

## Scoring

A soft capture needs all four gates at once, shown live on the HUD: range
< 1.0 m, speed relative to the moving port < 0.10 m/s, lateral offset < 0.70 m,
attitude error < 5 deg. Score rewards fuel remaining, contact softness,
alignment and time taken. The personal best is kept in `.docking_best.json`
next to the script -- that file is not covered by the repo `.gitignore`, so add
it there if you do not want it tracked.

## Tuning

The constants worth reaching for first are all at the top of `docking.py`:

| constant | default | effect |
| --- | --- | --- |
| `TIME_SCALE` | `30.0` | everything else is calibrated against this; raising it makes the ship twitchier in wall-clock terms, because translation authority scales with it and angular acceleration with its square |
| `MISSION_SIM_SECONDS` | `5400` | 180 real seconds of clock |
| `FUEL_DV` | `3.0` | m/s of RCS budget. A competent run uses 1.4-2.1 |
| `THRUST_LEVELS` | `(0.001, 0.0035, 0.01)` | m/s^2 for FINE / MED / COARSE |
| `STATION_ROLL_DEG_S` | `0.12` | how fast the port sweeps; ~100 real seconds per revolution |
| `CAPTURE_SPEED` | `0.10` | the contact limit, and so the difficulty of the last metre |
| `ROT_ACCEL` | `0.05` | attitude authority. Remember it is deg/s^2 of *simulated* time |
