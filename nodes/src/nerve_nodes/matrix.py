"""The 8x8 LED matrix on the ATmega328P board, over USB serial (firmware env uno-matrix).

A frame is 12 bytes: A5 5A, eight row bytes (top first, bit c = column c from the left),
a brightness byte 0..255, and the XOR of those nine bytes. The board answers `ok` to each
good frame and keeps showing the last one until another arrives. The format is owned by
nodes/firmware/src/targets/matrix/main.cpp; this is the Python side of it.

Also a command line, to drive the board by hand without the /nerves/matrix page:

    pip install -e 'nodes[matrix]'
    python -m nerve_nodes.matrix --fill
    python -m nerve_nodes.matrix --rows ff 81 81 81 81 81 81 ff --bright 64
    python -m nerve_nodes.matrix --clear
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence

import serial

from .brains import find_port

SIZE = 8
BAUD = 115200
SYNC = bytes((0xA5, 0x5A))
BOOT_S = 0.6  # opening the port resets the board; it draws a ring for 0.5 s, then listens


def encode(rows: Sequence[int], bright: int = 255) -> bytes:
    """One frame. `rows` is 8 bytes, top row first, bit c lighting column c from the left."""
    if len(rows) != SIZE:
        raise ValueError(f"need {SIZE} rows, got {len(rows)}")
    body = bytes(r & 0xFF for r in rows) + bytes((max(0, min(255, bright)),))
    check = 0
    for b in body:
        check ^= b
    return SYNC + body + bytes((check,))


def grid_to_rows(grid: Sequence[Sequence[bool]]) -> list[int]:
    """8 lists of 8 booleans, [row][col], to the 8 row bytes the frame carries."""
    return [sum(1 << c for c, on in enumerate(row) if on) for row in grid]


class Board:
    """An open link to the board. Waits out the boot reset, then sends frames on demand."""

    def __init__(self, port: str, baud: int = BAUD) -> None:
        self.ser = serial.Serial(port, baud, timeout=0.2)
        time.sleep(BOOT_S)
        self.ser.reset_input_buffer()  # the boot banner

    def show(self, rows: Sequence[int], bright: int = 255) -> bool:
        """Send one frame; True if the board acknowledged it."""
        self.ser.write(encode(rows, bright))
        return self.ser.readline().strip() == b"ok"

    def close(self) -> None:
        self.ser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serial", help="serial port (default: the first USB serial port found)")
    picture = parser.add_mutually_exclusive_group(required=True)
    picture.add_argument("--fill", action="store_true", help="every LED on")
    picture.add_argument("--clear", action="store_true", help="every LED off")
    picture.add_argument("--rows", nargs=SIZE, metavar="HEX", help="8 row bytes in hex, top first")
    parser.add_argument("--bright", type=int, default=255, help="0..255 (default 255)")
    args = parser.parse_args()

    port = args.serial or find_port()
    if not port:
        print("no USB serial port found; pass --serial", file=sys.stderr)
        return 1
    rows = [0xFF] * SIZE if args.fill else [0] * SIZE if args.clear else [int(h, 16) for h in args.rows]
    board = Board(port)
    try:
        ok = board.show(rows, args.bright)
    finally:
        board.close()
    print("ok" if ok else "no answer: is the uno-matrix firmware flashed?", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
