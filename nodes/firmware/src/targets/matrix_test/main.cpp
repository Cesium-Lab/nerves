// Matrix test: lights every LED, every row, every column, then the whole matrix, then a few
// patterns, and loops. Whole rows and "all on" are scanned (core/matrix), never more than
// matrix::MAX_LIT LEDs at the same instant, so this is safe to leave running.
//
// Open the serial monitor (pio device monitor -e uno-matrix_test) to see which phase is on
// and what it should look like. Keys, each followed by Enter or not, depending on the monitor:
//   n  next phase            p  pause / resume
//   r  flip row polarity     c  flip column polarity
//   m  measure: hold one LED steady for a meter across its 83 ohm resistor (I = V / 83)
//   +  measure the next LED  >  the same column one row down  (any other key leaves)
//
// If phase 1 lights everything *except* one LED, a polarity is backwards: press r, then c.

#include <Arduino.h>

#include "core/matrix.h"

using matrix::frame;
using matrix::SIZE;

struct Phase {
  const char* name;
  const char* expect;
  uint8_t steps;
  uint16_t stepMs;
  void (*draw)(uint8_t step);
};

static void walk(uint8_t s) {
  matrix::clear();
  frame[s / SIZE] = 1 << (s % SIZE);
}
static void rows(uint8_t s) {
  matrix::clear();
  frame[s] = 0xFF;
}
static void cols(uint8_t s) {
  for (uint8_t r = 0; r < SIZE; r++) frame[r] = 1 << s;
}
static void all(uint8_t) { matrix::fill(); }
static void checker(uint8_t s) {
  for (uint8_t r = 0; r < SIZE; r++) frame[r] = (r + s) & 1 ? 0xAA : 0x55;
}
// Square rings from the edge inward, then back out.
static void rings(uint8_t s) {
  uint8_t k = s < 4 ? s : 7 - s;
  uint8_t lo = k, hi = 7 - k;
  matrix::clear();
  for (uint8_t i = lo; i <= hi; i++) {
    frame[lo] |= 1 << i;
    frame[hi] |= 1 << i;
    frame[i] |= (1 << lo) | (1 << hi);
  }
}

static const Phase PHASES[] = {
    {"1 walk", "one LED at a time, left to right, top to bottom; a dark spot is a dead LED", 64, 80, walk},
    {"2 rows", "each row fully lit, top to bottom", 8, 400, rows},
    {"3 columns", "each column fully lit, left to right", 8, 400, cols},
    {"4 all", "every LED on, evenly bright", 1, 2500, all},
    {"5 checker", "checkerboard, flipping", 6, 400, checker},
    {"6 rings", "squares shrinking in, growing out", 8, 250, rings},
};
static const uint8_t N = sizeof PHASES / sizeof PHASES[0];

static uint8_t phase = 0, step = 0;
static uint32_t nextStep = 0;
static bool paused = false;
static bool measuring = false;
static uint8_t measureLed = 0;

static void announce() {
  Serial.print(F("phase "));
  Serial.print(PHASES[phase].name);
  Serial.print(F(": "));
  Serial.println(PHASES[phase].expect);
}

static void enter(uint8_t p) {
  phase = p % N;
  step = 0;
  nextStep = millis();
  announce();
}

static void polarity() {
  Serial.print(F("rows on "));
  Serial.print(matrix::rowOnHigh() ? F("HIGH") : F("LOW"));
  Serial.print(F(", columns on "));
  Serial.println(matrix::colOnLow() ? F("LOW") : F("HIGH"));
}

static void measure() {
  uint8_t r = measureLed / SIZE, c = measureLed % SIZE;
  matrix::hold(r, c);
  Serial.print(F("measure: row "));
  Serial.print(r);
  Serial.print(F(" (pin "));
  Serial.print(matrix::ROWS[r]);
  Serial.print(F(")"));
  Serial.print(F(" column "));
  Serial.print(c);
  Serial.print(F(" (pin "));
  Serial.print(matrix::COLS[c]);
  Serial.println(F(") held on; meter across its resistor, I = V / 83. + next LED, > next row, other keys exit"));
}

static void key(char k) {
  if (k == '\r' || k == '\n') return;
  if (measuring) {
    if (k == '+' || k == '>') {
      measureLed = (measureLed + (k == '+' ? 1 : SIZE)) % (SIZE * SIZE);
      measure();
      return;
    }
    measuring = false;
    matrix::resume();
    Serial.println(F("measure off"));
    announce();
    return;
  }
  switch (k) {
    case 'n': enter(phase + 1); break;
    case 'p':
      paused = !paused;
      Serial.println(paused ? F("paused") : F("running"));
      break;
    case 'r': matrix::setPolarity(!matrix::rowOnHigh(), matrix::colOnLow()); polarity(); break;
    case 'c': matrix::setPolarity(matrix::rowOnHigh(), !matrix::colOnLow()); polarity(); break;
    case 'm': measuring = true; measure(); break;
    default: Serial.println(F("keys: n next, p pause, r/c flip polarity, m measure"));
  }
}

void setup() {
  Serial.begin(115200);
  matrix::begin();
  Serial.println(F("\nmatrix test. keys: n next, p pause, r/c flip polarity, m measure"));
  polarity();
  enter(0);
}

void loop() {
  while (Serial.available()) key(Serial.read());
  if (measuring || paused || (int32_t)(millis() - nextStep) < 0) return;
  if (step >= PHASES[phase].steps) {
    // The last step has had its full time; the next phase starts now.
    phase = (phase + 1) % N;
    step = 0;
    announce();
  }
  const Phase& p = PHASES[phase];
  p.draw(step++);
  nextStep += p.stepMs;
}
