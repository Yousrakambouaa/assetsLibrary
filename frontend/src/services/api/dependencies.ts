import { apiRequest } from './client';
import type { DependencyGraph, DependencyPage, GraphParameters, Pagination } from '@/types/api';
export const dependenciesApi = {
  direct: (id: string, params: Pagination = {}, signal?: AbortSignal) =>
    apiRequest<DependencyPage>(`/assets/${encodeURIComponent(id)}/dependencies`, {
      params,
      signal,
    }),
  recursive: (id: string, params: GraphParameters = {}, signal?: AbortSignal) =>
    apiRequest<DependencyGraph>(`/assets/${encodeURIComponent(id)}/dependencies/recursive`, {
      params,
      signal,
    }),
  dependents: (id: string, params: Pagination = {}, signal?: AbortSignal) =>
    apiRequest<DependencyPage>(`/assets/${encodeURIComponent(id)}/dependents`, { params, signal }),
  graph: (id: string, params: GraphParameters = {}, signal?: AbortSignal) =>
    apiRequest<DependencyGraph>(`/assets/${encodeURIComponent(id)}/dependency-graph`, {
      params,
      signal,
    }),
};
