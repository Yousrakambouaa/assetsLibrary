"""Read-only preview endpoints addressed exclusively by indexed asset UUIDs."""

from functools import lru_cache
from io import BytesIO
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.repositories.assets import get
from app.services.asset_preview import byte_range, format_for, matches_signature, text_prefix
from app.services.fbx_preview import validate_fbx
from app.storage.base import StorageProvider
from app.storage.exceptions import StorageError
from app.storage.factory import get_storage_provider

router = APIRouter(tags=["Asset previews"])
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]
SAFE = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "sandbox; default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "cross-origin",
    "Referrer-Policy": "no-referrer",
}


def lookup(session, asset_id):
    try:
        asset = get(session, asset_id)
    except SQLAlchemyError:
        raise HTTPException(503, "Asset database is unavailable.") from None
    if asset is None:
        raise HTTPException(404, "Asset not found.")
    return asset


def stored_size(asset, storage):
    # Sidecars, archives, and files associated with another package are outside this API.
    if not asset.storage_key.startswith(f"packages/{asset.package_id}/"):
        raise ValueError("Content outside package")
    size = storage.get_size(asset.storage_key)
    if size != asset.file_size:
        raise ValueError("Indexed size differs")
    return size


def image_info(source, extension):
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
    image = Image.open(source, formats=[formats[extension]])
    if not image.width or not image.height or image.width * image.height > settings.PREVIEW_MAX_IMAGE_PIXELS:
        image.close()
        raise OverflowError("Pixel limit")
    return image


def inspect(asset, storage):
    extension = asset.extension.lower()
    fmt = format_for(extension)
    try:
        size = stored_size(asset, storage)
    except (StorageError, ValueError):
        return {"status": "unavailable", "kind": None, "message": "The indexed file is unavailable in managed storage."}
    if fmt is None:
        return {"status": "unsupported", "kind": None, "message": "This file format has no preview."}

    limit = settings.PREVIEW_MAX_FILE_BYTES
    if fmt.kind == "image":
        limit = min(limit, settings.PREVIEW_MAX_IMAGE_BYTES)
    elif fmt.kind in {"model", "font"}:
        limit = min(limit, settings.PREVIEW_MAX_MODEL_BYTES, 8 * 1024 * 1024)
    if size > limit and fmt.kind not in {"text", "unity"}:
        return {"status": "oversized", "kind": fmt.kind, "message": "The file exceeds the configured preview size limit."}

    result = {"status": "available", "kind": fmt.kind, "size": size}
    try:
        with storage.open(asset.storage_key) as source:
            if fmt.kind in {"text", "unity"}:
                value = text_prefix(source, size)
                result["source"] = value
                result["truncated"] = size > min(settings.PREVIEW_MAX_TEXT_BYTES, 1024 * 1024)
                if fmt.kind == "unity" and not value.lstrip().startswith(("%YAML", "--- !u!")):
                    return {"status": "unsupported", "kind": "unity", "message": "This Unity asset is not recognized as text serialization."}
                if result["truncated"]:
                    result.update(status="limited", message="Only the beginning of this file is shown.")
            elif fmt.kind == "image":
                with image_info(source, extension) as image:
                    result.update(width=image.width, height=image.height)
                    image.verify()
            elif extension == ".fbx":
                validate_fbx(source.read(limit + 1))
            elif not matches_signature(extension, source.read(32 * 1024)):
                raise ValueError("Format signature mismatch")
            if fmt.kind in {"audio", "model", "font"}:
                result.update(status="limited", message={
                    "audio": "Playback depends on the browser’s codec support.",
                    "font": "The browser validates the font before displaying it.",
                    "model": "Geometry preview with neutral materials. External resources and Unity rendering are outside this preview.",
                }[fmt.kind])
    except (OverflowError, Image.DecompressionBombError):
        return {"status": "oversized", "kind": fmt.kind, "message": "The image exceeds the preview pixel limit."}
    except (OSError, ValueError, SyntaxError, StorageError, UnidentifiedImageError):
        return {"status": "invalid", "kind": fmt.kind, "message": "The file could not be validated for preview."}
    return result


@router.get("/assets/{asset_id}/preview")
def preview(asset_id: UUID, session: Database, storage: Storage):
    return inspect(lookup(session, asset_id), storage)


def stream_bytes(storage, key, start, length):
    with storage.open(key) as source:
        if start:
            source.seek(start)
        while length:
            chunk = source.read(min(length, 64 * 1024))
            if not chunk:
                break
            length -= len(chunk)
            yield chunk


@router.get("/assets/{asset_id}/content")
def content(asset_id: UUID, request: Request, session: Database, storage: Storage):
    asset = lookup(session, asset_id)
    capability = inspect(asset, storage)
    if capability["status"] not in {"available", "limited"}:
        statuses = {"unavailable": 404, "unsupported": 415, "oversized": 413, "invalid": 422}
        raise HTTPException(statuses[capability["status"]], capability["message"])
    fmt = format_for(asset.extension.lower())
    assert fmt is not None
    headers = {**SAFE, "Cache-Control": "private, no-store"}
    if fmt.kind in {"text", "unity"}:
        return Response(capability["source"], media_type="text/plain", headers=headers)

    size = capability["size"]
    start, end, status = 0, size - 1, 200
    headers["Accept-Ranges"] = "bytes"
    value = request.headers.get("range")
    if value:
        try:
            start, end = byte_range(value, size)
        except ValueError:
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(end - start + 1)
    if fmt.kind == "model":
        headers["Content-Disposition"] = "attachment"
    return StreamingResponse(stream_bytes(storage, asset.storage_key, start, end - start + 1),
                             status_code=status, media_type=fmt.mime, headers=headers)


@lru_cache(maxsize=128)
def thumbnail_bytes(storage, key, revision, extension):
    with storage.open(key) as source, image_info(source, extension) as image:
        image.thumbnail((256, 256))
        output = BytesIO()
        image.convert("RGBA").save(output, format="PNG")
        return output.getvalue()


@router.get("/assets/{asset_id}/thumbnail")
def thumbnail(asset_id: UUID, session: Database, storage: Storage):
    asset = lookup(session, asset_id)
    extension = asset.extension.lower()
    fmt = format_for(extension)
    if fmt is None or fmt.kind != "image":
        raise HTTPException(415, "This format has no thumbnail.")
    try:
        size = stored_size(asset, storage)
        if size > min(settings.PREVIEW_MAX_IMAGE_BYTES, settings.PREVIEW_MAX_FILE_BYTES):
            raise HTTPException(413, "The thumbnail source is too large.")
        result = thumbnail_bytes(storage, asset.storage_key, (asset.updated_at, asset.sha256, size), extension)
    except (StorageError, ValueError, OSError, SyntaxError, OverflowError, Image.DecompressionBombError):
        raise HTTPException(404, "Thumbnail unavailable.") from None
    return Response(result, media_type="image/png", headers={**SAFE, "Cache-Control": "private, max-age=300"})
