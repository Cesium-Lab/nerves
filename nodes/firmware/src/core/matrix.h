// The 8x8 LED matrix on the ATmega328P board: pin map, polarity and a row scanner.
//
// Wiring, from the sketch that was on the chip (resources/328p-dump): rows go through a
// high-side transistor each, columns through 83 ohm resistors straight into ATmega pins.
// Every lit LED's current lands on a column pin, and pins 6-13 share one 100 mA group, so
// the scanner never lights more than MAX_LIT LEDs at once. At ~26 mA per LED a
// full row would be ~210 mA.
// See resources/matrix-ideas.md, "Current".
//
// The frame is 8 bytes, one per row, top first; bit c is column c, left first.
#pragma once

#include <stdint.h>

namespace matrix {

constexpr uint8_t SIZE = 8;
constexpr uint8_t MAX_LIT = 3;  // LEDs lit at the same instant; raise only after measuring
constexpr uint8_t ROWS[SIZE] = {17, 16, 15, 14, 5, 4, 3, 2};  // 14-17 are A0-A3
constexpr uint8_t COLS[SIZE] = {13, 12, 11, 10, 9, 8, 7, 6};

// The frame being shown. Write it whenever; the scanner reads it from an interrupt.
extern volatile uint8_t frame[SIZE];

// Pins as outputs, everything off, and the scanner running on Timer2 (Timer0 stays free
// for millis and delay).
void begin();

// 0 (off) .. 255 (full). Scaled for the eye, so 128 looks about half as bright as 255.
void setBrightness(uint8_t level);

// Which level turns a row or column on. The original sketch drove rows HIGH and columns
// LOW. If the test shows every LED lit but one, a polarity is backwards.
void setPolarity(bool rowOnHigh, bool colOnLow);
bool rowOnHigh();
bool colOnLow();

// Stop scanning and hold exactly one LED on, steadily, so a meter across its resistor
// reads the real per-LED current (V / 83). resume() goes back to scanning `frame`.
void hold(uint8_t row, uint8_t col);
void resume();

// Fill the frame.
void clear();
void fill();

}  // namespace matrix
