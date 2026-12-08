// TSOP38238 IR receiver on an ESP32 -> one line per decoded code on USB serial, and, in the
// Wi-Fi envs (-D IR_BUS), the remote's state straight onto the nerves bus as well.
//
//   esp32-ir       serial only: nerve_nodes.ir reads the lines on whichever box the board is
//                  plugged into and publishes them, the same split as brains.py.
//   esp32-ir_lan   serial, plus v3 frames over Wi-Fi straight to mr-ray (core/bus). Needs
//                  only power: no computer has to run ir.py. Serial stays on, so
//                  `python -m nerve_nodes.ir --learn` works with either build.
//
// Wiring (dome facing you, legs down: pin 1 OUT, pin 2 GND, pin 3 VS):
//   VS  -> 3.3V
//   GND -> GND
//   OUT -> IR_PIN (GPIO15 by default; platformio.ini), and 1k from OUT to 3.3V
// Power it from 3.3V, not 5V: OUT is pulled up to VS and the ESP32 isn't 5V tolerant.
// Full pinout and notes: nodes/README.md, "ir.py".
//
// One line per code, space separated, the contract with nerve_nodes/ir.py:
//   IR <protocol> <address hex> <command hex> <repeat 0|1>
//   IR NEC 0x0004 0x08 0
// A held button on NEC sends a short repeat frame every ~110 ms, which comes through as the
// same address and command with repeat 1. Sony resends the whole code every 45 ms, which
// IRremote also flags as repeats.

#include <Arduino.h>
#include <IRremote.hpp>

#ifndef IR_PIN
#define IR_PIN 15
#endif

#ifdef IR_BUS
#include "core/bus.h"
#include "ir_keymap.h"  // generated from ir.py's keymap by scripts/ir_keymap.py

// The same frame ir.py publishes, so the tile and any consumer can't tell which one sent it:
// channels addr, cmd, btn, count; bits held, repeat. See nerve_nodes/ir.py for why a press
// becomes `held` for HOLD_MS after the last code and `count` is the edge to watch.
static const uint32_t HOLD_MS = 200;
static const uint32_t MIN_GAP_MS = 1000 / 60;   // ceiling on change-driven sends
static const uint32_t KEEPALIVE_MS = 1000 / 5;  // and a floor, so a quiet remote still shows up

struct Remote {
  bool any = false;
  uint16_t addr = 0, cmd = 0;
  uint8_t btn = 0;
  const char* name = nullptr;
  uint32_t count = 0;
  bool repeat = false;
  uint32_t until = 0;  // millis() when `held` turns off

  // True if this code began a new press rather than continuing one.
  bool feed(const IRData& d, uint32_t now) {
    bool rep = d.flags & IRDATA_FLAGS_IS_REPEAT;
    bool fresh = !rep || !any;
    if (fresh) {
      any = true;
      addr = d.address;
      cmd = d.command;
      lookup(getProtocolString(d.protocol));
      count++;
    }
    repeat = rep;
    until = now + HOLD_MS;
    return fresh;
  }

  void lookup(const char* proto) {
    btn = 0;
    name = nullptr;
    for (const IrKey* k = IR_KEYS; k->proto; k++) {
      if (k->addr == addr && k->cmd == cmd && strcmp(k->proto, proto) == 0) {
        btn = k->btn;
        name = k->name;
        return;
      }
    }
  }

  bool held(uint32_t now) const { return (int32_t)(until - now) > 0; }
  int bits(uint32_t now) const { return held(now) ? (repeat ? 3 : 1) : 0; }
};

static Remote remote;
static uint32_t lastSend = 0;
static uint32_t sentCount = 0;
static int sentBits = -1;
static uint8_t sentBtn = 0;

// `btns` names each btn value, so a consumer (heart's matrix service) acts on "on" or
// "brightnessup" without knowing this numbering.
static void describe() {
  static char desc[1200];
  snprintf(desc, sizeof desc,
           "\"desc\":{\"ch\":{"
           "\"addr\":{\"unit\":\"\",\"lo\":0,\"hi\":65535},"
           "\"cmd\":{\"unit\":\"\",\"lo\":0,\"hi\":255},"
           "\"btn\":{\"unit\":\"\",\"lo\":0,\"hi\":%u},"
           "\"count\":{\"unit\":\"\",\"lo\":0,\"hi\":100}},"
           "\"bits\":[\"held\",\"repeat\"],\"btns\":%s}",
           IR_BUTTONS, IR_BTNS_JSON);
  bus::emit(desc);
}

static void publish(uint32_t now) {
  int bits = remote.bits(now);
  bool changed = remote.count != sentCount || bits != sentBits || remote.btn != sentBtn;
  uint32_t since = now - lastSend;
  if (!(changed && since >= MIN_GAP_MS) && since < KEEPALIVE_MS) return;
  char body[128];
  snprintf(body, sizeof body, "\"ch\":{\"addr\":%u,\"cmd\":%u,\"btn\":%u,\"count\":%lu},\"bits\":%d", remote.addr,
           remote.cmd, remote.btn, (unsigned long)remote.count, bits);
  bus::emit(body);
  lastSend = now;
  sentCount = remote.count;
  sentBits = bits;
  sentBtn = remote.btn;
}
#endif

void setup() {
  Serial.begin(115200);
  IrReceiver.begin(IR_PIN, ENABLE_LED_FEEDBACK);  // the dev board's blue LED blinks on each burst
  Serial.printf("\nir on gpio %d\n", IR_PIN);
#ifdef IR_BUS
  Serial.printf("keymap %s, %u buttons\n", IR_REMOTE, IR_BUTTONS);
  bus::begin("esp32", "ir");
#endif
}

void loop() {
#ifdef IR_BUS
  bus::poll();
  if (bus::descDue()) describe();
#endif
  if (IrReceiver.decode()) {
    const IRData& d = IrReceiver.decodedIRData;
    // UNKNOWN is noise or a protocol IRremote can't name (a fluorescent light, sunlight, an
    // AC remote's long frame). Its address and command are meaningless, so it never reaches
    // the bus.
    if (d.protocol != UNKNOWN) {
      Serial.printf("IR %s 0x%04X 0x%02X %d\n", getProtocolString(d.protocol), d.address, d.command,
                    (d.flags & IRDATA_FLAGS_IS_REPEAT) ? 1 : 0);
#ifdef IR_BUS
      remote.feed(d, millis());
#endif
    }
    IrReceiver.resume();
  }
#ifdef IR_BUS
  publish(millis());
#endif
}
