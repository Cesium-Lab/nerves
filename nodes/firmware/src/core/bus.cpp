#include "bus.h"

#include <Arduino.h>
#include <ESPmDNS.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <time.h>

#if !__has_include("secrets.h")
#error "copy include/secrets.example.h to include/secrets.h and fill in Wi-Fi"
#endif
#include "secrets.h"

#ifdef CLOUD
#include <WebSocketsClient.h>

#include "roots.h"
#ifndef BUS_TOKEN
#error "the cloud route needs BUS_TOKEN in include/secrets.h (scripts/cloud-setup.sh)"
#endif
#endif

// A build env can aim the board at the bus directly (the *_lan envs), skipping the relay;
// RELAY_HOST from secrets.h is then ignored.
#ifdef BUS_HOST
#undef RELAY_HOST
#define RELAY_HOST BUS_HOST
#endif

namespace bus {

namespace {

const uint16_t PORT = 42810;
const uint32_t DESC_EVERY_MS = 2000;  // same as node.py: a page opened late catches up

const char* node_ = "esp32";
const char* dev_ = "esp32";
uint32_t seq = 0;
uint32_t nextDesc = 0;

#ifdef CLOUD
const char* CLOUD_HOST = "cesiumlab.net";
const char* CLOUD_PATH = "/api/nerves/publish";
WebSocketsClient ws;
bool wsUp = false;
#else
WiFiUDP udp;
IPAddress dest;
#endif

// What the radio sees, so a join that never finishes says why: the SSID missing from the list
// means the board can't hear it (5 GHz only, phone asleep); present but failing means the
// password or security mode.
void scan() {
  int n = WiFi.scanNetworks();
  Serial.printf("\n%d networks visible:\n", n);
  for (int i = 0; i < n; i++) {
    Serial.printf("  %-32s ch %2d  %4d dBm  auth %d\n", WiFi.SSID(i).c_str(), WiFi.channel(i), WiFi.RSSI(i),
                  WiFi.encryptionType(i));
  }
  WiFi.scanDelete();
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  while (true) {
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    Serial.printf("joining %s", WIFI_SSID);
    for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {
      delay(250);
      Serial.print('.');
    }
    if (WiFi.status() == WL_CONNECTED) break;
    WiFi.disconnect();
    scan();
  }
  Serial.printf("\nip %s\n", WiFi.localIP().toString().c_str());
}

#ifndef CLOUD
// A dotted IP is used as is; anything else is looked up over mDNS, retried until it answers,
// since the laptop may join the hotspot after the board does.
void resolve() {
  if (dest.fromString(RELAY_HOST)) return;
  MDNS.begin(node_);
  while (true) {
    dest = MDNS.queryHost(RELAY_HOST, 2000);
    if (dest != IPAddress(0, 0, 0, 0)) break;
    Serial.printf("no answer from %s.local, retrying\n", RELAY_HOST);
  }
  Serial.printf("relay %s = %s\n", RELAY_HOST, dest.toString().c_str());
}
#endif

// `t` is unix time, so wait for NTP: a second or two on any network with internet.
void syncClock() {
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  while (time(nullptr) < 1700000000) delay(100);
}

double unixNow() {
  timeval tv;
  gettimeofday(&tv, nullptr);
  return tv.tv_sec + tv.tv_usec / 1e6;
}

#ifdef CLOUD
// The login is checked once, at the upgrade, so a 401 shows up only as a failed handshake and
// a disconnect; the library retries every 2 s. The serial log says which.
void connectCloud() {
  static char auth[160];
  snprintf(auth, sizeof auth, "Authorization: Bearer %s", BUS_TOKEN);
  ws.beginSslWithCA(CLOUD_HOST, 443, CLOUD_PATH, ROOT_CAS);
  ws.setExtraHeaders(auth);
  ws.setReconnectInterval(2000);
  ws.onEvent([](WStype_t type, uint8_t*, size_t) {
    if (type == WStype_CONNECTED) {
      wsUp = true;
      nextDesc = millis();  // describe first, so the tile has its channels at once
      Serial.printf("cloud: connected to %s\n", CLOUD_HOST);
    } else if (type == WStype_DISCONNECTED) {
      if (wsUp) Serial.println("cloud: disconnected");
      else Serial.println("cloud: handshake failed (no network, bad cert, or token rejected)");
      wsUp = false;
    }
  });
}
#endif

}  // namespace

const char* route() {
#if defined(CLOUD)
  return "cloud";
#elif defined(BUS_HOST)
  return "lan";
#else
  return "relay";
#endif
}

void begin(const char* node, const char* dev) {
  node_ = node;
  dev_ = dev;
  WiFi.onEvent(
      [](WiFiEvent_t, WiFiEventInfo_t info) {
        uint8_t reason = info.wifi_sta_disconnected.reason;
        Serial.printf("\ndisconnected: %u %s\n", reason, WiFi.disconnectReasonName((wifi_err_reason_t)reason));
      },
      ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  connectWifi();
  syncClock();  // needed for `t`, and for the cloud route to check the certificate's dates
#ifdef CLOUD
  connectCloud();
#else
  resolve();
  udp.begin(PORT);
#endif
  Serial.printf("bus: %s/%s over %s\n", node_, dev_, route());
}

void emit(const char* body) {
  // Room for a descriptor naming a full remote's buttons; heart's receive buffer is 2048.
  static char frame[1536];
  int n = snprintf(frame, sizeof frame, "{\"v\":3,\"node\":\"%s\",\"dev\":\"%s\",\"seq\":%lu,\"t\":%.3f,%s}\n", node_,
                   dev_, (unsigned long)seq, unixNow(), body);
  if (n <= 0 || n >= (int)sizeof frame) return;  // too big for a frame: drop it, don't truncate
  seq++;
#ifdef CLOUD
  if (wsUp) ws.sendTXT((uint8_t*)frame, n);
#else
  udp.beginPacket(dest, PORT);
  udp.write((const uint8_t*)frame, n);
  udp.endPacket();
#endif
}

bool descDue() {
  uint32_t now = millis();
  if ((int32_t)(now - nextDesc) < 0) return false;
  nextDesc = now + DESC_EVERY_MS;
  return true;
}

void poll() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();
#ifdef CLOUD
  ws.loop();
#endif
}

void idle(uint32_t ms) {
  uint32_t until = millis() + ms;
  do {
    poll();
    delay(1);
  } while ((int32_t)(millis() - until) < 0);
}

}  // namespace bus
