# VPN Connection Flow & API Lifecycle

## How the System Works End-to-End

The API acts as the **WireGuard Control Plane** while the Linux kernel (`wg0` + WireGuard client on your device) handles the **Data Plane** (encrypted UDP tunnel).

```mermaid
sequenceDiagram
    autonumber
    participant Admin as Admin / Operator
    participant API as FastAPI Control Plane
    participant DB as PostgreSQL
    participant WG as WireGuard Kernel (wg0)
    participant Client as User Device (WireGuard App)

    Admin->>API: POST /servers/ (X-Admin-Key)
    API->>DB: Save server endpoint, port, public_key, dns

    Admin->>API: POST /users/gitconfig (X-Provisioning-Key)
    API->>WG: wg genkey + wg pubkey (stdin)
    API->>DB: Store username, password_hash, public_key, allocated /32 IP
    API-->>Client: Return one-time .conf (PrivateKey never stored)

    Client->>API: POST /auth/login (username + password)
    API->>DB: Store SHA-256(token) in users.token_hash
    API-->>Client: Return Bearer JWT

    Client->>API: POST /users/connect (Bearer JWT + serverid)
    API->>WG: wg set wg0 peer <public_key> allowed-ips <ip>
    API->>DB: Mark user is_active=True, connection_at=now

    Client->>WG: Encrypted UDP handshake to <endpoint>:<port>
    Client->>API: POST /users/getstatus (Bearer JWT)
    API->>WG: wg show wg0 dump
    API-->>Client: Return handshake age, rx_bytes, tx_bytes, duration

    Client->>API: POST /users/disconnect (Bearer JWT)
    API->>WG: wg set wg0 peer <public_key> remove
    Client->>API: POST /auth/logout (Bearer JWT)
    API->>DB: Clear users.token_hash
```

## IP Address Allocation

- `WG_SUBNET` defaults to `10.10.0.0/24`.
- `10.10.0.1` is reserved for the server's `wg0` interface.
- Provisioned users are automatically assigned `/32` addresses starting at `10.10.0.2/32`, `10.10.0.3/32`, etc., preventing gateway IP collisions.
