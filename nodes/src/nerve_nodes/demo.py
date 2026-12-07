"""Node: made-up data, so the bus and the page can be checked without plugging anything in.

Standard library only -- no numpy, no sounddevice, no rtmidi -- so this runs anywhere the
other nodes are about to, including mr-ray itself. It publishes two devices that look like
the real ones (a level meter and a keyboard) to prove the whole path end to end: frame ->
UDP 42810 -> the nerves service -> SSE -> /nerves/devices/.

    python -m nerve_nodes.demo            # both, at 30 Hz
    python -m nerve_nodes.demo --only midi

If the page draws these and not your actual device, the problem is in that device's adapter.
If it draws neither, the problem is the bus or the service.
"""

from __future__ import annotations

import argparse
import math
import socket
import sys
import time

from .bus import PORT
from .node import Node

SCALE = [0, 2, 4, 5, 7, 9, 11, 12]  # a major scale, so the fake keyboard plays something


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("audio", "midi"), help="just one of them")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--rate", type=float, default=30.0)
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()
    dests = tuple(args.to) or None

    audio = midi = None
    if args.only != "midi":
        audio = Node("demo-audio", node=args.node, dests=dests)
        audio.channel("peak", -60, 0, "dBFS").channel("rms", -60, 0, "dBFS")
        audio.channel("pitch", 0, 1200, "Hz").channel("midi", 0, 127).channel("cents", -50, 50)
        audio.bits("signal", "clip")
    if args.only != "audio":
        midi = Node("demo-midi", node=args.node, dests=dests)
        midi.channel("vel", 0, 1).channel("mod", 0, 1).channel("bend", -1, 1).channel("held", 0, 16)
        midi.bits("sustain", "keys")

    print(f"publishing demo data as {args.node} at {args.rate:g} Hz", file=sys.stderr)
    t0 = time.monotonic()
    while True:
        now = time.monotonic() - t0
        if audio:
            # A level that breathes, and a pitch that walks up the scale a note a second.
            env = (math.sin(now * 1.1) + 1) / 2
            peak = -60 + 58 * env
            step = SCALE[int(now) % len(SCALE)]
            note = 57 + step  # A3 up
            hz = 440.0 * 2 ** ((note - 69) / 12)
            drift = math.sin(now * 3) * 20  # a needle that wobbles, like a real one
            audio.send(
                {"peak": peak, "rms": peak - 8, "pitch": hz, "midi": note, "cents": drift},
                bits=(1 if peak > -50 else 0) | (2 if peak >= -0.1 else 0),
            )
        if midi:
            # A chord that changes every two seconds, with the mod wheel sweeping.
            root = 48 + SCALE[int(now / 2) % len(SCALE)]
            keys = [root, root + 4, root + 7]
            midi.send(
                {"vel": 0.6 + 0.3 * math.sin(now), "mod": (math.sin(now * 0.7) + 1) / 2,
                 "bend": math.sin(now * 0.5), "held": len(keys)},
                bits=(1 if int(now) % 4 < 2 else 0) | 2,
                keys=keys,
            )
        time.sleep(max(0.0, 1.0 / args.rate))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
