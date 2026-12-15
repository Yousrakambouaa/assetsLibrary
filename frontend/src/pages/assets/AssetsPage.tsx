import { Grid2X2, List } from 'lucide-react';
import { useCallback, useState } from 'react';
import { useSearchParams } from 'react-router';
import { Button, EmptyState, ErrorState } from '@/components/ui';
import { ApiValidationIssues } from '@/components/ui/QueryView';
import { ResultPagination } from '@/components/navigation/ResultPagination';
import {
  CollectionFilters,
  CollectionSearch,
  type FilterChanges,
} from '@/features/asset-library/CollectionFilters';
import { CollectionSelection } from '@/features/asset-library/CollectionSelection';
import { CollectionResults } from '@/features/asset-library/CollectionResults';
import {
  useCollectionSelection,
  useCollectionView,
} from '@/features/asset-library/useCollectionPreferences';
import {
  facetsFromSearch,
  readParameters,
  searchFromUrl,
} from '@/features/search/search-parameters';
import { useAssets, useAssetFacets } from '@/hooks/useLibraryQueries';
import { apiErrorMessage } from '@/services/api/client';
import './collection.css';
import { CollectionMode, CuratedCollection } from '@/features/logical-assets/CuratedCollection';

const pageSizes = [24, 48, 96];
const sorting = {
  name: 'Name',
  relevance: 'Relevance',
  file_size: 'File size',
  created_at: 'Creation date',
  updated_at: 'Updated date',
};

const technicalFilters = [
  'extension',
  'unity_guid',
  'sha256',
  'min_file_size',
  'max_file_size',
  'metadata_status',
  'dependency_status',
  'has_duplicates',
  'created_from',
  'created_to',
  'imported_from',
  'imported_to',
];
const technicalCategories = ['scripts', 'documentation', 'configuration', 'shaders', 'other'];

export default function AssetsPage() {
  const [query] = useSearchParams();
  const mode = query.get('view');
  const technical =
    mode === 'files' ||
    (mode !== 'curated' &&
      (technicalFilters.some((key) => query.has(key)) ||
        technicalCategories.includes(query.get('category_slug') ?? '') ||
        (query.has('package_id') && (query.has('category_slug') || query.has('category_id')))));
  return technical ? <TechnicalCollection /> : <CuratedCollection />;
}

function TechnicalCollection() {
  const [parameters, setParameters] = useSearchParams();
  const [searchReset, setSearchReset] = useState(0);
  const parsed = readParameters(() => searchFromUrl(parameters, 24), {});
  const criteria = facetsFromSearch(parsed.parameters);
  const assets = useAssets(parsed.parameters, !parsed.error);
  const facets = useAssetFacets(criteria, !parsed.error);
  const selection = useCollectionSelection();
  const [view, setView] = useCollectionView();

  const write = useCallback(
    (changes: Record<string, string | undefined>, resetPage = true) => {
      const next = new URLSearchParams(parameters);
      for (const [key, value] of Object.entries(changes)) {
        if (value === undefined) next.delete(key);
        else next.set(key, value);
      }
      if (next.toString() === parameters.toString()) return;
      if (resetPage) next.delete('offset');
      setParameters(next);
    },
    [parameters, setParameters],
  );

  const search = useCallback((phrase: string) => write({ q: phrase || undefined }), [write]);
  const clearFilters = () => {
    const next = new URLSearchParams({ view: 'files' });
    for (const key of ['limit', 'sort', 'order']) {
      const value = parameters.get(key);
      if (value !== null) next.set(key, value);
    }
    setSearchReset((key) => key + 1);
    setParameters(next);
  };

  const data = assets.data;
  const items = data?.items ?? [];
  const limit = parsed.parameters.limit ?? 24;
  const sort = parsed.parameters.sort ?? (parsed.parameters.q?.trim() ? 'relevance' : 'name');
  const order = parsed.parameters.order ?? (sort === 'relevance' ? 'desc' : 'asc');
  const filtered = Object.entries(criteria).some(
    ([key, value]) => key !== 'facet_limit' && value !== undefined,
  );
  const offset = parsed.parameters.offset ?? 0;
  const resetUrl = () => {
    setSearchReset((key) => key + 1);
    setParameters(new URLSearchParams({ view: 'files' }));
  };

  return (
    <section className="full-collection" aria-labelledby="collection-title">
      <div className="collection-heading">
        <h1 id="collection-title">Full Collection</h1>
      </div>
      <CollectionMode technical />
      <section className="collection-filter-panel" aria-label="Search and filters">
        <CollectionSearch key={searchReset} value={parameters.get('q') ?? ''} onCommit={search} />
        <CollectionFilters
          parameters={parameters}
          criteria={criteria}
          facets={facets.data}
          facetError={facets.isError}
          facetPending={!parsed.error && facets.isPending}
          onRetryFacets={() => void facets.refetch()}
          onClear={clearFilters}
          onChange={(changes: FilterChanges) => write(changes)}
        />
      </section>
      <section aria-label="Collection results" className="collection-content">
        <div className="collection-controls">
          <div className="collection-view" role="group" aria-label="Browsing view">
            <Button
              variant="secondary"
              aria-pressed={view === 'grid'}
              onClick={() => setView('grid')}
            >
              <Grid2X2 aria-hidden="true" size={17} /> Grid
            </Button>
            <Button
              variant="secondary"
              aria-pressed={view === 'list'}
              onClick={() => setView('list')}
            >
              <List aria-hidden="true" size={18} /> List
            </Button>
          </div>
          <label className="collection-field">
            Sort by
            <select
              value={sort}
              onChange={(event) => write({ sort: event.target.value, order: undefined })}
            >
              {Object.entries(sorting).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="collection-field">
            Order
            <select value={order} onChange={(event) => write({ order: event.target.value })}>
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </label>
          <label className="collection-field">
            Assets per page
            <select value={limit} onChange={(event) => write({ limit: event.target.value })}>
              {!pageSizes.includes(limit) && <option value={limit}>{limit} (linked)</option>}
              {pageSizes.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>
        </div>
        <CollectionSelection items={items} selection={selection} selectionType="physical" />

        {parsed.error ? (
          <>
            <ErrorState title="Check the URL filters." description={parsed.error} />
            <Button variant="secondary" onClick={resetUrl}>
              Reset filters and page
            </Button>
          </>
        ) : (
          <>
            {assets.isFetching && (
              <div className="collection-loading" role="status">
                {assets.isPaused
                  ? 'Waiting for the library connection…'
                  : data
                    ? 'Refreshing assets…'
                    : offset
                      ? 'Loading this page…'
                      : filtered
                        ? 'Searching the collection…'
                        : 'Loading the collection…'}
              </div>
            )}
            {assets.isPending && (
              <div className="collection-skeleton" aria-hidden="true">
                {pageSizes.map((size) => (
                  <span key={size} />
                ))}
              </div>
            )}
            {assets.isPaused && !data && !assets.isFetching && (
              <p role="status">Waiting for the library connection…</p>
            )}
            {assets.isError && (
              <>
                <ErrorState
                  title={
                    data
                      ? 'Could not refresh these assets'
                      : offset
                        ? 'Could not load this page'
                        : 'Could not load the collection'
                  }
                  description={apiErrorMessage(assets.error)}
                  onRetry={() => void assets.refetch()}
                />
                <ApiValidationIssues error={assets.error} />
                {!!offset && (
                  <Button variant="secondary" onClick={() => write({ offset: undefined }, false)}>
                    Return to first page
                  </Button>
                )}
              </>
            )}
            {data && (
              <>
                <ResultPagination page={data} label="assets" />
                {items.length > 0 ? (
                  <CollectionResults
                    assets={items}
                    view={view}
                    selected={selection.selected}
                    onToggle={(asset) => selection.change([asset])}
                  />
                ) : data.total > 0 ? (
                  <EmptyState
                    title="This page is empty"
                    description="The collection has changed since this page was opened."
                    action={{
                      label: 'Return to first page',
                      onClick: () => write({ offset: undefined }, false),
                    }}
                  />
                ) : filtered ? (
                  <EmptyState
                    title="No matching assets."
                    description="Try another search or clear the active filters."
                    action={{ label: 'Clear filters', onClick: clearFilters }}
                  />
                ) : (
                  <EmptyState
                    title="No imported assets yet"
                    description="Imported assets will appear here."
                    action={{
                      label: 'Refresh collection',
                      onClick: () => {
                        void assets.refetch();
                        void facets.refetch();
                      },
                    }}
                  />
                )}
              </>
            )}
          </>
        )}
      </section>
    </section>
  );
}
