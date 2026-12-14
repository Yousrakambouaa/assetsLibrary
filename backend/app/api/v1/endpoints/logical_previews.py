"""Logical preview manifests and immutable derived PNG artifacts."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import JSONResponse, Response

from app.config import settings
from app.services.unity_preview_staging import root_blocker
from app.services.unity_preview_queue import ELIGIBLE, METADATA_REJECTION, cached_unity, previous_static, status as unity_status, worker_online
from app.api.v1.endpoints.discovery import get_record
from app.api.v1.endpoints.previews import Database, SAFE, Storage
from app.services.discovery.service import present
from app.services.logical_preview import PREFIX, request_preview
from app.storage.exceptions import StorageError
from app.models import Package
from app.services.package_previews import progress, schedule

router = APIRouter(tags=["Logical previews"])


@router.get("/logical-assets/{logical_id}/preview")
def logical_preview(logical_id: UUID, session: Database, storage: Storage):
    row, asset, package = get_record(session, logical_id)
    revision = (asset.updated_at, asset.sha256, package.updated_at)
    native = request_preview(storage, row.id, revision, present(row)["kind"])
    result = native
    if (settings.UNITY_PREVIEW_ENABLED and asset.extension.lower() in ELIGIBLE
        and native["status"] in {"pending", "processing"}):
        prior = cached_unity(session, row, asset, package) or previous_static(session, row, asset, package)
        if prior:
            result = {**prior, "unity": {"status": "pending"}}
    if (settings.UNITY_PREVIEW_ENABLED and asset.extension.lower() in ELIGIBLE
        and (native["status"] in {"unsupported", "failed"} or native.get("kind") == "geometry")):
        blocker = native.get("unity_blocker")
        if blocker == METADATA_REJECTION and asset.extension.lower() == ".prefab":
            blocker = root_blocker(storage, asset)
        unity = {"status": "unsupported", "message": blocker} if blocker else unity_status(session, row, asset, package)
        if unity["status"] in {"pending", "processing"} and not worker_online():
            unity = {"status": "failed", "message": "The Unity preview worker is offline."}
        prior = previous_static(session, row, asset, package) if unity["status"] != "completed" else None
        if prior:
            result = {**prior, "unity": unity}
        elif unity["status"] == "completed" or native.get("kind") != "geometry":
            result = {**unity, "provider": "unity"}
        else:
            result = {**native, "unity": unity}
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


@router.post("/logical-assets/{logical_id}/preview")
def retry_preview(logical_id: UUID, session: Database):
    row, asset, package = get_record(session, logical_id)
    if not settings.UNITY_PREVIEW_ENABLED or asset.extension.lower() not in ELIGIBLE:
        raise HTTPException(409, "Unity preview generation is unavailable.")
    return unity_status(session, row, asset, package, retry=True)


@router.get("/logical-preview-artifacts/{digest}/{filename}")
def logical_artifact(
    digest: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    filename: Annotated[str, Path(pattern=r"^[0-9]{1,2}\.(?:png|webp)$")],
    storage: Storage,
):
    try:
        with storage.open(f"{PREFIX}{digest}/{filename}") as stream:
            content = stream.read(4 * 1024 * 1024 + 1)
    except StorageError:
        raise HTTPException(404, "Preview artifact unavailable.") from None
    webp = filename.endswith(".webp")
    valid = content[:4] == b"RIFF" and content[8:12] == b"WEBP" if webp else content.startswith(b"\x89PNG\r\n\x1a\n")
    if len(content) > 4 * 1024 * 1024 or not valid:
        raise HTTPException(404, "Preview artifact unavailable.")
    return Response(content, media_type="image/webp" if webp else "image/png", headers={
        **SAFE, "Cache-Control": "private, max-age=31536000, immutable",
    })


@router.get("/packages/{package_id}/preview-preparation")
def package_preview_progress(package_id: UUID, session: Database):
    if session.get(Package, package_id) is None:
        raise HTTPException(404, "Package not found.")
    return progress(package_id)


@router.post("/packages/{package_id}/preview-preparation", status_code=202)
def prepare_package_previews(package_id: UUID, session: Database):
    package = session.get(Package, package_id)
    if package is None:
        raise HTTPException(404, "Package not found.")
    if package.import_status != "completed":
        raise HTTPException(409, "The package must be indexed first.")
    return schedule(package_id)
