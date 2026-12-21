from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.auth.dependencies import get_current_user, require_provisioning_key
from app.schemas.user_schema import (
    ConnectionResponse,
    ConnectRequest,
    ProvisionResponse,
    ProvisionUserRequest,
    StatusResponse,
)
from app.services.user_service import CreateUser, Getstatus, connect_user, disconnect_user

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.post("/gitconfig", response_model=ProvisionResponse)
def get_config(
    request: ProvisionUserRequest,
    db: Session = Depends(get_db),
    _authorized: bool = Depends(require_provisioning_key),
):
    return CreateUser(
        request.serverid,
        request.username,
        request.password,
        db,
    )


@router.post("/getstatus", response_model=StatusResponse)
def get_status(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return Getstatus(current_user, db)


@router.post("/connect", response_model=ConnectionResponse)
def connect_to_server(
    request: ConnectRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return connect_user(request.serverid, current_user, db)


@router.post("/disconnect", response_model=ConnectionResponse)
def disconnect_from_server(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return disconnect_user(current_user, db)


@router.get("/ping")
def ping():
    return {"success": True, "data": "pong", "error": None}
