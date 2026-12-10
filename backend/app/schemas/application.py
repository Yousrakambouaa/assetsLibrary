"""Public application information; excludes infrastructure configuration."""

from pydantic import BaseModel


class ApplicationInfoResponse(BaseModel):
    name: str
    version: str
    api_prefix: str
    docs_url: str
    redoc_url: str
