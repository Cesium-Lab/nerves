// Minimal ESP32 node: joins the hotspot and publishes v3 frames (nodes/README.md) at 10 Hz.
//
// The bus port only accepts LAN and Tailscale traffic, and a phone hotspot is neither, so
// frames go to relay.py on a laptop on the same hotspot, which forwards them to mr-ray over
// Tailscale. The bytes are a complete v3 frame either way; the relay doesn't touch them.

#include <Arduino.h>
#include <ESPmDNS.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <time.h>

#include "secrets.h"

// A build env can aim the board at the bus directly (env:mr-ray in platformio.ini), skipping
// the relay; RELAY_HOST from secrets.h is then ignored.
#ifdef BUS_HOST
#undef RELAY_HOST
#define RELAY_HOST BUS_HOST
#endif

static const uint16_t PORT = 42810;
static const char* NODE = "esp32";
static const char* DEV = "test";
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

static void emit(const char* body) {
  char frame[512];
  int n = snprintf(frame, sizeof frame, "{\"v\":3,\"node\":\"%s\",\"dev\":\"%s\",\"seq\":%lu,\"t\":%.3f,%s}\n",
                   NODE, DEV, (unsigned long)seq, unixNow(), body);
  seq++;  // every datagram, so a gap in seq is a dropped one
  udp.beginPacket(relay, PORT);
  udp.write((const uint8_t*)frame, n);
  udp.endPacket();
}

static void describe() {
  emit("\"desc\":{\"ch\":{"
       "\"rssi\":{\"unit\":\"dBm\",\"lo\":-100,\"hi\":-30},"
       "\"temp\":{\"unit\":\"C\",\"lo\":20,\"hi\":80},"
       "\"heap\":{\"unit\":\"kB\",\"lo\":0,\"hi\":320},"
       "\"up\":{\"unit\":\"s\",\"lo\":0,\"hi\":3600}},"
       "\"bits\":[\"boot\"]}");
}

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BUTTON, INPUT_PULLUP);
  connectWifi();
  syncClock();
  resolveRelay();
  udp.begin(PORT);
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
  delay(PERIOD_MS);
}
