import { useMutation, useQuery } from '@tanstack/react-query';
import { Button } from '@/components/ui';
import { apiRequest } from '@/services/api/client';

type Progress = {
  status: string;
  prepared: number;
  total: number;
  unity: Record<string, number>;
};

export function PackagePreviewProgress({ id }: { id: string }) {
  const path = '/packages/' + encodeURIComponent(id) + '/preview-preparation';
  const state = useQuery({
    queryKey: ['package-preview-preparation', id],
    queryFn: ({ signal }) => apiRequest<Progress>(path, { signal, timeoutMs: 5000 }),
    refetchInterval: (query) => (query.state.data?.status === 'processing' ? 4000 : false),
    retry: false,
  });
  const prepare = useMutation({
    mutationFn: () => apiRequest<Progress>(path, { method: 'POST' }),
    onSuccess: () => state.refetch(),
  });
  const value = state.data;
  const unityWaiting =
    (value?.unity?.pending ?? 0) + (value?.unity?.processing ?? 0) + (value?.unity?.waiting ?? 0);
  return (
    <section className="vault-section" aria-label="Package previews">
      <h2>Asset previews</h2>
      {value && value.status !== 'idle' && (
        <p aria-live="polite">
          {value.total
            ? value.prepared.toLocaleString() +
              ' of ' +
              value.total.toLocaleString() +
              ' entries checked'
            : 'Discovering reusable assets'}
          {unityWaiting > 0 &&
            ' · ' + unityWaiting.toLocaleString() + ' Unity previews queued or rendering'}
          {value.status === 'failed' && ' · Preparation stopped'}
        </p>
      )}
      <Button
        variant="secondary"
        disabled={prepare.isPending || value?.status === 'processing'}
        onClick={() => prepare.mutate()}
      >
        {value?.status === 'processing' ? 'Preparation in progress' : 'Prepare previews'}
      </Button>
      {prepare.isError && <p role="status">Preview preparation could not start.</p>}
    </section>
  );
}
