import { apiRequest } from './client';
import { IMPORT_TIMEOUT_MS } from './packages';
import type { LocalProjectImport, Page, Project, ProjectParameters } from '@/types/api';
export const projectsApi = {
  list: (params: ProjectParameters = {}, signal?: AbortSignal) =>
    apiRequest<Page<Project>>('/projects', { params, signal }),
  detail: (id: string, signal?: AbortSignal) =>
    apiRequest<Project>(`/projects/${encodeURIComponent(id)}`, { signal }),
  importLocal: (body: LocalProjectImport, signal?: AbortSignal) =>
    apiRequest<Project>('/projects/import', {
      method: 'POST',
      body,
      signal,
      timeoutMs: IMPORT_TIMEOUT_MS,
    }),
  importArchive: (file: File, signal?: AbortSignal) => {
    const body = new FormData();
    body.append('file', file);
    return apiRequest<Project>('/projects/import/archive', {
      method: 'POST',
      body,
      signal,
      timeoutMs: IMPORT_TIMEOUT_MS,
    });
  },
};
