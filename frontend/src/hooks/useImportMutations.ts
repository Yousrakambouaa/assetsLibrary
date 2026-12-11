import { useMutation, useQueryClient } from '@tanstack/react-query';
import { libraryKeys } from './useLibraryQueries';
import { packagesApi } from '@/services/api/packages';
import { projectsApi } from '@/services/api/projects';
import type { LocalProjectImport } from '@/types/api';

/** Prepared only: no upload UI. Aborting a request cannot undo server-side imports. */
export function useImportMutations() {
  const client = useQueryClient();
  const invalidate = async () => {
    await Promise.all(
      Object.values(libraryKeys).map((queryKey) => client.invalidateQueries({ queryKey })),
    );
  };
  return {
    packageImport: useMutation({
      mutationFn: ({ file, signal }: { file: File; signal?: AbortSignal }) =>
        packagesApi.import(file, signal),
      retry: false,
      onSuccess: invalidate,
      onError: invalidate,
    }),
    localProjectImport: useMutation({
      mutationFn: ({ body, signal }: { body: LocalProjectImport; signal?: AbortSignal }) =>
        projectsApi.importLocal(body, signal),
      retry: false,
      onSuccess: invalidate,
      onError: invalidate,
    }),
    projectArchiveImport: useMutation({
      mutationFn: ({ file, signal }: { file: File; signal?: AbortSignal }) =>
        projectsApi.importArchive(file, signal),
      retry: false,
      onSuccess: invalidate,
      onError: invalidate,
    }),
  };
}
