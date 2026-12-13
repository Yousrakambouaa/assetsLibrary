"""Logical preview manifests and immutable derived PNG artifacts."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import JSONResponse, Response

from app.api.v1.endpoints.discovery import get_record
from app.api.v1.endpoints.previews import Database, SAFE, Storage
from app.services.discovery.service import present
from app.services.logical_preview import PREFIX, request_preview
from app.storage.exceptions import StorageError

router = APIRouter(tags=["Logical previews"])


@router.get("/logical-assets/{logical_id}/preview")
def logical_preview(logical_id: UUID, session: Database, storage: Storage):
    row, asset, package = get_record(session, logical_id)
    revision = (asset.updated_at, asset.sha256, package.updated_at)
    return JSONResponse(
        content=request_preview(storage, row.id, revision, present(row)["kind"]),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/logical-preview-artifacts/{digest}/{filename}")
def logical_artifact(
    digest: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    filename: Annotated[str, Path(pattern=r"^[0-9]{1,2}\.png$")],
    storage: Storage,
):
    try:
        with storage.open(f"{PREFIX}{digest}/{filename}") as stream:
            content = stream.read(4 * 1024 * 1024 + 1)
    except StorageError:
        raise HTTPException(404, "Preview artifact unavailable.") from None
    if len(content) > 4 * 1024 * 1024 or not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(404, "Preview artifact unavailable.")
    return Response(content, media_type="image/png", headers={
        **SAFE, "Cache-Control": "private, max-age=31536000, immutable",
    })
