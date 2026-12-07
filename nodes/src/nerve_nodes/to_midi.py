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

from .bus import PORT, Frame, Subscriber
from .kit import LT, LX, LY, RT, RX, RY, Kit

CHANNEL = 1
STALE_S = 0.5  # silence longer than this releases held notes, so a dead publisher leaves none ringing

# Controllers. Nothing may rest at a value that silences the track, which rules out volume
# (CC 7) and expression (CC 11) for anything resting at 0. The sticks rest at centre, so
# they take the parameters that want a middle.
PAN, RESONANCE, CUTOFF = 10, 71, 74

AXIS_CC = {LX: PAN, LY: CUTOFF, RY: RESONANCE}
BEND_AXIS = RX  # the axis that springs back to centre like a pitch wheel
TRIGGERS = (LT, RT)  # 0..1 on the wire, where the sticks are -1..1
INVERTED = (LY, RY)  # SDL reads a stick pushed away from you as negative

# The drums -- which button is the snare, how the hat and its pedal interact -- are in
# kit.py, shared with drums.py so the bus and Logic play the same kit.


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
        self.kit = Kit()
        self.last_seq: int | None = None

    def send(self, message: list[int]) -> None:
        if self.verbose:
            print(f"{time.monotonic():10.3f}  " + " ".join(f"{b:02x}" for b in message),
                  file=sys.stderr)
        self.out.send_message(message)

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

        for note, velocity in self.kit.update(frame.axes, frame.buttons):
            self.send([self.status_on, note, velocity] if velocity else [self.status_off, note, 0])

    def release(self) -> None:
        """Let go of everything held. Losing the stream must not leave a note sounding."""
        for note, _ in self.kit.release():
            self.send([self.status_off, note, 0])

    def forget(self) -> None:
        """Release, then drop the cache so the next frame re-sends every control."""
        for note, _ in self.kit.forget():
            self.send([self.status_off, note, 0])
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
