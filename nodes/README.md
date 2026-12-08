# nodes

Edge nodes that read local hardware and publish it onto a UDP bus for the home
server (`heart` on `mr-ray`) to consume.

It is a package, `nerve_nodes`, so anything else in this repo can import the
bus (`from nerve_nodes.bus import Publisher`). Install it editable into the venv once;
the hardware libraries are extras, so a subscriber or relay installs nothing else:

```sh
.venv/bin/pip install -e nodes            # bus.py and node.py only, stdlib
.venv/bin/pip install -e 'nodes[all]'     # plus every adapter's hardware library
.venv/bin/pip install -e 'nodes[midi]'    # or one of: audio, midi, keys, xbox
```

Run an adapter as a module, with the venv active: `python -m nerve_nodes.demo`.

- `bus.py` — wire format and UDP transport. No hardware dependencies, so a
  headless subscriber can import it.
- `xbox.py` — Bluetooth Xbox controller → bus at 60 Hz.
- `to_midi.py` — bus → a virtual MIDI port, for Logic and anything else
  listening to CoreMIDI. Subscribes like any other consumer; no hardware
  dependency, no pygame.
- `kit.py` — the drum kit the pad plays, shared by `to_midi.py` and `drums.py`
  so Logic and heart agree on which button is the snare.
- `relay.py` — forwards bus datagrams from a phone hotspot to mr-ray, unchanged, for an
  ESP32 on the hotspot (`python -m nerve_nodes.relay`; `firmware/README.md`, "Wi-Fi").

```sh
python -m nerve_nodes.xbox
python -m nerve_nodes.xbox --to 127.0.0.1:42810
```

## Targets

Frames are unicast to the first address that accepts a send, tried in order:

| # | Target | Path |
| ---: | --- | --- |
| 1 | `192.168.0.13` | direct on the home LAN |
| 2 | `mr-ray` | Tailscale MagicDNS → `100.115.33.104` |
| 3 | `100.115.33.104` | Tailscale address, if MagicDNS is down |

Note that 1 and 3 are the same path by different names, so as listed the LAN
route is only reached if MagicDNS fails. Put `192.168.0.13` first in `TARGETS`
to prefer the LAN and avoid the WireGuard hop.

UDP has no handshake, so there is nothing to probe: the first frame *is* the
reachability test. A dead route raises `EHOSTUNREACH`, that target is dropped,
and the next is tried — one lost frame, corrected 16 ms later. Falling back is
one-way; restart the node to return to a better route. `--to` replaces the list
entirely.

## Wire format

Port `42810`, allocated in `heart/docs/homenet/network.md`. That file is the source of
truth for the port; this one is the source of truth for the frame.
One JSON object per datagram, newline terminated, ~96 bytes:

```json
{"v":1,"node":"mac","seq":7,"t":1764547200.5,"axes":[-0.5,0.25,0,-1,1,0.125],"buttons":5}
```

| Field | Meaning |
| --- | --- |
| `v` | schema version; bump it when this table changes |
| `node` | which node sent it |
| `seq` | increments per frame — gaps are dropped datagrams |
| `t` | unix time at capture |
| `axes` | LX, LY, RX, RY, LT, RT. Sticks −1..1, triggers 0..1 |
| `buttons` | bitfield, bit *i* = button *i* |

Buttons: 0 A, 1 B, 2 X, 3 Y, 4 View, 5 Xbox, 6 Menu, 7 LS, 8 RS, 9 LB, 10 RB,
11–14 D-pad up/down/left/right.

Every frame is a complete state snapshot, so a dropped datagram is corrected
16 ms later. Buttons are levels, not edges: derive presses by comparing
consecutive frames, and watch `seq` for gaps. Read the stream raw with
`nc -ul 42810`.

JSON over a binary layout costs ~5 KB/s at 60 Hz and buys a packet that
explains itself on the wire. If a battery-powered node ever makes that trade
wrong, a compact encoding can come back as a second schema version.

## Any device: the v3 frame

v1 above means "an Xbox pad" — `axes` is LX, LY, RX, RY, LT, RT by position — and
v2 (in heart, for the phone) means "an iPhone". Both are closed, so each new
device used to cost three edits: a schema version here, a branch in heart's
`validate()`, and a hand-written page. v3 closes none of them. **The node names
its own channels and the page draws whatever arrives**, so adding a device is
writing one adapter in this folder and touching nothing else.

Two shapes share the version, told apart by which key is present:

```json
{"v":3,"node":"psyche","dev":"scarlett","seq":7,"t":1764547200.5,
 "ch":{"peak":-6.2,"rms":-14.1},"bits":1}
{"v":3,"node":"psyche","dev":"scarlett","seq":8,"t":1764547200.5,
 "desc":{"ch":{"peak":{"unit":"dBFS","lo":-60,"hi":0}},"bits":["signal","clip"]}}
```

| Field | Meaning |
| --- | --- |
| `node` | which box it is plugged into |
| `dev` | which device on that box — `node`+`dev` identifies a publisher |
| `ch` | channel name → value. At most 16, names ≤ 12 ascii characters |
| `bits` | a 16-bit field of on/off states, low bit first |
| `keys` | active discrete items, ≤ 16 (MIDI note numbers). **`[]` when none are held; absent only if the device has no notes at all** — so one frame tells a consumer whether this is a keyboard, with no descriptor needed |
| `desc` | the channels' units and ranges, and names for the bits. `"kit":"gm"` in it says `keys` are GM drums, struck rather than held. `"btns":["on","off",…]` names the values of a `btn` channel: `btn` = i is `btns[i-1]`, 0 is none (≤ 64 names, ≤ 16 characters each) |

The descriptor **repeats every two seconds** instead of being sent once at
startup, so a page opened at any moment catches up rather than waiting for a
restart. That is how this bus already thinks: every frame is a full snapshot, so
what is lost is corrected by the next one and never retransmitted. A node that
never declares a channel still works — the page auto-scales from the range it
has seen; declaring ranges just stops the axes moving.

`node.py` is the helper. A node reads as its own description:

```python
n = Node("scarlett")
n.channel("peak", -60, 0, "dBFS").channel("pitch", 0, 1200, "Hz").bits("signal", "clip")
n.send({"peak": -6.2, "pitch": 440.0}, bits=1)
```

It targets **loopback when it is running on mr-ray and the network otherwise**,
so the same command works whichever box the device is plugged into — without it,
a node on mr-ray would resolve `mr-ray` through Tailscale and take a WireGuard
round trip to reach a socket on its own loopback. `--to` still overrides.

Numbers only. A datagram is capped at 4 KB and heart's receive buffer is 2048
bytes, so audio and pixels are categorically out; what crosses is the
measurement, computed on the box the device is plugged into.

### The adapters

| Node | Device | Needs | Publishes |
| --- | --- | --- | --- |
| `demo.py` | nothing | stdlib | fake audio + keyboard, to test the path |
| `audio.py` | any audio input (Scarlett Solo) | `sounddevice numpy` | `peak` `rms` `pitch` `midi` `cents` |
| `midi.py` | any MIDI controller (Alesis V49) | `python-rtmidi` | `vel` `mod` `bend` `held` + `keys` |
| `keys.py` | the computer keyboard, as a piano | `pynput` | `vel` `held` `octave` + `keys` |
| `drums.py` | the Xbox pad, as a drum kit | `pygame` | `vel` `pedal` + `keys`, with `"kit":"gm"` |
| `brains.py` | a brains board on USB serial (`brains/flight` playground) | `pyserial` | `icm_*` accel/gyro/temp, `adxl_*`, `mag_*`, parsed from its UART text |
| `ir.py` | a TSOP38238 IR receiver on an ESP32 (`firmware`, env `esp32-ir`), any TV remote | `pyserial` | `addr` `cmd` `btn` `count` + bits `held` `repeat` |
| `matrix.py` | the 8×8 LED matrix on the ATmega328P (`firmware`, env `uno-matrix`) | `pyserial` | nothing: it **writes** frames to the board (`--fill`, `--rows …`). The web page is heart's `/nerves/matrix/` |

```sh
python -m nerve_nodes.demo                  # no hardware, proves the path
python -m nerve_nodes.audio --list          # which inputs exist
python -m nerve_nodes.audio --device scarlett
python -m nerve_nodes.midi --port v49       # it enumerates as "V49 Out"
python -m nerve_nodes.keys                  # ` arms and disarms it
python -m nerve_nodes.drums                 # the pad's kit, for Monitor
python -m nerve_nodes.brains --echo         # a brains board on USB serial
python -m nerve_nodes.ir --no-send          # an IR receiver board; prints presses, sends nothing
```

They show up at **cesiumlab.net/nerves/devices/**, one tile each, built from the
descriptor.

`audio.py` measures rather than records: peak and RMS in dBFS, and pitch by
autocorrelation over an 85 ms window, which is what a meter and a tuner need. Two
things about the pitch that are worth not rediscovering. It steps past the
autocorrelation's **main lobe** before searching — a pure 82 Hz sine still
correlates 0.91 with itself at the shortest lag in range, so searching from the
bottom reports a low E as a high D (this was a real bug, caught on a synthetic
low E). And it prefers the **earliest** strong lag over the strongest one,
because a signal correlates nearly as well at twice its period, which otherwise
reports the note an octave down about half the time. Accurate to about 2 cents
across 82–880 Hz on synthetic tones; reports 0 for silence, DC and noise rather
than guessing.

### `ir.py`: a TV remote through a TSOP38238

`ir.py` reads a TSOP38238 (a 38 kHz IR receiver) through an ESP32 running
`firmware/src/targets/ir`, which decodes each code with IRremote and prints
`IR Sony 0x0001 0x15 0` (protocol, address, command, repeat) over USB serial. Like
`brains.py`, the box it is plugged into publishes. Flashed as `esp32-ir_lan` instead, the
board also publishes the same frame itself over the home Wi-Fi, as `esp32/ir`, so it only
needs power. See `firmware/README.md`, "Wi-Fi".

**Pinout.** Hold the TSOP38238 with the dome facing you and the legs down:

| Pin | Name | Goes to |
| ---: | --- | --- |
| 1 (left) | OUT | ESP32 GPIO15, and 1 kΩ to 3.3V |
| 2 (middle) | GND | ESP32 GND |
| 3 (right) | VS | ESP32 3.3V |

```
            TSOP38238 (dome toward you)
              ___
             /   \
            |  O  |
            |_____|
             | | |
           OUT GND VS
             |  |   |
   GPIO15 ---+  |   +------- 3.3V
             |  |            |
             +--[ 1 kΩ ]-----+
                |
   GND ---------+
```

- **3.3V, not 5V.** OUT idles at whatever it is pulled up to, and the ESP32's pins
  aren't 5V tolerant.
- **The 1 kΩ pull-up** is stronger than it needs to be (the part has its own ~33 kΩ pull-up
  inside, and 10 kΩ is the usual external value), but it's within spec: when OUT pulls low
  it sinks 3.3 mA, under the part's 5 mA limit. It just makes edges sharper.
- **No capacitor.** Vishay's datasheet suggests 100 Ω in series with VS and 4.7 µF from
  VS to GND to filter supply noise. It works without them off a dev board's 3.3V. Add them
  if you see codes from nowhere or misreads while the Wi-Fi radio is busy.
- OUT is **active low**: high at idle, pulsing low during a burst.
- `-D IR_PIN=` in `firmware/platformio.ini` (env `esp32-ir`) moves the data pin.

**Run it.**

```sh
cd nodes/firmware && pio run -e esp32-ir -t upload   # flash the board once
# or: pio run -e esp32-ir_lan -t upload   # also publishes over Wi-Fi, no computer needed
python -m nerve_nodes.ir --no-send             # print presses in the terminal, nothing on the bus
python -m nerve_nodes.ir                       # publish to the bus
```

A press is an event and the bus carries levels, so `held` stays on until 200 ms after the
last code. NEC repeats every ~110 ms while a button is down; Sony resends the whole code
every 45 ms. `count` goes up once per new press. Watch `count`, not `held`, to catch presses.

**Button names.** `remotes/rm-y138.json` is the keymap for the Sony RM-Y138 (TV/VCR):
its 46 buttons in layout order, top left to bottom right, and the code each one sends. Fill
it in by pressing buttons when asked:

```sh
python -m nerve_nodes.ir --learn               # every unmapped button, in order
python -m nerve_nodes.ir --learn play rew      # redo just these
```

Enter skips a button, and `q` then Enter stops. It saves after every button, so the next
`--learn` picks up where you left off. Names don't go on the bus (it carries numbers), so
`btn` is the button's position in the list, counting from 1, and 0 means an unknown code.
For another remote, copy the file with its own `buttons` and pass `--remote <name>`.

REC is a record interlock: press the two buttons on either side of the ●REC label **together**.
Either one alone sends nothing, so a stray tap can't record over a tape. In the keymap they
are one button, `rec`.

`remotes/led.json` is the LED light's remote (on, off, normal, auto1, auto2, brightness
up/down, 10/60/100%, and the timers). Name it with `--remote led`:

```sh
python -m nerve_nodes.ir --remote led --learn
python -m nerve_nodes.ir --remote led --no-send
```

`midi.py` sends **on change** rather than on a clock, capped at 120 Hz
with a 5 Hz keepalive underneath: notes are short and a 30 Hz snapshot would miss
a quick tap. Its `keys` is the keyboard's *state*, not a performance — a note
played and released between two frames never happened as far as the bus is
concerned. Recording what was played is a different job (heart's MIDI logger).
## Playing the V49 on cesiumlab.net

The piano page (`/music/piano`, in heart) reads a MIDI keyboard itself through the
browser's Web MIDI API, so this doesn't involve the bus or any node. Plug the keyboard
into the laptop, open the page there, and the sound comes out of the laptop's speakers.
mr-ray only serves the page.

The change lives in `~/cesium/heart/frontend/src/pages/music/piano.astro`, edited on the
laptop. Nothing reaches the site until mr-ray has it and rebuilds:

```sh
# laptop
cd ~/cesium/heart
git add frontend/src/pages/music/piano.astro
git commit -m "Piano: play from a MIDI keyboard"
git push                                  # the branch you are on (games, at the time of writing)

# mr-ray
cd ~/cesium/heart
git pull                                  # merge it into the branch mr-ray serves first
./scripts/publish.sh                      # rebuild and swap in, ~10 s, no sudo
```

To try it before publishing, preview on the laptop (needs Node >= 22.19, `brew install node`):

```sh
cd ~/cesium/heart/frontend && npm ci && npm run dev    # then open localhost:4321/music/piano
```

Then:

1. Open the page in **Chrome or Edge**. Safari has no Web MIDI, and the page says so.
2. Allow MIDI when Chrome asks. The line under the Sustain button should say `MIDI: V49 Out, ...`.
3. **Click the page once.** Browsers keep a page silent until it's clicked, and MIDI notes
   don't count.
4. Play. Velocity and the sustain pedal work, the sidebar picks the instrument, and the
   on-screen keys light up for C4–A5. The page's Z/X octave shift doesn't apply; use the
   V49's octave buttons.

If nothing shows up, run `python -m nerve_nodes.midi --list`. If `V49 Out` isn't
listed, the laptop can't see the keyboard, and no browser will either.

### Hearing it on another machine

The piano page above makes its sound in the same browser the keyboard is plugged into. To
hear it *somewhere else*, publish the keyboard onto the bus instead and press **Monitor** on
its tile at [cesiumlab.net/nerves/devices/](https://cesiumlab.net/nerves/devices/):

```sh
python -m nerve_nodes.midi --port v49 --dev v49
```

No V49 to hand? `keys.py` publishes the same frame from the computer keyboard, laid out as
on the piano page (A S D F… white keys from middle C, W E T… black, Z/X octave, Space
sustain), so Monitor plays it the same way.

No audio crosses the network — it cannot, a datagram is 4 KB. What crosses is which notes are
down, the last velocity and the pedal, and the page resynthesises from that. Any number of
browsers can monitor the same keyboard at once, each making its own sound. Budget tens of
milliseconds of delay (publisher → UDP → SSE → browser → audio): this is for hearing what
someone is playing, not for playing along with them. A chord shares one velocity, since `vel`
is the last note-on rather than one value per note.

## Drums on heart

The kit below (in `kit.py`) plays in two places on cesiumlab.net, as well as in Logic.

**Played here: `/music/drums`.** The page reads the pad through the browser's Gamepad
API, the way the piano page reads the V49 through Web MIDI. No node and no bus are
involved, and the sound comes out of the machine the pad is paired to. This is the
low-latency path, so use it to play. Open it in Chrome or Edge, click once (a controller
press doesn't unlock audio), and press a button so the browser exposes the pad. Its
map is a copy of `kit.py`, so change both together.

**Heard somewhere else: `drums.py` → Monitor.** `drums.py` publishes the kit as v3,
and **Monitor drums** on its tile at cesiumlab.net/nerves/devices/ plays it in that
browser:

```sh
python -m nerve_nodes.drums
```

Its `keys` are the GM notes being held, and the descriptor's `"kit":"gm"` tells the page
to play each newly appearing note as a one-shot drum instead of a piano key. `keys` is
state but a hit is an event, and the two disagree on a roll: with A holding the kick,
striking it again on d-pad down leaves `keys` at `[36]` throughout. So a re-strike sends
one extra frame without the note first. That frame is the bus's equivalent of
`to_midi.py`'s note-off before a note-on. If that datagram is dropped, that hit is lost.
Frames go out on change, with a 30 Hz keepalive so a dropped frame arrives late rather
than not at all. Budget the same tens of milliseconds as the keyboard Monitor: this path
is for listening, not for playing along.

## MIDI

`to_midi.py` turns frames into MIDI on a virtual CoreMIDI source. Logic sees it
as an ordinary input — no driver, no config file — and Controller Assignments in
Learn mode does the rest: wiggle a stick, click the parameter.

Needs `python-rtmidi`:

```sh
.venv/bin/pip install -e 'nodes[midi]'
```

Watch the name. The unrelated `rtmidi` package on PyPI installs into the same
`rtmidi/` directory and exposes an `RtMidiOut` instead of a `MidiOut`, so with
both installed whichever landed last wins and uninstalling either takes the
other's files with it. If the import looks wrong, uninstall both and reinstall
only `python-rtmidi`.

Keep it local. Nothing musical should cross the network, so point the publisher
at loopback and run both on this machine:

```sh
python -m nerve_nodes.xbox --to 127.0.0.1:42810 --rate 250
python -m nerve_nodes.to_midi
```

Note that `--to` *replaces* the target list rather than adding to it, and
`Publisher.send` stops at the first target that accepts — so while the publisher
is pointed at loopback, `mr-ray` gets nothing. Feeding both at once would need
fanout in `bus.py`.

`--rate` is here because latency is the whole game: at the default 60 Hz a press
waits up to 16 ms for the next poll, on top of the 10–25 ms Bluetooth costs on
its own. Polling is cheap, so 250 Hz costs little and cuts the first term to
4 ms. USB removes most of the rest. Even then this is a controller for shaping
sound rather than playing it — the triggers and sticks are the real win, not the
buttons as drum pads.

A kit, laid out on the GM drum map so Drum Kit Designer and most samplers agree
with it without being told:

| Control | Plays | Velocity |
| --- | --- | ---: |
| A | kick 36 | 110 |
| X | snare 38 | 105 |
| B | floor tom 43 | 100 |
| Y | ride 51 | 85 |
| D-pad down / left | kick / snare again, under the other thumb, so a roll can alternate | 110 / 105 |
| D-pad up | high tom 50 | 100 |
| D-pad right | side stick 37 | 70 |
| LB and RB | hi-hat: open 46, or closed 42 while the pedal is down | 80 |
| LT | the hi-hat pedal — chicks (44) when stomped, shuts both bumpers' hats | 70 |
| RT | crash 49 | 120 |

A button has no pressure to report, so each one carries its own velocity in the
map rather than a single number for the whole kit. That is what keeps the hats
behind the kick instead of every drum landing at the same weight.

The sticks stay continuous, and rest at a centre:

| Control | Sends |
| --- | --- |
| Left stick X / Y | CC 10 pan / CC 74 cutoff |
| Right stick X / Y | pitch bend, 14-bit and smoother than a CC / CC 71 resonance |

The triggers strike rather than sweep, so they need a notion of struck: past 0.5
counts as down, and it has to come back under 0.35 before it can strike again.
One threshold would let a trigger resting on the line strike and release on
alternate frames, which at 250 Hz is a machine gun rather than a crash.

Two buttons may name the same note — kick and snare do — and they stay
independent. What the node tracks is which *control* is holding which note, not
which notes are sounding, so either button can strike the drum while the other
is still down, each at its own velocity. That is what makes an alternating roll
possible: a note-keyed model would see the drum as already sounding and skip the
second hit. Releasing one of them sends nothing while the other still holds the
note, so letting go never cuts the other's hit short.

Striking a drum that is already ringing sends a note-off immediately before the
new note-on. A second note-on for a sounding pitch is ambiguous in MIDI and many
instruments gate it — one voice per pitch, the new hit dropped until an off
arrives — which silently swallows every second hit of a roll. The off costs
nothing on a one-shot drum sample. Point this at a sustaining patch instead and
it is audible, so that is the thing to change first if these notes ever drive
something other than a kit.

Sticks are centred at 64 (8192 for bend) and the publisher's deadzone makes rest
land exactly there. Y axes are flipped on the way out, so pushing a stick away
from you raises the value.

What a control reads *at rest* decides what it can drive. A stick rests at
centre, so it suits anything with a meaningful middle. A trigger rests at 0,
which is why neither drives volume (CC 7) or expression (CC 11) here: those are
silence at 0, so the track would stay mute until you held a trigger down. Map a
trigger to CC 11 if you want swells, and expect exactly that.

### In Logic

Start the node before Logic. The virtual port exists only while the process
runs, so a node started afterwards may not appear until Logic rescans.

Playing needs no setup at all: Logic routes every enabled input to the
record-enabled track. Load Drum Kit Designer on a Software Instrument track, arm
it, and the pad plays it — the notes above are where that kit already keeps its
drums.

Pointing a stick at a specific plug-in parameter takes Learn mode:

1. Select the track and open the plug-in window.
2. `⌘K` — Controller Assignments opens with Learn on. (Logic Pro → Control
   Surfaces → Controller Assignments, if that shortcut is bound elsewhere.)
3. Click the parameter in the plug-in.
4. Move the stick or trigger. Whatever moves gets the assignment.
5. `⌘K` to close. Leave Learn on and the next thing you touch is reassigned.

Smart Controls (`B`) are quicker for a handful of knobs: select one, open the
inspector, hit Learn under External Assignment.

Transport would need the Expert view of the same window: switch to it, set Class
to Key Command, choose Play or Stop or Record, then Learn and press a control.
Nothing is assigned that way here — the d-pad plays drums instead — but D-pad
right is free if you want one.

Two things that look like bugs and are not:

- A silent track usually means a controller resting at 0 on something that
  treats 0 as off — volume, expression, a closed filter. Check what the map
  sends at rest before suspecting the port.
- Learn binds whatever moves, and a released stick springs back through dozens
  of values on its way to centre. Let go before clicking the next parameter.

If Logic sees nothing, check Settings → MIDI → Inputs, where a port can be
switched off. `--list` will not reveal that: it lists what this machine can send
*to*, not who is listening.

Where the bus repeats itself, this node does the opposite: it holds the last
value sent for every control and emits only changes, because MIDI is events over
a reliable local connection and an unchanged CC re-sent 250 times a second is
just flooding. Two consequences fall out of that. A `seq` that goes backwards
means the publisher restarted, so the cache is dropped and every control re-sent.
Half a second of silence releases every held note, so a publisher that dies
mid-press doesn't leave one ringing.

```sh
python -m nerve_nodes.to_midi --list      # what CoreMIDI can see
python -m nerve_nodes.to_midi --open IAC  # use the IAC Driver instead
python -m nerve_nodes.to_midi --channel 2
```


# TODO
- Read through `xbox_publisher.py` properly and break it apart. Reading the pad and
  publishing frames are two jobs in one `main()`, and the loop body knows about trigger
  scaling, deadzones and the wire layout all at once
- Confirm the triggers really rest at 0 on the wire rather than -1 — the warm-up race in
  `trigger_rest()` is a guess until something watches it. Matters more now that LT and RT
  are drums and need to cross 0.5
- Buttons are levels in a snapshot, so a press shorter than a frame is invisible. Either
  put edges on the wire or keep polling fast and accept it
- One process should own the pad; two publishers were running at once at one point
- `Publisher.send` stops at the first target that accepts, so pointing at loopback for
  MIDI means mr-ray gets nothing. Fanout in `bus.py` would feed the site and Logic together
- Velocity is a fixed number per button. RT's travel could set the crash velocity instead

# Ideas

## LED matrix

An audio meter, IR remote feedback, Game of Life and a falling-blocks game on the
8×8 matrix from the ATmega328P board: `firmware/resources/matrix-ideas.md`.

## Phone drums → Logic

Tap the kit at cesiumlab.net/music/drums on the phone and have it play Drum Kit Designer in
Logic on the Mac. Nothing does this yet. `/music/drums` plays only in its own browser,
`/nerves/transmit/` sends the phone's tilt/stick/pads rather than drum hits, and `to_midi.py`
reads only v1 Xbox frames on local UDP. Two pieces are missing:

1. **`/music/drums` publishes its hits** (heart) with `BusPublisher`, the way `/music/piano`
   does: v3 with `"kit":"gm"`, `keys` = the GM notes struck, plus a re-strike frame as in
   `drums.py`.
2. **A Mac node from the site's stream to MIDI** (here): subscribe to cesiumlab.net's
   `/api/nerves/stream`, pick one `node`+`dev`, and turn newly appearing `keys` into
   note-on/off on a virtual CoreMIDI port. It's like `to_midi.py` but reads v3, and should
   reuse `kit.py`'s note map so Logic and the site agree on the kit.

Latency is the catch: phone → Cloudflare → mr-ray → Cloudflare → Mac is roughly 50–150 ms,
fine for sketching, late for tight playing. If the phone and Mac share Wi-Fi, a direct path
(the page sending to a small WebSocket server on the Mac that writes MIDI) cuts out both
internet hops.

# Video
- Showing both windows at the bottom 
- Diagram with what's happening with my server too
- How to get it working in general
- panning
- 