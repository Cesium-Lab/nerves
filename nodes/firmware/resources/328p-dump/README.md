# ATmega328P dump

What was on the ATMEGA328P-MU (date code 1546) before anything was flashed to it, read
on 2026-12-08 over its bootloader:

```sh
avrdude -c arduino -p m328p -P /dev/cu.usbserial-DB00JMBK -b 115200 -U flash:r:flash.hex:i
```

| File | What |
| --- | --- |
| `flash.hex` | all 32 KB of flash, Intel hex. Write it back with `-U flash:w:flash.hex:i` |
| `flash.bin` | the same, raw |
| `flash.asm` | the sketch disassembled (`avr-objdump -D -m avr5 -b binary --stop-address=0x424`) |

- **Bootloader:** Optiboot 6.2 at 115200 baud, in the top 512 bytes (`0x7E00`). It's the
  same as an Uno's, so flash it as `board = uno`.
- **Sketch:** 1,060 bytes at `0x0000`, built with the Arduino core. It contains no
  strings and no Serial output.
- **EEPROM:** can't be read through this bootloader. Optiboot builds without EEPROM
  support answer an EEPROM read with flash, so the read came back as a copy of the first
  1 KB of flash and was thrown away. Reading the real EEPROM needs an ISP programmer.

## The sketch: an 8×8 LED matrix scanner

The sketch lights one LED of an 8×8 matrix at a time, 200 ms each, column by column
within each row. It walks all 64 in about 13 s, then starts again. Rebuilt from the
disassembly:

```cpp
// Rows are driven HIGH (anodes), columns LOW (cathodes). Pins 14-17 are A0-A3.
const byte ROWS[8] = {17, 16, 15, 14, 5, 4, 3, 2};
const byte COLS[8] = {13, 12, 11, 10, 9, 8, 7, 6};

void setup() {
  for (byte i = 0; i < 8; i++) {
    pinMode(ROWS[i], OUTPUT);
    pinMode(COLS[i], OUTPUT);
    digitalWrite(ROWS[i], LOW);   // every LED off
    digitalWrite(COLS[i], HIGH);
  }
}

void loop() {
  for (byte r = 0; r < 8; r++) {
    digitalWrite(ROWS[r], HIGH);
    for (byte c = 0; c < 8; c++) {
      digitalWrite(COLS[c], LOW);   // this one LED on
      delay(200);
      digitalWrite(COLS[c], HIGH);
    }
    digitalWrite(ROWS[r], LOW);
  }
}
```

Where that comes from in `flash.asm`:
- **Pin tables:** the initialized data at `0x414`, copied to RAM at `0x100`/`0x108`, is
  `0d 0c 0b 0a 09 08 07 06` (columns) and `11 10 0f 0e 05 04 03 02` (rows).
- **Setup:** `0x338`–`0x366` is the loop in `setup()`.
- **Main loop:** `0x370`–`0x40e` is `loop()`, with `delay(200)` inlined as 200 passes of
  `micros()` against 1000 (`0x3a0`–`0x3de`).

Rows and columns may be the other way round on the actual matrix. The code only says
which pins go HIGH and which go LOW.
