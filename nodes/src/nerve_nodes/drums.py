"""Node: the Xbox pad as a drum kit, onto the bus as v3, for heart's Monitor to play.

The same kit as to_midi.py -- kit.py is shared, so A is the kick in both -- but where that
node plays Logic on this machine, this one publishes the drums, so any browser with
cesiumlab.net/nerves/devices/ open can press Monitor and hear them.

    pip install pygame
    python -m nerve_nodes.drums

`keys` is the GM notes the pad is holding and `vel` the loudest strike in the last frame.
The descriptor says `"kit":"gm"`, which is what tells the page to play each note that
appears as a one-shot drum rather than as a piano key.

`keys` is state, and a drum is an event, which goes wrong in one place: a roll. With the
kick held on A, striking it again on d-pad down leaves `keys` at [36] throughout, and the
page sees nothing new. So a re-strike of a note already published sends an extra frame
without it first -- the bus's version of to_midi.py's note-off before the note-on. Lose that
one datagram and that one hit is lost; it is UDP, and this is for listening, not recording.

Sends on change, capped only by the poll rate, with a keepalive underneath so a frame that is
dropped is repeated rather than lost -- a held note arrives late instead of never.
"""

from __future__ import annotations

import argparse
import socket
import sys
import time

import pygame

from .bus import PORT
from .kit import Kit
from .node import Node
from .xbox import TRIGGERS, scale_trigger, trigger_rest

RATE = 250.0  # polls per second; a press waits up to one period, on top of Bluetooth
KEEPALIVE_HZ = 30.0


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dev", default="drums", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    parser.add_argument("--rate", type=float, default=RATE, metavar="HZ",
                        help=f"how often to poll the pad (default {RATE:g})")
    args = parser.parse_args()

    pygame.init()
    pygame.joystick.init()
    if not pygame.joystick.get_count():
        print("No controller found.", file=sys.stderr)
        return 1
    pad = pygame.joystick.Joystick(0)
    pad.init()
    rest = trigger_rest(pad)

    n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
    n.channel("vel", 0, 1).channel("pedal", 0, 1).kit("gm")

    kit = Kit()
    published: list[int] | None = None
    vel = 0.0
    last_send = 0.0

    print(f"{pad.get_name()} -> {args.node}/{args.dev}", file=sys.stderr)
    while True:
        pygame.event.pump()
        # The kit reads only the triggers and buttons; the sticks stay at rest.
        axes = [0.0] * 6
        for i in TRIGGERS:
            rest[i] = min(rest[i], pad.get_axis(i))  # as in xbox.py: the lowest seen is rest
            axes[i] = scale_trigger(pad.get_axis(i), rest[i])
        buttons = sum(pad.get_button(i) << i for i in range(pad.get_numbuttons()))

        struck = {note: velocity for note, velocity in kit.update(tuple(axes), buttons) if velocity}
        keys = sorted(kit.sounding)
        values = {"vel": vel, "pedal": axes[TRIGGERS[0]]}
        if struck:
            vel = values["vel"] = max(struck.values()) / 127
            again = struck.keys() & set(published or ())
            if again:
                n.send(values, keys=[k for k in keys if k not in again])

        now = time.monotonic()
        if struck or keys != published or now - last_send >= 1 / KEEPALIVE_HZ:
            n.send(values, keys=keys)
            published, last_send = keys, now
        time.sleep(1 / args.rate)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
