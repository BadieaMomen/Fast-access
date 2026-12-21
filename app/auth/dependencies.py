import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.auth.jwt_handler import decode_access_token, hash_token
from app.core.config import ADMIN_API_KEY, PROVISIONING_API_KEY
from app.db import models

security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> models.User:

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = decode_access_token(token)

    user_id = payload.get("id") if payload else None
    if not isinstance(user_id, int):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(models.User).filter_by(id=user_id).first()

    presented_hash = hash_token(token)
    if not user or not user.token_hash or not secrets.compare_digest(
        user.token_hash, presented_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_provisioning_key(
    key: Optional[str] = Header(default=None, alias="X-Provisioning-Key"),
) -> bool:
    """Authorizes the one-time VPN profile provisioning call only.

    Deliberately a distinct secret from ADMIN_API_KEY: the system that
    provisions end-user VPN profiles should not also be able to manage
    the server fleet (least privilege).
    """
    if key is None or not secrets.compare_digest(key, PROVISIONING_API_KEY):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing provisioning key",
        )

    return True


def require_admin_key(
    key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
) -> bool:
    """Authorizes server-fleet management endpoints (`/servers/*`)."""
    if key is None or not secrets.compare_digest(key, ADMIN_API_KEY):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing admin key",
        )

    return True
