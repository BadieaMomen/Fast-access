from typing import Generator

from sqlalchemy.orm import Session

from app.db.session import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """Request-scoped database session; always closed after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
