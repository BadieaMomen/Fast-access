from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth.jwt_handler import create_access_token, hash_token
from app.auth.password import verify_password
from app.db import models


def login_user(db: Session, username: str, password: str):
    user = db.query(models.User).filter_by(username=username).first()

    if not user or not verify_password(password, user.password_hash):
        # Same error for unknown username and wrong password: avoids
        # leaking which usernames exist.
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token({"id": user.id})
    user.token_hash = hash_token(token)
    db.commit()

    return {
        "access_token": token,
        "token_type": "bearer",
    }


def logout_user(db: Session, user: models.User) -> dict:
    user.token_hash = None
    db.commit()
    return {
        "success": True,
        "data": {"logged_out": True},
        "error": None,
    }
