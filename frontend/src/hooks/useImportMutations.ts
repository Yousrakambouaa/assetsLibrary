import { useMutation, useQueryClient } from '@tanstack/react-query';
import { libraryKeys } from './useLibraryQueries';
import { packagesApi } from '@/services/api/packages';
import { projectsApi } from '@/services/api/projects';
import type { LocalProjectImport } from '@/types/api';

export function useImportMutations() {
  const client = useQueryClient();
  const invalidate = async () => {
    await Promise.all(
      [...Object.values(libraryKeys), ['logical-assets']].map((queryKey) =>
        client.invalidateQueries({ queryKey }),
      ),
    );
  };
  return {
    packageImport: useMutation({
      mutationFn: ({
        file,
        signal,
        onUploaded,
      }: {
        file: File;
        signal?: AbortSignal;
        onUploaded?: () => void;
      }) => packagesApi.import(file, signal, onUploaded),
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
      mutationFn: ({
        file,
        signal,
        onUploaded,
      }: {
        file: File;
        signal?: AbortSignal;
        onUploaded?: () => void;
      }) => projectsApi.importArchive(file, signal, onUploaded),
      retry: false,
      onSuccess: invalidate,
      onError: invalidate,
    }),
  };
}
