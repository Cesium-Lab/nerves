"""UDP bus shared by the nodes here.

The contract between nodes is the JSON frame documented in README.md, not this
file: an ESP32 node will emit the same object from C and never import Python.
Keep this module dependency-free so a headless subscriber can decode without
the hardware libraries a publishing node needs.
"""

from __future__ import annotations

import json
import socket
import sys
import time
from collections import deque
from typing import NamedTuple

VERSION = 1
PORT = 42810  # allocated in heart/docs/homenet/network.md -- that file decides it
# Tried in order; a node falls through to the next when a send fails. Note that
# mr-ray resolves through Tailscale MagicDNS to 100.115.33.104, so the first and
# last entries are the same path by different names; the middle one is the
# direct LAN route.
TARGETS = ("mr-ray", "192.168.0.13", "100.115.33.104")
DESTS = tuple((host, PORT) for host in TARGETS)


class Frame(NamedTuple):
    node: str
    seq: int
    t: float
    axes: tuple[float, ...]
    buttons: int

    def encode(self) -> bytes:
        body = {"v": VERSION, "node": self.node, "seq": self.seq, "t": round(self.t, 6),
                "axes": [round(a, 4) for a in self.axes], "buttons": self.buttons}
        return (json.dumps(body, separators=(",", ":")) + "\n").encode()

    @classmethod
    def decode(cls, data: bytes) -> Frame:
        body = json.loads(data)
        if body.get("v") != VERSION:
            raise ValueError(f"unsupported schema version {body.get('v')}")
        return cls(body["node"], body["seq"], body["t"], tuple(body["axes"]), body["buttons"])


class Publisher:
    """Unicast to the first target that accepts a send.

    The working target is kept at the head of the deque, so the happy path is a
    single sendto and the rest of the list is only touched after a failure.
    Nothing is discarded: a target that fails now rotates to the back and gets
    tried again once the others have been.

    This only catches routing and name-resolution failures. UDP has no
    handshake, so a server that is simply not listening looks identical to one
    that is -- rotation cannot detect that.
    """

    def __init__(self, node: str, dests: tuple[tuple[str, int], ...] = DESTS) -> None:
        if not dests:
            raise ValueError("need at least one target")
        self.node = node
        self.seq = 0
        self.dests = deque(dests)
        self.current: tuple[str, int] | None = None
        self.down = False
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, axes: tuple[float, ...], buttons: int) -> None:
        data = Frame(self.node, self.seq, time.time(), axes, buttons).encode()
        self.seq += 1  # counts frames produced, so a dropped one shows as a gap
        self.send_raw(data)

    def send_raw(self, data: bytes) -> None:
        """Put one datagram on the bus, whatever it encodes.

        The v1 frame above is no longer the only thing on this wire: node.py builds v3 frames
        and hands the bytes straight to here. Keeping the transport separate from the encoding
        means a new schema inherits the target rotation instead of reimplementing it.
        """
        for _ in range(len(self.dests)):
            try:
                self.sock.sendto(data, self.dests[0])
            except OSError:
                self.dests.rotate(-1)
                continue
            if self.dests[0] != self.current or self.down:
                self.current = self.dests[0]
                self.down = False
                print(f"publishing to {self.current[0]}:{self.current[1]}", file=sys.stderr)
            return
        if not self.down:
            self.down = True
            print("no reachable target, dropping frames", file=sys.stderr)


class Subscriber:
    def __init__(self, port: int = PORT) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("", port))

    def recv(self) -> Frame:
        return Frame.decode(self.sock.recvfrom(2048)[0])
