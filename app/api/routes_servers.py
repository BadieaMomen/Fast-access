from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.auth.dependencies import require_admin_key
from app.schemas.server import ServerCreate, ServerResponse, ServerUpdate
from app.services.server_service import (
    create_server,
    delete_server,
    get_server,
    get_servers,
    update_server,
)

router = APIRouter(
    prefix="/servers",
    tags=["Servers"],
    dependencies=[Depends(require_admin_key)],
)


@router.post("/", response_model=ServerResponse)
def create(server: ServerCreate, db: Session = Depends(get_db)):
    return create_server(db, server)


@router.get("/", response_model=list[ServerResponse])
def get_all(db: Session = Depends(get_db)):
    return get_servers(db)


@router.get("/{server_id}", response_model=ServerResponse)
def get_one(server_id: int, db: Session = Depends(get_db)):
    server = get_server(db, server_id)
    if not server:
        raise HTTPException(404, "Server not found")
    return server


@router.put("/{server_id}", response_model=ServerResponse)
def update(server_id: int, data: ServerUpdate, db: Session = Depends(get_db)):
    server = update_server(db, server_id, data)
    if not server:
        raise HTTPException(404, "Server not found")
    return server


@router.delete("/{server_id}")
def delete(server_id: int, db: Session = Depends(get_db)):
    ok = delete_server(db, server_id)
    if not ok:
        raise HTTPException(404, "Server not found")
    return {"success": True}
