// Copy to include/secrets.h (gitignored) and fill in. Every Wi-Fi env (core/bus) uses it.
// The *_lan envs need the home network here, since they send straight to mr-ray on the LAN.
#pragma once
#define WIFI_SSID "your-hotspot"
#define WIFI_PASS "password"
// Relay envs only: the laptop running `python -m nerve_nodes.relay`, by mDNS name (no ".local") or as a dotted IP.
#define RELAY_HOST "psyche"
// Cloud envs only: this board's device token for cesiumlab.net/api/nerves/publish.
// scripts/cloud-setup.sh mints one and puts its hash on mr-ray. Needs heart's device-token
// publish code (backend/services/nerves/PUBLISH.md, on heart's iot-esp32 branch).
// #define BUS_TOKEN "..."
