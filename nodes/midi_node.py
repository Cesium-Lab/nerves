"""Node: bus frames -> MIDI, on a virtual port Logic sees as an instrument input.

Everything here stays on this machine: run the publisher with --to 127.0.0.1 and
the whole path from stick to synth is loopback, with no network hop in the middle
of something where milliseconds are the point.

The bus carries full-state snapshots at a fixed rate; MIDI is events. This node is
where that converts. It remembers the last value sent for every control and emits
only what changed, because a CC re-sent 60 times a second floods a sequencer that
already knows the value -- the exact inverse of why the bus itself repeats.

Wants `python-rtmidi`, which imports as `rtmidi`. The unrelated `rtmidi` package
on PyPI installs under that same name and exposes an RtMidiOut instead, so with
the wrong one in the venv this fails at import.
"""

from __future__ import annotations

import argparse
import socket
import sys
import time

import rtmidi

from bus import PORT, Frame, Subscriber

CHANNEL = 1
STALE_S = 0.5  # silence longer than this releases held notes, so a dead publisher leaves none ringing

# Names for the wire. README.md owns the axis order and the button bit positions; this is
# only a vocabulary for them, so the maps at the bottom of this block read as what they are.
LX, LY, RX, RY, LT, RT = range(6)
A, B, X, Y = range(4)
VIEW, XBOX, MENU, LS, RS, LB, RB = range(4, 11)
DPAD_UP, DPAD_DOWN, DPAD_LEFT, DPAD_RIGHT = range(11, 15)

# Controllers. Nothing may rest at a value that silences the track, which rules out volume
# (CC 7) and expression (CC 11) for anything resting at 0. The sticks rest at centre, so
# they take the parameters that want a middle.
PAN, RESONANCE, CUTOFF = 10, 71, 74

AXIS_CC = {LX: PAN, LY: CUTOFF, RY: RESONANCE}
BEND_AXIS = RX  # the axis that springs back to centre like a pitch wheel
TRIGGERS = (LT, RT)  # 0..1 on the wire, where the sticks are -1..1
INVERTED = (LY, RY)  # SDL reads a stick pushed away from you as negative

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


def cc_value(value: float, unipolar: bool) -> int:
    """A wire axis as a 0..127 controller value."""
    span = value if unipolar else (value + 1) / 2
    return min(127, max(0, round(span * 127)))


def bend_value(value: float) -> int:
    """A stick axis as a 14-bit pitch bend, centred at 8192."""
    return min(16383, max(0, round((value + 1) / 2 * 16383)))


class Mapper:
    """Frames in, MIDI out, holding the last value sent for every control."""

    def __init__(self, out: rtmidi.MidiOut, channel: int, verbose: bool = False) -> None:
        self.out = out
        self.channel = channel  # 0-based, as it goes out on the wire
        self.verbose = verbose
        self.status_cc = 0xB0 | channel
        self.status_bend = 0xE0 | channel
        self.status_on = 0x90 | channel
        self.status_off = 0x80 | channel
        self.cc: dict[int, int] = {}
        self.bend: int | None = None
        self.held: dict[tuple[str, int], tuple[int, int]] = {}
        self.pressed: set[int] = set()
        self.last_seq: int | None = None

    def send(self, message: list[int]) -> None:
        if self.verbose:
            print(f"{time.monotonic():10.3f}  " + " ".join(f"{b:02x}" for b in message),
                  file=sys.stderr)
        self.out.send_message(message)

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

    def frame(self, frame: Frame) -> None:
        if self.last_seq is not None and frame.seq <= self.last_seq:
            self.forget()  # the publisher restarted and its counter went back to zero
        self.last_seq = frame.seq

        for axis, value in enumerate(frame.axes):
            if axis == BEND_AXIS:
                bend = bend_value(value)
                if bend != self.bend:
                    self.bend = bend
                    self.send([self.status_bend, bend & 0x7F, bend >> 7])
            elif axis in AXIS_CC:
                control = AXIS_CC[axis]
                level = cc_value(-value if axis in INVERTED else value, axis in TRIGGERS)
                if level != self.cc.get(control):
                    self.cc[control] = level
                    self.send([self.status_cc, control, level])

        # What is holding what, keyed by the control rather than by the note, so that two
        # buttons naming one drum stay independent: either can strike it while the other is
        # still down, which is the whole point of having the kick under two thumbs. A note-off
        # waits until nothing is holding that note any more, so a roll never cuts itself off.
        self.update_triggers(frame.axes)
        hat = HAT_CLOSED if HAT_PEDAL in self.pressed else HAT_OPEN
        down: dict[tuple[str, int], tuple[int, int]] = {}
        for axis in self.pressed:
            down[("trigger", axis)] = TRIGGER_NOTE[axis]
        for bit, (note, velocity) in BUTTON_NOTE.items():
            if frame.buttons >> bit & 1:
                down[("button", bit)] = (hat if note == HAT else note, velocity)

        sounding = {note for note, _ in down.values()}
        ringing = {note for note, _ in self.held.values()}
        for key, (note, _) in sorted(self.held.items()):
            if note != down.get(key, (None,))[0] and note not in sounding and note in ringing:
                self.send([self.status_off, note, 0])
                ringing.discard(note)
        for key, (note, velocity) in sorted(down.items()):
            if note != self.held.get(key, (None,))[0]:
                # Re-strike. A second note-on for a pitch already sounding is ambiguous, and
                # plenty of instruments gate it -- one voice per pitch, the new hit dropped
                # until an off arrives. Hardware pads send the off themselves, which costs
                # nothing on a one-shot drum sample and is the only way the roll is heard.
                if note in ringing:
                    self.send([self.status_off, note, 0])
                self.send([self.status_on, note, velocity])
                ringing.add(note)
        self.held = down

    def release(self) -> None:
        """Let go of everything held. Losing the stream must not leave a note sounding."""
        for note in sorted({note for note, _ in self.held.values()}):
            self.send([self.status_off, note, 0])
        self.held.clear()

    def forget(self) -> None:
        """Release, then drop the cache so the next frame re-sends every control."""
        self.release()
        self.pressed.clear()
        self.cc.clear()
        self.bend = None
        self.last_seq = None


def main() -> int:

    # Arguments
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT, help=f"bus port to listen on (default {PORT})")
    parser.add_argument("--name", default="Xbox Pad", help="name for the virtual MIDI port to create")
    parser.add_argument("--open", metavar="MATCH",
                        help="send to an existing output whose name contains MATCH (e.g. IAC) "
                             "instead of creating a virtual port")
    parser.add_argument("--channel", type=int, default=CHANNEL, choices=range(1, 17), metavar="1-16")
    parser.add_argument("--list", action="store_true", help="list the MIDI outputs visible here and exit")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="print every message sent, to see what the pad is really doing")
    args = parser.parse_args()

    out = rtmidi.MidiOut()
    ports = out.get_ports()
    if args.list:
        print("\n".join(ports) if ports else "no MIDI outputs")
        return 0

    # A virtual port appears in Logic on its own; --open is the way out if CoreMIDI is
    # awkward about that and you would rather go through the IAC Driver.
    if args.open:
        matches = [i for i, name in enumerate(ports) if args.open.lower() in name.lower()]
        if not matches:
            print(f"no MIDI output matching {args.open!r}; try --list", file=sys.stderr)
            return 1
        out.open_port(matches[0])
        where = ports[matches[0]]
    else:
        out.open_virtual_port(args.name)
        where = f"{args.name} (virtual)"

    mapper = Mapper(out, args.channel - 1, args.verbose)
    sub = Subscriber(args.port)
    sub.sock.settimeout(STALE_S)
    print(f"bus :{args.port} -> {where} on channel {args.channel}")

    quiet = True
    try:
        while True:
            try:
                frame = sub.recv()
            except TimeoutError:
                if not quiet:
                    quiet = True
                    mapper.release()
                continue
            except ValueError:
                continue  # something that is not a bus frame arrived; the bus owns the format
            quiet = False
            mapper.frame(frame)
    finally:
        mapper.release()
        out.close_port()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
