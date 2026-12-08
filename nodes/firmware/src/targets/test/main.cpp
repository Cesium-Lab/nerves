// The smallest ESP32 node (was iot/esp32-test): publishes its own health at 10 Hz, as
// esp32/<route>, so each route gets its own tile at /nerves/devices/ and you can see which one
// is live. Channels: Wi-Fi RSSI, chip temperature, free heap, uptime; the BOOT button is bit 0.
//
// Wi-Fi, the clock and the route are core/bus; which route is the env:
//   esp32-test (relay)   esp32-test_lan (straight to mr-ray)   esp32-test_cloud (cesiumlab.net)

#include <Arduino.h>
#include <WiFi.h>

#include "core/bus.h"

static const uint32_t PERIOD_MS = 100;
static const int BOOT_BUTTON = 0;  // GPIO0, the BOOT button, low when pressed

static void describe() {
  bus::emit(
      "\"desc\":{\"ch\":{"
      "\"rssi\":{\"unit\":\"dbm\",\"lo\":-100,\"hi\":-30},"
      "\"temp\":{\"unit\":\"c\",\"lo\":20,\"hi\":80},"
      "\"heap\":{\"unit\":\"kb\",\"lo\":0,\"hi\":320},"
      "\"up\":{\"unit\":\"s\",\"lo\":0,\"hi\":3600}},"
      "\"bits\":[\"boot\"]}");
}

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BUTTON, INPUT_PULLUP);
  // `dev` names the route, so each build is its own tile.
  Serial.printf("\nesp32/%s\n", bus::route());
  bus::begin("esp32", bus::route());
}

void loop() {
  bus::poll();
  if (bus::descDue()) describe();
  char body[160];
  snprintf(body, sizeof body, "\"ch\":{\"rssi\":%d,\"temp\":%.1f,\"heap\":%.1f,\"up\":%lu},\"bits\":%d", WiFi.RSSI(),
           temperatureRead(), ESP.getFreeHeap() / 1024.0, (unsigned long)(millis() / 1000),
           digitalRead(BOOT_BUTTON) == LOW ? 1 : 0);
  bus::emit(body);
  bus::idle(PERIOD_MS);
}
