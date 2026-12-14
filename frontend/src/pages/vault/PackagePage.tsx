import type { ReactNode } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { Button, EmptyState, ErrorState } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import { useAssetFacets, usePackage, useProject } from '@/hooks/useLibraryQueries';
import { ApiError } from '@/services/api/client';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import { VaultCover } from '@/features/game-vault/VaultCover';
import { ImportStatus, PackageFacts } from '@/features/game-vault/VaultRecords';
import { PackagePreviewProgress } from '@/features/logical-assets/PackagePreviewProgress';
import { packageAssetsHref } from '@/features/game-vault/vault-model';
import type { Package } from '@/types/api';
import './vault.css';

const facetPageSize = 100;
const lastFacetOffset = 1_000_000;

function breakdownLabel(name: string, count: number) {
  return name + ', ' + count.toLocaleString() + (count === 1 ? ' asset' : ' assets');
}

function Breakdown({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="vault-breakdown" aria-label={title}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}

function PackageOverview({ item }: { item: Package }) {
  const [parameters, setParameters] = useSearchParams();
  const { state } = useLocation();
  const requestedPage = Number(parameters.get('facet_page') ?? 1);
  const requestedOffset = (requestedPage - 1) * facetPageSize;
  const facetOffset =
    Number.isSafeInteger(requestedPage) &&
    requestedOffset >= 0 &&
    requestedOffset <= lastFacetOffset
      ? requestedOffset
      : 0;

  const move = (offset: number) => {
    const next = new URLSearchParams(parameters);
    if (offset > 0) next.set('facet_page', String(offset / facetPageSize + 1));
    else next.delete('facet_page');
    setParameters(next, { replace: true, state });
  };
  const failedImport = item.import_status === 'failed';
  const facets = useAssetFacets(
    {
      package_id: item.id,
      facet_limit: facetPageSize,
      facet_offset: facetOffset || undefined,
    },
    !failedImport || item.total_assets > 0,
  );
  const project = useProject(item.project_id ?? undefined);
  const total = facets.data?.total_assets ?? item.total_assets;
  const hasMore = facets.data?.categories.has_more || facets.data?.extensions.has_more;
  const projectLink = project.data && (
    <Link to={'/vault?' + new URLSearchParams({ association: project.data.id }).toString()}>
      {project.data.name}
    </Link>
  );

  return (
    <>
      <article className="vault-detail">
        <VaultCover id={item.id} />
        <div className="vault-detail__body">
          <h2>{item.name}</h2>
          <div className="vault-flags">
            <ImportStatus status={item.import_status} />
            <span>{total.toLocaleString()} indexed assets</span>
          </div>
          {item.description && <p className="vault-description">{item.description}</p>}
          <PackageFacts
            item={item}
            project={projectLink ?? (project.isFetching ? 'Loading project…' : undefined)}
          />
          {item.project_id && project.isError && (
            <Button variant="secondary" onClick={() => void project.refetch()}>
              Retry project details
            </Button>
          )}
          {total > 0 && (
            <ButtonLink to={packageAssetsHref(item.id)}>
              Browse All Assets <ArrowRight aria-hidden="true" size={18} />
            </ButtonLink>
          )}
        </div>
      </article>

      {item.import_status === 'completed' && <PackagePreviewProgress id={item.id} />}
      {failedImport && total === 0 ? (
        <EmptyState title="Import failed" description="This import has no indexed assets." />
      ) : (
        <section className="vault-section" aria-labelledby="vault-package-breakdown">
          <h2 id="vault-package-breakdown">Indexed contents</h2>
          <QueryView query={facets} label="Counting the indexed contents…">
            {(data) =>
              data.total_assets === 0 ? (
                <EmptyState
                  title="No indexed assets"
                  description="This package currently has no indexed assets to browse."
                />
              ) : (
                <div className="vault-breakdowns">
                  <Breakdown title="Categories">
                    {data.categories.items.length ? (
                      <ul>
                        {data.categories.items.map((category) => (
                          <li key={category.id}>
                            <Link
                              to={packageAssetsHref(item.id, { category_slug: category.slug })}
                              aria-label={breakdownLabel(category.name, category.count)}
                            >
                              <span
                                className="arca-category-label"
                                data-tone={categoryVisual(category.slug).tone}
                              >
                                {category.name}
                              </span>
                              <span>{category.count.toLocaleString()}</span>
                            </Link>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>No categories on this page.</p>
                    )}
                  </Breakdown>
                  <Breakdown title="File extensions">
                    {data.extensions.items.length ? (
                      <ul>
                        {data.extensions.items.map((entry) => (
                          <li key={entry.extension}>
                            <Link
                              to={packageAssetsHref(item.id, { extension: entry.extension })}
                              aria-label={breakdownLabel(
                                entry.extension || 'No extension',
                                entry.count,
                              )}
                            >
                              <span>{entry.extension || 'No extension'}</span>
                              <span>{entry.count.toLocaleString()}</span>
                            </Link>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>No extensions on this page.</p>
                    )}
                  </Breakdown>
                </div>
              )
            }
          </QueryView>
          {(facetOffset > 0 || hasMore) && (
            <nav className="vault-page-controls" aria-label="Breakdown pages">
              <Button
                variant="secondary"
                disabled={facetOffset === 0}
                onClick={() => move(facetOffset - facetPageSize)}
              >
                Previous breakdown page
              </Button>
              <span>Page {facetOffset / facetPageSize + 1}</span>
              <Button
                variant="secondary"
                disabled={!hasMore || facetOffset >= lastFacetOffset}
                onClick={() => move(facetOffset + facetPageSize)}
              >
                Next breakdown page
              </Button>
            </nav>
          )}
        </section>
      )}
    </>
  );
}

export default function PackagePage() {
  const { packageId } = useParams();
  const item = usePackage(packageId);
  const { state } = useLocation();
  const navigate = useNavigate();
  const missing = item.error instanceof ApiError && item.error.status === 404;
  const backIcon = <ArrowLeft aria-hidden="true" size={17} />;

  return (
    <section className="game-vault" aria-labelledby="vault-title">
      <div className="vault-heading">
        <h1 id="vault-title">Package contents</h1>
        {state?.fromVault ? (
          <Button variant="secondary" onClick={() => navigate(-1)}>
            {backIcon} Back to Vault
          </Button>
        ) : (
          <ButtonLink to="/vault" variant="secondary">
            {backIcon} Back to Vault
          </ButtonLink>
        )}
      </div>
      {missing ? (
        <ErrorState
          title="Package not found"
          description="This package ID is unavailable in the Vault."
        />
      ) : (
        <QueryView query={item} label="Loading package details…">
          {(data) => <PackageOverview key={data.id} item={data} />}
        </QueryView>
      )}
    </section>
  );
}
