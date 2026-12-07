"""Node: an audio input's levels and pitch onto the bus. Built for the Scarlett Solo.

What this does NOT do is carry audio. A bus datagram is capped at 4 KB and heart's receive
buffer is 2048 bytes, so a second of 48 kHz mono would need about 400 of them -- the bus is
for control data and always was. What it carries instead is the measurement: peak, RMS and
pitch, computed here on the box the interface is plugged into, 30 times a second. That is
exactly what a level meter and a tuner need, so the site gets both for whatever is plugged
into the interface, from anywhere, without the audio ever leaving the machine.

    pip install sounddevice numpy
    python -m nerve_nodes.audio --list
    python -m nerve_nodes.audio --device scarlett

Pitch is autocorrelation over an 85 ms window: cheap, and honest down to a low E. It reports
0 when nothing is playing rather than guessing at noise.
"""

from __future__ import annotations

import argparse
import math
import queue
import socket
import sys
import time

import numpy as np
import sounddevice as sd

from .bus import PORT
from .node import Node

WINDOW = 4096  # ~85 ms at 48 kHz: seven periods of an 82 Hz low E, enough to correlate
FLOOR_DB = -60.0  # what silence reports, and the bottom of the meter
SIGNAL_DB = -50.0  # above this, bit 0 says something is actually plugged in and playing
CLIP_DB = -0.1
PITCH_MIN, PITCH_MAX = 70.0, 1200.0
PITCH_CONFIDENCE = 0.3  # correlation peak as a fraction of lag zero; below it, call it noise
OCTAVE_TOL = 0.9  # how close a shorter lag must come to the best one to be preferred over it


def db(amplitude: float) -> float:
    """Amplitude to dBFS, floored. log10(0) is -inf, which is not a number this bus sends."""
    return FLOOR_DB if amplitude <= 0 else max(FLOOR_DB, 20.0 * math.log10(amplitude))


def pitch_hz(x: np.ndarray, sr: int) -> float:
    """Fundamental by autocorrelation, or 0.0 if there isn't a convincing one.

    The DC offset comes off first: a biased signal correlates with itself everywhere and the
    peak search then finds the bias rather than the note. The peak is interpolated across its
    two neighbours because a lag is a whole number of samples -- at 48 kHz and 1 kHz that is a
    21 Hz step, a third of a semitone, which a tuner would show as a wobble that isn't there.
    """
    x = x - x.mean()
    corr = np.correlate(x, x, mode="full")[len(x) - 1 :]
    if corr[0] <= 0:
        return 0.0
    lo, hi = int(sr / PITCH_MAX), min(int(sr / PITCH_MIN), len(corr) - 2)
    if hi <= lo:
        return 0.0

    # Step off the main lobe first. Every signal correlates with a slightly shifted copy of
    # itself, and for a low note that lobe is wide: a pure 82 Hz sine still reads 0.91 at lag
    # 40, the shortest lag in range, so searching from `lo` finds the shoulder of lag zero and
    # calls a low E a high D. Measured, not guessed -- it was the one case that failed. The
    # first non-positive lag is the end of the lobe and the start of the real search.
    after = np.flatnonzero(corr[lo : hi + 1] <= 0)
    if not len(after):
        return 0.0
    start = int(after[0]) + lo
    if start >= hi:
        return 0.0

    best = float(corr[start : hi + 1].max())
    if best / corr[0] < PITCH_CONFIDENCE:
        return 0.0
    # Past the lobe, a signal still correlates almost as strongly at twice its period as at its
    # period, so a plain argmax reports the note an octave low about as often as not. The true
    # period is the SHORTEST lag that correlates well and the multiples are the ones to ignore,
    # so take the earliest lag within OCTAVE_TOL of the best and then climb to the top of that
    # peak -- the first lag over the line sits on its shoulder, not its apex.
    i = int(np.flatnonzero(corr[start : hi + 1] >= OCTAVE_TOL * best)[0]) + start
    while i < hi and corr[i + 1] > corr[i]:
        i += 1
    a, b, c = corr[i - 1], corr[i], corr[i + 1]
    denom = a - 2 * b + c
    lag = i + (0.5 * (a - c) / denom if denom else 0.0)
    return sr / lag if lag > 0 else 0.0


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="", help="substring of the input device's name")
    parser.add_argument("--list", action="store_true", help="print the input devices and exit")
    parser.add_argument("--dev", default="audio", help="the name this appears under on the bus")
    parser.add_argument("--node", default=socket.gethostname().split(".")[0][:16])
    parser.add_argument("--rate", type=float, default=30.0, help="frames per second")
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()

    if args.list:
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"]:
                print(f"{i:3d}  {d['name']}  ({d['max_input_channels']} in, {int(d['default_samplerate'])} Hz)")
        return 0

    device = args.device or None
    info = sd.query_devices(device, "input")
    sr = int(info["default_samplerate"])
    print(f"{info['name']} @ {sr} Hz", file=sys.stderr)

    n = Node(args.dev, node=args.node, dests=tuple(args.to) or None)
    n.channel("peak", FLOOR_DB, 0, "dBFS").channel("rms", FLOOR_DB, 0, "dBFS")
    n.channel("pitch", 0, PITCH_MAX, "Hz").channel("midi", 0, 127).channel("cents", -50, 50)
    n.bits("signal", "clip")

    # The callback hands blocks over and returns; the measuring and the sending happen on the
    # main thread. Audio callbacks run on a deadline -- a sendto that stalls while the target
    # list rotates would be heard as a dropout.
    blocks: queue.Queue[np.ndarray] = queue.Queue(maxsize=8)

    def on_audio(indata, _frames, _t, status):
        if status:
            print(status, file=sys.stderr)
        try:
            blocks.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    ring = np.zeros(WINDOW, dtype=np.float32)
    period = 1.0 / args.rate
    with sd.InputStream(device=device, channels=1, samplerate=sr, blocksize=int(sr * period), callback=on_audio):
        print(f"publishing {args.node}/{args.dev} at {args.rate:g} Hz", file=sys.stderr)
        while True:
            deadline = time.monotonic() + period
            while True:
                try:
                    block = blocks.get(timeout=max(0.0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                take = block[-WINDOW:]
                ring = np.concatenate((ring[len(take) :], take))

            peak = db(float(np.abs(ring).max()))
            rms = db(float(np.sqrt(np.mean(np.square(ring, dtype=np.float64)))))
            hz = pitch_hz(ring.astype(np.float64), sr) if rms > SIGNAL_DB else 0.0
            # 69 is A4 = 440 Hz; cents is the distance to the nearest note, which is what a
            # tuner's needle shows.
            note = 69 + 12 * math.log2(hz / 440.0) if hz else 0.0
            bits = (1 if rms > SIGNAL_DB else 0) | (2 if peak >= CLIP_DB else 0)
            n.send(
                {"peak": peak, "rms": rms, "pitch": hz,
                 "midi": round(note) if hz else 0,
                 "cents": (note - round(note)) * 100 if hz else 0.0},
                bits=bits,
            )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
