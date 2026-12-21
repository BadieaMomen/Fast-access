import ipaddress
import logging
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.password import hash_password
from app.core.config import WG_SUBNET
from app.db import models
from app.services.vpn_service import generate_wg_config
from app.services.wireguard_service import (
    ONLINE_HANDSHAKE_SECONDS,
    WireGuardCommandError,
    add_peer,
    disconnect_peer,
    generate_keys,
    getstatus,
)

logger = logging.getLogger("app.users")


def _allocate_peer_ip(user_id: int) -> str:
    """Allocate a client /32 IP from WG_SUBNET, skipping the .1 server gateway."""
    network = ipaddress.IPv4Network(WG_SUBNET, strict=False)
    peer_host = network.network_address + 1 + user_id
    if peer_host not in network or peer_host == network.broadcast_address:
        raise HTTPException(status_code=507, detail="VPN IP pool exhausted")
    return f"{peer_host}/32"


def _seconds_since(moment: datetime | None) -> float:
    """Seconds elapsed since `moment`, treating a naive datetime as UTC.

    PostgreSQL returns timezone-aware values for DateTime(timezone=True);
    other backends (SQLite in tests) return naive ones.
    """
    if moment is None:
        return 0
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - moment).total_seconds()


def CreateUser(serverid: int, username: str, password: str, db: Session):
    try:
        server = db.query(models.Server).filter_by(id=serverid, is_active=True).first()
        if not server:
            raise HTTPException(status_code=404, detail="Active server not found")

        if server.current_users >= server.max_users:
            raise HTTPException(status_code=409, detail="Server capacity reached")

        if db.query(models.User).filter_by(username=username).first():
            raise HTTPException(status_code=409, detail="Username already exists")

        keys = generate_keys()
        user = models.User(
            username=username,
            password_hash=hash_password(password),
            public_key=keys["public"],
            server_id=serverid,
        )
        db.add(user)
        db.flush()

        user.ip_address = _allocate_peer_ip(user.id)
        server.current_users += 1

        # The private key is embedded in the one-time response the
        # authorized provisioning caller receives and is never written to
        # the database or logged.
        config = generate_wg_config(user, keys["private"], server)
        db.commit()
        db.refresh(user)

        return {
            "success": True,
            "data": {"config": config["config"]},
            "error": None,
        }
    except HTTPException:
        db.rollback()
        raise
    except (SQLAlchemyError, WireGuardCommandError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to provision VPN user") from exc


def connect_user(serverid: int, user: models.User, db: Session):
    if user.server_id != serverid:
        raise HTTPException(status_code=403, detail="User is not assigned to this server")

    server = db.query(models.Server).filter_by(id=serverid, is_active=True).first()
    if not server:
        raise HTTPException(status_code=404, detail="Active server not found")

    try:
        add_peer(user.public_key, user.ip_address)
        user.connection_at = datetime.now(timezone.utc)
        # The peer is now meant to stay on wg0 until an explicit disconnect.
        # is_active (device online) is left to the next handshake reading.
        user.peer_enabled = True
        db.commit()
        return {
            "success": True,
            "data": {"status": True},
            "error": None,
        }
    except (SQLAlchemyError, WireGuardCommandError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Unable to connect VPN peer") from exc


def disconnect_user(user: models.User, db: Session):
    try:
        result = disconnect_peer(user.public_key)
        if not result["success"]:
            raise HTTPException(status_code=502, detail="Unable to disconnect VPN peer")

        user.peer_enabled = False
        user.is_active = False
        user.connection_at = None
        db.commit()
        return {
            "success": True,
            "data": {"status": False},
            "error": None,
        }
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Unable to disconnect VPN peer") from exc


def Getstatus(user: models.User, db: Session):
    """Report the live tunnel state of the caller's peer.

    Only `is_active` (device online, i.e. a recent handshake) is refreshed
    here. `peer_enabled` is never touched: a phone asleep for a few minutes
    has a stale handshake but must keep its peer on wg0, including across a
    reboot. Only disconnect_user clears that.
    """
    try:
        data = getstatus(user.public_key)
    except WireGuardCommandError as exc:
        raise HTTPException(status_code=502, detail="Unable to read VPN peer status") from exc

    if not data:
        user.is_active = False
        db.commit()
        return {
            "success": True,
            "data": {
                "status": False,
                "peer_enabled": user.peer_enabled,
                "last_handshake": 0,
                "rx_byte": 0,
                "tx_byte": 0,
                "duration": 0,
            },
            "error": None,
        }

    # last_handshake == 0 means "never": report it as 0 and offline.
    handshake_age = (
        int(time.time()) - data["last_handshake"] if data["last_handshake"] else 0
    )
    user.is_active = bool(data["last_handshake"]) and handshake_age < ONLINE_HANDSHAKE_SECONDS
    db.commit()

    duration = _seconds_since(user.connection_at)

    return {
        "success": True,
        "data": {
            "status": user.is_active,
            "peer_enabled": user.peer_enabled,
            "last_handshake": handshake_age,
            "rx_byte": data["rx_bytes"],
            "tx_byte": data["tx_bytes"],
            "duration": duration,
        },
        "error": None,
    }


def restore_active_peers(db: Session) -> int:
    """Re-attach every peer that was connected and never disconnected.

    Peers added with `wg set` live only in kernel memory: a host reboot or a
    `systemctl restart wg-quick@wg0` wipes them while the database still
    says the users are connected, so their tunnels hand-shake with nothing.
    Selection is by `peer_enabled`, not `is_active`: whether the device
    happened to be online at the last status read must not decide whether
    its peer survives a reboot.
    Called once at API startup to bring the interface back in line with the
    database. Failures are logged per peer and never stop the API booting.
    """
    restored = 0
    users = (
        db.query(models.User)
        .filter(models.User.peer_enabled.is_(True))
        .filter(models.User.public_key.isnot(None))
        .filter(models.User.ip_address.isnot(None))
        .all()
    )
    for user in users:
        try:
            add_peer(user.public_key, user.ip_address)
            restored += 1
        except WireGuardCommandError:
            logger.warning("Could not restore WireGuard peer for user id=%s", user.id)
    return restored


def list_all_users(db: Session):
    return db.query(models.User).all()


def count_active_users(db: Session) -> int:
    return db.query(models.User).filter(models.User.is_active.is_(True)).count()
