"""Node: a MIDI controller onto the bus. Built for the Alesis keyboard.

The mirror of midi_node.py, which goes the other way (bus -> a virtual CoreMIDI port Logic
can see). This one reads a real controller plugged into whichever box it runs on and puts its
state on the bus, so the keyboard can drive anything downstream: the site, the lights, a page
on a phone.

    pip install python-rtmidi
    python3 nodes/midi_in_node.py --list
    python3 nodes/midi_in_node.py --port v49      # the Alesis enumerates as "V49 Out"

Held notes go in `keys`; the continuous controls go in channels. Unlike the other nodes this
one sends on change rather than on a clock: notes are short, and a 30 Hz snapshot would miss
a quick tap entirely. Sends are capped at MAX_HZ and there is a slow keepalive underneath, so
a receiver that joins late still learns the current state within a fifth of a second.

Note that `keys` is the keyboard's *state*, not a performance. A dropped datagram is corrected
by the next frame, but a note played and released between two frames never happened as far as
the bus is concerned. For recording what was played, record MIDI -- that is the MIDI logger in
heart's ideas.md, a different job from this.
"""

from __future__ import annotations

import argparse
import socket
import sys
import time

import rtmidi

from bus import PORT
from node import Node

MAX_HZ = 120.0  # ceiling on change-driven sends
KEEPALIVE_HZ = 5.0  # floor, so a late receiver learns the state without touching a key
POLL_S = 0.001

NOTE_OFF, NOTE_ON, CC, BEND = 0x80, 0x90, 0xB0, 0xE0
CC_MOD, CC_SUSTAIN = 1, 64


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="", help="substring of the MIDI input's name (the Alesis is 'V49')")
    parser.add_argument("--list", action="store_true", help="print the MIDI inputs and exit")
    parser.add_argument("--dev", default="midi", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    parser.add_argument("--range", default="36:96", metavar="LO:HI",
                        help="MIDI note span this keyboard covers (default C2-C7)")
    args = parser.parse_args()

    midi = rtmidi.MidiIn()
    ports = midi.get_ports()
    if args.list or not ports:
        for i, name in enumerate(ports):
            print(f"{i:3d}  {name}")
        if not ports:
            print("no MIDI inputs found", file=sys.stderr)
        return 0 if args.list else 1

    wanted = [i for i, name in enumerate(ports) if args.port.lower() in name.lower()]
    if not wanted:
        # Print what IS here rather than just saying no. The name is never what you expect --
        # the Alesis V49 enumerates as "V49 Out", with no "Alesis" in it anywhere.
        print(f"no MIDI input matching {args.port!r}. Found:", file=sys.stderr)
        for i, name in enumerate(ports):
            print(f"  {i:3d}  {name}", file=sys.stderr)
        return 1
    midi.open_port(wanted[0])
    print(f"{ports[wanted[0]]}", file=sys.stderr)

    n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
    n.channel("vel", 0, 1).channel("mod", 0, 1).channel("bend", -1, 1).channel("held", 0, 16)
    n.bits("sustain", "keys")
    lo, _, hi = args.range.partition(":")
    n.keyrange(int(lo), int(hi or lo))

    held: set[int] = set()
    vel = mod = bend = 0.0
    sustain = False
    last_send = 0.0
    dirty = True

    print(f"publishing {args.node}/{args.dev}", file=sys.stderr)
    while True:
        got = midi.get_message()
        if got:
            msg = got[0]
            status, kind = msg[0], msg[0] & 0xF0
            if kind == NOTE_ON and len(msg) > 2:
                # Note-on with velocity 0 is the common way to say note-off; a keyboard that
                # sends it that way would otherwise stick every key down forever.
                if msg[2]:
                    held.add(msg[1])
                    vel = msg[2] / 127.0
                else:
                    held.discard(msg[1])
                dirty = True
            elif kind == NOTE_OFF and len(msg) > 1:
                held.discard(msg[1])
                dirty = True
            elif kind == CC and len(msg) > 2:
                if msg[1] == CC_MOD:
                    mod, dirty = msg[2] / 127.0, True
                elif msg[1] == CC_SUSTAIN:
                    sustain, dirty = msg[2] >= 64, True
            elif kind == BEND and len(msg) > 2:
                # 14 bits, little end first, centred at 8192.
                bend = ((msg[2] << 7 | msg[1]) - 8192) / 8192.0
                dirty = True
            if status == 0xFF:  # reset
                held.clear()
                dirty = True
            continue  # drain the queue before sending, so a chord goes out as one frame

        now = time.monotonic()
        due = dirty and now - last_send >= 1.0 / MAX_HZ
        if due or now - last_send >= 1.0 / KEEPALIVE_HZ:
            n.send(
                {"vel": vel, "mod": mod, "bend": bend, "held": len(held)},
                bits=(1 if sustain else 0) | (2 if held else 0),
                keys=sorted(held),
            )
            last_send, dirty = now, False
        time.sleep(POLL_S)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
