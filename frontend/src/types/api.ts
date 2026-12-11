/** Wire contracts mirrored from backend/app/schemas. UUIDs/datetimes are JSON strings. */
export type UUID = string;
export type JsonObject = Record<string, unknown>;
export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}
export interface Pagination {
  offset?: number;
  limit?: number;
}
export interface Health {
  status: 'ok';
}
export interface DatabaseHealth extends Health {
  database: 'connected';
}
export interface Category {
  id: UUID;
  name: string;
  slug: string;
  description: string | null;
  icon: string | null;
  parent_id: UUID | null;
}
export type CategorySummary = Pick<Category, 'id' | 'name' | 'slug'>;
export interface ProjectInfo {
  id: UUID;
  name: string;
  project_type: string;
}
export interface PackageInfo {
  id: UUID;
  name: string;
  source_type: string;
  project: ProjectInfo | null;
}
export interface Package {
  id: UUID;
  project_id: UUID | null;
  name: string;
  description: string | null;
  version: string | null;
  source_type: string;
  original_filename: string | null;
  storage_key: string;
  import_status: string;
  total_assets: number;
  created_at: string;
  updated_at: string;
}
export interface Project extends ProjectInfo {
  description: string | null;
  local_path: string | null;
  unity_version: string | null;
  render_pipeline: string | null;
  installed_packages: JsonObject[];
  created_at: string;
  updated_at: string;
  packages: Package[];
}
export interface ProjectParameters extends Pagination {
  project_type?: 'archived_game' | 'unity_project';
}
export interface LocalProjectImport {
  path: string;
}
export interface Asset {
  id: UUID;
  package_id: UUID;
  category_id: UUID;
  category: Category;
  name: string;
  extension: string;
  original_path: string;
  storage_key: string;
  meta_storage_key: string | null;
  file_size: number;
  unity_guid: string | null;
  sha256: string | null;
  metadata: JsonObject;
  created_at: string;
  updated_at: string;
}
export type MetadataStatus = 'valid' | 'missing' | 'malformed' | 'unsupported' | 'not_extracted';
export type DependencyStatus =
  'resolved' | 'missing' | 'ambiguous' | 'builtin' | 'unresolved' | 'none';
export type SortField = 'name' | 'relevance' | 'file_size' | 'created_at' | 'updated_at';
export type SortOrder = 'asc' | 'desc';
export interface AssetFilters {
  q?: string;
  category_id?: UUID;
  category_slug?: string;
  extension?: string;
  package_id?: UUID;
  project_id?: UUID;
  min_file_size?: number;
  max_file_size?: number;
  unity_guid?: string;
  sha256?: string;
  metadata_status?: MetadataStatus;
  has_duplicates?: boolean;
  dependency_status?: DependencyStatus;
  created_from?: string;
  created_to?: string;
  imported_from?: string;
  imported_to?: string;
}
export interface AssetSearchParameters extends AssetFilters, Pagination {
  sort?: SortField;
  order?: SortOrder;
}
export interface AssetFacetParameters extends AssetFilters {
  facet_offset?: number;
  facet_limit?: number;
}
export interface AssetSearchItem {
  id: UUID;
  name: string;
  category_id: UUID;
  category: CategorySummary;
  extension: string;
  original_path: string;
  file_size: number;
  package_id: UUID;
  project_id: UUID | null;
  package: PackageInfo;
  unity_guid: string | null;
  sha256: string | null;
  metadata_status: MetadataStatus;
  has_duplicates: boolean;
  relevance: number;
  created_at: string;
  updated_at: string;
  imported_at: string;
}
export interface AssetSearchPage extends Page<AssetSearchItem> {
  has_more: boolean;
  next_offset: number | null;
  previous_offset: number | null;
  sort: SortField;
  order: SortOrder;
}
export interface FacetPage<T> extends Page<T> {
  has_more: boolean;
}
export interface CategoryFacet extends CategorySummary {
  count: number;
}
export interface NamedFacet {
  id: UUID;
  name: string;
  count: number;
}
export interface ExtensionFacet {
  extension: string;
  count: number;
}
export interface AssetFacets {
  total_assets: number;
  unassigned_project_assets: number;
  categories: FacetPage<CategoryFacet>;
  extensions: FacetPage<ExtensionFacet>;
  packages: FacetPage<NamedFacet>;
  projects: FacetPage<NamedFacet>;
  filtering_behavior: 'all_active_filters';
}
export interface DuplicateAsset {
  id: UUID;
  name: string;
  package_id: UUID;
  package: PackageInfo;
  original_path: string;
  file_size: number;
  unity_guid: string | null;
}
export interface DuplicateGroup {
  sha256: string;
  asset_count: number;
  assets: DuplicateAsset[];
  member_offset: number;
  member_limit: number;
  has_more_members: boolean;
}
export interface DuplicateParameters extends Pagination {
  member_offset?: number;
  member_limit?: number;
}
export interface DuplicatePage extends Page<DuplicateGroup> {
  comparison: 'binary_content_only';
  compatibility_note: string;
}
export interface AssetDuplicatePage extends Page<DuplicateAsset> {
  asset_id: UUID;
  sha256: string | null;
  fingerprint_status: 'available' | 'not_calculated';
  comparison: 'binary_content_only';
  compatibility_note: string;
}
export interface DependencyAsset {
  id: UUID;
  name: string;
  extension: string;
  original_path: string;
  unity_guid: string | null;
  category: CategorySummary;
  package: PackageInfo;
  scan: JsonObject;
}
export interface DependencyReference {
  id: UUID;
  source: DependencyAsset;
  target: DependencyAsset | null;
  referenced_guid: string;
  dependency_type: string;
  resolution_status: string;
}
export interface DependencyPage extends Page<DependencyReference> {
  asset: DependencyAsset;
  direction: 'dependencies' | 'dependents';
  coverage_note: string;
}
export interface GraphParameters {
  max_depth?: number;
  max_nodes?: number;
}
export interface DependencyNode {
  id: string;
  kind: 'asset' | 'reference';
  asset: DependencyAsset | null;
  referenced_guid: string | null;
  resolution_status: string | null;
  depth: number;
}
export interface DependencyEdge {
  id: string;
  source: string;
  target: string;
  referenced_guid: string;
  dependency_type: string;
  resolution_status: string;
  cyclic: boolean;
}
export interface DependencyGraph {
  root_asset_id: UUID;
  nodes: DependencyNode[];
  edges: DependencyEdge[];
  cycles: string[][];
  cycle_detected: boolean;
  truncated: boolean;
  limits_reached: string[];
  max_depth: number;
  max_nodes: number;
  max_edges: number;
  coverage_note: string;
}
export interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
  type: string;
}
