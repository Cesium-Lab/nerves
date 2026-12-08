// ESP32 onto the nerves bus: join Wi-Fi, set the clock, and send v3 frames (nodes/README.md).
//
// The route is chosen at build time, one env per route (platformio.ini):
//   relay  default: UDP to relay.py (python -m nerve_nodes.relay) on a laptop on the same
//          hotspot, which forwards over Tailscale. RELAY_HOST in secrets.h, an mDNS name or IP.
//   lan    -D BUS_HOST="192.168.0.13": UDP straight to mr-ray. Board and mr-ray share a LAN.
//   cloud  -D CLOUD: TLS WebSocket to cesiumlab.net/api/nerves/publish with BUS_TOKEN from
//          secrets.h (scripts/cloud-setup.sh). Any network with internet.
// Wi-Fi credentials come from include/secrets.h (copy include/secrets.example.h).
#pragma once

#include <stdint.h>

namespace bus {

// Join Wi-Fi (printing what the radio sees if it can't), wait for NTP so `t` is unix time,
// and open the route. Blocks until all of that is done.
void begin(const char* node, const char* dev);

// One v3 frame. `body` is the JSON after the header fields, without braces:
//   "\"ch\":{\"rssi\":-60},\"bits\":1"     or     "\"desc\":{\"ch\":{...},\"bits\":[...]}"
// Bumps seq for every frame, so a gap in seq is a dropped one.
void emit(const char* body);

// True when the descriptor should go out: every DESC_EVERY_MS, and at once after the cloud
// route reconnects. The caller builds and emits the descriptor itself.
bool descDue();

// Keep Wi-Fi up and the WebSocket serviced. Call every loop.
void poll();

// Wait `ms` while poll()ing, for a loop that sends on a fixed period.
void idle(uint32_t ms);

// "relay", "lan" or "cloud": which route this build sends over.
const char* route();

}  // namespace bus
