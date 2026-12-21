from typing import Optional

from pydantic import BaseModel, Field


class ProvisionUserRequest(BaseModel):
    serverid: int = Field(gt=0)
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=12, max_length=256)


class ConnectRequest(BaseModel):
    serverid: int = Field(gt=0)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)
    role: str = "user"


class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    ip_address: Optional[str]
    is_active: bool

    class Config:
        from_attributes = True


# --- Response envelopes for /users/* ----------------------------------------
#
# Every /users endpoint replies with the same {success, data, error} shape so
# a frontend can handle them uniformly. These models exist purely to give
# that shape a documented, typed OpenAPI schema.


class ProvisionData(BaseModel):
    config: str


class ProvisionResponse(BaseModel):
    success: bool
    data: Optional[ProvisionData]
    error: Optional[str] = None


class StatusData(BaseModel):
    status: bool
    # True while the peer is meant to stay on wg0 (connected, not yet
    # disconnected), independent of whether the device is online right now.
    peer_enabled: bool = False
    last_handshake: int
    rx_byte: int
    tx_byte: int
    duration: float


class StatusResponse(BaseModel):
    success: bool
    data: Optional[StatusData]
    error: Optional[str] = None


class ConnectionData(BaseModel):
    status: bool


class ConnectionResponse(BaseModel):
    success: bool
    data: Optional[ConnectionData]
    error: Optional[str] = None
