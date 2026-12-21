#!/bin/sh
# Simulates the droplet: a kernel wg0 on the "host", then the API as the
# unprivileged `app` user (exercises the setcap path, like production).
set -e
command -v ip >/dev/null || (apt-get update -qq && apt-get install -y -qq iproute2 >/dev/null)
# The key survives `docker restart` (container fs persists) => reboot simulation.
[ -f /var/lib/server.key ] || wg genkey > /var/lib/server.key
ip link del wg0 2>/dev/null || true
ip link add wg0 type wireguard
wg set wg0 private-key /var/lib/server.key listen-port 51820
ip addr add 10.10.0.1/24 dev wg0
ip link set wg0 up
echo "wg0 up, peers: $(wg show wg0 peers | wc -l)"
exec su -m -s /bin/sh app -c "alembic upgrade head && uvicorn app.main:app --host 127.0.0.1 --port 8001"
