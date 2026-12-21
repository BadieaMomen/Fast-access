# System Architecture & Security Model

## 1. Layered Code Structure

```text
app/
├── main.py                  FastAPI app, CORS middleware, global exception handlers
├── api/                     HTTP routers & request dependencies (no business logic)
│   ├── deps.py              Database session dependency
│   ├── routes_health.py     GET /health (DB liveness check)
│   ├── routes_auth.py       POST /auth/login, POST /auth/logout
│   ├── routes_users.py      POST /users/gitconfig, /connect, /disconnect, /getstatus
│   └── routes_servers.py    /servers/* CRUD
├── auth/                    Security primitives
│   ├── dependencies.py      Bearer JWT verification, X-Provisioning-Key, X-Admin-Key
│   ├── jwt_handler.py       HS256 JWT creation/decoding & SHA-256 token hashing
│   └── password.py          PBKDF2-SHA256 password hashing (600,000 iterations)
├── core/config.py           Fail-fast environment settings & validation
├── db/                      SQLAlchemy models & session factory
├── schemas/                 Pydantic v2 request/response contracts
└── services/                Business logic & safe WireGuard CLI wrappers
alembic/                     Versioned database schema migrations
tests/                       Security & end-to-end API smoke tests
docs/                        Architecture, connection flow, WireGuard & Docker guides
```

## 2. Security Architecture (Least Privilege & Defense-in-Depth)

| Control | Implementation | Purpose |
| :--- | :--- | :--- |
| **Privilege Separation** | `X-Admin-Key` (`/servers/*`) vs `X-Provisioning-Key` (`/users/gitconfig`) vs `Bearer JWT` (`/users/*`) | Provisioning clients cannot modify servers; users cannot provision new accounts. |
| **Token Revocation** | Only SHA-256 `token_hash` is stored in `users.token_hash`; `POST /auth/logout` clears it. | Prevents token replay if the database is inspected; enables instant server-side revocation. |
| **Zero Private-Key Storage** | Client private keys are generated via `wg genkey`, piped to `wg pubkey` over `stdin`, and returned once. | Private keys never touch disk, logs, process arguments (`ps`), or PostgreSQL. |
| **Constant-Time Checks** | `secrets.compare_digest()` for API keys and token hashes. | Prevents timing side-channel attacks. |
| **Subprocess Hardening** | Argument lists only (`shell=False`), bounded timeout (`WG_COMMAND_TIMEOUT_SECONDS`), generic HTTP 502 errors. | Blocks command injection and avoids leaking host stderr to callers. |
| **Container Hardening** | Non-root user `app`, `setcap cap_net_admin,cap_net_raw+ep` on `wg` only (no `--privileged`). | Minimizes blast radius inside Docker. |
