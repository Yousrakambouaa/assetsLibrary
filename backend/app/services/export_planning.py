"""Build non-destructive, dependency-aware Unity export plans."""

import unicodedata
from collections import Counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, AssetDiscovery, Category, IntegrationItem, IntegrationJob, Package, Project
from app.services.discovery.membership import assembled_files
from app.services.importer.validation import validate_path
from app.storage import StorageProvider
from app.storage.exceptions import StorageError

MAX_PLAN_ASSETS = 5_000
MAX_PLAN_REFERENCES = 10_000
MAX_PLAN_FILES = 20_000


class ExportPlanError(ValueError):
    """An export selection or destination cannot be prepared safely."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _safe_relative(path: str) -> str:
    try:
        return validate_path(path)
    except Exception as exc:
        raise ExportPlanError("An asset has an unsafe original path; export preparation stopped.", 409) from exc


def _asset_rows(session: Session, asset_ids: set[UUID]):
    if not asset_ids:
        return {}
    rows = session.execute(
        select(Asset, Package, Project, Category)
        .join(Package, Package.id == Asset.package_id)
        .outerjoin(Project, Project.id == Package.project_id)
        .join(Category, Category.id == Asset.category_id)
        .where(Asset.id.in_(asset_ids))
    ).all()
    return {asset.id: (asset, package, project, category) for asset, package, project, category in rows}


def prepare_export_plan(session: Session, storage: StorageProvider, request) -> tuple[dict, IntegrationJob | None]:
    selected: dict[UUID, dict] = {}
    root_ids: set[UUID] = set()

    logical_rows = session.execute(
        select(AssetDiscovery, Asset.id)
        .join(Asset, Asset.id == AssetDiscovery.entry_id)
        .where(AssetDiscovery.id.in_(request.logical_asset_ids))
    ).all() if request.logical_asset_ids else []
    found_logical = {row.id for row, _ in logical_rows}
    if found_logical != set(request.logical_asset_ids):
        raise ExportPlanError("One or more logical assets were not found.", 404)
    for row, entry_id in logical_rows:
        selected[entry_id] = {"selection_type": "logical_asset", "selection_id": str(row.id),
                              "name": row.name, "kind": row.kind, "role": row.role}
        root_ids.add(entry_id)

    physical = session.scalars(select(Asset).where(Asset.id.in_(request.asset_ids))).all() if request.asset_ids else []
    if len(physical) != len(request.asset_ids):
        raise ExportPlanError("One or more physical assets were not found.", 404)
    for asset in physical:
        selected.setdefault(asset.id, {"selection_type": "physical_asset", "selection_id": str(asset.id),
                                       "name": asset.name})
        root_ids.add(asset.id)

    contexts = _asset_rows(session, root_ids)
    if len(contexts) != len(root_ids):
        raise ExportPlanError("A selected asset no longer has valid package provenance.", 409)

    target = None
    if request.target_project_id:
        target = session.get(Project, request.target_project_id)
        if target is None:
            raise ExportPlanError("Target project not found.", 404)
        if target.project_type != "unity_project":
            raise ExportPlanError("Integration target must be a connected Unity project.", 409)

    assembled: dict[UUID, dict] = {}
    coverage_by_root = []
    all_edges: dict[tuple, dict] = {}
    for root_id in sorted(root_ids, key=str):
        files, edges, coverage = assembled_files(session, root_id)
        coverage_by_root.append({"root_asset_id": str(root_id), **coverage})
        for item in files:
            assembled.setdefault(item["id"], item)
        if len(assembled) > MAX_PLAN_ASSETS:
            raise ExportPlanError(f"The selection exceeds the {MAX_PLAN_ASSETS}-asset export plan limit.", 422)
        for edge in edges:
            key = (edge["source_id"], edge["guid"], edge["target_id"], edge["status"])
            all_edges.setdefault(key, {**edge,
                "source_id": str(edge["source_id"]),
                "target_id": str(edge["target_id"]) if edge["target_id"] else None,
                "reference_id": str(edge["reference_id"]) if edge["reference_id"] else None,
            })
            if len(all_edges) > MAX_PLAN_REFERENCES:
                raise ExportPlanError(f"The selection exceeds the {MAX_PLAN_REFERENCES}-reference export plan limit.", 422)

    all_ids = set(assembled)
    asset_rows = _asset_rows(session, all_ids)
    if all_ids - set(asset_rows):
        raise ExportPlanError("A dependency record points to an asset that is no longer available.", 409)

    # Legal documents are relevant package provenance, not ordinary dependencies.
    discovery_rows = session.scalars(select(AssetDiscovery).where(AssetDiscovery.entry_id.in_(all_ids))).all()
    license_docs: dict[UUID, set[UUID]] = {}
    for row in discovery_rows:
        for doc in row.evidence.get("documentation", []):
            if isinstance(doc, dict) and doc.get("kind") == "license" and doc.get("id"):
                try:
                    license_docs.setdefault(UUID(doc["id"]), set()).add(row.entry_id)
                except (ValueError, TypeError):
                    continue
    license_ids = set(license_docs) - all_ids
    license_rows = _asset_rows(session, license_ids)
    if license_ids - set(license_rows):
        license_ids -= set(license_rows)
    asset_rows.update(license_rows)
    file_ids = all_ids | license_ids

    selected_entries = []
    for asset_id in sorted(root_ids, key=str):
        asset, package, project, category = asset_rows[asset_id]
        selected_entries.append({
            **selected[asset_id], "asset_id": str(asset_id), "name": asset.name,
            "original_path": _safe_relative(asset.original_path), "extension": asset.extension,
            "file_size": asset.file_size, "sha256": asset.sha256, "unity_guid": asset.unity_guid,
            "category": {"id": str(category.id), "name": category.name, "slug": category.slug},
            "package": {"id": str(package.id), "name": package.name, "source_type": package.source_type},
            "project": ({"id": str(project.id), "name": project.name,
                         "project_type": project.project_type} if project else None),
        })

    dependency_entries = []
    for asset_id, item in assembled.items():
        if asset_id in root_ids:
            continue
        asset, package, project, category = asset_rows[asset_id]
        dependency_entries.append({
            "asset_id": str(asset_id), "name": asset.name, "category": {"id": str(category.id),
            "name": category.name, "slug": category.slug}, "file_size": asset.file_size,
            "sha256": asset.sha256, "extension": asset.extension,
            "original_path": _safe_relative(asset.original_path), "unity_guid": asset.unity_guid,
            "depth": item["depth"], "relationship": item["relationship"],
            "package": {"id": str(package.id), "name": package.name, "source_type": package.source_type},
            "project": ({"id": str(project.id), "name": project.name,
                         "project_type": project.project_type} if project else None),
        })
    dependency_entries.sort(key=lambda row: (row["depth"], row["original_path"].casefold(), row["asset_id"]))

    license_entries = []
    for license_id in sorted(license_docs, key=str):
        if license_id not in asset_rows:
            continue
        doc_asset, doc_package, _, _ = asset_rows[license_id]
        license_entries.append({
            "asset_id": str(license_id), "path": _safe_relative(doc_asset.original_path),
            "package_id": str(doc_package.id),
            "associated_asset_ids": sorted(str(asset_id) for asset_id in license_docs[license_id]),
            "included": True,
        })

    included_files: dict[tuple[str, str], dict] = {}
    issues: list[dict] = []
    warnings: list[dict] = []
    path_owners: dict[str, tuple[str, str]] = {}
    directory_owners: dict[str, set[str]] = {}
    guid_owners: dict[str, str] = {}

    def add_file(asset_id: UUID, destination: str, key: str, file_kind: str, guid: str | None):
        destination = _safe_relative(destination)
        folded = unicodedata.normalize("NFC", destination).casefold()
        identity = (str(asset_id), key)
        prior = path_owners.get(folded)
        if prior is not None and prior[1] != key:
            issues.append({"type": "destination_path_conflict", "path": destination,
                           "asset_ids": sorted({prior[0], str(asset_id)}),
                           "message": "Different source files map to the same case-insensitive destination path."})
        else:
            path_owners[folded] = identity
        parts = folded.split("/")
        for index in range(1, len(parts)):
            parent = "/".join(parts[:index])
            directory_owners.setdefault(parent, set()).add(str(asset_id))
            ancestor_file = path_owners.get(parent)
            if ancestor_file is not None and ancestor_file[1] != key:
                issues.append({"type": "destination_file_directory_conflict", "path": destination,
                               "asset_ids": sorted({ancestor_file[0], str(asset_id)}),
                               "message": "A source file path is also required as a destination directory."})
        descendants = directory_owners.get(folded, set())
        if descendants and any(owner != str(asset_id) for owner in descendants):
            issues.append({"type": "destination_file_directory_conflict", "path": destination,
                           "asset_ids": sorted(descendants | {str(asset_id)}),
                           "message": "A destination file path is already required as a directory."})
        file_identity = (key, destination)
        if file_identity in included_files:
            return
        if len(included_files) >= MAX_PLAN_FILES:
            raise ExportPlanError(f"The selection exceeds the {MAX_PLAN_FILES}-file export plan limit.", 422)
        try:
            if not storage.exists(key):
                raise StorageError("missing")
            size = storage.get_size(key)
        except StorageError:
            issues.append({"type": "source_file_missing", "asset_id": str(asset_id),
                           "path": destination, "message": "A required source file is missing from storage."})
            return
        _, package, project, _ = asset_rows[asset_id]
        included_files[file_identity] = {
            "asset_id": str(asset_id), "path": destination, "storage_key": key,
            "kind": file_kind, "size_bytes": size, "unity_guid": guid,
            "source_package": {"id": str(package.id), "name": package.name},
            "source_project": ({"id": str(project.id), "name": project.name} if project else None),
        }

    for asset_id in sorted(file_ids, key=str):
        asset, package, _, _ = asset_rows[asset_id]
        path = _safe_relative(asset.original_path)
        expected_key = f"packages/{package.id}/{path}"
        if asset.storage_key != expected_key:
            issues.append({"type": "unsafe_storage_mapping", "asset_id": str(asset_id),
                           "path": path, "message": "Stored source key does not match the asset's package-relative path."})
            continue
        file_kind = "license_asset" if asset_id in license_ids else "asset"
        add_file(asset_id, path, asset.storage_key, file_kind, asset.unity_guid)
        expected_meta_key = expected_key + ".meta"
        if asset.meta_storage_key and asset.meta_storage_key != expected_meta_key:
            issues.append({"type": "unsafe_storage_mapping", "asset_id": str(asset_id),
                           "path": path + ".meta", "message": "Stored metadata key does not match the asset's package-relative path."})
        elif asset.meta_storage_key:
            add_file(asset_id, path + ".meta", expected_meta_key, "asset_meta", asset.unity_guid)
        else:
            # Recover an existing sidecar if an older asset row did not retain the association.
            try:
                if storage.exists(expected_meta_key):
                    add_file(asset_id, path + ".meta", expected_meta_key, "asset_meta", asset.unity_guid)
            except StorageError:
                issues.append({"type": "storage_unavailable", "asset_id": str(asset_id),
                               "path": path + ".meta", "message": "Storage could not be checked safely."})
        # Unity folder metadata is not an indexed asset; include it when present.
        parts = path.split("/")[:-1]
        for depth in range(1, len(parts) + 1):
            folder = "/".join(parts[:depth])
            folder_key = f"packages/{package.id}/{folder}.meta"
            try:
                has_folder_meta = storage.exists(folder_key)
            except StorageError:
                issues.append({"type": "storage_unavailable", "asset_id": str(asset_id),
                               "path": folder + ".meta", "message": "Storage could not be checked safely."})
                break
            if has_folder_meta:
                add_file(asset_id, folder + ".meta", folder_key, "folder_meta", None)
        if asset.unity_guid:
            previous = guid_owners.get(asset.unity_guid.casefold())
            if previous is not None and previous != str(asset_id):
                issues.append({"type": "unity_guid_conflict", "unity_guid": asset.unity_guid,
                               "asset_ids": sorted({previous, str(asset_id)}),
                               "message": "Multiple included assets have the same Unity GUID."})
            else:
                guid_owners[asset.unity_guid.casefold()] = str(asset_id)

    ref_statuses = Counter(edge["status"] for edge in all_edges.values())
    for status in ("missing", "not_indexed", "ambiguous", "unresolved"):
        if ref_statuses[status]:
            issue_type = "missing_dependencies" if status in {"missing", "not_indexed"} else f"{status}_dependencies"
            issues.append({"type": issue_type, "count": ref_statuses[status],
                           "message": f"{ref_statuses[status]} serialized references have {status} targets."})
    if ref_statuses["builtin"]:
        warnings.append({"type": "builtin_references", "count": ref_statuses["builtin"],
                         "message": "Built-in Unity resources are references, not library files."})

    incomplete_roots = []
    for coverage in coverage_by_root:
        if coverage["truncated"] or any(status not in {"scanned", "complete", "not_applicable"}
                                         for status in coverage["scan_statuses"]):
            incomplete_roots.append(coverage["root_asset_id"])
    if incomplete_roots:
        warnings.append({"type": "incomplete_dependency_coverage", "root_asset_ids": incomplete_roots,
                         "message": "Dependency coverage is incomplete or bounded. Binary assets, runtime-loaded resources, dynamic C# references and external packages may be absent."})

    # Package declarations are provenance, not a claim that every declaration is required by the selection.
    project_declarations = {}
    project_ids = {asset_rows[asset_id][2].id for asset_id in all_ids if asset_rows[asset_id][2]}
    projects = session.scalars(select(Project).where(Project.id.in_(project_ids))).all() if project_ids else []
    for project in projects:
        project_declarations[str(project.id)] = {
            "project_name": project.name, "declarations": project.installed_packages or []
        }

    license_info = []
    for asset_id in sorted(all_ids, key=str):
        asset, _, _, _ = asset_rows[asset_id]
        unity = (asset.asset_metadata or {}).get("unity_metadata")
        properties = unity.get("properties") if isinstance(unity, dict) else None
        license_type = properties.get("licenseType") if isinstance(properties, dict) else None
        if isinstance(license_type, str) and license_type.strip():
            license_info.append({"asset_id": str(asset_id), "path": _safe_relative(asset.original_path),
                                 "license_type": license_type, "source": "unity_meta"})
    license_info.extend(license_entries)

    files = sorted(included_files.values(), key=lambda file: (file["path"].casefold(), file["asset_id"], file["kind"]))
    total_size = sum(file["size_bytes"] for file in files)
    ready = not issues
    compatibility = "not_assessed_incomplete_coverage" if incomplete_roots else (
        "not_assessed" if warnings else "not_assessed_serialized_references_only"
    )
    plan = {
        "format": request.export_format,
        "status": "prepared" if ready and not warnings else "prepared_with_warnings" if ready else "blocked",
        "ready_for_packaging": ready,
        "compatibility_assessment": compatibility,
        "target_project": ({"id": str(target.id), "name": target.name} if target else None),
        "selected_assets": selected_entries,
        "required_dependencies": dependency_entries,
        "files": files,
        "file_count": len(files), "estimated_size_bytes": total_size,
        "limits": {"selected_ids": 100, "assets": MAX_PLAN_ASSETS,
                   "references": MAX_PLAN_REFERENCES, "files": MAX_PLAN_FILES},
        "dependency_edges": sorted(all_edges.values(), key=lambda edge: (
            edge["source_id"], edge["guid"], edge["status"], edge["target_id"] or ""
        )),
        "missing_dependencies": [edge for edge in all_edges.values() if edge["status"] in {"missing", "not_indexed"}],
        "ambiguous_dependencies": [edge for edge in all_edges.values() if edge["status"] == "ambiguous"],
        "unresolved_dependencies": [edge for edge in all_edges.values() if edge["status"] == "unresolved"],
        "guid_conflicts": [issue for issue in issues if issue["type"] == "unity_guid_conflict"],
        "destination_path_conflicts": [issue for issue in issues if issue["type"].startswith("destination_")],
        "blocking_issues": issues,
        "warnings": warnings,
        "known_external_package_requirements": {
            "scope": "Source project declarations; not all are proven necessary for this selection.",
            "by_project": project_declarations,
        },
        "license_information": license_info,
        "dependency_coverage": coverage_by_root,
        "dependency_coverage_note": (
            "Observed serialized GUID references only. Binary Unity assets, runtime-loaded resources, "
            "dynamic C# references and external Unity packages are not fully covered. A prepared plan "
            "does not establish Unity integration compatibility."
        ),
        "identity_policy": "Files are grouped by asset identity and destination path. Equal SHA-256 values do not merge different Unity GUIDs or paths.",
    }

    job = None
    if target:
        job = IntegrationJob(target_project_id=target.id, integration_method="export_preparation",
                             status="prepared" if ready else "blocked", integration_plan=plan)
        session.add(job)
        session.flush()
        for file in files:
            action = {"asset": "copy_asset", "license_asset": "copy_license_document", "asset_meta": "copy_meta",
                      "folder_meta": "copy_folder_meta"}[file["kind"]]
            issue = next((issue for issue in issues if issue.get("path") == file["path"]), None)
            session.add(IntegrationItem(
                integration_job_id=job.id, asset_id=UUID(file["asset_id"]),
                destination_path=file["path"], action=action,
                status="blocked" if issue else "prepared",
                conflict_type=issue["type"] if issue else None,
                error_message=issue["message"] if issue else None,
            ))
        plan["plan_id"] = str(job.id)
        job.integration_plan = plan
    return plan, job


def get_export_plan(session: Session, plan_id: UUID) -> dict | None:
    job = session.get(IntegrationJob, plan_id)
    if job is None or job.integration_method != "export_preparation":
        return None
    return {"plan_id": str(job.id), "plan": job.integration_plan}
