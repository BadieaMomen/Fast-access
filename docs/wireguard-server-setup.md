# WireGuard Host Setup Guide (Linux VPS)

Before your device's WireGuard client can pass traffic through the server, the Linux host must have an active `wg0` interface, IP forwarding enabled, and NAT configured.

## 1. Install WireGuard on the VPS (Ubuntu/Debian)

```bash
sudo apt update && sudo apt install -y wireguard iptables
```

## 2. Generate the Server Keypair

```bash
wg genkey | sudo tee /etc/wireguard/server_private.key | wg pubkey | sudo tee /etc/wireguard/server_public.key
sudo chmod 600 /etc/wireguard/server_private.key
```

Save the contents of `/etc/wireguard/server_public.key` — you will register it via `POST /servers/`.

## 3. Enable IPv4 Forwarding

```bash
echo "net.ipv4.ip_forward=1" | sudo tee /etc/sysctl.d/99-wireguard.conf
sudo sysctl --system
```

## 4. Create `/etc/wireguard/wg0.conf`

Start from [`deploy/wg0.conf.example`](../deploy/wg0.conf.example) and replace `<SERVER_PRIVATE_KEY>` and `eth0` (check with `ip route show default`; it is `eth0` on DigitalOcean):

```ini
[Interface]
Address = 10.10.0.1/24
ListenPort = 51820
PrivateKey = <SERVER_PRIVATE_KEY>
MTU = 1420
PostUp = iptables -I FORWARD 1 -i %i -j ACCEPT
PostUp = iptables -I FORWARD 1 -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
PostUp = iptables -t nat -A POSTROUTING -s 10.10.0.0/24 -o eth0 -j MASQUERADE
PostUp = iptables -t mangle -A FORWARD -o %i -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
PostDown = iptables -D FORWARD -i %i -j ACCEPT
PostDown = iptables -D FORWARD -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
PostDown = iptables -t nat -D POSTROUTING -s 10.10.0.0/24 -o eth0 -j MASQUERADE
PostDown = iptables -t mangle -D FORWARD -o %i -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
```

> **Why both FORWARD rules?** Docker sets the host's `FORWARD` policy to `DROP`.
> The earlier version of this guide only accepted traffic *from* `wg0`
> (`-A FORWARD -i wg0`), so replies coming back *to* `wg0` were dropped: the
> phone showed a handshake and sent data but had no internet.

Start and enable `wg0`:

```bash
sudo chmod 600 /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
sudo wg show wg0
```

## 5. Open the WireGuard UDP Port

- **DigitalOcean Cloud Firewall** (if attached to the droplet): inbound `UDP 51820`, `TCP 22`, and later `TCP 80/443`.
- **UFW** (if you enable it):

```bash
sudo ufw allow OpenSSH
sudo ufw allow 51820/udp
sudo ufw route allow in on wg0 out on eth0
sudo ufw enable
```

## 6. Important Note on Docker Networking

When `wg0` runs on the **host** OS, `wg` inside the `api` container must see the host's network namespace. `docker-compose.yml` therefore runs the `api` service with `network_mode: host` and points `DATABASE_URL` at `127.0.0.1:5433`, so `wg set wg0 ...` modifies the host `wg0` interface directly.

## 7. Verify

```bash
sudo bash deploy/diagnose.sh
```

It checks the interface, forwarding, FORWARD/NAT rules, UFW, peers and the API, and names the failing link.
