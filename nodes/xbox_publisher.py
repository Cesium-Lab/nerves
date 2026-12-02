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
WARMUP_S = 1.0  # how long to wait for SDL's first real axis report before reading the rest


def scale_trigger(value: float, rest: float) -> float:
    """Map a trigger's raw reading to the 0..1 this bus promises, given where it rests."""
    if rest >= 1.0:
        return 0.0  # a trigger held flat out at startup; nothing sane to scale against
    return min(1.0, max(0.0, (value - rest) / (1 - rest)))


def trigger_rest(pad: pygame.joystick.Joystick) -> dict[int, float]:
    """What the triggers read with nothing pressed.

    SDL rests Xbox triggers at -1 on some backends and 0 on others, and it reports 0 for every
    axis until the first real report arrives. Reading them the instant the pad opens therefore
    races that first report: lose, and a pad that rests at -1 is recorded as resting at 0, the
    scaling below turns into a no-op, and raw -1..1 goes onto a wire documented as 0..1. So wait
    for SDL to say something first. A pad that really is all-zeros at rest never breaks the loop
    and costs the full WARMUP_S -- but for that pad 0 was the right answer anyway.
    """
    deadline = time.time() + WARMUP_S
    while time.time() < deadline:
        pygame.event.pump()
        if any(pad.get_axis(i) for i in range(pad.get_numaxes())):
            break
        time.sleep(0.02)
    return {i: pad.get_axis(i) for i in TRIGGERS}


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:

    # Arguments
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:8])
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT",
                        help=f"override the target list (default: {', '.join(TARGETS)})")
    parser.add_argument("--rate", type=float, default=RATE, metavar="HZ",
                        help=f"frames per second (default {RATE:g}); raise it for a subscriber "
                             "like midi_node.py, where poll jitter is audible")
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
    rest = trigger_rest(pad)

    pub = Publisher(args.node, tuple(args.to) or DESTS)
    print(f"{pad.get_name()} -> {' then '.join(f'{h}:{p}' for h, p in pub.dests)} as {args.node}")

    while True:
        pygame.event.pump()
        axes = []
        for i in range(6):
            value = pad.get_axis(i)
            if i in TRIGGERS:
                # Keep the lowest reading ever seen as the resting point, so a trigger that was
                # held down during warm-up corrects itself the first time it is released
                # instead of being wrong until the node restarts.
                rest[i] = min(rest[i], value)
                value = scale_trigger(value, rest[i])
            elif abs(value) < DEADZONE:
                value = 0.0
            axes.append(value)
        pub.send(tuple(axes), sum(pad.get_button(i) << i for i in range(pad.get_numbuttons())))
        time.sleep(1 / args.rate)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
