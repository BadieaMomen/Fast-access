# Docker Deployment & Live Client Testing Guide

## 1. Prepare `.env` on the Server

```bash
cp .env.example .env
```

Generate three distinct 32+ character secrets:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Fill `SECRET_KEY_AUTH`, `PROVISIONING_API_KEY`, `ADMIN_API_KEY`, and a strong `POSTGRES_PASSWORD` in `.env`.

## 2. Build and Start the Stack

```bash
docker compose up -d --build
docker compose ps
```

The `api` container automatically runs `alembic upgrade head` before starting `uvicorn`. Verify health:

```bash
curl -s http://127.0.0.1:8001/health
```

## 3. Register Your VPN Server

```bash
curl -X POST http://127.0.0.1:8001/servers/ \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: <YOUR_ADMIN_API_KEY>" \
  -d '{
    "name": "vps-node-1",
    "country": "DE",
    "city": "Frankfurt",
    "endpoint": "<YOUR_VPS_PUBLIC_IP>",
    "port": 51820,
    "public_key": "<SERVER_PUBLIC_KEY>",
    "dns": "1.1.1.1",
    "max_users": 100
  }'
```

## 4. Provision a User & Export the WireGuard `.conf`

```bash
curl -X POST http://127.0.0.1:8001/users/gitconfig \
  -H "Content-Type: application/json" \
  -H "X-Provisioning-Key: <YOUR_PROVISIONING_API_KEY>" \
  -d '{"serverid": 1, "username": "alice", "password": "StrongPassword123!"}'
```

Copy the returned `data.config` string into a file named `alice.conf` and import it into the **WireGuard** desktop/mobile app on your device.

## 5. Login, Connect, Check Status, Disconnect

1. **Login**:
   ```bash
   curl -X POST http://127.0.0.1:8001/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username": "alice", "password": "StrongPassword123!"}'
   ```
2. **Connect** (adds peer to `wg0`):
   ```bash
   curl -X POST http://127.0.0.1:8001/users/connect \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer <ACCESS_TOKEN>" \
     -d '{"serverid": 1}'
   ```
3. Activate the tunnel in your WireGuard client app and verify traffic/handshake:
   ```bash
   curl -X POST http://127.0.0.1:8001/users/getstatus \
     -H "Authorization: Bearer <ACCESS_TOKEN>"
   ```
4. **Disconnect** & **Logout**:
   ```bash
   curl -X POST http://127.0.0.1:8001/users/disconnect -H "Authorization: Bearer <ACCESS_TOKEN>"
   curl -X POST http://127.0.0.1:8001/auth/logout -H "Authorization: Bearer <ACCESS_TOKEN>"
   ```
