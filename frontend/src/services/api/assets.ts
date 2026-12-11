import { apiRequest } from './client';
import type {
  Asset,
  AssetFacets,
  AssetFacetParameters,
  AssetSearchPage,
  AssetSearchParameters,
  Category,
  DuplicatePage,
  DuplicateParameters,
  AssetDuplicatePage,
  Pagination,
} from '@/types/api';
export const assetsApi = {
  categories: (signal?: AbortSignal) => apiRequest<Category[]>('/categories', { signal }),
  search: (params: AssetSearchParameters = {}, signal?: AbortSignal) =>
    apiRequest<AssetSearchPage>('/assets', { params, signal }),
  facets: (params: AssetFacetParameters = {}, signal?: AbortSignal) =>
    apiRequest<AssetFacets>('/assets/facets', { params, signal }),
  detail: (id: string, signal?: AbortSignal) =>
    apiRequest<Asset>(`/assets/${encodeURIComponent(id)}`, { signal }),
  duplicates: (params: DuplicateParameters = {}, signal?: AbortSignal) =>
    apiRequest<DuplicatePage>('/assets/duplicates', { params, signal }),
  assetDuplicates: (id: string, params: Pagination = {}, signal?: AbortSignal) =>
    apiRequest<AssetDuplicatePage>(`/assets/${encodeURIComponent(id)}/duplicates`, {
      params,
      signal,
    }),
};
