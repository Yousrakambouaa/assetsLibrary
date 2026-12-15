"""Verify source integrity, Unity metadata, and declared compatibility for export plans."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Package, Project
from app.schemas.export import ExportPlanRequest
from app.services.export_planning import ExportPlanError, prepare_export_plan
from app.services.importer.validation import validate_path
from app.services.unity_metadata.extractor import extract_metadata
from app.storage import StorageProvider
from app.storage.exceptions import StorageError


def _issue(kind: str, message: str, **details):
    return {"type": kind, "message": message, **details}


def unity_destination(path: str) -> str:
    """Map package-relative archive paths into a Unity project without rewriting Assets paths."""
    safe = validate_path(path)
    if safe == "Assets" or safe.startswith("Assets/") or safe == "Packages" or safe.startswith("Packages/"):
        return safe
    return validate_path("Assets/" + safe)


def validate_export_plan(session: Session, storage: StorageProvider, request: ExportPlanRequest):
    """Recompute the shared plan and validate every included source byte before writing."""
    plan, integration_job = prepare_export_plan(session, storage, request)
    file_asset_ids = {UUID(file["asset_id"]) for file in plan["files"]}
    assets = {asset.id: asset for asset in session.scalars(
        select(Asset).where(Asset.id.in_(file_asset_ids))
    ).all()} if file_asset_ids else {}

    blocking = list(plan["blocking_issues"])
    warnings = list(plan["warnings"])
    integrity = []
    metadata_by_asset = {}
    guid_owners: dict[str, str] = {}
    sidecars: dict[UUID, dict] = {}
    folder_sidecars = []

    for file in plan["files"]:
        file["archive_path"] = unity_destination(file["path"])
        asset_id = UUID(file["asset_id"])
        asset = assets.get(asset_id)
        try:
            observed_size = storage.get_size(file["storage_key"])
            digest = storage.calculate_sha256(file["storage_key"])
        except StorageError:
            blocking.append(_issue("source_file_unavailable", "A source file could not be read for integrity verification.",
                                   asset_id=str(asset_id), path=file["path"]))
            integrity.append({"path": file["path"], "status": "unavailable"})
            continue
        file["sha256"] = digest
        file["size_bytes"] = observed_size
        integrity.append({"path": file["path"], "size_bytes": observed_size,
                          "sha256": digest, "status": "verified"})
        if file["kind"] in {"asset", "license_asset"} and asset is not None:
            if observed_size != asset.file_size:
                blocking.append(_issue("file_size_mismatch", "Stored asset size differs from the indexed size.",
                                       asset_id=str(asset_id), path=file["path"],
                                       indexed_size=asset.file_size, observed_size=observed_size))
            if asset.sha256 and asset.sha256.casefold() != digest:
                blocking.append(_issue("sha256_mismatch", "Stored asset content differs from its indexed fingerprint.",
                                       asset_id=str(asset_id), path=file["path"],
                                       indexed_sha256=asset.sha256, observed_sha256=digest))
        if file["kind"] == "asset_meta":
            sidecars[asset_id] = file
        elif file["kind"] == "folder_meta":
            folder_sidecars.append(file)

    # Extract sidecar GUIDs with the existing bounded, non-executing Unity metadata parser.
    for asset_id, asset in assets.items():
        expected_key = f"packages/{asset.package_id}/{asset.original_path}.meta"
        sidecar = sidecars.get(asset_id)
        has_sidecar = sidecar is not None
        if not has_sidecar:
            try:
                has_sidecar = storage.exists(expected_key)
            except StorageError:
                blocking.append(_issue("metadata_unavailable", "Unity metadata could not be checked.",
                                       asset_id=str(asset_id), path=asset.original_path + ".meta"))
        result = extract_metadata(storage, expected_key if has_sidecar else None)
        metadata_by_asset[asset_id] = result
        record = {"asset_id": str(asset_id), "path": asset.original_path + ".meta",
                  "status": result.status, "guid": result.guid,
                  "file_format_version": result.file_format_version,
                  "importer_type": result.importer_type, "reason": result.reason}

        if result.status == "malformed":
            blocking.append(_issue("metadata_malformed", "Unity metadata is malformed and cannot be safely exported.",
                                   asset_id=str(asset_id), path=asset.original_path + ".meta",
                                   reason=result.reason))
        elif result.status == "missing":
            allowed_new_guid = request.export_format == "zip" and request.allow_new_unity_guid
            if request.export_format == "unitypackage" or asset.unity_guid or not allowed_new_guid:
                blocking.append(_issue(
                    "metadata_missing", "This asset has no original Unity .meta file. Native Unity packages require its original GUID.",
                    asset_id=str(asset_id), path=asset.original_path + ".meta",
                    policy="ZIP export can proceed only with allow_new_unity_guid=true when no indexed GUID exists."))
            else:
                warnings.append(_issue(
                    "unity_guid_will_be_generated_by_unity",
                    "No GUID is present in ARCA. A Unity project importing this ZIP will assign a new GUID; ARCA does not generate one.",
                    asset_id=str(asset_id), path=asset.original_path))
                record["guid_policy"] = "Unity assigns a new GUID on import; no GUID is written by ARCA."
        else:
            if result.guid is None:
                blocking.append(_issue("metadata_guid_invalid", "Unity metadata does not provide a validated GUID.",
                                       asset_id=str(asset_id), path=asset.original_path + ".meta",
                                       status=result.status, reason=result.reason))
            if asset.unity_guid and result.guid and asset.unity_guid.casefold() != result.guid.casefold():
                blocking.append(_issue("metadata_guid_mismatch", "The original .meta GUID differs from the indexed Unity GUID.",
                                       asset_id=str(asset_id), path=asset.original_path + ".meta",
                                       indexed_guid=asset.unity_guid, metadata_guid=result.guid))
            if result.status == "unsupported":
                warnings.append(_issue("metadata_format_unsupported", "Metadata was preserved, but one or more Unity importer fields are unsupported by ARCA.",
                                       asset_id=str(asset_id), path=asset.original_path + ".meta",
                                       reason=result.reason))
            selected_guid = result.guid or asset.unity_guid
            if selected_guid:
                owner = guid_owners.get(selected_guid.casefold())
                if owner and owner != str(asset_id):
                    blocking.append(_issue("unity_guid_conflict", "Included assets have the same Unity GUID.",
                                           unity_guid=selected_guid, asset_ids=sorted({owner, str(asset_id)})))
                else:
                    guid_owners[selected_guid.casefold()] = str(asset_id)
                for file in plan["files"]:
                    if file["asset_id"] == str(asset_id) and file["kind"] in {"asset", "license_asset", "asset_meta"}:
                        file["unity_guid"] = selected_guid
        metadata_by_asset[asset_id] = result
        plan.setdefault("metadata_validation", []).append(record)

    for file in folder_sidecars:
        result = extract_metadata(storage, file["storage_key"])
        record = {"path": file["path"], "status": result.status, "guid": result.guid,
                  "file_format_version": result.file_format_version, "reason": result.reason}
        plan.setdefault("folder_metadata_validation", []).append(record)
        if result.status == "malformed" or result.guid is None:
            blocking.append(_issue("folder_metadata_invalid", "Folder metadata lacks a valid Unity GUID.",
                                   path=file["path"], reason=result.reason))
        elif result.properties.get("folderAsset") is False:
            blocking.append(_issue("folder_metadata_invalid", "Folder metadata explicitly declares folderAsset: no.",
                                   path=file["path"]))
        elif result.properties.get("folderAsset") is None:
            warnings.append(_issue(
                "legacy_folder_metadata",
                "This original folder .meta has a valid GUID but no folderAsset flag; the original bytes are preserved.",
                path=file["path"],
            ))
            file["unity_guid"] = result.guid
            owner = guid_owners.get(result.guid.casefold())
            if owner:
                blocking.append(_issue("unity_guid_conflict", "A folder and another included Unity object share a GUID.",
                                       unity_guid=result.guid, asset_ids=sorted({owner, file["asset_id"]})))
            else:
                guid_owners[result.guid.casefold()] = file["asset_id"]
        else:
            file["unity_guid"] = result.guid
            owner = guid_owners.get(result.guid.casefold())
            if owner:
                blocking.append(_issue("unity_guid_conflict", "A folder and another included Unity object share a GUID.",
                                       unity_guid=result.guid, asset_ids=sorted({owner, file["asset_id"]})))
            else:
                guid_owners[result.guid.casefold()] = file["asset_id"]

    # A Unity archive path is derived from the original path. Check collisions after
    # the Assets/ prefix is applied as well as before it (notably Assets/Foo vs Foo).
    destinations: dict[str, dict] = {}
    destination_directories: dict[str, set[str]] = {}
    for file in plan["files"]:
        normalized = file["archive_path"].casefold()
        previous = destinations.get(normalized)
        if previous and previous["storage_key"] != file["storage_key"]:
            blocking.append(_issue("destination_path_conflict",
                "Different source files map to the same Unity archive destination.",
                path=file["archive_path"], asset_ids=sorted({previous["asset_id"], file["asset_id"]})))
        else:
            destinations[normalized] = file
        parts = normalized.split("/")
        for index in range(1, len(parts)):
            destination_directories.setdefault("/".join(parts[:index]), set()).add(file["asset_id"])
        if normalized in destination_directories:
            blocking.append(_issue("destination_file_directory_conflict",
                "A destination file path is also required as a Unity folder.",
                path=file["archive_path"], asset_ids=sorted(destination_directories[normalized] | {file["asset_id"]})))
    for path, owners in destination_directories.items():
        file = destinations.get(path)
        if file:
            blocking.append(_issue("destination_file_directory_conflict",
                "A destination file path is also required as a Unity folder.",
                path=file["archive_path"], asset_ids=sorted(owners | {file["asset_id"]})))

    for entry in (*plan["selected_assets"], *plan["required_dependencies"]):
        result = metadata_by_asset.get(UUID(entry["asset_id"]))
        entry["metadata_status"] = result.status if result else "missing"
        entry["metadata_guid"] = result.guid if result else None
        if result and entry.get("unity_guid") is None:
            entry["unity_guid"] = result.guid

    # Provide compatibility evidence when a destination Unity version/pipeline was declared.
    package_ids = {asset.package_id for asset in assets.values()}
    packages = session.scalars(select(Package).where(Package.id.in_(package_ids))).all() if package_ids else []
    project_ids = {package.project_id for package in packages if package.project_id}
    projects = session.scalars(select(Project).where(Project.id.in_(project_ids))).all() if project_ids else []
    sources = [{"project_id": str(project.id), "name": project.name,
                "unity_version": project.unity_version, "render_pipeline": project.render_pipeline}
               for project in projects]
    plan["source_compatibility"] = sources
    known_versions = {row["unity_version"] for row in sources if row["unity_version"]}
    known_pipelines = {row["render_pipeline"] for row in sources if row["render_pipeline"]}
    if len(known_versions) > 1:
        warnings.append(_issue("mixed_source_unity_versions", "Included assets originate from projects using different Unity versions.",
                                versions=sorted(known_versions)))
    if len(known_pipelines) > 1:
        warnings.append(_issue("mixed_source_render_pipelines", "Included assets originate from projects using different render pipelines.",
                                render_pipelines=sorted(known_pipelines)))
    if request.target_unity_version:
        for source_version in sorted(known_versions):
            if source_version.split(".")[:2] != request.target_unity_version.split(".")[:2]:
                warnings.append(_issue("unity_version_compatibility_unverified",
                    "Source and requested target Unity versions differ; editor compatibility has not been tested.",
                    source_version=source_version, target_version=request.target_unity_version))
    else:
        warnings.append(_issue("target_unity_version_not_assessed",
                               "No target Unity version was provided; version compatibility is not assessed."))
    if request.target_render_pipeline:
        for source_pipeline in sorted(known_pipelines):
            if source_pipeline.casefold() != request.target_render_pipeline.casefold():
                warnings.append(_issue("render_pipeline_compatibility_unverified",
                    "Source and requested target render pipelines differ; shader/material compatibility has not been tested.",
                    source_pipeline=source_pipeline, target_pipeline=request.target_render_pipeline))
    elif known_pipelines:
        warnings.append(_issue("target_render_pipeline_not_assessed",
                               "No target render pipeline was provided; pipeline compatibility is not assessed.",
                               source_pipelines=sorted(known_pipelines)))
    else:
        warnings.append(_issue("source_render_pipeline_unknown",
                               "Source render pipeline information is unavailable."))

    external = plan.get("known_external_package_requirements", {}).get("by_project", {})
    if any(info.get("declarations") for info in external.values()):
        warnings.append(_issue("external_package_declarations", "The source project declares external Unity packages. Their selection-specific requirements are not fully known.",
                               projects=external))

    file_integrity_failed = any(row["status"] == "unavailable" for row in integrity) or any(
        issue["type"] in {"source_file_missing", "source_file_unavailable", "file_size_mismatch", "sha256_mismatch"}
        for issue in blocking
    )
    plan["file_integrity"] = {"status": "failed" if file_integrity_failed else "verified", "files": integrity}
    plan["blocking_issues"] = blocking
    plan["warnings"] = warnings
    plan["ready_for_packaging"] = not blocking
    plan["status"] = "blocked" if blocking else "prepared_with_warnings" if warnings else "prepared"
    plan["compatibility_assessment"] = "not_assessed" if warnings or plan.get("dependency_coverage") else "assessed"
    plan["identity_policy"] = (
        "Existing .meta bytes and GUIDs are preserved. For ZIP only, explicit allow_new_unity_guid consent "
        "permits missing metadata; Unity generates the new GUID on import. ARCA never invents or silently replaces a GUID."
    )
    plan["validation"] = {
        "blocking_error_count": len(blocking), "warning_count": len(warnings),
        "source_integrity": plan["file_integrity"]["status"],
        "metadata": plan.get("metadata_validation", []),
        "folder_metadata": plan.get("folder_metadata_validation", []),
    }
    if integration_job:
        integration_job.status = "blocked" if blocking else "prepared"
        integration_job.integration_plan = plan
    return plan, integration_job
