from typing import Optional

from pydantic import BaseModel


class HealthData(BaseModel):
    status: str
    database: str
    wireguard: Optional[str] = None


class HealthResponse(BaseModel):
    success: bool
    data: Optional[HealthData]
    error: Optional[str] = None
