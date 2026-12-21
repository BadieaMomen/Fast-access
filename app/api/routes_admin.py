from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.auth.dependencies import require_admin_key
from app.schemas.admin_schema import (
    AdminActionResponse,
    AdminUsersResponse,
    OverviewResponse,
)
from app.services.admin_service import (
    admin_connect_user,
    admin_delete_user,
    admin_disconnect_user,
    get_overview,
    list_users_with_peers,
)

# Every route here manages the whole fleet, so all of them require the
# admin key (X-Admin-Key), never the provisioning key or a user token.
router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin_key)],
)


@router.get("/overview", response_model=OverviewResponse)
def overview(db: Session = Depends(get_db)):
    return get_overview(db)


@router.get("/users", response_model=AdminUsersResponse)
def users(db: Session = Depends(get_db)):
    return list_users_with_peers(db)


@router.post("/users/{user_id}/connect", response_model=AdminActionResponse)
def connect(user_id: int, db: Session = Depends(get_db)):
    return admin_connect_user(db, user_id)


@router.post("/users/{user_id}/disconnect", response_model=AdminActionResponse)
def disconnect(user_id: int, db: Session = Depends(get_db)):
    return admin_disconnect_user(db, user_id)


@router.delete("/users/{user_id}", response_model=AdminActionResponse)
def delete(user_id: int, db: Session = Depends(get_db)):
    return admin_delete_user(db, user_id)
