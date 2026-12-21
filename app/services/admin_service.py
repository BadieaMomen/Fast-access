"""Business logic behind the /admin/* dashboard endpoints.

Reads join the database with one live `wg show dump`, so the dashboard
sees both what *should* be on wg0 (peer_enabled) and what *is* on it.
"""

import logging
import time
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import models
from app.services.user_service import connect_user, disconnect_user
from app.services.wireguard_service import (
    ONLINE_HANDSHAKE_SECONDS,
    WG_INTERFACE,
    WireGuardCommandError,
    disconnect_peer,
    interface_is_up,
    read_dump,
)

logger = logging.getLogger("app.admin")


def _read_wireguard() -> tuple[Optional[dict], dict[str, dict]]:
    """(interface summary or None when wg0 is unreadable, peers by key)."""
    try:
        return read_dump()
    except WireGuardCommandError:
        return None, {}


def _is_online(peer: Optional[dict], now: int) -> bool:
    return bool(peer and peer["last_handshake"] and now - peer["last_handshake"] < ONLINE_HANDSHAKE_SECONDS)


def get_overview(db: Session) -> dict:
    now = int(time.time())
    interface, peers = _read_wireguard()

    wireguard = {
        "status": "ok" if interface else "unavailable",
        "interface": WG_INTERFACE,
        "public_key": interface["public_key"] if interface else None,
        "listen_port": interface["listen_port"] if interface else None,
        "peers_on_interface": len(peers),
    }
    traffic = {
        "rx_bytes": sum(p["rx_bytes"] for p in peers.values()),
        "tx_bytes": sum(p["tx_bytes"] for p in peers.values()),
    }

    database, servers, users = "ok", None, None
    try:
        db.execute(text("SELECT 1"))
        servers = {
            "total": db.query(func.count(models.Server.id)).scalar() or 0,
            "active": db.query(func.count(models.Server.id))
            .filter(models.Server.is_active.is_(True))
            .scalar()
            or 0,
        }
        public_keys = [
            k for (k,) in db.query(models.User.public_key).filter(models.User.public_key.isnot(None))
        ]
        users = {
            "total": db.query(func.count(models.User.id)).scalar() or 0,
            "peer_enabled": db.query(func.count(models.User.id))
            .filter(models.User.peer_enabled.is_(True))
            .scalar()
            or 0,
            # Only count devices that belong to a known user.
            "online": sum(1 for k in public_keys if _is_online(peers.get(k), now)),
        }
    except SQLAlchemyError:
        logger.exception("Overview database query failed")
        database = "unavailable"

    return {
        "success": database == "ok",
        "data": {
            "api": "ok",
            "database": database,
            "wireguard": wireguard,
            "servers": servers,
            "users": users,
            "traffic": traffic,
            "online_threshold_seconds": ONLINE_HANDSHAKE_SECONDS,
        },
        "error": None if database == "ok" else "database unavailable",
    }


def list_users_with_peers(db: Session) -> dict:
    now = int(time.time())
    interface, peers = _read_wireguard()
    wireguard_available = interface is not None

    rows = (
        db.query(models.User, models.Server.name)
        .outerjoin(models.Server, models.User.server_id == models.Server.id)
        .order_by(models.User.id)
        .all()
    )

    users = []
    for user, server_name in rows:
        peer = peers.get(user.public_key) if user.public_key else None
        last = peer["last_handshake"] if peer and peer["last_handshake"] else None
        users.append(
            {
                "id": user.id,
                "username": user.username,
                "server_id": user.server_id,
                "server_name": server_name,
                "ip_address": user.ip_address,
                "public_key": user.public_key,
                "peer_enabled": user.peer_enabled,
                "peer_on_interface": (peer is not None) if wireguard_available else None,
                "online": _is_online(peer, now),
                "endpoint": peer["endpoint"] if peer else None,
                "last_handshake_at": last,
                "handshake_age_seconds": (now - last) if last else None,
                "rx_bytes": peer["rx_bytes"] if peer else 0,
                "tx_bytes": peer["tx_bytes"] if peer else 0,
                "connection_at": user.connection_at,
            }
        )

    return {
        "success": True,
        "data": {
            "wireguard_available": wireguard_available,
            "online_threshold_seconds": ONLINE_HANDSHAKE_SECONDS,
            "users": users,
        },
        "error": None,
    }


def _get_user(db: Session, user_id: int) -> models.User:
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def admin_connect_user(db: Session, user_id: int) -> dict:
    user = _get_user(db, user_id)
    if user.server_id is None:
        raise HTTPException(status_code=409, detail="User has no server assigned")
    if not user.public_key or not user.ip_address:
        raise HTTPException(status_code=409, detail="User has no WireGuard key or IP")
    connect_user(user.server_id, user, db)
    return {"success": True, "data": {"user_id": user.id, "peer_enabled": True}, "error": None}


def admin_disconnect_user(db: Session, user_id: int) -> dict:
    user = _get_user(db, user_id)
    disconnect_user(user, db)
    return {"success": True, "data": {"user_id": user.id, "peer_enabled": False}, "error": None}


def admin_delete_user(db: Session, user_id: int) -> dict:
    """Remove the peer from wg0, then delete the user and free its server slot.

    Order matters: if the peer cannot be removed while wg0 is up, nothing is
    deleted. Otherwise the database would forget a key that still opens the
    tunnel, and nothing could clean it up afterwards. When wg0 itself is
    down there is no live peer to remove, and the deleted user will not be
    restored at the next startup, so the delete goes ahead.
    """
    user = _get_user(db, user_id)

    if user.public_key:
        result = disconnect_peer(user.public_key)
        if not result["success"]:
            if interface_is_up():
                raise HTTPException(status_code=502, detail="Unable to remove VPN peer; user not deleted")
            logger.warning("wg0 down while deleting user id=%s; no live peer to remove", user.id)

    try:
        if user.server_id is not None:
            # Atomic decrement in SQL, never below zero.
            db.query(models.Server).filter(
                models.Server.id == user.server_id, models.Server.current_users > 0
            ).update(
                {models.Server.current_users: models.Server.current_users - 1},
                synchronize_session=False,
            )
        db.delete(user)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to delete user") from exc

    return {"success": True, "data": {"user_id": user_id, "deleted": True}, "error": None}
