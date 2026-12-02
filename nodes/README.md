# nodes

Edge nodes that read local hardware and publish it onto a UDP bus for the home
server (`heart` on `mr-ray`) to consume.

- `bus.py` — wire format and UDP transport. No hardware dependencies, so a
  headless subscriber can import it.
- `xbox_publisher.py` — Bluetooth Xbox controller → bus at 60 Hz.

```sh
.venv/bin/python nodes/xbox_publisher.py
.venv/bin/python nodes/xbox_publisher.py --to 127.0.0.1:42810
```

## Targets

Frames are unicast to the first address that accepts a send, tried in order:

| # | Target | Path |
| ---: | --- | --- |
| 1 | `192.168.0.13` | direct on the home LAN |
| 2 | `mr-ray` | Tailscale MagicDNS → `100.115.33.104` |
| 3 | `100.115.33.104` | Tailscale address, if MagicDNS is down |

Note that 1 and 3 are the same path by different names, so as listed the LAN
route is only reached if MagicDNS fails. Put `192.168.0.13` first in `TARGETS`
to prefer the LAN and avoid the WireGuard hop.

UDP has no handshake, so there is nothing to probe: the first frame *is* the
reachability test. A dead route raises `EHOSTUNREACH`, that target is dropped,
and the next is tried — one lost frame, corrected 16 ms later. Falling back is
one-way; restart the node to return to a better route. `--to` replaces the list
entirely.

## Wire format

Port `42810`, allocated in `heart/docs/homenet/network.md`. That file is the source of
truth for the port; this one is the source of truth for the frame.
One JSON object per datagram, newline terminated, ~96 bytes:

```json
{"v":1,"node":"mac","seq":7,"t":1764547200.5,"axes":[-0.5,0.25,0,-1,1,0.125],"buttons":5}
```

| Field | Meaning |
| --- | --- |
| `v` | schema version; bump it when this table changes |
| `node` | which node sent it |
| `seq` | increments per frame — gaps are dropped datagrams |
| `t` | unix time at capture |
| `axes` | LX, LY, RX, RY, LT, RT. Sticks −1..1, triggers 0..1 |
| `buttons` | bitfield, bit *i* = button *i* |

Buttons: 0 A, 1 B, 2 X, 3 Y, 4 View, 5 Xbox, 6 Menu, 7 LS, 8 RS, 9 LB, 10 RB,
11–14 D-pad up/down/left/right.

Every frame is a complete state snapshot, so a dropped datagram is corrected
16 ms later. Buttons are levels, not edges: derive presses by comparing
consecutive frames, and watch `seq` for gaps. Read the stream raw with
`nc -ul 42810`.

JSON over a binary layout costs ~5 KB/s at 60 Hz and buys a packet that
explains itself on the wire. If a battery-powered node ever makes that trade
wrong, a compact encoding can come back as a second schema version.