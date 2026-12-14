import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { packageAssetsHref } from '@/features/game-vault/vault-model';
import { logicalApi } from '@/features/logical-assets/logical-api';
import { apiRequest } from '@/services/api/client';
import { assetsApi } from '@/services/api/assets';
import type { Package, Project } from '@/types/api';

type PreviewProgress = {
  status: string;
  prepared: number;
  total: number;
  unity: Record<string, number>;
};

export function WorkshopResult({ record }: { record: Package | Project }) {
  const project = 'packages' in record ? record : undefined;
  const packages = 'packages' in record ? record.packages : [record];
  return (
    <section className="workshop-result" aria-labelledby="workshop-result-title">
      <p className="specimen-label">Import complete</p>
      <h2 id="workshop-result-title">{record.name}</h2>
      {project?.unity_version && <p>Unity {project.unity_version}</p>}
      {packages.map((item) => (
        <PackageResult key={item.id} item={item} />
      ))}
      <Link to="/vault">Open Game Vault</Link>
    </section>
  );
}

function PackageResult({ item }: { item: Package }) {
  const params = { package_id: item.id };
  const path = '/packages/' + encodeURIComponent(item.id);
  const reusable = useQuery({
    queryKey: ['workshop-result', item.id, 'reusable'],
    queryFn: ({ signal }) => logicalApi.list({ ...params, limit: 1 }, signal),
  });
  const categories = useQuery({
    queryKey: ['workshop-result', item.id, 'categories'],
    queryFn: ({ signal }) => assetsApi.facets({ ...params, facet_limit: 100 }, signal),
  });
  const duplicates = useQuery({
    queryKey: ['workshop-result', item.id, 'duplicates'],
    queryFn: ({ signal }) =>
      assetsApi.search({ ...params, limit: 1, has_duplicates: true }, signal),
  });
  const dependencies = useQuery({
    queryKey: ['workshop-result', item.id, 'dependencies'],
    queryFn: ({ signal }) =>
      apiRequest<{ references: Record<string, number> }>(path + '/dependency-summary', { signal }),
  });
  const previews = useQuery({
    queryKey: ['package-preview-preparation', item.id],
    queryFn: ({ signal }) =>
      apiRequest<PreviewProgress>(path + '/preview-preparation', { signal, timeoutMs: 5000 }),
    retry: false,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      const waiting =
        (data.unity.pending ?? 0) + (data.unity.processing ?? 0) + (data.unity.waiting ?? 0);
      return ['pending', 'processing'].includes(data.status) || waiting ? 4000 : false;
    },
  });
  const summary = (query: { isError: boolean; data?: { total: number } }) =>
    query.data ? query.data.total.toLocaleString() : query.isError ? 'Unavailable' : 'Checking…';
  const progress = previews.data;
  return (
    <div className="workshop-result__package">
      <dl className="workshop-stats">
        <div>
          <dt>Indexed files</dt>
          <dd>{item.total_assets.toLocaleString()}</dd>
        </div>
        <div>
          <dt>Reusable assets</dt>
          <dd>{summary(reusable)}</dd>
        </div>
        <div>
          <dt>Files with matching content</dt>
          <dd>{summary(duplicates)}</dd>
        </div>
      </dl>
      <p>
        <strong>Categories</strong>{' '}
        {categories.data
          ? categories.data.categories.items.map((category) => category.name).join(', ') ||
            'None detected'
          : categories.isError
            ? 'Unavailable'
            : 'Checking…'}
      </p>
      <p>
        <strong>Indexed dependencies</strong>{' '}
        {dependencies.data
          ? Object.entries(dependencies.data.references)
              .map(([status, count]) => count.toLocaleString() + ' ' + status)
              .join(', ') || 'No references recorded'
          : dependencies.isError
            ? 'Unavailable'
            : 'Checking…'}
      </p>
      <p aria-live="polite">
        <strong>Preview preparation</strong>{' '}
        {progress
          ? progress.status === 'processing' || progress.status === 'pending'
            ? progress.total
              ? `Preparing previews · ${progress.prepared} of ${progress.total} checked`
              : 'Preparing previews'
            : progress.status === 'failed'
              ? 'Preparation stopped'
              : progress.status === 'idle'
                ? 'Not scheduled'
                : `${progress.prepared} entries checked`
          : previews.isError
            ? 'Status unavailable'
            : 'Checking…'}
        {!!progress &&
          Object.entries(progress.unity)
            .map(([state, count]) => ` · ${count} Unity ${state}`)
            .join('')}
      </p>
      <div className="workshop-actions">
        <Link className="arca-button" to={packageAssetsHref(item.id)}>
          Browse imported assets
        </Link>
        <Link to={'/vault/' + encodeURIComponent(item.id)}>Package in Game Vault</Link>
      </div>
    </div>
  );
}
