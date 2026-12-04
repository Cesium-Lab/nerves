"""The drum kit the pad plays: which control strikes which drum, and when.

Shared by to_midi.py (the kit into Logic, on this machine) and drums.py (the kit onto the
bus, for heart's Monitor), so the two never disagree about where the snare is. No hardware
and no MIDI library here -- just frames in, strikes out.
"""

from __future__ import annotations

# Names for the wire. README.md owns the axis order and the button bit positions; this is
# only a vocabulary for them, so the maps at the bottom of this block read as what they are.
LX, LY, RX, RY, LT, RT = range(6)
A, B, X, Y = range(4)
VIEW, XBOX, MENU, LS, RS, LB, RB = range(4, 11)
DPAD_UP, DPAD_DOWN, DPAD_LEFT, DPAD_RIGHT = range(11, 15)

# The General MIDI drum map in full, so remapping a pad is a matter of swapping a name.
# Logic's Drum Kit Designer follows it and most sampled kits do too; one that doesn't makes
# these names labels rather than promises, and the numbers are what actually goes out.
KICK_ACOUSTIC, KICK = 35, 36
SIDE_STICK, SNARE, CLAP, SNARE_ELECTRIC = 37, 38, 39, 40
LOW_FLOOR_TOM, FLOOR_TOM, LOW_TOM = 41, 43, 45
LOW_MID_TOM, HI_MID_TOM, HIGH_TOM = 47, 48, 50
HAT_CLOSED, PEDAL_HAT, HAT_OPEN = 42, 44, 46
CRASH, CRASH_2, SPLASH, CHINESE = 49, 57, 55, 52
RIDE, RIDE_2, RIDE_BELL = 51, 59, 53
TAMBOURINE, COWBELL, VIBRASLAP = 54, 56, 58
BONGO_HI, BONGO_LOW = 60, 61
CONGA_MUTE, CONGA_OPEN, CONGA_LOW = 62, 63, 64
TIMBALE_HI, TIMBALE_LOW = 65, 66
AGOGO_HI, AGOGO_LOW = 67, 68
CABASA, MARACAS = 69, 70
WHISTLE_SHORT, WHISTLE_LONG = 71, 72
GUIRO_SHORT, GUIRO_LONG = 73, 74
CLAVES, WOOD_BLOCK_HI, WOOD_BLOCK_LOW = 75, 76, 77
CUICA_MUTE, CUICA_OPEN = 78, 79
TRIANGLE_MUTE, TRIANGLE_OPEN = 80, 81

# the hi-hat is whatever the foot wants
HAT = -1

# MAPPINGS RAHHHH
BUTTON_NOTE = {A: (KICK, 110), B: (FLOOR_TOM, 100), X: (SNARE, 105), Y: (RIDE, 85),
               LB: (HAT, 80), RB: (HAT, 80),
               DPAD_UP: (HIGH_TOM, 100), DPAD_DOWN: (KICK, 110),
               DPAD_LEFT: (SNARE, 105), DPAD_RIGHT: (SIDE_STICK, 30)}


TRIGGER_NOTE = {LT: (PEDAL_HAT, 70), RT: (CRASH, 100)}
HAT_PEDAL = LT
PRESS = 0.5  # how far a trigger travels before it counts as struck
RELEASE = 0.35  # and how far back before it can strike again; one threshold would let a
                # trigger resting on the line strike and release on alternate frames


class Kit:
    """Controller state in, note events out, as (note, velocity) with velocity 0 for an off.

    What is holding what is keyed by the control rather than by the note, so that two
    buttons naming one drum stay independent: either can strike it while the other is still
    down, which is the whole point of having the kick under two thumbs. A note-off waits
    until nothing is holding that note any more, so a roll never cuts itself off.
    """

    def __init__(self) -> None:
        self.held: dict[tuple[str, int], tuple[int, int]] = {}
        self.pressed: set[int] = set()

    @property
    def sounding(self) -> set[int]:
        return {note for note, _ in self.held.values()}

    def update_triggers(self, axes: tuple[float, ...]) -> None:
        """Decide which triggers count as pressed, keeping a gap between the two thresholds.

        One threshold would let a trigger held on the line strike and release on alternate
        frames, which at 250 Hz is a machine gun rather than a crash.
        """
        for axis in TRIGGER_NOTE:
            if axis >= len(axes):
                continue
            if axes[axis] >= PRESS:
                self.pressed.add(axis)
            elif axes[axis] <= RELEASE:
                self.pressed.discard(axis)

    def update(self, axes: tuple[float, ...], buttons: int) -> list[tuple[int, int]]:
        self.update_triggers(axes)
        hat = HAT_CLOSED if HAT_PEDAL in self.pressed else HAT_OPEN
        down: dict[tuple[str, int], tuple[int, int]] = {}
        for axis in self.pressed:
            down[("trigger", axis)] = TRIGGER_NOTE[axis]
        for bit, (note, velocity) in BUTTON_NOTE.items():
            if buttons >> bit & 1:
                down[("button", bit)] = (hat if note == HAT else note, velocity)

        events: list[tuple[int, int]] = []
        sounding = {note for note, _ in down.values()}
        ringing = self.sounding
        for key, (note, _) in sorted(self.held.items()):
            if note != down.get(key, (None,))[0] and note not in sounding and note in ringing:
                events.append((note, 0))
                ringing.discard(note)
        for key, (note, velocity) in sorted(down.items()):
            if note != self.held.get(key, (None,))[0]:
                # Re-strike. A second note-on for a pitch already sounding is ambiguous, and
                # plenty of instruments gate it -- one voice per pitch, the new hit dropped
                # until an off arrives. Hardware pads send the off themselves, which costs
                # nothing on a one-shot drum sample and is the only way the roll is heard.
                if note in ringing:
                    events.append((note, 0))
                events.append((note, velocity))
                ringing.add(note)
        self.held = down
        return events

    def release(self) -> list[tuple[int, int]]:
        """Let go of everything held. Losing the stream must not leave a note sounding."""
        events = [(note, 0) for note in sorted(self.sounding)]
        self.held.clear()
        return events

    def forget(self) -> list[tuple[int, int]]:
        """Release, and forget which triggers were down, as for a publisher that restarted."""
        self.pressed.clear()
        return self.release()
