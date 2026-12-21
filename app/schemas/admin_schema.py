"""Response models for /admin/*.

Every field returned to the admin dashboard is listed here explicitly, so
nothing secret (password_hash, token_hash, the server's private key) can
reach the browser through a stray attribute.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


# --- /admin/overview -----------------------------------------------------------


class WireGuardOverview(BaseModel):
    status: str  # "ok" | "unavailable"
    interface: str
    public_key: Optional[str] = None
    listen_port: Optional[int] = None
    peers_on_interface: int = 0


class ServerCounts(BaseModel):
    total: int
    active: int


class UserCounts(BaseModel):
    total: int
    peer_enabled: int
    online: int


class TrafficTotals(BaseModel):
    # Server-side view: rx = bytes received from clients (their upload),
    # tx = bytes sent to clients (their download).
    rx_bytes: int
    tx_bytes: int


class OverviewData(BaseModel):
    api: str
    database: str
    wireguard: WireGuardOverview
    servers: Optional[ServerCounts] = None
    users: Optional[UserCounts] = None
    traffic: TrafficTotals
    online_threshold_seconds: int


class OverviewResponse(BaseModel):
    success: bool
    data: Optional[OverviewData]
    error: Optional[str] = None


# --- /admin/users ----------------------------------------------------------------


class AdminUser(BaseModel):
    id: int
    username: str
    server_id: Optional[int] = None
    server_name: Optional[str] = None
    ip_address: Optional[str] = None
    # Public key only (not secret); lets the admin match a row to `wg show`.
    public_key: Optional[str] = None
    # Should this peer be on wg0? (set by connect, cleared by disconnect)
    peer_enabled: bool
    # Is it actually on wg0 right now? None when wg0 could not be read.
    peer_on_interface: Optional[bool] = None
    # Recent handshake, i.e. the device is online now.
    online: bool = False
    endpoint: Optional[str] = None
    last_handshake_at: Optional[int] = None  # unix seconds, None = never
    handshake_age_seconds: Optional[int] = None
    rx_bytes: int = 0
    tx_bytes: int = 0
    connection_at: Optional[datetime] = None


class AdminUsersData(BaseModel):
    wireguard_available: bool
    online_threshold_seconds: int
    users: list[AdminUser]


class AdminUsersResponse(BaseModel):
    success: bool
    data: Optional[AdminUsersData]
    error: Optional[str] = None


# --- actions -------------------------------------------------------------------


class AdminActionData(BaseModel):
    user_id: int
    peer_enabled: Optional[bool] = None
    deleted: bool = False


class AdminActionResponse(BaseModel):
    success: bool
    data: Optional[AdminActionData]
    error: Optional[str] = None
