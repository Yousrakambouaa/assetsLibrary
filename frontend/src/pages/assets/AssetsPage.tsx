import { useSearchParams } from 'react-router';
import { PageFoundation } from '@/components/navigation/PageFoundation';
import { ErrorState } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import { ResultPagination } from '@/components/navigation/ResultPagination';
import { AssetResults } from '@/features/asset-library/AssetResults';
import {
  searchFromUrl,
  facetsFromSearch,
  readParameters,
} from '@/features/search/search-parameters';
import {
  useAssets,
  useAssetFacets,
  useCategories,
  useDuplicateGroups,
} from '@/hooks/useLibraryQueries';
export default function AssetsPage() {
  const [parameters] = useSearchParams();
  const phrase = parameters.get('q');
  const parsed = readParameters(() => searchFromUrl(parameters), {});
  const assets = useAssets(parsed.parameters, !parsed.error);
  const facets = useAssetFacets(facetsFromSearch(parsed.parameters), !parsed.error);
  const categories = useCategories();
  const duplicates = useDuplicateGroups({ limit: 1, member_limit: 1 });
  return (
    <PageFoundation title="Full Collection" room="All Assets">
      {phrase && (
        <div className="query-note">
          <p className="specimen-label">Your search phrase</p>
          <p className="query-phrase">{phrase}</p>
        </div>
      )}
      <p>A place for every asset and every possibility.</p>
      <p className="foundation-note">
        Live library data in a temporary layout. Search, filter and sorting parameters stay in the
        URL.
      </p>
      {parsed.error ? (
        <ErrorState title="Check the URL filters." description={parsed.error} />
      ) : (
        <>
          <QueryView query={assets}>
            {(data) => (
              <>
                <ResultPagination page={data} label="assets" />
                <AssetResults assets={data.items} />
              </>
            )}
          </QueryView>
          <section className="integration-section" aria-label="Matching search facets">
            <h2>Matching filters</h2>
            <QueryView query={facets}>
              {(data) => (
                <>
                  <p>
                    {data.total_assets.toLocaleString()} matching assets. Facets include every
                    active filter.
                  </p>
                  <ul className="reference-list">
                    {data.categories.items.map((item) => (
                      <li key={item.id}>
                        {item.name}: {item.count.toLocaleString()}
                      </li>
                    ))}
                  </ul>
                  <p className="foundation-note">
                    {data.extensions.total} extensions · {data.packages.total} packages ·{' '}
                    {data.projects.total} projects ·{' '}
                    {data.unassigned_project_assets.toLocaleString()} assets without a project. Up
                    to {data.categories.limit} values per facet dimension.
                  </p>
                </>
              )}
            </QueryView>
          </section>
        </>
      )}
      <QueryView query={categories}>
        {(data) => (
          <p className="foundation-note">
            {data.length.toLocaleString()} library categories available.
          </p>
        )}
      </QueryView>
      <QueryView query={duplicates}>
        {(data) => (
          <p className="foundation-note">
            {data.total.toLocaleString()} identical-content groups across the library.{' '}
            {data.compatibility_note}
          </p>
        )}
      </QueryView>
    </PageFoundation>
  );
}
