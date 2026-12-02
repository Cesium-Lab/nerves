"""Node: publish Xbox controller state onto the bus at 60 Hz.

Full-state snapshots, so a dropped datagram is corrected by the next one.
Buttons are levels; a receiver derives presses by comparing consecutive frames.
"""

from __future__ import annotations

import argparse
import socket
import sys
import time

import pygame

from bus import DESTS, PORT, TARGETS, Publisher

RATE = 60.0
DEADZONE = 0.08
TRIGGERS = (4, 5)


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:

    # Arguments
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:8])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT",
                        help=f"override the target list (default: {', '.join(TARGETS)})")
    args = parser.parse_args()

    # Pygame detects controllers (super super clutch)
    pygame.init()
    pygame.joystick.init()
    if not pygame.joystick.get_count():
        print("No controller found.", file=sys.stderr)
        return 1

    # The actual controller
    pad = pygame.joystick.Joystick(0)
    pad.init()
    pygame.event.pump()
    # SDL rests Xbox triggers at -1 on some backends and 0 on others, so take
    # whatever they read at startup as zero. Leave the triggers alone on launch.
    rest = {i: pad.get_axis(i) for i in TRIGGERS}

    pub = Publisher(args.node, tuple(args.to) or DESTS)
    print(f"{pad.get_name()} -> {' then '.join(f'{h}:{p}' for h, p in pub.dests)} as {args.node}")

    while True:
        pygame.event.pump()
        axes = []
        for i in range(6):
            value = pad.get_axis(i)
            if i in TRIGGERS:
                value = (value - rest[i]) / (1 - rest[i])
            elif abs(value) < DEADZONE:
                value = 0.0
            axes.append(value)
        pub.send(tuple(axes), sum(pad.get_button(i) << i for i in range(pad.get_numbuttons())))
        time.sleep(1 / RATE)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
