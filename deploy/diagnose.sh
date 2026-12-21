#!/usr/bin/env bash
# deploy/diagnose.sh — checks every link in the "phone -> wg0 -> internet" chain.
#
# Run on the server:   sudo bash deploy/diagnose.sh
# Optional env:        WG_IFACE=wg0  WG_SUBNET=10.10.0.0/24  API_PORT=8001
#
# Read-only: it changes nothing, it only reports what is missing.

set -u
WG_IFACE="${WG_IFACE:-wg0}"
WG_SUBNET="${WG_SUBNET:-10.10.0.0/24}"
API_PORT="${API_PORT:-8001}"
WAN_IFACE="$(ip route show default 2>/dev/null | awk '/default/ {print $5; exit}')"

ok()   { printf '  \033[32m[OK]\033[0m   %s\n' "$*"; }
bad()  { printf '  \033[31m[FAIL]\033[0m %s\n' "$*"; FAILS=$((FAILS+1)); }
warn() { printf '  \033[33m[WARN]\033[0m %s\n' "$*"; }
FAILS=0

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo bash $0"; exit 1
fi

echo "== 1. WireGuard interface"
if ip link show "$WG_IFACE" >/dev/null 2>&1; then
  ok "$WG_IFACE exists"
  port="$(wg show "$WG_IFACE" listen-port 2>/dev/null)"
  [ -n "$port" ] && ok "listening on UDP $port" || bad "wg cannot read $WG_IFACE"
  ss -lun | grep -q ":${port:-51820} " && ok "UDP socket open" || bad "nothing listening on UDP ${port:-51820}"
else
  bad "$WG_IFACE missing -> sudo systemctl enable --now wg-quick@$WG_IFACE"
fi
systemctl is-enabled "wg-quick@$WG_IFACE" >/dev/null 2>&1 \
  && ok "wg-quick@$WG_IFACE starts on boot" \
  || warn "wg-quick@$WG_IFACE not enabled on boot"

echo "== 2. Kernel forwarding"
[ "$(sysctl -n net.ipv4.ip_forward)" = "1" ] && ok "net.ipv4.ip_forward=1" \
  || bad "IP forwarding off -> echo net.ipv4.ip_forward=1 > /etc/sysctl.d/99-wireguard.conf && sysctl --system"

echo "== 3. Firewall FORWARD chain (WAN: ${WAN_IFACE:-unknown})"
policy="$(iptables -S FORWARD | awk '/^-P FORWARD/ {print $3}')"
echo "     FORWARD policy: $policy"
iptables -C FORWARD -i "$WG_IFACE" -j ACCEPT 2>/dev/null \
  && ok "tunnel -> internet allowed" || bad "no 'iptables -I FORWARD -i $WG_IFACE -j ACCEPT'"
if iptables -C FORWARD -o "$WG_IFACE" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT 2>/dev/null \
   || iptables -C FORWARD -o "$WG_IFACE" -j ACCEPT 2>/dev/null; then
  ok "internet -> tunnel replies allowed"
elif [ "$policy" = "DROP" ]; then
  bad "replies to $WG_IFACE are DROPPED (Docker set FORWARD policy DROP). This is the 'handshake but no internet' bug. Use deploy/wg0.conf.example"
else
  warn "no explicit return rule (works only while policy is ACCEPT)"
fi

echo "== 4. NAT"
if iptables -t nat -S POSTROUTING | grep -q -- "-o ${WAN_IFACE} .*MASQUERADE\|MASQUERADE.*-o ${WAN_IFACE}"; then
  ok "MASQUERADE on $WAN_IFACE"
  iptables -t nat -S POSTROUTING | grep -q -- "-s ${WG_SUBNET}" \
    || warn "MASQUERADE rule is not scoped to $WG_SUBNET (works, but broader than needed)"
else
  bad "no MASQUERADE on ${WAN_IFACE} -> clients cannot reach the internet"
fi

echo "== 5. UFW"
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw status | grep -q "51820/udp" && ok "ufw allows 51820/udp" || bad "ufw active but 51820/udp not allowed"
  grep -q 'DEFAULT_FORWARD_POLICY="ACCEPT"' /etc/default/ufw \
    || ufw status verbose | grep -qi "allow.*on $WG_IFACE" \
    || warn "ufw routed policy is deny; add: ufw route allow in on $WG_IFACE out on $WAN_IFACE"
else
  ok "ufw inactive (DigitalOcean Cloud Firewall must still allow UDP 51820)"
fi

echo "== 6. Peers"
peers="$(wg show "$WG_IFACE" peers 2>/dev/null | wc -l)"
echo "     $peers peer(s) on $WG_IFACE"
[ "$peers" -eq 0 ] && warn "no peers: call POST /users/connect after login, or restart the api container"
now="$(date +%s)"
wg show "$WG_IFACE" dump 2>/dev/null | tail -n +2 | while IFS=$'\t' read -r pk _ ep aips hs rx tx _; do
  age=$(( hs > 0 ? now - hs : -1 ))
  printf '     %s… ip=%s endpoint=%s handshake=%ss rx=%s tx=%s\n' "${pk:0:10}" "$aips" "$ep" "$age" "$rx" "$tx"
  if [ "$hs" -eq 0 ]; then
    # Case (a): nothing valid ever arrived from this peer. FORWARD/NAT are irrelevant here.
    warn "  case (a) NO HANDSHAKE: packets never reach UDP 51820 or keys mismatch."
    warn "  check: DigitalOcean Cloud Firewall (UDP 51820), phone Endpoint, phone [Peer] PublicKey"
    warn "  = $(wg show "$WG_IFACE" public-key), phone Address = $aips."
    warn "  then run: tcpdump -ni ${WAN_IFACE:-eth0} udp port 51820 while toggling the phone tunnel"
  elif [ "$rx" -gt 0 ] && [ "$tx" -lt 1000 ]; then
    warn "  case (b) handshake OK but replies not returning -> check FORWARD/NAT above"
  fi
done

echo "== 7. Outbound from the server itself"
ping -c1 -W2 1.1.1.1 >/dev/null 2>&1 && ok "server reaches 1.1.1.1" || bad "server itself has no internet"

echo "== 8. API"
if curl -fsS "http://127.0.0.1:${API_PORT}/health" -o /tmp/vpn_health.json 2>/dev/null; then
  ok "API answers: $(cat /tmp/vpn_health.json)"
  grep -q '"wireguard":"ok"' /tmp/vpn_health.json || bad "API cannot drive $WG_IFACE (check network_mode: host / NET_ADMIN)"
else
  bad "API not answering on 127.0.0.1:${API_PORT} -> docker compose logs api"
fi

echo
[ "$FAILS" -eq 0 ] && echo "All checks passed." || echo "$FAILS check(s) failed — fix them top to bottom."
