import { useQuery } from '@tanstack/react-query';
import { libraryKeys } from '@/hooks/useLibraryQueries';
import { ApiError } from '@/services/api/client';
import { packagesApi } from '@/services/api/packages';
import { projectsApi } from '@/services/api/projects';
import type { Page, Pagination } from '@/types/api';

const batchSize = 100;

async function readCatalog<T extends { id: string }>(
  list: (pagination: Pagination, signal?: AbortSignal) => Promise<Page<T>>,
  signal: AbortSignal,
) {
  const items = new Map<string, T>();
  let offset = 0;
  let total: number | undefined;
  do {
    const page = await list({ offset, limit: batchSize }, signal);
    if (page.offset !== offset || (total !== undefined && page.total !== total)) {
      throw new ApiError('The source archive changed while loading. Try again.', 'protocol');
    }
    total = page.total;
    for (const item of page.items) items.set(item.id, item);
    offset += page.items.length;
    if (page.items.length === 0) break;
  } while (offset < total);

  if (items.size !== total) {
    throw new ApiError('The source archive changed while loading. Try again.', 'protocol');
  }
  return [...items.values()];
}

export function useVaultPackages() {
  return useQuery({
    queryKey: [...libraryKeys.packages, 'vault-catalog'],
    queryFn: ({ signal }) => readCatalog(packagesApi.list, signal),
  });
}

export function useVaultProjects() {
  return useQuery({
    queryKey: [...libraryKeys.projects, 'vault-catalog'],
    queryFn: ({ signal }) => readCatalog(projectsApi.list, signal),
  });
}
