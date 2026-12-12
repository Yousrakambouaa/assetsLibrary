import type { Package, Project } from '@/types/api';

export const importStatuses = ['completed', 'failed', 'processing', 'pending'];

const archiveNames: Record<string, string> = {
  zip: 'ZIP archive',
  rar: 'RAR archive',
  unitypackage: 'Unity package',
  unity_project: 'Unity project source',
  unity_project_archive: 'Unity project archive',
  unity_project_zip: 'Unity project ZIP',
  unity_project_rar: 'Unity project RAR',
  unity_project_local: 'Local Unity source',
  archive: 'Archive',
};

export function sourceLabel(type: string) {
  return Object.hasOwn(archiveNames, type) ? archiveNames[type] : readableLabel(type);
}

export function readableLabel(value: string) {
  const label = value.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function projectTypeLabel(type: string) {
  if (type === 'archived_game') return 'Archived game';
  if (type === 'unity_project') return 'Unity project';
  return readableLabel(type);
}

export function packageAssetsHref(
  id: string,
  filters: { category_slug?: string; extension?: string } = {},
) {
  const parameters = new URLSearchParams({ package_id: id });
  if (filters.category_slug) parameters.set('category_slug', filters.category_slug);
  if (filters.extension !== undefined) parameters.set('extension', filters.extension);
  return '/assets?' + parameters.toString();
}

export const vaultSortOptions = {
  date: 'Newest import',
  name: 'Name A–Z',
  assets: 'Most indexed assets',
} as const;

export type VaultSort = keyof typeof vaultSortOptions;

export function sortSources<T extends Pick<Package, 'id' | 'name' | 'created_at'>>(
  items: T[],
  sort: VaultSort,
  count: (item: T) => number,
) {
  return items.toSorted((a, b) => {
    const order =
      sort === 'assets'
        ? count(b) - count(a)
        : sort === 'date'
          ? Date.parse(b.created_at) - Date.parse(a.created_at)
          : 0;
    return order || a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
  });
}

export function projectAssetCount(project: Project) {
  return project.packages.reduce((total, item) => total + item.total_assets, 0);
}
