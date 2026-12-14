import { useQuery } from '@tanstack/react-query';
import { assetsApi } from '@/services/api/assets';
import { packagesApi } from '@/services/api/packages';
import { projectsApi } from '@/services/api/projects';
import { dependenciesApi } from '@/services/api/dependencies';
import { healthApi } from '@/services/api/health';
import type {
  AssetSearchParameters,
  AssetFacetParameters,
  Pagination,
  DuplicateParameters,
  ProjectParameters,
  GraphParameters,
} from '@/types/api';

// Keys include every argument, so pages/filters never share the wrong cached data.
export const libraryKeys = {
  assets: ['library', 'assets'] as const,
  packages: ['library', 'packages'] as const,
  projects: ['library', 'projects'] as const,
  categories: ['library', 'categories'] as const,
};
export function useBackendHealth() {
  return useQuery({
    queryKey: ['health', 'backend'],
    queryFn: ({ signal }) => healthApi.backend(signal),
    staleTime: 10_000,
    retry: false,
  });
}
export function useDatabaseHealth() {
  return useQuery({
    queryKey: ['health', 'database'],
    queryFn: ({ signal }) => healthApi.database(signal),
    staleTime: 10_000,
    retry: false,
  });
}
export function useCategories(enabled = true) {
  return useQuery({
    queryKey: libraryKeys.categories,
    queryFn: ({ signal }) => assetsApi.categories(signal),
    staleTime: 5 * 60_000,
    enabled,
  });
}
export function useAssets(params: AssetSearchParameters = {}, enabled = true) {
  return useQuery({
    queryKey: [...libraryKeys.assets, 'search', params],
    queryFn: ({ signal }) => assetsApi.search(params, signal),
    enabled,
  });
}
export function useAssetFacets(params: AssetFacetParameters = {}, enabled = true) {
  return useQuery({
    queryKey: [...libraryKeys.assets, 'facets', params],
    queryFn: ({ signal }) => assetsApi.facets(params, signal),
    enabled,
  });
}
export function useAsset(id: string | undefined) {
  return useQuery({
    queryKey: [...libraryKeys.assets, 'detail', id],
    queryFn: ({ signal }) => assetsApi.detail(id!, signal),
    enabled: !!id,
  });
}
export function useDuplicateGroups(params: DuplicateParameters = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, 'duplicates', params],
    queryFn: ({ signal }) => assetsApi.duplicates(params, signal),
  });
}
export function useAssetDuplicates(id: string | undefined, params: Pagination = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, id, 'duplicates', params],
    queryFn: ({ signal }) => assetsApi.assetDuplicates(id!, params, signal),
    enabled: !!id,
  });
}
export function usePackages(params: Pagination = {}, enabled = true) {
  return useQuery({
    queryKey: [...libraryKeys.packages, 'list', params],
    enabled,
    queryFn: ({ signal }) => packagesApi.list(params, signal),
  });
}
export function usePackage(id: string | undefined) {
  return useQuery({
    queryKey: [...libraryKeys.packages, id],
    queryFn: ({ signal }) => packagesApi.detail(id!, signal),
    enabled: !!id,
  });
}
export function usePackageAssets(id: string | undefined, params: Pagination = {}) {
  return useQuery({
    queryKey: [...libraryKeys.packages, id, 'assets', params],
    queryFn: ({ signal }) => packagesApi.assets(id!, params, signal),
    enabled: !!id,
  });
}
export function useProjects(params: ProjectParameters = {}, enabled = true) {
  return useQuery({
    queryKey: [...libraryKeys.projects, 'list', params],
    enabled,
    queryFn: ({ signal }) => projectsApi.list(params, signal),
  });
}
export function useProject(id: string | undefined) {
  return useQuery({
    queryKey: [...libraryKeys.projects, id],
    queryFn: ({ signal }) => projectsApi.detail(id!, signal),
    enabled: !!id,
  });
}
export function useDependencies(id: string | undefined, params: Pagination = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, id, 'dependencies', params],
    queryFn: ({ signal }) => dependenciesApi.direct(id!, params, signal),
    enabled: !!id,
  });
}
export function useDependents(id: string | undefined, params: Pagination = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, id, 'dependents', params],
    queryFn: ({ signal }) => dependenciesApi.dependents(id!, params, signal),
    enabled: !!id,
  });
}
export function useRecursiveDependencies(id: string | undefined, params: GraphParameters = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, id, 'recursive', params],
    queryFn: ({ signal }) => dependenciesApi.recursive(id!, params, signal),
    enabled: !!id,
  });
}
export function useDependencyGraph(id: string | undefined, params: GraphParameters = {}) {
  return useQuery({
    queryKey: [...libraryKeys.assets, id, 'graph', params],
    queryFn: ({ signal }) => dependenciesApi.graph(id!, params, signal),
    enabled: !!id,
  });
}
