# VPN Platform API (WireGuard Control Plane)

A security-focused FastAPI control plane for managing WireGuard VPN servers, user provisioning, tunnel connections, and live peer telemetry.

## Key Capabilities

- **Server Fleet Management (`/servers/*`)**: CRUD operations protected by a dedicated `X-Admin-Key`.
- **One-Time Profile Provisioning (`/users/gitconfig`)**: Protected by `X-Provisioning-Key`; generates WireGuard keypairs via `wg` without storing client private keys in the database or logs.
- **Session Lifecycle (`/auth/login`, `/auth/logout`)**: PBKDF2-SHA256 password verification, short-lived HS256 JWTs, and server-side `token_hash` (SHA-256) storage for immediate token revocation.
- **Tunnel Control (`/users/connect`, `/users/disconnect`, `/users/getstatus`)**: Safe `wg` subprocess execution (`shell=False`, bounded timeout, non-root `CAP_NET_ADMIN` capability).
- **Database Migrations**: Managed via Alembic (`alembic/`).

## Documentation

- **[دليل التشغيل على DigitalOcean + تقرير الفحص (عربي)](docs/SERVER-DEPLOYMENT-GUIDE-AR.md)**
- **[لوحة الإدارة React + Admin API: التشغيل والاختبار (عربي)](docs/admin-dashboard.md)**
- [Architecture & Security Model](docs/architecture.md)
- [VPN Connection Flow & API Lifecycle](docs/connection-flow.md)
- [WireGuard Host Setup (Linux VPS)](docs/wireguard-server-setup.md)
- [Docker Deployment & Client Testing](docs/deployment-docker.md)

## Quick Start (Docker)

```bash
cp .env.example .env
# Populate SECRET_KEY_AUTH, PROVISIONING_API_KEY, ADMIN_API_KEY, POSTGRES_PASSWORD
docker compose up -d --build
curl -s http://127.0.0.1:8001/health
```

## Running Tests

```bash
python -m unittest discover -s tests -v     # unit/API tests (29)
cd frontend && npm ci && npm run build       # dashboard typecheck + build
bash tests/e2e/run.sh                        # full stack in Docker, real WireGuard handshake (25 checks)
```
