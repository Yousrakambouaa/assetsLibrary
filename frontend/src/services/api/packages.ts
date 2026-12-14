import { apiRequest } from './client';
import type { Asset, Package, Page, Pagination } from '@/types/api';
export const IMPORT_TIMEOUT_MS = 30 * 60 * 1000;
export const packagesApi = {
  list: (params: Pagination = {}, signal?: AbortSignal) =>
    apiRequest<Page<Package>>('/packages', { params, signal }),
  detail: (id: string, signal?: AbortSignal) =>
    apiRequest<Package>(`/packages/${encodeURIComponent(id)}`, { signal }),
  assets: (id: string, params: Pagination = {}, signal?: AbortSignal) =>
    apiRequest<Page<Asset>>(`/packages/${encodeURIComponent(id)}/assets`, { params, signal }),
  import: (file: File, signal?: AbortSignal, onUploaded?: () => void) => {
    const body = new FormData();
    body.append('file', file);
    return apiRequest<Package>('/packages/import', {
      method: 'POST',
      body,
      signal,
      timeoutMs: IMPORT_TIMEOUT_MS,
      importRequest: true,
      onUploaded,
    });
  },
};
