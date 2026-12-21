from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.session import Base


class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(String(50), unique=True, index=True, nullable=False)

    password_hash = Column(String(255), nullable=False)

    # SHA-256 hex digest of the currently issued bearer token, never the raw
    # token itself. This lets a login be revoked (and the DB inspected)
    # without ever storing a value an attacker could replay directly.
    token_hash = Column(String(64), unique=True, index=True, nullable=True)

    ip_address = Column(String(64), nullable=True)

    # The WireGuard public key only. The matching private key is generated
    # on the fly during provisioning, returned once in the client config,
    # and never written to the database or to logs.
    public_key = Column(Text, nullable=True)

    connection_at = Column(DateTime(timezone=True), nullable=True)

    # Two distinct states, deliberately kept apart:
    # - peer_enabled: the user (or an admin) asked for this peer to be on the
    #   WireGuard interface. Set only by connect / cleared only by disconnect.
    #   This is what is restored onto wg0 after a reboot.
    # - is_active: the last observed handshake was recent (the device is
    #   actually online right now). Refreshed by status reads; a phone that
    #   sleeps flips it to False without the peer being removed.
    peer_enabled = Column(Boolean, default=False, nullable=False)

    is_active = Column(Boolean, default=False, nullable=False)

    server_id = Column(Integer, ForeignKey("servers.id"), nullable=True)

    server = relationship("Server", back_populates="users")


class Server(Base):

    __tablename__ = "servers"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(100), nullable=False)

    country = Column(String(100), nullable=False)

    city = Column(String(100), nullable=False)

    endpoint = Column(String(255), nullable=False, unique=True)

    port = Column(Integer, nullable=False)

    public_key = Column(Text, nullable=False)

    dns = Column(String(100), nullable=False)

    is_active = Column(Boolean, default=True, nullable=False)

    max_users = Column(Integer, default=100, nullable=False)

    current_users = Column(Integer, default=0, nullable=False)

    protocol = Column(String(30), default="wireguard", nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="server")
