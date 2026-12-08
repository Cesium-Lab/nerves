"""Forward bus datagrams from the hotspot to mr-ray, unchanged.

The ESP32 on a phone hotspot can reach this laptop but not the bus, which only listens on the
LAN and Tailscale. Run this on a laptop that is on the same hotspot *and* on Tailscale; it
receives on 42810 and re-sends each datagram through bus.Publisher, so it gets the same target
rotation as every other node.

For the firmware's relay route (env esp32-test, nodes/firmware/src/core/bus.h).

    pip install -e nodes            # once, from the repo root
    python -m nerve_nodes.relay
    python -m nerve_nodes.relay --to 127.0.0.1:42811   # e.g. to watch with nc instead
"""

from __future__ import annotations

import argparse
import socket
import sys

from .bus import DESTS, PORT, Publisher


def target(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    return host, int(port or PORT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=PORT, help="where to listen")
    parser.add_argument("--to", type=target, action="append", default=[], metavar="HOST:PORT")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", args.port))
    pub = Publisher("relay", tuple(args.to) or DESTS)
    print(f"relaying :{args.port} -> bus", file=sys.stderr)
    count = 0
    while True:
        data, (host, _) = sock.recvfrom(4096)
        pub.send_raw(data)
        count += 1
        if count == 1 or count % 100 == 0:
            print(f"{count} frames, last from {host}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
