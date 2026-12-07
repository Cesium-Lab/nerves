"""Node: the computer keyboard as a piano, onto the bus. For when the V49 isn't plugged in.

Publishes the same frame midi.py does -- held notes in `keys`, the sustain pedal in bit 0 --
so anything that plays the V49 off the bus plays this too, without knowing the difference.
The layout is the one /music/piano uses, so the hands carry over: A S D F ... is the white
keys from middle C, W E T Y U ... the black ones, Z and X shift an octave, Space is sustain.

    pip install pynput
    python -m nerve_nodes.keys
    python -m nerve_nodes.keys --dev keys --vel 0.6

A terminal can't do this. It reports a key going down and never a key coming up, so a held
note would have no end. pynput reads the keyboard below the terminal, which sees both -- and
on macOS that takes Accessibility permission for whichever app runs this (System Settings ->
Privacy & Security -> Accessibility). Without it the listener starts fine and hears nothing.

It hears every key typed anywhere on the machine, not just in this window, and puts the
mapped ones on a bus a web page draws. ` (backtick) disarms it before you type anything you
wouldn't play, and arms it again.
"""

from __future__ import annotations

import argparse
import queue
import socket
import sys
import time

from pynput import keyboard

from .bus import PORT
from .node import Node

MAX_HZ = 120.0  # ceiling on change-driven sends, as midi.py
KEEPALIVE_HZ = 5.0
BASE = 60  # middle C, where /music/piano starts
OCTAVES = (-5, 3)  # the highest key is BASE + 21, so +3 is the last octave that stays under 128

# The piano page's map, key for key: index i is note BASE + i.
LAYOUT = ["a", "w", "s", "e", "d", "f", "t", "g", "y", "h", "u", "j",
          "k", "o", "l", "p", ";", "'", "]", "enter", ".", "/"]
NOTE = {k: i for i, k in enumerate(LAYOUT)}
OCT_DOWN, OCT_UP, SUSTAIN, ARM = "z", "x", "space", "`"

def name(key: keyboard.Key | keyboard.KeyCode | None) -> str:
    """One string per physical key: the character, lowercased, or the special key's name.

    Lowercased because Shift turns `a` into `A`, and a chord with Shift held would otherwise
    press keys this map has never heard of -- and then release ones it has.
    """
    if isinstance(key, keyboard.Key):
        return key.name
    char = getattr(key, "char", None)
    return char.lower() if char else ""


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", default="keys", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--vel", type=float, default=0.8, help="0..1; a key has no pressure to report")
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()

    n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
    n.channel("vel", 0, 1).channel("held", 0, 16).channel("octave", *OCTAVES)
    n.bits("sustain", "keys", "armed")

    # The listener's callbacks run on its own thread; they hand events over and return, and
    # the state lives on this one. Same split as audio.py, for the same reason.
    events: queue.Queue[tuple[bool, str]] = queue.Queue()
    listener = keyboard.Listener(
        on_press=lambda k: events.put((True, name(k))),
        on_release=lambda k: events.put((False, name(k))),
    )
    listener.start()
    if not getattr(listener, "IS_TRUSTED", True):
        print("no Accessibility permission: this will hear nothing (see the docstring)", file=sys.stderr)

    # Physical key -> the note it started, not just a set of notes. Shift the octave with a
    # key held and the release has to end the note that key actually began, or it sticks.
    held: dict[str, int] = {}
    octave = 0
    sustain = False
    armed = True
    last_send = 0.0
    dirty = True

    print(f"publishing {args.node}/{args.dev} -- ` to disarm", file=sys.stderr)
    while True:
        try:
            down, key = events.get(timeout=1.0 / KEEPALIVE_HZ)
        except queue.Empty:
            down, key = None, ""

        if down is not None:
            if key == ARM and down:
                armed, dirty = not armed, True
                held.clear()
                sustain = False
                print("armed" if armed else "disarmed", file=sys.stderr)
            elif not armed:
                pass
            elif key in NOTE:
                # Auto-repeat sends the same press again and again while a key is down. The
                # dict makes it a no-op, and keeps the octave the note began in.
                if down and key not in held:
                    held[key] = BASE + 12 * octave + NOTE[key]
                    dirty = True
                elif not down and key in held:
                    del held[key]
                    dirty = True
            elif key == SUSTAIN and sustain != down:
                sustain, dirty = down, True
            elif key in (OCT_DOWN, OCT_UP) and down:
                octave = min(max(octave + (1 if key == OCT_UP else -1), OCTAVES[0]), OCTAVES[1])
                dirty = True
            if not events.empty():
                continue  # drain first, so a chord goes out as one frame

        now = time.monotonic()
        due = dirty and now - last_send >= 1.0 / MAX_HZ
        if due or now - last_send >= 1.0 / KEEPALIVE_HZ:
            notes = set(held.values())
            n.send(
                {"vel": args.vel, "held": len(notes), "octave": octave},
                bits=(1 if sustain else 0) | (2 if notes else 0) | (4 if armed else 0),
                keys=sorted(notes),
            )
            last_send, dirty = now, False
        elif dirty:
            time.sleep(1.0 / MAX_HZ - (now - last_send))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
