#!/usr/bin/env bash
# tests/e2e/run.sh — end-to-end test of the whole stack on real PostgreSQL,
# a real WireGuard handshake, Caddy and the built React dashboard.
#
#   bash tests/e2e/run.sh          # build, run every check, tear down
#   KEEP=1 bash tests/e2e/run.sh   # leave the stack up (dashboard on http://127.0.0.1:18080)
#
# Needs Docker with a kernel that has WireGuard (Linux, Docker Desktop/WSL2).
set -u
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: do not rewrite /paths
HERE="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"   # pwd -W: Windows form under Git Bash
REPO="$(cd "$HERE/../.." && (pwd -W 2>/dev/null || pwd))"
cd "$HERE"

B=http://127.0.0.1:18080
A="X-Admin-Key: e2e-admin-key-0123456789abcdef0123456789abcdef"
P="X-Provisioning-Key: e2e-provisioning-key-0123456789abcdef012345"
J="Content-Type: application/json"
DC="docker compose -p vpn-e2e -f $HERE/compose.yml"
PASS=0; FAIL=0
check() { if eval "$2"; then echo "  PASS  $1"; PASS=$((PASS+1)); else echo "  FAIL  $1"; FAIL=$((FAIL+1)); fi; }
py() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)" 2>/dev/null || python -c "import sys,json; d=json.load(sys.stdin); print($1)"; }
wait_for() { local t=$1; shift; local s=$(date +%s); until eval "$*" >/dev/null 2>&1; do [ $(( $(date +%s) - s )) -ge "$t" ] && return 1; sleep 1; done; }

echo "== build images from the working tree"
docker build -q -t vpn-e2e-api "$REPO" >/dev/null || exit 1
docker build -q -t vpn-e2e-web -f "$REPO/frontend/Dockerfile" "$REPO" >/dev/null || exit 1
$DC down -v >/dev/null 2>&1
$DC up -d >/dev/null 2>&1 || { echo "compose up failed"; exit 1; }
wait_for 180 'curl -s $B/api/health | grep -q "\"database\":\"ok\""' || { echo "API never came up"; $DC logs api | tail -30; exit 1; }
wait_for 180 'docker logs vpn-e2e-client-1 2>&1 | grep -q client-ready' || { echo "client never ready"; exit 1; }

echo "== UI + health through Caddy"
check "dashboard index.html served" 'curl -s $B/ | grep -q "<div id=\"root\">"'
check "SPA fallback for deep links" '[ "$(curl -s -o /dev/null -w %{http_code} $B/users)" = 200 ]'
check "security headers (CSP)" 'curl -sI $B/ | grep -qi "content-security-policy"'
H=$(curl -s $B/api/health); echo "     $H"
check "health: database ok + wireguard ok" 'echo "$H" | grep -q "\"database\":\"ok\"" && echo "$H" | grep -q "\"wireguard\":\"ok\""'
check "admin route without key -> 401" '[ "$(curl -s -o /dev/null -w %{http_code} $B/api/admin/overview)" = 401 ]'
check "admin route with provisioning key -> 401" '[ "$(curl -s -o /dev/null -w %{http_code} $B/api/admin/overview -H "X-Admin-Key: ${P#*: }")" = 401 ]'

echo "== register server + provision client"
SPUB=$($DC exec -T api wg show wg0 public-key | tr -d '\r')
SID=$(curl -s -X POST $B/api/servers/ -H "$A" -H "$J" -d "{\"name\":\"e2e-node\",\"country\":\"DE\",\"city\":\"Frankfurt\",\"endpoint\":\"api\",\"port\":51820,\"public_key\":\"$SPUB\",\"dns\":\"1.1.1.1\",\"max_users\":10}" | py 'd["id"]')
check "server created" '[ -n "$SID" ]'
CONF=$(curl -s -X POST $B/api/users/gitconfig -H "$P" -H "$J" -d "{\"serverid\":$SID,\"username\":\"phone1\",\"password\":\"e2e-strong-password\"}" | py 'd["data"]["config"]')
check "config carries server key + endpoint" 'echo "$CONF" | grep -q "PublicKey = $SPUB" && echo "$CONF" | grep -q "Endpoint = api:51820"'
U=$(curl -s $B/api/admin/users -H "$A")
UID_=$(echo "$U" | py '[u["id"] for u in d["data"]["users"] if u["username"]=="phone1"][0]')
check "user listed, peer not enabled yet" 'echo "$U" | py "d[\"data\"][\"users\"][0][\"peer_enabled\"]" | grep -q False'
check "no password/token hashes in /admin/users" '! echo "$U" | grep -qE "password_hash|token_hash|pbkdf2"'
check "server delete refused while it has users (409)" '[ "$(curl -s -o /dev/null -w %{http_code} -X DELETE $B/api/servers/$SID -H "$A")" = 409 ]'

echo "== admin connect + real WireGuard handshake"
check "admin connect" '[ "$(curl -s -o /dev/null -w %{http_code} -X POST $B/api/admin/users/$UID_/connect -H "$A")" = 200 ]'
CIP=$(echo "$CONF" | sed -n "s/^Address = \(.*\)$/\1/p")
# Address/DNS are wg-quick-only keys: applied by hand. This folder is mounted at /e2e.
echo "$CONF" | grep -vE "^(Address|DNS)" > "$HERE/client.conf"
$DC exec -T client sh -c "ip link del wg0 2>/dev/null; ip link add wg0 type wireguard && wg setconf wg0 /e2e/client.conf && ip addr add $CIP dev wg0 && ip link set wg0 up && ip route add 10.10.0.1/32 dev wg0"
rm -f "$HERE/client.conf"
check "ping 10.10.0.1 through the tunnel" '$DC exec -T client ping -c 3 -W 2 10.10.0.1 >/dev/null'
U=$(curl -s $B/api/admin/users -H "$A")
check "/admin/users: online, endpoint, traffic" 'echo "$U" | py "(lambda u: u[\"online\"] and u[\"endpoint\"] is not None and u[\"rx_bytes\"]>0)(d[\"data\"][\"users\"][0])" | grep -q True'
O=$(curl -s $B/api/admin/overview -H "$A")
check "/admin/overview: 1 online, traffic > 0" 'echo "$O" | py "d[\"data\"][\"users\"][\"online\"]==1 and d[\"data\"][\"traffic\"][\"rx_bytes\"]>0" | grep -q True'
KEY=$($DC exec -T api sh -c 'cat /var/lib/server.key' | tr -d '\r')
check "server private key never returned" '[ ${#KEY} -eq 44 ] && ! curl -s $B/api/admin/overview -H "$A" | grep -qF "$KEY" && ! curl -s $B/api/admin/users -H "$A" | grep -qF "$KEY"'

echo "== reboot simulation: api restarts with an empty wg0 (same server key)"
$DC restart api >/dev/null 2>&1
# Harness only: Caddy shares api's network namespace here (production: host network).
$DC restart web >/dev/null 2>&1
wait_for 120 'curl -s $B/api/health | grep -q "\"wireguard\":\"ok\""'
check "peer restored onto wg0 at startup" '[ "$($DC exec -T api wg show wg0 peers | wc -l)" -ge 1 ]'
# The client re-handshakes on its own once its old session times out (~15-20s).
check "tunnel recovers by itself within 60s" 'wait_for 60 "$DC exec -T client ping -c 1 -W 1 10.10.0.1"'

echo "== disconnect / delete"
check "admin disconnect" '[ "$(curl -s -o /dev/null -w %{http_code} -X POST $B/api/admin/users/$UID_/disconnect -H "$A")" = 200 ]'
check "peer removed from wg0" '[ "$($DC exec -T api wg show wg0 peers | wc -l)" -eq 0 ]'
check "tunnel stops after disconnect" '! $DC exec -T client ping -c 2 -W 2 10.10.0.1 >/dev/null'
check "admin delete user" '[ "$(curl -s -o /dev/null -w %{http_code} -X DELETE $B/api/admin/users/$UID_ -H "$A")" = 200 ]'
check "server slot freed (current_users=0)" '[ "$(curl -s $B/api/servers/$SID -H "$A" | py "d[\"current_users\"]")" = 0 ]'
check "server delete allowed once empty" '[ "$(curl -s -o /dev/null -w %{http_code} -X DELETE $B/api/servers/$SID -H "$A")" = 200 ]'
check "PostgreSQL migrated to 0002" '$DC exec -T db psql -U vpn_app -d vpn_platform -tAc "select version_num from alembic_version" | grep -q 0002'

echo; echo "RESULT: $PASS passed, $FAIL failed"
if [ -z "${KEEP:-}" ]; then $DC down -v >/dev/null 2>&1; else echo "Stack left running: $B  (stop: $DC down -v)"; fi
[ "$FAIL" -eq 0 ]
