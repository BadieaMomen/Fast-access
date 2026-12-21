from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.models import Server, User

from app.schemas.server import (
    ServerCreate,
    ServerUpdate
)
def create_server(
        db: Session,
        data: ServerCreate
):

    server = Server(
        **data.model_dump()
    )

    db.add(server)

    db.commit()

    db.refresh(server)

    return server

def get_servers(db: Session):

    return db.query(Server).all()

def get_server(
        db: Session,
        server_id: int
):

    return db.query(Server).filter(

        Server.id == server_id

    ).first()
def update_server(

        db: Session,

        server_id: int,

        data: ServerUpdate

):

    server = get_server(

        db,

        server_id

    )

    if not server:

        return None

    values = data.model_dump(

        exclude_unset=True

    )

    for key, value in values.items():

        setattr(

            server,

            key,

            value

        )

    db.commit()

    db.refresh(server)

    return server
def delete_server(

        db: Session,

        server_id: int

):

    server = get_server(

        db,

        server_id

    )

    if not server:

        return False

    # Users reference servers by foreign key; deleting a server that still
    # has users would fail in PostgreSQL with an IntegrityError (500).
    if db.query(User).filter(User.server_id == server_id).first():
        raise HTTPException(
            status_code=409,
            detail="Server still has users assigned; deactivate it instead",
        )

    db.delete(server)

    db.commit()

    return True