// TSOP38238 IR receiver on an ESP32 -> one line per decoded code on USB serial.
//
// No Wi-Fi here: nerve_nodes.ir reads these lines on whichever box the board is plugged into
// and puts them on the bus, the same split as brains.py. So the board stays a dumb sensor and
// the wire format lives in one place (nodes/README.md).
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
// same address and command with repeat 1.

#include <Arduino.h>
#include <IRremote.hpp>

#ifndef IR_PIN
#define IR_PIN 15
#endif

void setup() {
  Serial.begin(115200);
  IrReceiver.begin(IR_PIN, ENABLE_LED_FEEDBACK);  // the dev board's blue LED blinks on each burst
  Serial.printf("\nir on gpio %d\n", IR_PIN);
}

void loop() {
  if (!IrReceiver.decode()) return;
  const IRData& d = IrReceiver.decodedIRData;
  // UNKNOWN is noise or a protocol IRremote can't name (a fluorescent light, sunlight, an
  // AC remote's long frame). Its address and command are meaningless, so it never reaches the bus.
  if (d.protocol != UNKNOWN) {
    Serial.printf("IR %s 0x%04X 0x%02X %d\n", getProtocolString(d.protocol), d.address, d.command,
                  (d.flags & IRDATA_FLAGS_IS_REPEAT) ? 1 : 0);
  }
  IrReceiver.resume();
}
