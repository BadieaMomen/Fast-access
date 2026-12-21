from pydantic import BaseModel


class ServerCreate(BaseModel):

    name: str

    country: str

    city: str

    endpoint: str

    port: int

    public_key: str

    dns: str

    max_users: int = 100


class ServerUpdate(BaseModel):

    name: str | None = None

    country: str | None = None

    city: str | None = None

    endpoint: str | None = None

    port: int | None = None

    public_key: str | None = None

    dns: str | None = None

    is_active: bool | None = None

    max_users: int | None = None


class ServerResponse(BaseModel):

    id: int

    name: str

    country: str

    city: str

    endpoint: str

    port: int

    public_key: str

    dns: str

    is_active: bool

    max_users: int

    current_users: int

    class Config:

        from_attributes = True