# LED matrix ideas

The 8×8 matrix on the ATmega328P (see `328p-dump/`): rows on pins 2–5 and A0–A3,
columns on 6–13. Nothing here is built yet.

## Shared plumbing

All four ideas use the same two pieces, so none of them needs its own firmware.

- **Firmware: a framebuffer and nothing else.** It reads frames over the USB serial
  link at 115200 baud: a 2-byte header `A5 5A`, 8 row bytes (bit = LED), 1 brightness byte,
  and a checksum. A timer interrupt scans the rows at about 1 kHz (8 rows × 125 Hz, no
  flicker), and brightness sets how long each row stays on in its slot. If no frame
  arrives for 3 s it shows a slow single-pixel "breathing" idle, so a dead host is
  obvious.
- **Host: `to_matrix.py`, a bus subscriber.** It reads v3 frames keyed by `node`/`dev`.
  Each mode is a small class with `tick(now, bus) -> 8 row bytes` and
  `button(name)`. It sends frames at 30–60 Hz; the serial link can carry about 1000/s.
- **Current: never light a whole row at once.**
  - **Hardware:** 83 Ω resistors on the columns and a transistor on each row's high
    side, so the rows can supply plenty of current. Each LED's current still flows back
    into an ATmega column pin.
  - **Estimate:** about 26 mA per LED on 5 V with red LEDs: (5 − 2.0 − 0.2) / (83 + ~25 Ω
    of pin resistance). That's under the pin's 40 mA absolute maximum, though above the
    recommended 20 mA. Blue or white LEDs (about 3 V) come to roughly 17 mA.
  - **The group limit:** pins 6–13 (PD6, PD7, PB0–PB5) share one 100 mA group, so a
    full row of 8 is about 210 mA. Three at once is about 78 mA.
  - **Plan:** scan 8 rows × 3 sub-slots of at most 3 LEDs (24 slots at 2–3 kHz). If the
    measured current is under 25 mA, 4 at once fits (2 sub-slots, brighter).
  - **Settle it with a measurement:** run the original sketch (one LED at a time) and
    measure across one 83 Ω resistor. The per-LED current is V / 83, and the LEDs lit at
    once can be at most 100 mA divided by that. Check VCC too.
  - **Polarity:** the original sketch turns a row on with HIGH. If one LED lights at a
    time, that's right. If everything but one lights, invert the row logic in firmware.
    "B5"/"250" don't identify the transistor confidently. With a PNP part, HIGH would
    mean off.
- **Grayscale (stretch goal):** bit-angle modulation across 4 sub-frames gives 4 levels
  per pixel. Several ideas below get better with it (fading, cell age, a dim ghost
  piece). Each frame grows to 16 bytes.

## 1. Audio meter

Source: `audio.py` on the bus (`peak`, `rms` in dBFS; `pitch`, `midi`, `cents`).

- **Level bars:** map −48..0 dBFS onto 8 rows, 6 dB per LED.
  - **RMS:** a solid bar, rising instantly and falling at about 20 dB/s, like a real
    meter. Without that slow fall it jitters too much to read.
  - **Peak:** a single dot above the bar that holds for 1 s, then drops one row every
    100 ms.
  - **Wide version:** 8 columns of the same bar, each slightly delayed, so the meter
    has some width rather than being a 1-pixel line.
- **Scrolling history:** one column per 250 ms, newest at the right, so the screen holds
  the last 2 s. Good for watching a take or a breathing pattern.
- **Clip flash:** when peak goes over −0.5 dBFS, invert the whole frame for 100 ms. You
  can see it across the room.
- **Tuner:** cents −50..+50 across the columns as a needle, with the middle two columns
  lit solid within ±5 cents. Rows show the octave (`midi // 12`). It needs a held note;
  below −50 dBFS it shows nothing rather than jumping around.
- **Spectrum (needs `audio.py` changes):** have `audio.py` also publish 8 octave bands
  (63 Hz … 8 kHz) as `b0`..`b7`. That's 13 channels in all, under the bus's limit of 16.
  Then 8 columns become a real spectrum analyser.
- **Silence:** below −60 dBFS for 10 s, hand over to Game of Life as a screensaver,
  and come back on the first sound.
- **Beat pulse:** a sudden jump in RMS (more than 6 dB above its 1 s average) flashes
  the border. Feeds idea 3's audio-reactive seeding.

## 2. IR remote feedback

Source: `ir.py` on the bus (`btn`, `count`, `held`), using the keymaps in
`nerve_nodes/remotes/`. Feedback is an **overlay**: it shows for 1.5 s after the last
press, then slides away back to the current mode.

- **Level bars (vol, brightness, speed):**
  - **Layout:** a 2-column icon on the left, then a 6-column bar that fills from the
    left, 3 rows tall in the middle. A blinking last pixel gives 12 steps from 6
    columns.
  - **Icons:** brightness = a sun (a dot with rays), volume = a speaker, speed = `>>`.
  - **Bump at the end:** at min or max, the whole bar flashes once, so you know you've
    hit the end and the press wasn't lost.
- **Holding a button:** Sony resends every 45 ms. Step once per 150 ms while `held`, so a
  long hold sweeps the bar smoothly instead of jumping to the end.
- **Sony RM-Y138 mapping:**

  | Button | Action |
  | --- | --- |
  | digits | pick a mode; the digit shows big (5×7 font) for 0.6 s first |
  | `ch_up` / `ch_down` | next / previous mode, with the old frame sliding out as the new one slides in |
  | `vol_up` / `vol_down` | whatever the mode uses as "amount": meter range, Life speed, falling-blocks gravity |
  | `play` / `pause` / `stop` | run / freeze / reset animations and games |
  | `ff` / `rew` | speed ×2 / ÷2 |
  | `mute` | blank the matrix, with an × icon for 0.5 s |
  | `power` | fade out or in through the brightness levels instead of cutting off |
  | `display` | show the current mode number and brightness |

- **LED light remote:** it controls the matrix too.
  - **brightness:** `brightnessup`/`brightnessdown` step brightness, and `10%`,
    `60%` and `100%` jump straight to a preset.
  - **Sleep timer:** `15min` … `120min` start one, shown as a bar along the bottom row
    that drains over the time; `timeroff` cancels it.
  - **Other buttons:** `auto1`/`auto2` pick the screensaver (Life / random sparkle),
    `on`/`off` turn the matrix on and off.
- **Unknown code:** blink the top-left pixel once, so you can tell the IR was received
  but isn't mapped. That's the cue to run `--learn`.

## 3. Game of Life

- **Board:** a torus (edges wrap), so a glider crosses the whole board and comes back
  in 32 generations instead of dying at the wall.
- **Seeds:** random at about 35% density. Named patterns on the digits: glider, blinker,
  toad, R-pentomino (the chaotic one), and a lightweight spaceship (it fits on 8 wide
  with the wrap).
- **Stopping it going stale:** an 8×8 board settles fast.
  - **Detect it:** keep hashes of the last 16 generations; a repeat means a still life
    or a short cycle.
  - **Revive it:** after 20 generations of that, drop in a glider, or wipe and reseed
    with a dissolve.
  - **Empty board:** reseed at once.
- **Speed:** 100–800 ms per generation, on vol±/ff/rew.
- **Cell age (with grayscale):** newborn cells bright, old survivors dim. This makes
  the motion readable on a board this small.
- **Audio-reactive:** each beat (idea 1's beat pulse) drops 3–5 random live cells, so
  music keeps it alive and silence lets it die back.
- **Draw mode:** a blinking cursor.
  - **Controls:** the rocker moves up/down, `slow_minus`/`slow_plus` move left/right,
    `enter` toggles a cell, and `play` runs it. The pad works too: d-pad and A.
- **Back onto the bus:** publish `gen`, `pop` and `births` as their own v3 device
  (`matrix/life`). The devices page then graphs the population over time.

## 4. Falling blocks

A falling-blocks puzzle on an 8 × 8 well, our own rules sized for the board.

- **The well is tiny:** 8 wide, 8 tall, against the usual 10 × 20. Keep it fun by:
  - **Pieces:** the 7 four-block pieces, plus an option for 3-block pieces (I3, L3) as
    an easy mode.
  - **Shuffled bag:** deal all 7 pieces in random order before repeating any, so the
    long piece never goes missing for long.
  - **Short games:** lines clear often and games last a couple of minutes.
- **Controls:**
  - **Xbox pad (best):** d-pad left/right, A rotate, B rotate the other way, down = soft
    drop, up = hard drop. Read from the bus; `drums.py` must not be running at the
    same time.
  - **Sony remote:** the keypad as a phone pad. `4`/`6` left/right, `5` rotate, `8` soft
    drop, `2` hard drop. IR adds about 50 ms, fine at this speed.
- **Rotation:** rotate about the piece centre. If that hits something, try shifting
  1 column left, then right, then 1 row up, before refusing the rotation.
- **Gravity:** 800 ms per row at first, 50 ms faster per line cleared, never below
  150 ms. A landed piece gets 400 ms to slide before it locks.
- **Feedback:**
  - **Line clear:** the row blinks 3 times (80 ms each) before the rows above drop. Four
    rows at once inverts the whole well.
  - **Ghost piece:** where the piece will land, blinking at 4 Hz, or dim once there's
    grayscale.
  - **Next piece:** no room for a preview, so flash the next piece in the top rows for
    150 ms as each piece spawns.
- **Game over:** the well fills from the bottom up row by row, then the score scrolls
  across in a 3×5 font. `play` starts a new game.
- **On the bus:** publish `score`, `lines` and `level` as `matrix/blocks`, so the devices
  page keeps a score tile. Line clears could also publish `keys` with
  `"kit":"gm"` so Monitor plays a hit on each clear.

## Build order

1. Framebuffer firmware and a `to_matrix.py` that sends a test pattern. This proves the
   serial frame and the scan rate.
2. The v3 bus reader, then the audio meter (bars only).
3. The IR overlay and mode switching. This is what makes everything after it usable.
4. Game of Life.
5. Falling blocks.
6. Grayscale, the spectrum bands in `audio.py`, and the publish-back tiles.
