// LED matrix display: shows whatever frame arrives over UART, and nothing else.
//
// The host (mr-ray) owns the picture; this only draws it. A frame is 12 bytes at 115200:
//
//   A5 5A  r0 r1 r2 r3 r4 r5 r6 r7  bright  check
//
//   r0..r7  one byte per row, top first; bit c lights column c, left first
//   bright  0 (off) .. 255 (full)
//   check   XOR of the 9 bytes r0..bright
//
// A frame with a bad check is dropped and the parser waits for the next A5 5A, so a lost
// byte costs one frame. Every good frame gets `ok\n` back, so the host can tell the board is
// alive without reading anything else. The last good frame stays up indefinitely: the host
// resends now and then, but a quiet link doesn't blank the picture.
//
// On boot (opening the port resets the board) it draws a ring for half a second, so a
// working board is obvious before the host sends anything, then shows a blank frame.

#include <Arduino.h>

#include "core/matrix.h"

static const uint8_t SYNC0 = 0xA5, SYNC1 = 0x5A;
static const uint8_t PAYLOAD = matrix::SIZE + 1;  // rows + brightness

static uint8_t buf[PAYLOAD + 1];  // payload + check
static uint8_t got = 0;
enum State : uint8_t { WAIT0, WAIT1, BODY };
static State state = WAIT0;

static void apply() {
  uint8_t x = 0;
  for (uint8_t i = 0; i < PAYLOAD; i++) x ^= buf[i];
  if (x != buf[PAYLOAD]) return;  // corrupt: drop it, keep the old picture
  for (uint8_t r = 0; r < matrix::SIZE; r++) matrix::frame[r] = buf[r];
  matrix::setBrightness(buf[matrix::SIZE]);
  Serial.print(F("ok\n"));
}

static void feed(uint8_t b) {
  switch (state) {
    case WAIT0:
      if (b == SYNC0) state = WAIT1;
      break;
    case WAIT1:
      // A5 A5 5A is still a frame start: the first A5 was noise, the second is real.
      state = b == SYNC1 ? BODY : (b == SYNC0 ? WAIT1 : WAIT0);
      got = 0;
      break;
    case BODY:
      buf[got++] = b;
      if (got == sizeof buf) {
        apply();
        state = WAIT0;
      }
      break;
  }
}

void setup() {
  Serial.begin(115200);
  matrix::begin();
  // Outer ring, so you can see the board booted (and which rows are dead).
  matrix::frame[0] = matrix::frame[7] = 0xFF;
  for (uint8_t r = 1; r < 7; r++) matrix::frame[r] = 0x81;
  delay(500);
  matrix::clear();
  Serial.print(F("matrix ready\n"));
}

void loop() {
  while (Serial.available()) feed(Serial.read());
}
