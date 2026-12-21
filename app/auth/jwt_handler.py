import hashlib
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY_AUTH

ALGORITHM = "HS256"
ACCESS_TOKEN_LIFETIME = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    to_encode["exp"] = datetime.now(timezone.utc) + ACCESS_TOKEN_LIFETIME

    return jwt.encode(to_encode, SECRET_KEY_AUTH, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, SECRET_KEY_AUTH, algorithms=[ALGORITHM])

        if not payload.get("exp") or not payload.get("id"):
            return None

        return payload

    except JWTError:
        return None


def hash_token(token: str) -> str:
    """Return a SHA-256 hex digest of a bearer token.

    Only this digest is persisted (as User.token_hash), never the raw
    token, so reading the database can never hand out a usable session.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
