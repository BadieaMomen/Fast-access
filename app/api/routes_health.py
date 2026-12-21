from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import HealthResponse
from app.services.wireguard_service import interface_is_up

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except SQLAlchemyError:  # pragma: no cover - defensive, DB down scenario
        db_status = "unavailable"

    # Reported but not part of `success`: the API itself is healthy even
    # when wg0 is down, and the operator needs to see which half failed.
    wg_status = "ok" if interface_is_up() else "unavailable"

    return {
        "success": db_status == "ok",
        "data": {"status": "ok", "database": db_status, "wireguard": wg_status},
        "error": None if db_status == "ok" else "database unavailable",
    }
