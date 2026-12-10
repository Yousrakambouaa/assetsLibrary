"""Shared API response contracts."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str
