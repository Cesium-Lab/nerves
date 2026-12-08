"""Node: a TSOP38238 IR receiver on an ESP32, over USB serial -> v3 frames on the bus.

Point any TV remote at it. The board (nodes/firmware, env esp32-ir) decodes each burst with
IRremote and prints one line per code; this reads those lines and publishes the remote's state:

    IR NEC 0x0004 0x08 0        protocol, address, command, repeat

An IR press is an event and the bus carries levels, so it is turned into one. `held` stays
on from a code until HOLD_S after the last one -- NEC repeats every ~110 ms while a button is
down, Sony resends the whole code every 45 ms -- so a held button reads as held, and `count`
goes up by one per new press. `count` is the edge: a consumer that sees it change knows a
press happened even if it missed every frame where `held` was on.

Buttons get names from a keymap in remotes/ (rm-y138.json, the Sony VCR remote, by default).
`btn` is the button's 1-based position in the keymap's list, 0 for a code it doesn't know, and
the descriptor carries the list itself as `btns`, so a consumer reads names off the bus rather
than knowing this numbering. Every press is printed with its name.

    pip install -e 'nodes[ir]'
    python -m nerve_nodes.ir                        # publish, first USB serial port found
    python -m nerve_nodes.ir --no-send              # print presses only, nothing on the bus
    python -m nerve_nodes.ir --learn                # walk the keymap, press each button asked for
    python -m nerve_nodes.ir --learn play rew       # redo just these
"""

from __future__ import annotations

import argparse
import json
import select
import socket
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import serial

from .brains import find_port, target
from .node import Node

BAUD = 115200  # nodes/firmware/platformio.ini: monitor_speed
HOLD_S = 0.2  # past NEC's ~110 ms repeat period, so a held button never flickers off
MAX_HZ = 60.0  # ceiling on change-driven sends
KEEPALIVE_HZ = 5.0
REMOTES = Path(__file__).parent / "remotes"
DEFAULT_REMOTE = "rm-y138"


class Code(NamedTuple):
    proto: str
    addr: int
    cmd: int
    repeat: bool

    @property
    def key(self) -> str:
        """The button's identity, minus the repeat flag; also how a keymap stores it."""
        return f"{self.proto} 0x{self.addr:04X} 0x{self.cmd:02X}"


def parse(line: str) -> Code | None:
    """One of the firmware's `IR ...` lines, or None for anything else (boot log, noise)."""
    parts = line.split()
    if len(parts) != 5 or parts[0] != "IR":
        return None
    try:
        return Code(parts[1], int(parts[2], 16), int(parts[3], 16), parts[4] == "1")
    except ValueError:
        return None  # a byte dropped mid-line


class Keymap:
    """A remote's button names, in layout order, and the code each one sends.

    The file is plain JSON so it can be edited by hand: `buttons` is the list (its order is
    what `btn` numbers), `codes` maps a name to the code it sends, as Code.key writes it.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        data = json.loads(path.read_text()) if path.exists() else {}
        self.buttons: list[str] = data.get("buttons", [])
        self.codes: dict[str, str] = data.get("codes", {})
        self._data = data

    def name(self, code: Code) -> str | None:
        return next((n for n, k in self.codes.items() if k == code.key), None)

    def index(self, code: Code) -> int:
        """1-based position of the button in `buttons`, 0 if the code isn't mapped."""
        name = self.name(code)
        return self.buttons.index(name) + 1 if name in self.buttons else 0

    def save(self) -> None:
        # Codes in layout order, so the file reads top to bottom like the remote does.
        order = {n: i for i, n in enumerate(self.buttons)}
        codes = dict(sorted(self.codes.items(), key=lambda kv: order.get(kv[0], len(order))))
        self._data.update(buttons=self.buttons, codes=codes)
        self.path.write_text(json.dumps(self._data, indent=2) + "\n")


class Remote:
    """Codes in, the remote's state out. Kept apart from the serial loop so it can be tested."""

    def __init__(self) -> None:
        self.last: Code | None = None
        self.count = 0
        self.repeat = False  # whether the latest code was a repeat frame
        self.until = 0.0  # monotonic time `held` turns off

    def feed(self, code: Code, now: float) -> bool:
        """Take one code; True if it began a new press rather than continuing one."""
        # A repeat frame continues a press. Anything else is a new one -- including the same
        # button pressed again before the hold ran out, which a remote sends without a repeat.
        new = not code.repeat or self.last is None
        if new:
            self.count += 1
            self.last = code
        self.repeat = code.repeat
        self.until = now + HOLD_S
        return new

    def held(self, now: float) -> bool:
        return now < self.until

    def frame(self, now: float, keymap: Keymap) -> tuple[dict[str, float], int]:
        last = self.last
        values = {"addr": last.addr if last else 0, "cmd": last.cmd if last else 0,
                  "btn": keymap.index(last) if last else 0, "count": self.count}
        held = self.held(now)
        return values, (1 if held else 0) | (2 if held and self.repeat else 0)


def lines(port: str, baud: int, echo: bool) -> Iterator[tuple[Code | None, float]]:
    """(code or None, monotonic time) at least MAX_HZ times a second, forever.

    The ticks with no code are what let `held` turn off on time with no line arriving.
    Opening the port resets the board; its boot log fails parse() and is dropped.
    """
    while True:
        try:
            with serial.Serial(port, baud, timeout=1.0 / MAX_HZ) as ser:
                while True:
                    line = ser.readline().decode("utf-8", "replace").strip()
                    if line and echo:
                        print(line, file=sys.stderr)
                    yield parse(line), time.monotonic()
        except serial.SerialException as e:
            # Unplugged, or the port taken by an upload: wait it out, as brains.py does.
            print(f"{port}: {e}; retrying in 2 s", file=sys.stderr)
            time.sleep(2)


def typed() -> str | None:
    """A line typed at the terminal, if one is waiting; None if not. Never blocks."""
    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.readline().strip().lower()
    return None


def learn(ticks: Iterator[tuple[Code | None, float]], keymap: Keymap, only: list[str]) -> int:
    """Ask for each button in turn and record the code it sends. Saves after every button,
    so stopping halfway keeps what was learned and the next --learn carries on from there."""
    unknown = [n for n in only if n not in keymap.buttons]
    if unknown:
        print(f"not in {keymap.path.name}: {', '.join(unknown)}", file=sys.stderr)
        return 1
    todo = only or [n for n in keymap.buttons if n not in keymap.codes]
    if not todo:
        print("every button is mapped; name some to redo them (--learn play rew)")
        return 0
    print(f"{len(todo)} to map. Press each button once. Enter skips, q then Enter stops.\n")
    for i, name in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {name} ...", end=" ", flush=True)
        for code, _ in ticks:
            answer = typed()
            if answer == "q":
                print("stopped")
                return 0
            if answer is not None:
                print("skipped")
                break
            if code is None or code.repeat:
                continue  # Sony sends every press at least 3 times; only the first counts
            other = keymap.name(code)
            if other and other != name:
                print(f"\n  {code.key} is already {other}; press {name} ...", end=" ", flush=True)
                continue
            keymap.codes[name] = code.key
            keymap.save()
            print(code.key)
            break
    left = [n for n in keymap.buttons if n not in keymap.codes]
    print(f"\nsaved {keymap.path}" + (f"; still unmapped: {', '.join(left)}" if left else ""))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serial", help="serial port (default: the first USB serial port found)")
    parser.add_argument("--baud", type=int, default=BAUD)
    parser.add_argument("--echo", action="store_true", help="print every line the board sends")
    parser.add_argument("--no-send", action="store_true", help="print presses, publish nothing")
    parser.add_argument("--learn", nargs="*", metavar="BUTTON",
                        help="map buttons by pressing them: the unmapped ones, or just those named")
    parser.add_argument("--remote", default=DEFAULT_REMOTE,
                        help=f"keymap: a name in remotes/ or a path (default {DEFAULT_REMOTE})")
    parser.add_argument("--dev", default="ir", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()

    port = args.serial or find_port()
    if not port:
        print("no USB serial port found; plug the board in, or pass --serial", file=sys.stderr)
        return 1
    path = Path(args.remote)
    keymap = Keymap(path if path.suffix == ".json" else REMOTES / f"{args.remote}.json")
    ticks = lines(port, args.baud, args.echo)

    if args.learn is not None:
        print(f"{port} @ {args.baud}, learning into {keymap.path}", file=sys.stderr)
        return learn(ticks, keymap, args.learn)

    n: Node | None = None
    if not args.no_send:
        n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
        # Most remotes use an 8-bit address; extended NEC and a few others use all 16.
        n.channel("addr", 0, 0xFFFF).channel("cmd", 0, 0xFF)
        n.channel("btn", 0, len(keymap.buttons)).channel("count", 0, 100)
        n.bits("held", "repeat")
        n.buttons(keymap.buttons)  # so a consumer acts on "on" or "vol_up", not on btn numbers
    print(f"{port} @ {args.baud} -> {f'{n.node}/{n.dev}' if n else 'terminal only'}", file=sys.stderr)

    remote = Remote()
    sent: tuple[dict[str, float], int] | None = None
    last_send = 0.0
    for code, now in ticks:
        if code and remote.feed(code, now):
            print(f"{remote.count:5d}  {code.key}  {keymap.name(code) or '?'}", flush=True)
        if n is None:
            continue
        state = remote.frame(now, keymap)
        changed = state != sent and now - last_send >= 1.0 / MAX_HZ
        if changed or now - last_send >= 1.0 / KEEPALIVE_HZ:
            n.send(*state)
            sent, last_send = state, now
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
