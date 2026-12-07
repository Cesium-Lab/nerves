// Minimal ESP32 node: joins the hotspot and publishes v3 frames (nodes/README.md) at 10 Hz.
//
// The bus port only accepts LAN and Tailscale traffic, and a phone hotspot is neither, so
// frames go to relay.py on a laptop on the same hotspot, which forwards them to mr-ray over
// Tailscale. The bytes are a complete v3 frame either way; the relay doesn't touch them.
//
// Built with -D CLOUD (env:cloud) it sends over the internet instead: a TLS WebSocket to
// cesiumlab.net/api/nerves/publish, authenticated with a device token (BUS_TOKEN in secrets.h).
// The server rebuilds each frame and puts it on the bus as a datagram, so it looks the same.

#include <Arduino.h>
#include <ESPmDNS.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <time.h>

#include "secrets.h"

#ifdef CLOUD
#include <WebSocketsClient.h>

#include "roots.h"
#ifndef BUS_TOKEN
#error "env:cloud needs BUS_TOKEN in secrets.h (see secrets.example.h)"
#endif
static const char* CLOUD_HOST = "cesiumlab.net";
static const char* CLOUD_PATH = "/api/nerves/publish";
static WebSocketsClient ws;
static bool wsUp = false;
#endif

// A build env can aim the board at the bus directly (env:mr-ray in platformio.ini), skipping
// the relay; RELAY_HOST from secrets.h is then ignored.
#ifdef BUS_HOST
#undef RELAY_HOST
#define RELAY_HOST BUS_HOST
#endif

static const uint16_t PORT = 42810;
static const char* NODE = "esp32";
// `dev` names the route the frames take, so each build gets its own tile and you can see which
// one is live: relay (via relay.py on the laptop), lan (straight to mr-ray, env:mr-ray), cloud
// (WebSocket to cesiumlab.net, env:cloud). Override with -D DEV_NAME=\"...\" (<= 12 chars,
// lowercase).
#ifndef DEV_NAME
#if defined(CLOUD)
#define DEV_NAME "cloud"
#elif defined(BUS_HOST)
#define DEV_NAME "lan"
#else
#define DEV_NAME "relay"
#endif
#endif
static const char* DEV = DEV_NAME;
static const uint32_t PERIOD_MS = 100;
static const uint32_t DESC_EVERY_MS = 2000;  // same as node.py: a page opened late catches up
static const int BOOT_BUTTON = 0;            // GPIO0, the BOOT button, low when pressed

static WiFiUDP udp;
static IPAddress relay;
static uint32_t seq = 0;
static uint32_t nextDesc = 0;

// What the radio sees, so a join that never finishes says why: the SSID missing from the list
// means the board can't hear it (5 GHz only, phone asleep); present but failing means the
// password or security mode.
static void scan() {
  int n = WiFi.scanNetworks();
  Serial.printf("\n%d networks visible:\n", n);
  for (int i = 0; i < n; i++) {
    Serial.printf("  %-32s ch %2d  %4d dBm  auth %d\n", WiFi.SSID(i).c_str(), WiFi.channel(i), WiFi.RSSI(i),
                  WiFi.encryptionType(i));
  }
  WiFi.scanDelete();
}

static void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.onEvent(
      [](WiFiEvent_t, WiFiEventInfo_t info) {
        uint8_t reason = info.wifi_sta_disconnected.reason;
        Serial.printf("\ndisconnected: %u %s\n", reason, WiFi.disconnectReasonName((wifi_err_reason_t)reason));
      },
      ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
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

// A dotted IP is used as is; anything else is looked up over mDNS, retried until it answers,
// since the laptop may join the hotspot after the board does.
static void resolveRelay() {
  if (relay.fromString(RELAY_HOST)) return;
  MDNS.begin(NODE);
  while (true) {
    relay = MDNS.queryHost(RELAY_HOST, 2000);
    if (relay != IPAddress(0, 0, 0, 0)) break;
    Serial.printf("no answer from %s.local, retrying\n", RELAY_HOST);
  }
  Serial.printf("relay %s = %s\n", RELAY_HOST, relay.toString().c_str());
}

// `t` is unix time, so wait for NTP. The hotspot has internet, so this takes a second or two.
static void syncClock() {
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  while (time(nullptr) < 1700000000) delay(100);
}

static double unixNow() {
  timeval tv;
  gettimeofday(&tv, nullptr);
  return tv.tv_sec + tv.tv_usec / 1e6;
}

#ifdef CLOUD
// The login is checked once, at the upgrade, so a 401 shows up only as a failed handshake and
// a disconnect; the library retries every 2 s. The serial log says which.
static void connectCloud() {
  static char auth[160];
  snprintf(auth, sizeof auth, "Authorization: Bearer %s", BUS_TOKEN);
  ws.beginSslWithCA(CLOUD_HOST, 443, CLOUD_PATH, ROOT_CAS);
  ws.setExtraHeaders(auth);
  ws.setReconnectInterval(2000);
  ws.onEvent([](WStype_t type, uint8_t* payload, size_t len) {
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

static void emit(const char* body) {
  char frame[512];
  int n = snprintf(frame, sizeof frame, "{\"v\":3,\"node\":\"%s\",\"dev\":\"%s\",\"seq\":%lu,\"t\":%.3f,%s}\n",
                   NODE, DEV, (unsigned long)seq, unixNow(), body);
  seq++;  // every frame, so a gap in seq is a dropped one
#ifdef CLOUD
  if (wsUp) ws.sendTXT((uint8_t*)frame, n);
#else
  udp.beginPacket(relay, PORT);
  udp.write((const uint8_t*)frame, n);
  udp.endPacket();
#endif
}

// Waits out the frame period while letting the WebSocket run (its handshake, pings and
// reconnects happen inside ws.loop()); without CLOUD it is a plain delay.
static void idle(uint32_t ms) {
#ifdef CLOUD
  uint32_t until = millis() + ms;
  do {
    ws.loop();
    delay(1);
  } while ((int32_t)(millis() - until) < 0);
#else
  delay(ms);
#endif
}

static void describe() {
  emit("\"desc\":{\"ch\":{"
       "\"rssi\":{\"unit\":\"dbm\",\"lo\":-100,\"hi\":-30},"
       "\"temp\":{\"unit\":\"c\",\"lo\":20,\"hi\":80},"
       "\"heap\":{\"unit\":\"kb\",\"lo\":0,\"hi\":320},"
       "\"up\":{\"unit\":\"s\",\"lo\":0,\"hi\":3600}},"
       "\"bits\":[\"boot\"]}");
}

void setup() {
  Serial.begin(115200);
  Serial.printf("\n%s/%s\n", NODE, DEV);
  pinMode(BOOT_BUTTON, INPUT_PULLUP);
  connectWifi();
  syncClock();  // needed for `t`, and for CLOUD to check the certificate's dates
#ifdef CLOUD
  connectCloud();
#else
  resolveRelay();
  udp.begin(PORT);
#endif
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();
  uint32_t now = millis();
  if ((int32_t)(now - nextDesc) >= 0) {
    describe();
    nextDesc = now + DESC_EVERY_MS;
  }
  char body[160];
  snprintf(body, sizeof body, "\"ch\":{\"rssi\":%d,\"temp\":%.1f,\"heap\":%.1f,\"up\":%lu},\"bits\":%d",
           WiFi.RSSI(), temperatureRead(), ESP.getFreeHeap() / 1024.0, (unsigned long)(now / 1000),
           digitalRead(BOOT_BUTTON) == LOW ? 1 : 0);
  emit(body);
  idle(PERIOD_MS);
}
