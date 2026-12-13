"""Read physical membership from the current dependency index, without copying files."""

from collections import Counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, AssetDiscovery, Dependency
from app.services.discovery.service import analysis_metadata

MAX_DEPTH = 16
MAX_FILES = 500
MAX_EDGES = 4000


def physical_info(asset: Asset) -> dict:
    return {
        "id": asset.id, "name": asset.name, "original_path": asset.original_path,
        "extension": asset.extension, "file_size": asset.file_size, "package_id": asset.package_id,
        "unity_guid": asset.unity_guid, "sha256": asset.sha256,
        "dependency_scan": analysis_metadata(asset, "dependency_scan").get("status", "not_scanned"),
    }


def assembled_files(session: Session, root_id: UUID):
    visited = {root_id: 0}
    frontier = [root_id]
    edges = []
    reached = set()
    used_supplemental = False
    omitted_sources = set()
    for depth in range(MAX_DEPTH + 1):
        if not frontier or "edges" in reached:
            break
        capacity = MAX_EDGES - len(edges)
        indexed = session.scalars(select(Dependency).where(Dependency.source_asset_id.in_(frontier))
                                  .order_by(Dependency.source_asset_id, Dependency.id).limit(capacity + 1)).all()
        derived = session.execute(select(AssetDiscovery.entry_id, AssetDiscovery.evidence)
                                  .where(AssetDiscovery.entry_id.in_(frontier)).order_by(AssetDiscovery.entry_id)).all()
        if depth == MAX_DEPTH:
            if indexed or any(evidence.get("supplemental_references") for _, evidence in derived):
                reached.add("depth")
            break
        if len(indexed) > capacity:
            reached.add("edges")
        indexed_guids = {(row.source_asset_id, row.referenced_guid) for row in indexed}
        # Supplementary matches are derived as of the most recent refresh.
        pending = [(row.source_asset_id, row.target_asset_id, row.referenced_guid, row.resolution_status,
                    row.dependency_type, "indexed", row.id) for row in indexed[:capacity]]
        for source, evidence in derived:
            if evidence.get("references_bounded"):
                omitted_sources.add(source)
            for item in evidence.get("supplemental_references", ()):
                if (source, item["guid"]) in indexed_guids:
                    continue
                if len(pending) >= capacity:
                    reached.add("edges")
                    break
                target = UUID(item["target_id"]) if item["target_id"] else None
                pending.append((source, target, item["guid"], item["status"], item["field"], "discovery", None))
        following = []
        for source, target, guid, status, reference_type, origin, reference_id in pending:
            if origin == "discovery":
                used_supplemental = True
            edges.append({
                "reference_id": reference_id, "source_id": source, "target_id": target,
                "guid": guid, "status": status, "type": reference_type, "origin": origin,
            })
            if target is not None and status == "resolved" and target not in visited:
                if len(visited) >= MAX_FILES:
                    reached.add("files")
                    continue
                visited[target] = depth + 1
                following.append(target)
        frontier = following

    related = {item.id: item for item in session.scalars(select(Asset).where(Asset.id.in_(visited)))}
    absent = visited.keys() - related.keys()
    if absent:
        reached.add("stale_discovery")
    if omitted_sources:
        reached.add("supplemental_references")
    files = []
    for asset_id, depth in visited.items():
        if asset_id in related:
            role = "entry" if depth == 0 else "direct_dependency" if depth == 1 else "transitive_dependency"
            files.append({**physical_info(related[asset_id]), "depth": depth, "relationship": role})
    return files, edges, {
        "file_total": len(files), "reference_total": len(edges),
        "resolution_statuses": dict(Counter(edge["status"] for edge in edges)),
        "scan_statuses": dict(Counter(item["dependency_scan"] for item in files)),
        "supplemental": used_supplemental, "truncated": bool(reached), "limits_reached": sorted(reached),
        "limits": {"depth": MAX_DEPTH, "files": MAX_FILES, "edges": MAX_EDGES},
        "coverage_note": "Observed serialized references only. Supplemental matches are package-local snapshots. Binary, runtime and external references may be absent. Resolution does not establish integration readiness.",
    }
