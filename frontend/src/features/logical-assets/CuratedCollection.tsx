import { useCallback, useState } from 'react';
import { Grid2X2, List } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { Link, useLocation, useSearchParams } from 'react-router';
import { Button, EmptyState, ErrorState } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import { ResultPagination } from '@/components/navigation/ResultPagination';
import { CollectionSearch } from '@/features/asset-library/CollectionFilters';
import { CollectionSelection } from '@/features/asset-library/CollectionSelection';
import {
  useCollectionSelection,
  useCollectionView,
} from '@/features/asset-library/useCollectionPreferences';
import { AssetCard } from './AssetCard';
import { paginationFromUrl, readParameters } from '@/features/search/search-parameters';
import { usePackages, useCategories } from '@/hooks/useLibraryQueries';
import { fetchLogicalPreview, isVisualPreview, kindLabel, kinds, logicalApi } from './logical-api';
import './curated.css';

export function CollectionMode({ technical }: { technical: boolean }) {
  const [parameters] = useSearchParams();
  const next = new URLSearchParams();
  for (const key of ['q', 'package_id', 'project_id', 'category_id', 'category_slug']) {
    const value = parameters.get(key);
    if (value) next.set(key, value);
  }
  next.set('view', technical ? 'curated' : 'files');
  return (
    <nav className="curated-mode" aria-label="Collection mode">
      <span aria-current="page">{technical ? 'Technical Files' : 'Reusable Assets'}</span>
      <Link to={'/assets?' + next.toString()}>
        {technical ? 'Reusable Assets' : 'Technical Files'}
      </Link>
    </nav>
  );
}

export function CuratedCollection() {
  const [params, setParams] = useSearchParams();
  const [view, setView] = useCollectionView();
  const selection = useCollectionSelection();
  const packages = usePackages({ limit: 100 });
  const location = useLocation();
  const pagination = readParameters(() => paginationFromUrl(params, 24), { offset: 0, limit: 24 });
  const studio = params.get('studio') ?? '';
  const visualOnly = params.get('visual') === '1';
  const [rotating, setRotating] = useState<string | null>(null);
  const q = params.get('q') ?? '';
  const kind = params.get('kind') ?? '';
  const requestedRole = params.get('role') ?? '';
  const role = ['primary', 'independent'].includes(requestedRole) ? requestedRole : '';
  const packageId = params.get('package_id') ?? '';
  const categoryId = params.get('category_id') ?? '';
  const categorySlug = params.get('category_slug') ?? '';
  const categories = useCategories(Boolean(categoryId || categorySlug));
  const projectId = params.get('project_id') ?? '';
  const sort = params.get('sort') ?? (q ? 'relevance' : 'name');
  const order = params.get('order') ?? (sort === 'relevance' ? 'desc' : 'asc');
  const criteria = {
    ...pagination.parameters,
    q: q || undefined,
    kind: kind || undefined,
    role: role || undefined,
    package_id: packageId || undefined,
    category_id: categoryId || undefined,
    category_slug: categorySlug || undefined,
    project_id: projectId || undefined,
    sort,
    order,
  };
  const query = useQuery({
    queryKey: ['logical-assets', criteria],
    queryFn: ({ signal }) => logicalApi.list(criteria, signal),
    enabled: !studio && !pagination.error,
  });
  const studioQuery = useQuery({
    queryKey: ['asset-studio', studio, visualOnly],
    enabled: Boolean(studio),
    queryFn: async ({ signal }) => {
      const ids = [...new Set(studio.split(','))]
        .filter((id) => /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(id))
        .slice(0, 12);
      const items = await Promise.all(ids.map((id) => logicalApi.detail(id, signal)));
      if (!visualOnly) return items;
      const visuals = await Promise.all(
        items.map((item) =>
          fetchLogicalPreview(item.id, signal)
            .then(isVisualPreview)
            .catch(() => false),
        ),
      );
      return items.filter((_, index) => visuals[index]);
    },
  });
  const change = useCallback(
    (key: string, value: string) => {
      if ((params.get(key) ?? '') === value) return;
      const next = new URLSearchParams(params);
      if (value) next.set(key, value);
      else next.delete(key);
      next.delete('offset');
      if (key === 'sort') next.delete('order');
      setParams(next);
    },
    [params, setParams],
  );
  const search = useCallback((value: string) => change('q', value), [change]);
  const clear = () => setParams({ view: 'curated' });
  const packageRecords = packages.data?.items ?? [];
  const category = categories.data?.find(
    (item) => item.id === categoryId || item.slug === categorySlug,
  );
  const returning = location.pathname + location.search;
  const active = q || kind || packageId || role || categorySlug || categoryId || projectId;
  const assetCard = (item: NonNullable<typeof query.data>['items'][number]) => (
    <AssetCard
      key={item.id}
      item={item}
      selected={selection.selected.has(item.id)}
      toggle={() => selection.change([item])}
      returning={returning}
      studio={Boolean(studio)}
      rotating={rotating === item.id}
      onRotate={setRotating}
    />
  );
  if (studio) {
    return (
      <section
        className="full-collection curated-collection studio-collection"
        aria-labelledby="collection-title"
      >
        <div className="studio-collection__heading">
          <h1 id="collection-title">Full Collection</h1>
          <Link to="/assets">Browse all assets</Link>
        </div>
        <div className="studio-collection__tools">
          <label>
            <input
              type="checkbox"
              checked={visualOnly}
              onChange={(event) => change('visual', event.target.checked ? '1' : '')}
            />
            Visual previews only
          </label>
          <CollectionSelection
            items={studioQuery.data ?? []}
            selection={selection}
            selectionType="logical"
          />
        </div>
        <QueryView query={studioQuery} label="Loading studio assets?">
          {(items) =>
            items.length ? (
              <ul className="curated-results" aria-label="Studio assets">
                {items.map(assetCard)}
              </ul>
            ) : (
              <EmptyState title="No matching studio assets." />
            )
          }
        </QueryView>
      </section>
    );
  }
  return (
    <section className="full-collection curated-collection" aria-labelledby="collection-title">
      <div className="collection-heading">
        <h1 id="collection-title">Full Collection</h1>
      </div>
      <CollectionMode technical={false} />
      <section className="collection-filter-panel" aria-label="Search and filters">
        <CollectionSearch value={q} onCommit={search} label="Search reusable assets" />
        {q && (
          <p className="query-phrase" aria-label="Your search phrase">
            <strong>{q}</strong>
          </p>
        )}
        <div className="collection-fields">
          <label className="collection-field">
            Asset type
            <select value={kind} onChange={(e) => change('kind', e.target.value)}>
              <option value="">All asset types</option>
              {kind && !Object.hasOwn(kinds, kind) && (
                <option value={kind}>{kindLabel(kind)}</option>
              )}
              {Object.entries(kinds).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="collection-field">
            Source package
            <select value={packageId} onChange={(e) => change('package_id', e.target.value)}>
              <option value="">All packages</option>
              {packageId && !packageRecords.some((item) => item.id === packageId) && (
                <option value={packageId}>Selected package</option>
              )}
              {packageRecords.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <label className="collection-field">
            Reusable role
            <select value={role} onChange={(e) => change('role', e.target.value)}>
              <option value="">All reusable assets</option>
              <option value="primary">Primary candidates</option>
              <option value="independent">Independent resources</option>
            </select>
          </label>
        </div>
        {(categoryId || categorySlug || projectId) && (
          <div className="collection-chips">
            {categoryId || categorySlug ? (
              <Button
                variant="secondary"
                onClick={() => {
                  const next = new URLSearchParams(params);
                  next.delete('category_id');
                  next.delete('category_slug');
                  next.delete('offset');
                  setParams(next);
                }}
              >
                {category?.name ?? categorySlug ?? 'Category'} ×
              </Button>
            ) : null}
            {projectId && (
              <Button variant="secondary" onClick={() => change('project_id', '')}>
                Source project ×
              </Button>
            )}
          </div>
        )}
        {active && (
          <Button variant="secondary" onClick={clear}>
            Clear filters
          </Button>
        )}
      </section>
      <section className="collection-content" aria-label="Collection results">
        <div className="collection-controls">
          <div className="collection-view" role="group" aria-label="Browsing view">
            <Button
              variant="secondary"
              aria-pressed={view === 'grid'}
              onClick={() => setView('grid')}
            >
              <Grid2X2 size={17} aria-hidden="true" /> Grid
            </Button>
            <Button
              variant="secondary"
              aria-pressed={view === 'list'}
              onClick={() => setView('list')}
            >
              <List size={17} aria-hidden="true" /> List
            </Button>
          </div>
          <label className="collection-field">
            Sort by
            <select value={sort} onChange={(e) => change('sort', e.target.value)}>
              <option value="name">Name</option>
              <option value="relevance">Relevance</option>
              <option value="created_at">Date added</option>
              <option value="updated_at">Last updated</option>
              <option value="file_size">Entry file size</option>
            </select>
          </label>
          <label className="collection-field">
            Order
            <select value={order} onChange={(e) => change('order', e.target.value)}>
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </label>
          <label className="collection-field">
            Assets per page
            <select
              value={pagination.parameters.limit}
              onChange={(e) => change('limit', e.target.value)}
            >
              {Array.from(new Set([24, 48, 96, pagination.parameters.limit])).map((size) => (
                <option key={size}>{size}</option>
              ))}
            </select>
          </label>
        </div>
        <CollectionSelection
          items={query.data?.items ?? []}
          selection={selection}
          selectionType="logical"
        />
        {pagination.error ? (
          <ErrorState
            title="Check the URL filters."
            description={pagination.error}
            onRetry={clear}
          />
        ) : (
          <QueryView query={query} label="Loading reusable assets…">
            {(page) => (
              <>
                <ResultPagination page={page} label="reusable assets" />
                {!page.items.length ? (
                  <EmptyState
                    title={
                      active ? 'No matching reusable assets.' : 'No reusable entries on this page.'
                    }
                    description={
                      active
                        ? 'Try a different type or search phrase. Physical records are available under Technical Files.'
                        : 'Imported packages need a discovery pass before their reusable entries appear here.'
                    }
                    action={
                      active || page.offset
                        ? { label: 'Reset filters and page', onClick: clear }
                        : undefined
                    }
                  />
                ) : (
                  <ul className="curated-results" data-view={view} aria-label="Reusable assets">
                    {page.items.map(assetCard)}
                  </ul>
                )}
              </>
            )}
          </QueryView>
        )}
      </section>
    </section>
  );
}
