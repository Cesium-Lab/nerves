# firmware

Firmware for the boards that `nerve_nodes` reads, as one PlatformIO project. It's laid out
like `brains/flight`:

- **`src/targets/<name>/`:** one program per folder.
- **`src/core/`:** code shared by more than one target. Only add code here once two
  targets need it.
- **`resources/`:** non-code material.
- **`include/secrets.h`:** Wi-Fi credentials for the ESP32 Wi-Fi envs. It's gitignored;
  copy it from `include/secrets.example.h`.
- **`scripts/`:** `ir_keymap.py` (a build step) and `cloud-setup.sh`.
- **Envs:** each is named `<board>-<target>` and picks its folders with
  `build_src_filter` in `platformio.ini`. A suffix names a variant, such as the route a
  Wi-Fi build sends over (`_lan`, `_cloud`).

```sh
cd nodes/firmware
pio run -e esp32-ir -t upload                  # IR receiver on the ESP32, USB serial only
pio run -e esp32-ir_lan -t upload              # the same, also publishing over home Wi-Fi
pio run -e uno-matrix_test -t upload           # matrix test on the ATmega328P board
pio device monitor -e uno-matrix_test          # its serial menu
pio run -e uno-matrix -t upload                # the UART display, for /nerves/matrix/
```

| Env | Board | Target | What it does |
| --- | --- | --- | --- |
| `esp32-ir` | ESP32 dev board (CP2102, `/dev/cu.usbserial-0001`) | `targets/ir` | Decodes a TSOP38238 on GPIO15 and prints `IR <proto> <addr> <cmd> <repeat>` for `python -m nerve_nodes.ir`. Wiring is in `../README.md`, under `ir.py`. |
| `esp32-ir_lan` | ESP32 dev board | `targets/ir` + `core/bus` | The same serial lines, plus the remote's state straight to mr-ray over Wi-Fi as `esp32/ir`: no computer has to run `ir.py`. See "Wi-Fi" below. |
| `esp32-test` | ESP32 dev board | `targets/test` + `core/bus` | The smallest Wi-Fi node: its own RSSI, temperature, heap, uptime and BOOT button at 10 Hz, as `esp32/relay`, through a laptop relay. |
| `esp32-test_lan` / `esp32-test_cloud` | ESP32 dev board | same | The same over the other routes, as `esp32/lan` and `esp32/cloud`. |
| `uno-matrix_test` | ATmega328P board (FTDI, `/dev/cu.usbserial-DB00JMBK`) | `targets/matrix_test` + `core/matrix` | Exercises the 8×8 LED matrix. See below. |
| `uno-matrix` | ATmega328P board | `targets/matrix` + `core/matrix` | Shows frames sent over UART and answers `ok`. Driven from cesiumlab.net/nerves/matrix/ (see below). |

The ATmega board runs Optiboot 6.2 at 115200 baud, the Uno's bootloader, so its envs
use `board = uno`. Uploading replaces the chip's sketch. To put the original back:

```sh
avrdude -c arduino -p m328p -P /dev/cu.usbserial-DB00JMBK -b 115200 \
  -U flash:w:resources/328p-dump/flash.hex:i
```

## Wi-Fi: `core/bus`

Any ESP32 target can publish v3 frames (`../README.md`, "the v3 frame") itself. `core/bus`
joins Wi-Fi, waits for NTP so `t` is unix time, and sends over one of three routes, picked
by the env's flags:

| Route | Flag | Path | Needs |
| --- | --- | --- | --- |
| `lan` | `BUS_HOST` | UDP straight to mr-ray (`192.168.0.13:42810`) | The board on the home Wi-Fi |
| `relay` | none | UDP to `python -m nerve_nodes.relay` on a laptop on the same hotspot. It forwards over Tailscale. | `RELAY_HOST` in `secrets.h`. The laptop must be on the hotspot and on Tailscale at once. |
| `cloud` | `CLOUD` | TLS WebSocket to `cesiumlab.net/api/nerves/publish` with a device token | `BUS_TOKEN` from `scripts/cloud-setup.sh` (run on mr-ray), plus heart's device-token publish code, which is so far only on heart's `iot-esp32` branch |

The relay exists because the bus port accepts only LAN and Tailscale traffic, and a phone
hotspot is neither. If the hotspot doesn't carry mDNS between clients, put the laptop's
hotspot IP in `RELAY_HOST` instead (iPhone hotspots hand out `172.20.10.x`).

Wi-Fi credentials are in `include/secrets.h`, shared by every Wi-Fi env. A `_lan` build
needs the home network there. If the board can't join, the serial monitor lists every
network it can see, so a missing SSID (5 GHz only, phone asleep) is distinguishable from a
wrong password.

**The IR board over Wi-Fi (`esp32-ir_lan`):**
- **What it publishes:** `esp32/ir`, the same channels and bits as `ir.py` (`addr`, `cmd`,
  `btn`, `count`; `held`, `repeat`), at the same rates: on change up to 60 Hz, with a 5 Hz
  keepalive.
- **`btn` numbers and names:** from the keymap named by `custom_ir_remote`, currently
  `led`, the LED light's remote. `scripts/ir_keymap.py` bakes it into a header at build
  time. The descriptor carries the names as `btns`, matching `ir.py --remote led`. heart's
  matrix service reads those names off the bus to react to the remote. **Re-flash after
  `python -m nerve_nodes.ir --learn` changes a keymap.**
- **Serial stays on:** the board still prints its `IR …` lines, so `--learn` and
  `--no-send` work with this build too. Running `ir.py` (without `--no-send`) at the same
  time publishes a second tile, under the laptop's name.

To check it without the site, run `nc -ul 42810` on mr-ray (stop the nerves service first,
since only one program can bind the port), or watch for the `esp32` tiles on
cesiumlab.net/nerves/devices/.

## `core/matrix`: the LED matrix driver

- **Pins:** rows on 2–5 and A0–A3, each through a high-side transistor. Columns on
  6–13, through 83 Ω resistors.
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
| `m` | hold one LED steady, to measure across its resistor (I = V / 83) |
| `+` | while measuring, move to the next LED |
| `>` | while measuring, move to the same column one row down |

If phase 1 lights everything **except** one LED, a polarity is backwards: press `r`, and
if that doesn't fix it, `c`. Then tell the matrix firmware which way round it is.

## `matrix`: the UART display

The board shows whatever frame arrives on its serial port. It has no ideas of its own:
whoever sends the frames owns the picture.

```text
A5 5A  r0 r1 r2 r3 r4 r5 r6 r7  bright  check     115200 baud, 12 bytes
```

- **`r0`–`r7`:** one byte per row, top first. Bit c lights column c, counting from the
  left.
- **`bright`:** 0 (off) to 255 (full). It's scaled for the eye, so 128 looks about half
  as bright.
- **`check`:** the XOR of the 9 bytes `r0` to `bright`.
- **Replies:** each good frame gets `ok\n` back. A bad check is dropped silently, and the
  board waits for the next `A5 5A`.
- **Holding the picture:** the last good frame stays up until another arrives.
- **Boot:** opening the port resets the board. It draws the outer ring for 0.5 s (any dead
  row shows as a gap) and then goes blank.

Two things send these frames:

- **By hand, on whatever box it's plugged into:** `python -m nerve_nodes.matrix --fill`,
  `--clear`, or `--rows ff 81 81 81 81 81 81 ff --bright 64`. Install with
  `pip install -e 'nodes[matrix]'`.
- **From the web:** plug the board into mr-ray, and the `matrix` service in heart
  (`backend/services/matrix/`) drives it from
  [cesiumlab.net/nerves/matrix/](https://cesiumlab.net/nerves/matrix/). That page is
  login-only: click or drag to paint, with clear, fill, invert and brightness. The service
  also puts the picture on the bus as device `matrix`.

Only one program can hold the serial port at a time. Stop the service
(`sudo systemctl stop matrix`) before using `nerve_nodes.matrix` on mr-ray.

## Troubleshooting: dead rows (A1 and A2)

The rows on **A1 and A2** don't light. In the firmware's numbering they're row 2 (A1,
pin 15) and row 1 (A2, pin 16): rows count from 0 at the top as the old sketch drew them,
which may not match which way up the matrix is mounted.

**Suspect a bridge before a bad joint.** A1 and A2 are neighbours on the chip: PC1 and
PC2, QFN pins 24 and 25, 0.5 mm apart. Two dead rows next to each other is what a solder
bridge between them looks like. When the scanner turns one of those rows on, the other is
being driven off, so the two pins fight and neither transistor gets enough drive. A cold
joint usually kills only one row.

Work through these in order. Each step narrows down where the signal stops.

1. **Look.** Under a loupe or a phone camera's zoom, check pins 24 and 25 on the chip's
   edge (counting counter-clockwise from the dot at pin 1), and the traces and joints
   from there to the two row transistors. Look for a bridge between the pads, or a joint
   that's dull, balled up or not wetting the pad.
2. **Continuity, board unpowered.**
   - **A1 to A2:** a beep means a bridge. Fix that first; it explains both rows.
   - **Each pin to its transistor:** chip pad to the transistor's base or gate,
     through its base resistor if there is one. No reading means an open joint or trace.
   - **Each pin to GND and to VCC:** a short here holds the row off whatever the code
     does.
3. **Drive the pin and measure, board powered.** In the test's serial monitor, press `m`
   to hold one LED on, then `>` to step down to row 1 (A2) or row 2 (A1). The monitor
   prints the row's pin. Measure from GND to:
   - **The chip side (pin or base resistor):** it should read the "on" level: about 5 V
     with rows on HIGH, the default. 0 V or a middling 2–3 V means the pin isn't getting
     out, or it's fighting a bridge.
   - **The transistor's output (the row line to the LEDs):** it should be near VCC
     while that row is on. A good drive on the base but a dead output means the
     transistor itself, or its own joints, is the problem.
   - **For comparison:** do the same on a working row, say row 0 (pin 17).
4. **Reflow.**
   - **Flux:** add flux before touching anything. QFN pads don't reflow cleanly without
     it.
   - **Clear the bridge:** drag a clean tip along the pin edge, or lift the bridge with
     solder wick.
   - **Cold joints on the transistor or resistor:** reheat each until it flows.
   - **Last resort for the chip's pads:** hot air. Then repeat step 2 to make sure no new
     bridge appeared.
5. **Check the software isn't the problem.** The test drives all eight rows the same way,
   and `rows` (phase 2) lights each one in turn. If the other six light, the code and pin
   map are fine for A1 and A2 too. A polarity flip (`r`) wouldn't affect just two rows.

When both rows come back, run the whole test: `walk` (every LED), then `all` (even
brightness) and `checker`, which catches any new short between neighbouring rows or
columns.
