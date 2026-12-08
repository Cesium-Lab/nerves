#!/usr/bin/env bash
# One-shot setup for env:esp32-test_cloud, run on mr-ray from nodes/firmware:
#   ./scripts/cloud-setup.sh   (add --flash to also upload)
#
#  1. gives this board a device token in include/secrets.h (keeps an existing one)
#  2. puts its hash in /etc/cesium/nerves.env as NERVES_DEVICE_TOKENS=esp32:<hash>   (sudo)
#  3. restarts nerves so it loads the hash and the token-aware publish.py              (sudo)
#  4. checks cesiumlab.net accepts the token: 101 = good, 401 = rejected
#  5. with --flash: builds, uploads and opens the serial monitor
#
# Safe to rerun: the token is reused and the esp32 entry is replaced, not duplicated.
set -euo pipefail
cd "$(dirname "$0")/.."  # nodes/firmware

SECRETS=include/secrets.h
ENVFILE=/etc/cesium/nerves.env
NAME=esp32

[ -f "$SECRETS" ] || { echo "no $SECRETS: cp include/secrets.example.h $SECRETS and fill in Wi-Fi first"; exit 1; }

# 1. token
tok=$(sed -n 's/^#define BUS_TOKEN "\(.*\)"/\1/p' "$SECRETS")
if [ -z "$tok" ]; then
  tok=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  printf '#define BUS_TOKEN "%s"\n' "$tok" >> "$SECRETS"
  echo "1. new token written to $SECRETS"
else
  echo "1. reusing the token already in $SECRETS"
fi
hash=$(printf '%s' "$tok" | sha256sum | cut -d' ' -f1)

# 2. hash on the server; other boards' entries are kept, a placeholder or old esp32 entry dropped
sudo install -d -m 0755 /etc/cesium
sudo touch "$ENVFILE"
sudo chown root:"$(id -gn)" "$ENVFILE"
sudo chmod 0640 "$ENVFILE"
old=$(sudo sed -n 's/^NERVES_DEVICE_TOKENS=//p' "$ENVFILE" | tail -1)
entries=$(printf '%s' "$old" | tr ',' '\n' | sed 's/^ *//' | grep -v "^$NAME:" | grep -E '^[a-z0-9_.-]+:[0-9a-f]{64}$' || true)
line="NERVES_DEVICE_TOKENS=$(printf '%s\n%s' "$entries" "$NAME:$hash" | sed '/^$/d' | paste -sd,)"
sudo sed -i '/^NERVES_DEVICE_TOKENS=/d' "$ENVFILE"
echo "$line" | sudo tee -a "$ENVFILE" >/dev/null
echo "2. $ENVFILE has $NAME's hash"

# 3. restart
sudo systemctl restart nerves
sleep 2
systemctl is-active --quiet nerves && echo "3. nerves restarted" || { echo "3. nerves failed to start:"; sudo journalctl -u nerves -n 20 --no-pager; exit 1; }

# 4. end to end through Cloudflare and Apache, the way the board will connect
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --http1.1 \
  -H "Authorization: Bearer $tok" -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: $(head -c16 /dev/urandom | base64)" \
  https://cesiumlab.net/api/nerves/publish || true)
case "$code" in
  101) echo "4. cesiumlab.net accepted the token (101)" ;;
  401) echo "4. REJECTED (401): the token didn't reach the gate, or the hash doesn't match"; exit 1 ;;
  *)   echo "4. unexpected HTTP $code from cesiumlab.net"; exit 1 ;;
esac

# 5. flash
if [ "${1:-}" = "--flash" ]; then
  sg dialout -c "pio run -e esp32-test_cloud -t upload && pio device monitor -e esp32-test_cloud"
else
  echo
  echo "Ready. To flash:  ./scripts/cloud-setup.sh --flash"
fi
