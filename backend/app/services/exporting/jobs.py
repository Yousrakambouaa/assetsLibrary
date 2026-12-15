"""Storage-backed export job states, plans, and finished archives."""

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.schemas.export import ExportPlanRequest
from app.services.export_planning import ExportPlanError
from app.services.exporting.validation import validate_export_plan
from app.services.exporting.writer import build_archive
from app.storage import StorageProvider
from app.storage.exceptions import StorageError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _save_json(storage: StorageProvider, key: str, value: dict) -> None:
    import io
    storage.save(key, io.BytesIO(_json_bytes(value)))


def _base(export_id: UUID) -> str:
    return f"exports/jobs/{export_id}"


def _status(storage: StorageProvider, export_id: UUID) -> dict:
    prefix = _base(export_id) + "/status"
    keys = sorted(storage.list_files(prefix))
    if not keys:
        raise FileNotFoundError
    with storage.open(keys[-1]) as source:
        state = json.loads(source.read(64 * 1024 + 1))
    if not isinstance(state, dict):
        raise ValueError("Invalid export state")
    return state


def create_export(session, storage: StorageProvider, request: ExportPlanRequest) -> dict:
    export_id = uuid4()
    base = _base(export_id)
    created = _now()
    plan = None
    try:
        _save_json(storage, f"{base}/status/00_validating.json", {
            "export_id": str(export_id), "status": "validating", "progress_percent": 5,
            "created_at": created, "updated_at": created,
        })
        if request.export_format == "unity_project":
            raise ExportPlanError("Downloadable exports support ZIP and native Unity package formats. Direct project integration is not implemented.", 422)
        plan, _ = validate_export_plan(session, storage, request)
        _save_json(storage, f"{base}/manifest.json", plan)
        if not plan["ready_for_packaging"]:
            state = {
                "export_id": str(export_id), "status": "blocked", "progress_percent": 100,
                "created_at": created, "updated_at": _now(), "completed_at": _now(),
                "format": request.export_format, "file_count": plan["file_count"],
                "estimated_size_bytes": plan["estimated_size_bytes"],
            }
            _save_json(storage, f"{base}/status/90_blocked.json", state)
            return {**state, "validation": plan}
        _save_json(storage, f"{base}/status/20_generating.json", {
            "export_id": str(export_id), "status": "generating", "progress_percent": 35,
            "created_at": created, "updated_at": _now(), "format": request.export_format,
        })
        stream, extension, content_type = build_archive(plan, storage)
        archive_key = f"{base}/output{extension}"
        try:
            storage.save(archive_key, stream)
        finally:
            stream.close()
        output_size = storage.get_size(archive_key)
        state = {
            "export_id": str(export_id), "status": "completed", "progress_percent": 100,
            "created_at": created, "updated_at": _now(), "completed_at": _now(),
            "format": request.export_format, "filename": f"arca-export-{export_id}{extension}",
            "content_type": content_type, "archive_storage_key": archive_key,
            "archive_size_bytes": output_size, "file_count": plan["file_count"],
            "estimated_size_bytes": plan["estimated_size_bytes"],
        }
        _save_json(storage, f"{base}/status/90_completed.json", state)
        return {**state, "validation": plan}
    except ExportPlanError as exc:
        if exc.status == 422:
            status = "failed"
        else:
            status = "failed"
        state = {
            "export_id": str(export_id), "status": status, "progress_percent": 100,
            "created_at": created, "updated_at": _now(), "completed_at": _now(),
            "format": request.export_format,
            "error": str(exc),
        }
        try:
            _save_json(storage, f"{base}/status/90_failed.json", state)
        except StorageError:
            pass
        return {**state, "validation": plan}
    except Exception:
        # Output is published only after the archive is complete. Remove an
        # already-published artifact if any subsequent state write fails.
        output_key = f"{base}/output.zip"
        package_key = f"{base}/output.unitypackage"
        for key in (output_key, package_key):
            try:
                if storage.exists(key):
                    storage.delete(key)
            except StorageError:
                pass
        state = {
            "export_id": str(export_id), "status": "failed", "progress_percent": 100,
            "created_at": created, "updated_at": _now(), "completed_at": _now(),
            "format": request.export_format,
            "error": "Export generation failed safely; source assets were not changed.",
        }
        try:
            _save_json(storage, f"{base}/status/90_failed.json", state)
        except StorageError:
            pass
        return {**state, "validation": plan}


def inspect_export(storage: StorageProvider, export_id: UUID) -> dict | None:
    try:
        state = _status(storage, export_id)
    except (StorageError, FileNotFoundError, ValueError, json.JSONDecodeError):
        return None
    try:
        with storage.open(f"{_base(export_id)}/manifest.json") as source:
            plan = json.loads(source.read(32 * 1024 * 1024 + 1))
    except StorageError:
        plan = None
    except (ValueError, json.JSONDecodeError):
        plan = None
    return {**state, "validation": plan}


def read_manifest(storage: StorageProvider, export_id: UUID) -> dict | None:
    try:
        with storage.open(f"{_base(export_id)}/manifest.json") as source:
            result = json.loads(source.read(32 * 1024 * 1024 + 1))
        return result if isinstance(result, dict) else None
    except (StorageError, ValueError, json.JSONDecodeError):
        return None

