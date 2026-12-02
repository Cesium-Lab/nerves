Connecting an Xbox controller over Bluetooth.

## Testing buttons

Pair the controller in System Settings → Bluetooth. The venv lives at the repo
root:

```sh
python3 -m venv .venv
.venv/bin/pip install pygame
```

Then from the repo root:

```sh
.venv/bin/python wireless/xbox-controller/test_buttons.py
```

Every press, release, D-pad and stick/trigger movement prints a line. Labels are
best effort; the raw SDL index is in brackets, so an input that comes up as `?`
or with the wrong name can still be identified.

Detected here: `Xbox One S Controller`, 15 buttons, 6 axes, 0 hats — the D-pad
arrives as buttons 11–14 rather than a hat.

## Ideas

- Decode the raw HID report with `hidapi` — stick axes, trigger values, D-pad nibble, button bitfield — and check it against `test_buttons.py`
- Capture the HCI stream with PacketLogger while re-pairing: connection request, SSP pairing, link key, and the two L2CAP channels HID runs on
- Redo the capture on Linux with `btmon`/BlueZ, where the host side is actually drivable
- Make a Linux box advertise *as* a HID peripheral — the device-side trick OpenHaystack pulls, with a HID profile instead of a Find My beacon
- Drive a CesiumJS camera with it: sticks for translate/look, triggers for altitude
