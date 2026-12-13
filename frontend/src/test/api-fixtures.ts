/** Test-only data. The running application never imports this module. */
import { vi } from 'vitest';
import type {
  Asset,
  AssetSearchItem,
  Category,
  Package,
  Project,
  DependencyAsset,
  DependencyGraph,
  AssetFacets,
  AssetSearchPage,
} from '@/types/api';
export const category: Category = {
  id: '10000000-0000-4000-8000-000000000001',
  name: 'Scripts',
  slug: 'scripts',
  description: null,
  icon: null,
  parent_id: null,
};
export const itemPackage: Package = {
  id: '20000000-0000-4000-8000-000000000001',
  project_id: null,
  name: 'Test package',
  description: null,
  version: null,
  source_type: 'zip',
  original_filename: 'test.zip',
  storage_key: 'archives/test/test.zip',
  import_status: 'completed',
  total_assets: 2,
  created_at: '2026-12-11T10:00:00Z',
  updated_at: '2026-12-11T10:00:00Z',
};
export const project: Project = {
  id: '30000000-0000-4000-8000-000000000001',
  name: 'Test project',
  project_type: 'archived_game',
  description: null,
  local_path: null,
  unity_version: '2022.3.1f1',
  render_pipeline: null,
  installed_packages: [],
  created_at: itemPackage.created_at,
  updated_at: itemPackage.updated_at,
  packages: [itemPackage],
};
export const asset: Asset = {
  id: '40000000-0000-4000-8000-000000000001',
  package_id: itemPackage.id,
  category_id: category.id,
  category,
  name: 'Player.cs',
  extension: '.cs',
  original_path: 'Assets/Scripts/Player.cs',
  storage_key: 'packages/test/Assets/Scripts/Player.cs',
  meta_storage_key: null,
  file_size: 42,
  unity_guid: null,
  sha256: 'a'.repeat(64),
  metadata: { unity_metadata: { status: 'missing' }, note: 'Keep this annotation' },
  created_at: itemPackage.created_at,
  updated_at: itemPackage.updated_at,
};
export const searchAsset: AssetSearchItem = {
  id: asset.id,
  package_id: itemPackage.id,
  project_id: null,
  category_id: category.id,
  category,
  name: asset.name,
  extension: asset.extension,
  original_path: asset.original_path,
  file_size: 42,
  package: { id: itemPackage.id, name: itemPackage.name, source_type: 'zip', project: null },
  unity_guid: null,
  sha256: asset.sha256,
  metadata_status: 'missing',
  has_duplicates: false,
  relevance: 0,
  created_at: asset.created_at,
  updated_at: asset.updated_at,
  imported_at: asset.created_at,
};
export const dependencyAsset: DependencyAsset = {
  id: asset.id,
  name: asset.name,
  extension: asset.extension,
  original_path: asset.original_path,
  unity_guid: null,
  category,
  package: searchAsset.package,
  scan: { status: 'unsupported' },
};
export const graph: DependencyGraph = {
  root_asset_id: asset.id,
  nodes: [
    {
      id: asset.id,
      kind: 'asset',
      asset: dependencyAsset,
      referenced_guid: null,
      resolution_status: null,
      depth: 0,
    },
  ],
  edges: [],
  cycles: [],
  cycle_detected: false,
  truncated: false,
  limits_reached: [],
  max_depth: 3,
  max_nodes: 100,
  max_edges: 100,
  coverage_note: 'Serialized references only; incomplete coverage.',
};
export const page = <T>(items: T[], total = items.length, offset = 0, limit = 20) => ({
  items,
  total,
  offset,
  limit,
});
export const searchPage: AssetSearchPage = {
  ...page([searchAsset]),
  has_more: false,
  next_offset: null,
  previous_offset: null,
  sort: 'name',
  order: 'asc',
};
export const facets: AssetFacets = {
  total_assets: 1,
  unassigned_project_assets: 1,
  categories: { ...page([{ ...category, count: 1 }], 1, 0, 100), has_more: false },
  extensions: { ...page([{ extension: '.cs', count: 1 }], 1, 0, 100), has_more: false },
  packages: {
    ...page([{ id: itemPackage.id, name: itemPackage.name, count: 1 }], 1, 0, 100),
    has_more: false,
  },
  projects: { ...page([], 0, 0, 100), has_more: false },
  filtering_behavior: 'all_active_filters',
};
export function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}
export function mockLibraryFetch() {
  return vi.fn<typeof fetch>(async (input) => {
    const url = new URL(String(input));
    const path = url.pathname.replace('/api/v1', '');
    if (path === '/health') return jsonResponse({ status: 'ok' });
    if (path === '/health/db') return jsonResponse({ status: 'ok', database: 'connected' });
    if (path === '/categories') return jsonResponse([category]);
    if (path === '/assets/facets') return jsonResponse(facets);
    if (path === '/assets/duplicates')
      return jsonResponse({
        ...page([]),
        comparison: 'binary_content_only',
        compatibility_note: 'Identical bytes do not establish compatibility.',
      });
    if (path === '/logical-assets')
      return jsonResponse(
        page([
          {
            id: 'logical-player',
            name: 'Player',
            kind: 'character',
            role: 'primary',
            confidence: 'high',
            entry: asset,
            source: {
              package_id: itemPackage.id,
              package_name: itemPackage.name,
              project_id: null,
            },
          },
        ]),
      );
    if (path === '/assets')
      return jsonResponse({
        ...searchPage,
        offset: Number(url.searchParams.get('offset') || 0),
        limit: Number(url.searchParams.get('limit') || 20),
      });
    if (/\/dependencies\/recursive$|\/dependency-graph$/.test(path)) return jsonResponse(graph);
    if (/\/dependencies$|\/dependents$/.test(path))
      return jsonResponse({
        ...page([]),
        asset: dependencyAsset,
        direction: path.endsWith('dependents') ? 'dependents' : 'dependencies',
        coverage_note: graph.coverage_note,
      });
    if (/\/duplicates$/.test(path))
      return jsonResponse({
        ...page([]),
        asset_id: asset.id,
        sha256: asset.sha256,
        fingerprint_status: 'available',
        comparison: 'binary_content_only',
        compatibility_note: 'Identical bytes do not establish compatibility.',
      });
    if (path.endsWith('/preview'))
      return jsonResponse({
        status: 'unsupported',
        kind: null,
        message: 'This file format has no preview.',
      });
    if (path.startsWith('/assets/')) return jsonResponse(asset);
    if (/\/packages\/[^/]+\/assets$/.test(path)) return jsonResponse(page([asset]));
    if (path === '/packages') return jsonResponse(page([itemPackage]));
    if (path.startsWith('/packages/')) return jsonResponse(itemPackage);
    if (path === '/projects') return jsonResponse(page([project]));
    if (path.startsWith('/projects/')) return jsonResponse(project);
    throw new Error(`Unexpected test request: ${path}`);
  });
}
