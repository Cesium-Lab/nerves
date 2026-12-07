"""Node: a brains board on a USB serial port -> v3 frames on the bus.

The board (brains/flight, the playground target on an ESP32) prints its sensors over UART
for a human, once a second, through the brains Uart library:

    ----- LOOP -----
    ICM20948:
    ID: 0xEA
    Acceleration [m/s2]: [0.12, -0.03, 9.81]
    Ang. Velocity [deg/s]: [1.50, -2.00, 0.25]
    Temperature [ºC]: 31.20
    ADXL375:
    ...
    LIS2MDL:
    ...
    Magnetic Field [uT]: [22.10, -5.40, 41.20]

This reads that text as it is, so brains needs no change. LINES says which (sensor header,
label) carries which channels; anything else -- the boot log, IDs, "Received" echoes -- is
ignored, or printed with --echo. A loop's readings go out as one frame as soon as all of
LINES has arrived, or at the next "----- LOOP -----" if some didn't.

The labels are the contract. Rename one in playground/main.cc and its channels quietly stop
updating here (the other channels keep going); --echo shows the line it no longer matches.

Runs wherever the board is plugged in -- on psyche, frames go over the LAN or Tailscale to
mr-ray; on mr-ray they stay on loopback (node.auto_dests).

    pip install -e 'nodes[brains]'
    python -m nerve_nodes.brains                    # first USB serial port found
    python -m nerve_nodes.brains --serial /dev/cu.usbserial-0001 --echo
"""

from __future__ import annotations

import argparse
import re
import socket
import sys
import time

import serial
from serial.tools import list_ports

from .bus import PORT
from .node import Node

BAUD = 115200  # brains/flight/platformio.ini: monitor_speed

# name: (lo, hi, unit). Units are lowercase [a-z0-9_.-] because heart's validate_v3 drops a
# descriptor with anything else (m/s2, C) on the cesiumlab.net path. The ranges are what
# the board is configured for, so the tile's axes hold still: the ICM20948 at +-4 g and +-2000 dps (playground/main.cc), the ADXL375 at its
# fixed +-200 g, and the LIS2MDL clipped to a few times Earth's field rather than its 4915 uT
# full scale, which would flatten every real reading to a line.
# Every name here must appear in LINES below, and the other way round.
G = 9.80665
CHANNELS: dict[str, tuple[float, float, str]] = {
    "icm_ax": (-4 * G, 4 * G, "m_s2"),
    "icm_ay": (-4 * G, 4 * G, "m_s2"),
    "icm_az": (-4 * G, 4 * G, "m_s2"),
    "icm_gx": (-2000, 2000, "dps"),
    "icm_gy": (-2000, 2000, "dps"),
    "icm_gz": (-2000, 2000, "dps"),
    "icm_t": (0, 60, "c"),
    "adxl_x": (-200 * G, 200 * G, "m_s2"),
    "adxl_y": (-200 * G, 200 * G, "m_s2"),
    "adxl_z": (-200 * G, 200 * G, "m_s2"),
    "mag_x": (-200, 200, "ut"),
    "mag_y": (-200, 200, "ut"),
    "mag_z": (-200, 200, "ut"),
}


LOOP = "----- LOOP -----"
SENSORS = ("ICM20948", "ADXL375", "LIS2MDL")  # the header lines, without their ":"
# (sensor, start of the label) -> the channels its numbers fill, in order.
LINES: dict[tuple[str, str], tuple[str, ...]] = {
    ("ICM20948", "Acceleration"): ("icm_ax", "icm_ay", "icm_az"),
    ("ICM20948", "Ang. Velocity"): ("icm_gx", "icm_gy", "icm_gz"),
    ("ICM20948", "Temperature"): ("icm_t",),
    ("ADXL375", "Acceleration"): ("adxl_x", "adxl_y", "adxl_z"),
    ("LIS2MDL", "Magnetic Field"): ("mag_x", "mag_y", "mag_z"),
}
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|-?nan|-?inf")


class Parser:
    """Feed it lines; it hands back one loop's readings when they're complete."""

    def __init__(self) -> None:
        self.sensor = ""
        self.values: dict[str, float] = {}
        self.seen: set[tuple[str, str]] = set()

    def _flush(self) -> dict[str, float] | None:
        out = self.values or None
        self.values, self.seen = {}, set()
        return out

    def feed(self, line: str) -> tuple[dict[str, float] | None, bool]:
        """(readings to publish or None, whether this line was one of ours)."""
        if line == LOOP:
            self.sensor = ""
            return self._flush(), True  # a loop that lost a line still sends what it had
        if line.endswith(":") and line[:-1] in SENSORS:
            self.sensor = line[:-1]
            return None, True
        label, sep, rest = line.partition(": ")
        # The label has its own digits ("[m/s2]"), so numbers come only from after ": ".
        key = next((k for k in LINES if k[0] == self.sensor and label.startswith(k[1])), None)
        if not sep or key is None:
            return None, False
        names = LINES[key]
        nums = NUMBER.findall(rest)
        if len(nums) != len(names):
            return None, False  # a byte dropped mid-line: lose this line, not the loop
        self.values.update(zip(names, map(float, nums)))
        self.seen.add(key)
        return (self._flush() if len(self.seen) == len(LINES) else None), True


def find_port() -> str | None:
    """The first USB serial adapter: the ESP32 dev boards use a CP210x or CH340."""
    ports = [p.device for p in list_ports.comports() if p.vid is not None]
    # macOS lists each adapter twice, as tty.* and cu.*; cu.* is the one that doesn't wait
    # for carrier detect.
    ports.sort(key=lambda d: ("/tty." in d, d))
    return ports[0] if ports else None


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serial", help="serial port (default: the first USB serial port found)")
    parser.add_argument("--baud", type=int, default=BAUD)
    parser.add_argument("--list", action="store_true", help="print the serial ports and exit")
    parser.add_argument("--echo", action="store_true", help="print the board's other lines too")
    parser.add_argument("--dev", default="brains", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()

    if args.list:
        for p in list_ports.comports():
            print(f"{p.device:32s} {p.description}")
        return 0
    port = args.serial or find_port()
    if not port:
        print("no USB serial port found; plug the board in, or pass --serial (see --list)", file=sys.stderr)
        return 1

    n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
    for name, (lo, hi, unit) in CHANNELS.items():
        n.channel(name, lo, hi, unit)

    print(f"{port} @ {args.baud} -> {n.node}/{n.dev}", file=sys.stderr)
    frames = 0
    while True:
        try:
            # Opening the port toggles DTR/RTS, which resets an ESP32 dev board: the first
            # second of output is its boot log, which parse() ignores like any other line.
            with serial.Serial(port, args.baud, timeout=1) as ser:
                parser = Parser()
                for raw in ser:
                    line = raw.decode("utf-8", "replace").strip()
                    values, ours = parser.feed(line)
                    if args.echo and line and not ours:
                        print(line, file=sys.stderr)
                    if values is None:
                        continue
                    n.send(values)
                    frames += 1
                    if frames == 1 or frames % 60 == 0:
                        print(f"{frames} frames", file=sys.stderr)
        except serial.SerialException as e:
            # Unplugged, or the port taken by an upload or `pio device monitor`: wait it out
            # rather than exit, so this can be left running while the board is reflashed.
            print(f"{port}: {e}; retrying in 2 s", file=sys.stderr)
            time.sleep(2)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
