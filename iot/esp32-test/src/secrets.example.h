// Copy to secrets.h (gitignored) and fill in.
#pragma once
#define WIFI_SSID "your-hotspot"
#define WIFI_PASS "password"
// The laptop running relay.py, by mDNS name (no ".local") or as a dotted IP.
#define RELAY_HOST "psyche"
// env:cloud only: this board's device token for cesiumlab.net/api/nerves/publish. Mint one and
// add its hash on mr-ray as in heart/backend/services/nerves/PUBLISH.md ("Who can publish").
// #define BUS_TOKEN "..."
