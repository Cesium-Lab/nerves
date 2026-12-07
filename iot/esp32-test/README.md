# esp32-test

The smallest ESP32 node: it joins the `giraffe` hotspot and publishes a v3 frame
(see `nodes/README.md`) ten times a second, as `esp32` / `<route>`. The frame carries
Wi-Fi RSSI, chip temperature, free heap, uptime, and the BOOT button as bit 0.

```
ESP32 --UDP--> laptop on hotspot (relay.py) --Tailscale--> mr-ray:42810
```

The relay exists because the bus port accepts only LAN and Tailscale traffic, and a
phone hotspot is neither. The laptop has to be on the hotspot and on Tailscale at once.

```sh
cp src/secrets.example.h src/secrets.h      # already done locally; gitignored
pio run -t upload && pio device monitor     # brew install platformio
python3 iot/esp32-test/relay.py             # on the laptop, from the repo root
```

The board looks the laptop up as `psyche.local` over mDNS. If the hotspot doesn't
carry mDNS between clients, put the laptop's hotspot IP in `RELAY_HOST` instead
(iPhone hotspots hand out `172.20.10.x`).

To check the board without the server, run `nc -ul 42810` on the laptop instead of
the relay. Once the relay is running, the board shows up as a tile at
cesiumlab.net/nerves/devices/.

## Which route a frame took

`dev` names the route, so each build is its own tile at /nerves/devices/ and the serial log's
first line says which one was flashed:

| env | tile | route |
|---|---|---|
| `esp32` | `esp32/relay` | hotspot → `relay.py` on the laptop → Tailscale → mr-ray |
| `mr-ray` | `esp32/lan` | LAN UDP straight to mr-ray (`192.168.0.13`) |
| `cloud` | `esp32/cloud` | TLS WebSocket to cesiumlab.net with a device token (`./cloud-setup.sh`) |
