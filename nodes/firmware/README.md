# firmware

Firmware for the boards that `nerve_nodes` reads, as one PlatformIO project. It's laid out
like `brains/flight`:

- **`src/targets/<name>/`:** one program per folder.
- **`src/core/`:** code shared by more than one target. Only add code here once two
  targets need it.
- **`resources/`:** non-code material.
- **Envs:** each is named `<board>-<target>` and picks its folders with
  `build_src_filter` in `platformio.ini`.

```sh
cd nodes/firmware
pio run -e esp32-ir -t upload                  # IR receiver on the ESP32
pio run -e uno-matrix_test -t upload           # matrix test on the ATmega328P board
pio device monitor -e uno-matrix_test          # its serial menu
```

| Env | Board | Target | What it does |
| --- | --- | --- | --- |
| `esp32-ir` | ESP32 dev board (CP2102, `/dev/cu.usbserial-0001`) | `targets/ir` | Decodes a TSOP38238 on GPIO15 and prints `IR <proto> <addr> <cmd> <repeat>` for `python -m nerve_nodes.ir`. Wiring is in `../README.md`, under `ir.py`. |
| `uno-matrix_test` | ATmega328P board (FTDI, `/dev/cu.usbserial-DB00JMBK`) | `targets/matrix_test` + `core/matrix` | Exercises the 8×8 LED matrix. See below. |

The ATmega board runs Optiboot 6.2 at 115200 baud, the Uno's bootloader, so its envs
use `board = uno`. Uploading replaces the chip's sketch. To put the original back:

```sh
avrdude -c arduino -p m328p -P /dev/cu.usbserial-DB00JMBK -b 115200 \
  -U flash:w:resources/328p-dump/flash.hex:i
```

## `core/matrix`: the LED matrix driver

- **Pins:** rows on 2–5 and A0–A3, each through a high-side transistor. Columns on
  6–13, through 42 Ω resistors.
- **Scanning:** Timer2 scans the frame at 2.4 kHz, in 24 slots, so the whole matrix
  redraws 100 times a second. Timer0 stays free for `millis()` and `delay()`.
- **Current limit:** at most `MAX_LIT` = 3 LEDs are lit at any instant. Every lit LED's
  current flows into a column pin, and pins 6–13 share a 100 mA budget. Raise `MAX_LIT`
  only after measuring the real per-LED current (`resources/matrix-ideas.md`, "Current").
- **Polarity:** `setPolarity()` flips which level turns a row or column on, in case the
  transistors invert.

## `matrix_test`

It loops through these phases, printing each one's name and what you should see on the
serial monitor:

1. **walk:** one LED at a time, the whole matrix. A dark spot is a dead LED or a broken
   connection.
2. **rows:** each row fully lit.
3. **columns:** each column fully lit.
4. **all:** every LED on. Uneven brightness points at a weak transistor or a bad
   resistor.
5. **checker:** a flipping checkerboard. Catches rows or columns shorted together.
6. **rings:** squares shrinking in and growing out.

Keys in the monitor:

| Key | Does |
| --- | --- |
| `n` | next phase |
| `p` | pause or resume |
| `r` / `c` | flip row / column polarity |
| `m` | hold one LED steady, to measure across its resistor (I = V / 42) |
| `+` | while measuring, move to the next LED |

If phase 1 lights everything **except** one LED, a polarity is backwards: press `r`, and
if that doesn't fix it, `c`. Then tell the matrix firmware which way round it is.
