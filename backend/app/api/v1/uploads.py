"""Shared archive upload parsing, limits, lifecycle and public error responses."""

from contextlib import asynccontextmanager

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from python_multipart.exceptions import FormParserError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException

from app.config import settings
from app.core.upload_limits import ArchiveMultipartParser, UploadBodyLimitExceeded
from app.schemas.package import ImportErrorResponse
from app.services.importer.exceptions import ArchiveImportError

ARCHIVE_REQUEST_BODY = {"requestBody": {
    "required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"],
        "properties": {"file": {"type": "string", "format": "binary"}},
    }}},
}}
IMPORT_ERROR_RESPONSES = {code: {"model": ImportErrorResponse} for code in (409, 413, 415, 422, 503)}
IMPORT_ERROR_RESPONSES[413]["description"] = "Upload size, extracted byte count, file count or archive metadata limit exceeded."
IMPORT_ERROR_RESPONSES[503]["description"] = "Storage/database/backend unavailable or a configured server processing timeout exceeded. The import is marked failed and handled writes are cleaned up."


@asynccontextmanager
async def archive_upload(request: Request):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(415, "Use multipart/form-data with one archive file.")
    form = None
    try:
        form = await ArchiveMultipartParser(request.headers, request.stream()).parse()
        file = form.get("file")
        if len(form) != 1 or not isinstance(file, UploadFile):
            raise HTTPException(422, "A single archive file is required in the 'file' field.")
        if file.size is not None and file.size > settings.IMPORT_MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Upload exceeds the configured archive size limit.")
        yield file
    except UploadBodyLimitExceeded:
        raise HTTPException(413, "Upload request exceeds the configured size limit.") from None
    except (MultiPartException, FormParserError):
        raise HTTPException(400, "Invalid multipart upload; supply one archive file and no form fields.") from None
    finally:
        if form is not None:
            await form.close()


def import_error_response(exc: ArchiveImportError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=ImportErrorResponse(detail=exc.message, package_id=exc.package_id).model_dump(mode="json"),
    )
