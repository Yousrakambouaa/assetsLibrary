"""Bounded breadth-first graph traversal and iterative cycle detection."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories import dependencies as repository
from app.schemas.dependencies import (
    DependencyAsset, DependencyCategory, DependencyEdge, DependencyGraph,
    DependencyNode, DependencyPage, DependencyReference,
)
from app.schemas.duplicates import DuplicatePackageInfo, DuplicateProjectInfo


def asset_info(asset) -> DependencyAsset:
    package = asset.package
    project = package.project
    metadata = asset.asset_metadata or {}
    scan = metadata.get("dependency_scan")
    return DependencyAsset(
        id=asset.id, name=asset.name, extension=asset.extension,
        original_path=asset.original_path, unity_guid=asset.unity_guid,
        category=DependencyCategory(id=asset.category.id, name=asset.category.name, slug=asset.category.slug),
        package=DuplicatePackageInfo(id=package.id, name=package.name, source_type=package.source_type,
                                    project=DuplicateProjectInfo(id=project.id, name=project.name,
                                                                 project_type=project.project_type) if project else None),
        scan=scan if isinstance(scan, dict) else {"status": "not_scanned"},
    )


def reference_page(session: Session, asset_id: UUID, offset: int, limit: int, *, reverse: bool = False) -> DependencyPage | None:
    asset = repository.get_asset(session, asset_id)
    if asset is None:
        return None
    rows, total = repository.page(session, asset_id, offset, limit, reverse=reverse)
    ids = {row.source_asset_id for row in rows} | {row.target_asset_id for row in rows if row.target_asset_id}
    identities = {item.id: asset_info(item) for item in repository.get_assets(session, ids)} if ids else {}
    return DependencyPage(
        asset=asset_info(asset), direction="dependents" if reverse else "dependencies",
        items=[DependencyReference(id=row.id, source=identities[row.source_asset_id],
                                   target=identities.get(row.target_asset_id), referenced_guid=row.referenced_guid,
                                   dependency_type=row.dependency_type, resolution_status=row.resolution_status) for row in rows],
        total=total, offset=offset, limit=limit,
    )


def _mark_cycles(nodes: dict[str, DependencyNode], edges: list[DependencyEdge]) -> list[list[str]]:
    """Kosaraju without Python recursion, bounded by the returned graph."""
    adjacency = {key: [] for key, node in nodes.items() if node.kind == "asset"}
    reverse = {key: [] for key in adjacency}
    for edge in edges:
        if edge.source in adjacency and edge.target in adjacency:
            adjacency[edge.source].append(edge.target)
            reverse[edge.target].append(edge.source)
    visited, order = set(), []
    for root in adjacency:
        if root in visited:
            continue
        stack = [(root, False)]
        while stack:
            node, done = stack.pop()
            if done:
                order.append(node)
            elif node not in visited:
                visited.add(node)
                stack.append((node, True))
                stack.extend((target, False) for target in reversed(adjacency[node]) if target not in visited)
    component, cycles = {}, []
    for root in reversed(order):
        if root in component:
            continue
        members, stack = [], [root]
        while stack:
            node = stack.pop()
            if node in component:
                continue
            component[node] = root
            members.append(node)
            stack.extend(reverse[node])
        if len(members) > 1 or root in adjacency[root]:
            cycles.append(sorted(members))
    cyclic_roots = {component[members[0]] for members in cycles}
    for edge in edges:
        edge.cyclic = (edge.source in component and edge.target in component
                       and component[edge.source] == component[edge.target]
                       and component[edge.source] in cyclic_roots)
    return sorted(cycles)


def dependency_graph(session: Session, asset_id: UUID, *, max_depth: int, max_nodes: int, max_edges: int) -> DependencyGraph | None:
    asset = repository.get_asset(session, asset_id)
    if asset is None:
        return None
    root = str(asset_id)
    nodes = {root: DependencyNode(id=root, kind="asset", asset=asset_info(asset), depth=0)}
    edges: list[DependencyEdge] = []
    visited = {asset_id}
    frontier = [asset_id]
    reached = set()
    for depth in range(max_depth):
        if not frontier:
            break
        remaining = max_edges - len(edges)
        rows = repository.frontier(session, frontier, remaining + 1)
        if len(rows) > remaining:
            rows = rows[:remaining]
            reached.add("edges")
        target_ids = list(dict.fromkeys(row.target_asset_id for row in rows
                                       if row.target_asset_id and row.target_asset_id not in visited))
        target_ids = target_ids[:max_nodes - len(nodes)]
        # Hydrate no more assets than the remaining node budget, even for
        # high fan-out. All edges still point at nodes actually returned.
        targets = {item.id: item for item in repository.get_assets(session, target_ids)} if target_ids else {}
        following = []
        for row in rows:
            target_id = row.target_asset_id
            if target_id is not None and target_id in visited:
                key = str(target_id)
            elif target_id is not None and target_id in targets:
                key = str(target_id)
                if len(nodes) >= max_nodes:
                    reached.add("nodes")
                    continue
                nodes[key] = DependencyNode(id=key, kind="asset", asset=asset_info(targets[target_id]), depth=depth + 1)
                visited.add(target_id)
                following.append(target_id)
            elif target_id is not None:
                reached.add("nodes")
                continue
            else:
                source_node = nodes[str(row.source_asset_id)]
                key = f"reference:{source_node.asset.package.id}:{row.referenced_guid}:{row.resolution_status}"
                if key not in nodes:
                    if len(nodes) >= max_nodes:
                        reached.add("nodes")
                        continue
                    nodes[key] = DependencyNode(id=key, kind="reference", referenced_guid=row.referenced_guid,
                                                resolution_status=row.resolution_status, depth=depth + 1)
            edges.append(DependencyEdge(id=str(row.id), source=str(row.source_asset_id), target=key,
                                        referenced_guid=row.referenced_guid, dependency_type=row.dependency_type,
                                        resolution_status=row.resolution_status))
        frontier = following
        if "edges" in reached:
            break
    if frontier and "edges" not in reached and repository.has_outgoing(session, frontier):
        reached.add("depth")
    cycles = _mark_cycles(nodes, edges)
    return DependencyGraph(root_asset_id=asset_id, nodes=list(nodes.values()), edges=edges,
                           cycles=cycles, cycle_detected=bool(cycles), truncated=bool(reached),
                           limits_reached=sorted(reached), max_depth=max_depth, max_nodes=max_nodes, max_edges=max_edges)
