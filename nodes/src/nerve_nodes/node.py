"""v3 frames: a node that names its own channels, so a page can draw it without knowing it.

v1 (bus.py) means "an Xbox pad" -- `axes` is LX, LY, RX, RY, LT, RT by position -- and v2
means "an iPhone". Both are closed schemas, so a new device costs three edits: a version here,
a branch in heart's validate(), and a hand-written page. v3 closes none of that. The node
declares its own channels by name and the page renders whatever turns up, so adding a device
is writing one adapter in this folder and touching nothing else.

Two shapes share the version, told apart by which key is present:

  data        {"v":3,"node":"psyche","dev":"scarlett","seq":7,"t":1764547200.5,
               "ch":{"peak":-6.2,"rms":-14.1},"bits":1}
  descriptor  {"v":3,"node":"psyche","dev":"scarlett","seq":8,"t":1764547200.5,
               "desc":{"ch":{"peak":{"unit":"dBFS","lo":-60,"hi":0}},
                       "bits":["signal","clip"]}}

The descriptor repeats every DESC_EVERY_S rather than being sent once at startup, so a page
opened at any moment catches up within a couple of seconds. That is how the rest of this bus
already thinks: every frame is a full snapshot, so what is lost is corrected by the next one
instead of being retransmitted. A node that never calls channel() still works -- the page
auto-scales from the range it has observed; declaring ranges just makes the axes hold still.

`keys` is the one concession to devices that are not a handful of dials: a list of active
discrete items (MIDI note numbers, for the Alesis). Bounded like everything else, so it
cannot become a general-purpose payload.

Numbers only. This bus carries control data, never media -- see PUBLISH.md in heart
(backend/services/nerves/) for why pixels and audio are categorically out of a 4 KB frame.
"""

from __future__ import annotations

import json
import math
import socket
import time

from .bus import DESTS, PORT, Publisher

VERSION = 3
DESC_EVERY_S = 2.0
MAX_CH = 16  # heart's validate() caps a browser-published frame at the same number
MAX_KEYS = 16
NAME_MAX = 12
MAX_BTNS = 64  # a remote's worth; the descriptor stays well under heart's 2048-byte buffer
BTN_NAME_MAX = 16
SERVER_HOSTS = ("mr-ray",)  # where the nerves service itself runs


def auto_dests() -> tuple[tuple[str, int], ...]:
    """Loopback when this box IS the server, the network targets otherwise.

    The point is that the same command works either way: plug the device into mr-ray and the
    frames never leave the machine; plug it into psyche and they go over the LAN or Tailscale.
    Without this a node running on mr-ray would resolve `mr-ray` through Tailscale and take a
    WireGuard round trip out and back to reach a UDP socket on its own loopback.
    """
    if socket.gethostname().split(".")[0].lower() in SERVER_HOSTS:
        return (("127.0.0.1", PORT),)
    return DESTS


def _name(text: str, what: str) -> str:
    """Channel and device names end up as object keys on the wire, so keep them boring."""
    text = str(text)
    if not text.isascii() or not 1 <= len(text) <= NAME_MAX:
        raise ValueError(f"{what} {text!r}: 1-{NAME_MAX} ascii characters")
    return text


def _finite(value: float) -> float:
    """NaN and inf are what json.dumps happily writes and no JSON parser will read.

    One of them on the wire would not break this node, which never sees the consequence -- it
    would break every consumer downstream at once, which is the worst place to find out. An
    audio node divides by a correlation peak and a MIDI node divides by a velocity, so this is
    a real path, not a theoretical one.
    """
    value = float(value)
    return value if math.isfinite(value) else 0.0


class Node:
    """One device on one box. Build it, declare what it has, then call send() in a loop."""

    def __init__(
        self,
        dev: str,
        node: str | None = None,
        dests: tuple[tuple[str, int], ...] | None = None,
        desc_every: float = DESC_EVERY_S,
    ) -> None:
        self.dev = _name(dev, "dev")
        self.node = (node or socket.gethostname().split(".")[0])[:16]
        self.pub = Publisher(self.node, dests or auto_dests())
        self.chans: dict[str, dict] = {}
        self.bit_names: list[str] = []
        self.kit_map: str | None = None
        self.btn_names: list[str] = []
        self.seq = 0
        self.desc_every = desc_every
        self._next_desc = 0.0

    def channel(self, name: str, lo: float = 0.0, hi: float = 1.0, unit: str = "") -> Node:
        """Declare one channel. Chainable, so a node reads as its own description."""
        name = _name(name, "channel")
        if len(self.chans) >= MAX_CH and name not in self.chans:
            raise ValueError(f"at most {MAX_CH} channels")
        self.chans[name] = {"unit": _name(unit, "unit") if unit else "", "lo": float(lo), "hi": float(hi)}
        return self

    def bits(self, *names: str) -> Node:
        """Name the bits of the `bits` field, low bit first."""
        self.bit_names = [_name(n, "bit") for n in names][:16]
        return self

    def kit(self, drum_map: str = "gm") -> Node:
        """Say that `keys` are drums on this map, struck rather than held.

        A page told nothing plays `keys` as a keyboard. Told this, it plays each note that
        appears as a one-shot drum and ignores the release -- a kick held down for a second
        is the same kick.
        """
        self.kit_map = _name(drum_map, "kit")
        return self

    def _emit(self, body: dict) -> None:
        body = {"v": VERSION, "node": self.node, "dev": self.dev, "seq": self.seq, "t": round(time.time(), 6), **body}
        self.seq += 1  # every datagram, so a gap in seq is a dropped datagram
        self.pub.send_raw((json.dumps(body, separators=(",", ":")) + "\n").encode())

    def buttons(self, names: list[str]) -> Node:
        """Name the values of a `btn` channel: `btn` = i means names[i - 1], 0 means none.

        Sent in the descriptor as `btns`, so a consumer can act on "vol_up" without knowing
        this node's numbering or reading its keymap. Names are values, not keys, so they get
        a looser limit than channel names.
        """
        if len(names) > MAX_BTNS:
            raise ValueError(f"at most {MAX_BTNS} button names")
        for name in names:
            if not name.isascii() or not 1 <= len(name) <= BTN_NAME_MAX:
                raise ValueError(f"button {name!r}: 1-{BTN_NAME_MAX} ascii characters")
        self.btn_names = list(names)
        return self

    def describe(self) -> None:
        desc: dict = {"ch": self.chans, "bits": self.bit_names}
        if self.kit_map:
            desc["kit"] = self.kit_map
        if self.btn_names:
            desc["btns"] = self.btn_names
        self._emit({"desc": desc})
        self._next_desc = time.monotonic() + self.desc_every

    def send(self, values: dict, bits: int = 0, keys: list[int] | None = None) -> None:
        """One state snapshot. Unknown channel names are dropped rather than sent undeclared.

        Dropping is deliberate: a typo'd name would otherwise reach the page as a channel with
        no range, and auto-scaling would quietly draw a bar for something the node never meant
        to publish.
        """
        if time.monotonic() >= self._next_desc:
            self.describe()
        ch = {k: round(_finite(v), 4) for k, v in values.items() if k in self.chans}
        body: dict = {"ch": ch, "bits": int(bits) & 0xFFFF}
        # `keys=[]` is published, `keys=None` is not. The difference is the whole point: an
        # empty list says "a keyboard with nothing held", an absent field says "not a keyboard".
        # Omitting the empty list instead would make a consumer wait for a keypress to learn
        # what kind of device this is, which is exactly the descriptor dependency this bus is
        # built to avoid -- every frame is a complete snapshot. It costs 11 bytes.
        if keys is not None:
            body["keys"] = sorted({int(k) & 0x7F for k in keys})[:MAX_KEYS]
        self._emit(body)
