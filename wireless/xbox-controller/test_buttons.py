"""Minimal Xbox controller tester: prints every button, D-pad and stick event."""

from __future__ import annotations

import sys

import pygame

# Best-effort SDL2 mappings for an Xbox Wireless Controller. Raw indices are
# always printed too, so a mislabelled input is still identifiable.
BUTTONS: dict[int, str] = {
    0: "A",
    1: "B",
    2: "X",
    3: "Y",
    4: "View",
    5: "Xbox",
    6: "Menu",
    7: "LS click",
    8: "RS click",
    9: "LB",
    10: "RB",
    11: "D-pad up",
    12: "D-pad down",
    13: "D-pad left",
    14: "D-pad right",
    15: "Share",
}
AXES: dict[int, str] = {
    0: "LX",
    1: "LY",
    2: "RX",
    3: "RY",
    4: "LT",
    5: "RT",
}
DEADZONE = 0.15


def label(names: dict[int, str], index: int) -> str:
    return f"{names.get(index, '?')} [{index}]"


def main() -> int:
    pygame.init()
    pygame.joystick.init()

    if pygame.joystick.get_count() == 0:
        print("No controller found. Pair it in Bluetooth settings and retry.")
        return 1

    pad = pygame.joystick.Joystick(0)
    pad.init()
    print(f"Connected: {pad.get_name()}")
    print(f"{pad.get_numbuttons()} buttons, {pad.get_numaxes()} axes, {pad.get_numhats()} hats")
    print("Press buttons to test. Ctrl-C to quit.\n")

    last_axis: dict[int, float] = {}

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return 0
            if event.type == pygame.JOYBUTTONDOWN:
                print(f"press    {label(BUTTONS, event.button)}")
            elif event.type == pygame.JOYBUTTONUP:
                print(f"release  {label(BUTTONS, event.button)}")
            elif event.type == pygame.JOYHATMOTION:
                print(f"hat      {event.value}")
            elif event.type == pygame.JOYAXISMOTION:
                value = round(event.value, 2)
                if abs(value) < DEADZONE:
                    value = 0.0
                if last_axis.get(event.axis) != value:
                    last_axis[event.axis] = value
                    print(f"axis     {label(AXES, event.axis)} = {value:+.2f}")

        pygame.time.wait(10)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nBye.")
