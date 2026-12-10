"""Health endpoint response contracts."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]


class DatabaseHealthResponse(HealthResponse):
    database: Literal["connected"]
