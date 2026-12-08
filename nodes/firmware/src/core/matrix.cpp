#include "matrix.h"

#include <Arduino.h>

namespace matrix {

volatile uint8_t frame[SIZE];

namespace {

// Each row is shown in slices of at most MAX_LIT columns: 8 rows x 3 slices = 24 slots.
constexpr uint8_t SLICES = (SIZE + MAX_LIT - 1) / MAX_LIT;
constexpr uint8_t SLOTS = SIZE * SLICES;

volatile bool rowHigh = true;
volatile bool colLow = true;
volatile bool scanning = false;
volatile bool dark = false;  // brightness 0: scan, but light nothing

void row(uint8_t r, bool on) { digitalWrite(ROWS[r], on == rowHigh ? HIGH : LOW); }
void col(uint8_t c, bool on) { digitalWrite(COLS[c], on == colLow ? LOW : HIGH); }

void allOff() {
  for (uint8_t i = 0; i < SIZE; i++) {
    col(i, false);  // columns first, so nothing ghosts onto the next row
    row(i, false);
  }
}

}  // namespace

// ~2.4 kHz: 24 slots, so the whole matrix redraws 100 times a second.
ISR(TIMER2_COMPA_vect) {
  static uint8_t slot = 0;
  static uint8_t lastRow = 0;
  if (!scanning) return;
  for (uint8_t c = 0; c < SIZE; c++) col(c, false);
  row(lastRow, false);

  uint8_t r = slot / SLICES;
  uint8_t first = (slot % SLICES) * MAX_LIT;
  uint8_t bits = frame[r];
  bool any = false;
  for (uint8_t c = first; c < first + MAX_LIT && c < SIZE; c++) {
    if (bits >> c & 1) {
      col(c, true);
      any = true;
    }
  }
  if (any && !dark) row(r, true);
  lastRow = r;
  slot = (slot + 1) % SLOTS;
}

// Brightness: compare B fires partway through the slot and switches the columns off, so
// each LED is lit for that fraction of its slot. Disabled at full brightness.
ISR(TIMER2_COMPB_vect) {
  if (!scanning) return;
  for (uint8_t c = 0; c < SIZE; c++) col(c, false);
}

void begin() {
  for (uint8_t i = 0; i < SIZE; i++) {
    pinMode(ROWS[i], OUTPUT);
    pinMode(COLS[i], OUTPUT);
  }
  allOff();
  clear();
  // Timer2, CTC mode, clk/64: 16 MHz / 64 / (103 + 1) = 2404 Hz.
  noInterrupts();
  TCCR2A = _BV(WGM21);
  TCCR2B = _BV(CS22);
  OCR2A = 103;
  TIMSK2 = _BV(OCIE2A);
  scanning = true;
  interrupts();
}

void setBrightness(uint8_t level) {
  noInterrupts();
  dark = level == 0;
  if (level == 255) {
    TIMSK2 &= ~_BV(OCIE2B);
  } else {
    // Squared, so equal steps of `level` look like equal steps of brightness; the eye
    // reads light logarithmically and a linear on-time bunches all the change at the bottom.
    uint16_t on = (uint16_t)level * level / 255;
    OCR2B = 1 + (uint8_t)(on * (OCR2A - 1) / 255);
    TIMSK2 |= _BV(OCIE2B);
  }
  interrupts();
}

void setPolarity(bool rowOnHigh, bool colOnLow) {
  noInterrupts();
  allOff();  // with the old levels, so nothing is left on
  rowHigh = rowOnHigh;
  colLow = colOnLow;
  allOff();
  interrupts();
}

bool rowOnHigh() { return rowHigh; }
bool colOnLow() { return colLow; }

void hold(uint8_t r, uint8_t c) {
  noInterrupts();
  scanning = false;
  allOff();
  col(c % SIZE, true);
  row(r % SIZE, true);
  interrupts();
}

void resume() {
  noInterrupts();
  allOff();
  scanning = true;
  interrupts();
}

void clear() {
  for (uint8_t i = 0; i < SIZE; i++) frame[i] = 0;
}

void fill() {
  for (uint8_t i = 0; i < SIZE; i++) frame[i] = 0xFF;
}

}  // namespace matrix
