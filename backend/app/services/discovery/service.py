"""Discover and atomically refresh reusable entries for an existing package."""

import time
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, AssetDiscovery, Dependency, Package
from app.services.asset_preview import format_for
from app.services.dependencies.parser import BUILTIN_GUIDS
from app.services.discovery.classify import (
    DOCUMENTATION, INDEPENDENT, PRIMARY, SUPPORTING, classify,
    inspectable_signature,
)
from app.services.discovery.structure import SCAN_BYTES, STRUCTURED, Structure, inspect_serialized
from app.storage import StorageError, StorageProvider

RULE_VERSION = 1
PRESENTED = (PRIMARY, INDEPENDENT)
MAX_PACKAGE_FILES = 20_000
MAX_SCANNED_BYTES = 512 * 1024 * 1024
MAX_PACKAGE_REFERENCES = 300_000


class DiscoveryError(ValueError):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def logical_id(asset_id: UUID) -> UUID:
    return uuid5(NAMESPACE_URL, f"arca:logical-asset:{asset_id}")


def analysis_metadata(asset: Asset, namespace: str) -> dict:
    value = asset.asset_metadata.get(namespace)
    return value if isinstance(value, dict) else {}


def read_evidence(asset: Asset, storage: StorageProvider, remaining: int):
    if not asset.storage_key.startswith(f"packages/{asset.package_id}/"):
        return Structure("unavailable"), b"", 0
    extension = asset.extension.lower()
    limit = min(remaining, SCAN_BYTES if extension in STRUCTURED else 32 * 1024)
    if limit <= 0:
        return Structure("bounded"), b"", 0
    try:
        with storage.open(asset.storage_key) as source:
            raw = source.read(limit + 1)
    except (StorageError, OSError):
        return Structure("unavailable"), b"", 0
    bounded = len(raw) > limit
    return (
        inspect_serialized(raw[:limit], prefix=bounded) if extension in STRUCTURED else Structure(),
        raw[:32 * 1024],
        len(raw),
    )


def present(record: AssetDiscovery) -> dict:
    manual = record.manual_override or {}
    return {key: manual.get(key, getattr(record, key)) for key in ("name", "role", "kind", "confidence")}


def discover(session: Session, package_id: UUID, storage: StorageProvider) -> dict:
    started = time.monotonic()
    package = session.scalar(select(Package).where(Package.id == package_id).with_for_update())
    if package is None:
        raise DiscoveryError("Package not found.", 404)
    if package.import_status != "completed":
        raise DiscoveryError("Only completed imports can be discovered.")
    files = session.scalars(select(Asset).where(Asset.package_id == package_id)
                            .order_by(Asset.original_path, Asset.id).limit(MAX_PACKAGE_FILES + 1)).all()
    if len(files) > MAX_PACKAGE_FILES:
        raise DiscoveryError("The package exceeds the discovery file limit.", 413)
    by_id = {asset.id: asset for asset in files}
    source_guids = defaultdict(list)
    for asset in files:
        if asset.unity_guid:
            source_guids[asset.unity_guid.lower()].append(asset.id)
    rows = session.scalars(select(Dependency).join(Asset, Asset.id == Dependency.source_asset_id)
                           .where(Asset.package_id == package_id)
                           .order_by(Dependency.id).limit(MAX_PACKAGE_REFERENCES + 1)).all()
    if len(rows) > MAX_PACKAGE_REFERENCES:
        raise DiscoveryError("The package exceeds the discovery reference limit.", 413)
    outgoing = defaultdict(dict)
    for row in rows:
        if row.resolution_status == "resolved":
            outgoing[row.source_asset_id][row.referenced_guid] = row.target_asset_id
        else:
            outgoing[row.source_asset_id].setdefault(row.referenced_guid, None)
    incoming = defaultdict(set)
    for row in session.execute(select(Dependency.target_asset_id, Dependency.source_asset_id)
                               .join(Asset, Asset.id == Dependency.target_asset_id)
                               .where(Asset.package_id == package_id, Dependency.resolution_status == "resolved")
                               .distinct().limit(MAX_PACKAGE_REFERENCES + 1)):
        incoming[row[0]].add(row[1])
    if sum(map(len, incoming.values())) > MAX_PACKAGE_REFERENCES:
        raise DiscoveryError("The package exceeds the incoming reference limit.", 413)

    structures, supplements = {}, {}
    scanned = 0
    for asset in files:
        structure, prefix, size = read_evidence(asset, storage, MAX_SCANNED_BYTES - scanned)
        scanned += size
        structures[asset.id] = (structure, prefix)
        bindings = []
        for guid in sorted(structure.reference_guids | structure.prefab_guids | structure.script_guids):
            if guid in outgoing[asset.id]:
                continue
            candidates = source_guids.get(guid, [])
            target = candidates[0] if len(candidates) == 1 and guid not in BUILTIN_GUIDS else None
            status = ("builtin" if guid in BUILTIN_GUIDS else "resolved" if target
                      else "ambiguous" if candidates else "not_indexed")
            field = ("source_prefab" if guid in structure.prefab_guids
                     else "script_binding" if guid in structure.script_guids else "serialized_pointer")
            bindings.append({"guid": guid, "target_id": str(target) if target else None,
                             "status": status, "field": field})
            if target:
                incoming[target].add(asset.id)
        supplements[asset.id] = bindings

    def resolve(asset_id, guid):
        if guid in outgoing[asset_id]:
            return outgoing[asset_id][guid]
        for binding in supplements[asset_id]:
            if binding["guid"] == guid and binding["target_id"]:
                return UUID(binding["target_id"])
        return None

    first_pass = {}
    script_names = {}
    for asset in files:
        structure, prefix = structures[asset.id]
        scripts = [by_id.get(resolve(asset.id, guid)) for guid in sorted(structure.data_scripts)]
        script_names[asset.id] = sorted({script.name for script in scripts if script and script.extension.lower() == ".cs"})
        first_pass[asset.id] = classify(asset, structure, prefix, len(incoming[asset.id]), script_names[asset.id])

    docs = defaultdict(list)
    for asset in files:
        if first_pass[asset.id][0] == DOCUMENTATION:
            docs[PurePosixPath(asset.original_path).parent].append(asset)

    existing = {record.entry_id: record for record in session.scalars(
        select(AssetDiscovery).where(AssetDiscovery.package_id == package_id)
    )}
    roles, kinds, coverage = Counter(), Counter(), Counter()
    for asset in files:
        structure, prefix = structures[asset.id]
        classified = first_pass[asset.id]
        if structure.prefab_guids and classified[0] not in PRESENTED and asset.extension.lower() == ".prefab":
            bases = {first_pass[target][1] for guid in structure.prefab_guids
                     if (target := resolve(asset.id, guid)) in first_pass and first_pass[target][0] in PRESENTED}
            # Multiple different entry types do not imply a single purpose.
            if len(bases) == 1 and structure.components["PrefabInstance"] == 1:
                classified = classify(asset, structure, prefix, len(incoming[asset.id]), script_names[asset.id],
                                      inherited=(PRIMARY, next(iter(bases))))
        role, kind, confidence, reason, name = classified
        roots = PurePosixPath(asset.original_path).parents
        document_refs = [
            {"id": str(document.id), "path": document.original_path, "kind": first_pass[document.id][1],
             "association": "ancestor_document"}
            for root in roots for document in docs.get(root, ()) if document.id != asset.id
        ][:12]
        scan = analysis_metadata(asset, "dependency_scan").get("status", "not_scanned")
        fmt = format_for(asset.extension.lower())
        evidence = {
            "version": RULE_VERSION, "rule": reason, "structure": structure.status,
            "components": dict(sorted(structure.components.items())),
            "owned_components": dict(sorted(structure.owned_components.items())),
            "root_names": structure.root_names, "root_components": dict(sorted(structure.root_components.items())), "data_scripts": script_names[asset.id],
            "prefab_source_guids": sorted(structure.prefab_guids),
            "incoming_sources": len(incoming[asset.id]), "dependency_scan": scan,
            "supplemental_references": supplements[asset.id], "references_bounded": structure.references_bounded,
            "importer": analysis_metadata(asset, "unity_metadata").get("importer_type"),
            "preview": {"kind": fmt.kind if fmt else None, "status": "check_required" if fmt else "unsupported",
                        "capability_url": f"/api/v1/assets/{asset.id}/preview" if fmt else None},
            "documentation": document_refs,
        }
        record = existing.get(asset.id)
        if record is None:
            record = AssetDiscovery(id=logical_id(asset.id), entry_id=asset.id, package_id=package_id)
            session.add(record)
        record.role, record.kind, record.confidence, record.name, record.evidence = role, kind, confidence, name, evidence
        effective = present(record)
        roles[effective["role"]] += 1
        if effective["role"] in PRESENTED:
            kinds[effective["kind"]] += 1
        coverage[scan] += 1
    session.flush()
    files_after = session.scalar(select(func.count()).select_from(Asset).where(Asset.package_id == package_id))
    return {
        "package_id": package_id, "physical_files_before": len(files), "physical_files_after": files_after,
        "logical_candidates": sum(kinds.values()), "roles": dict(roles), "candidate_kinds": dict(kinds),
        "shared_resources": sum(len(sources) > 1 for sources in incoming.values()),
        "dependency_scan_statuses": dict(coverage), "duration_ms": round((time.monotonic() - started) * 1000),
    }
