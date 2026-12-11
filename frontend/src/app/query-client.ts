import { QueryClient } from '@tanstack/react-query';
import { ApiError } from '@/services/api/client';
export function retryRead(failures: number, error: Error) {
  if (error.name === 'AbortError') return false;
  const transient =
    error instanceof ApiError &&
    (error.kind === 'network' ||
      error.kind === 'timeout' ||
      (error.status !== undefined && error.status >= 500));
  return transient && failures < 1;
}
export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        retry: retryRead,
        retryDelay: 1000,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  });
}
