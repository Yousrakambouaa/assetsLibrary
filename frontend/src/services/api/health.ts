import { apiRequest } from './client';
import type { DatabaseHealth, Health } from '@/types/api';
export const healthApi = {
  backend: (signal?: AbortSignal) => apiRequest<Health>('/health', { signal }),
  database: (signal?: AbortSignal) => apiRequest<DatabaseHealth>('/health/db', { signal }),
};
