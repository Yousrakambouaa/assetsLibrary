import { Link, useSearchParams } from 'react-router';
import { PageFoundation } from '@/components/navigation/PageFoundation';
import { ResultPagination } from '@/components/navigation/ResultPagination';
import { QueryView } from '@/components/ui/QueryView';
import { EmptyState, ErrorState } from '@/components/ui';
import { usePackages, useProjects } from '@/hooks/useLibraryQueries';
import { paginationFromUrl, readParameters } from '@/features/search/search-parameters';
export default function VaultPage() {
  const [parameters] = useSearchParams();
  const parsed = readParameters(() => paginationFromUrl(parameters), { offset: 0, limit: 20 });
  return (
    <PageFoundation title="Game Vault" room="Where stories began">
      <p>Source games, imported packages and their histories.</p>
      {parsed.error ? (
        <ErrorState description={parsed.error} />
      ) : (
        <VaultData pagination={parsed.parameters} />
      )}
    </PageFoundation>
  );
}
function VaultData({ pagination }: { pagination: { offset: number; limit: number } }) {
  const packages = usePackages(pagination);
  const projects = useProjects({ limit: 20 });
  return (
    <>
      <QueryView query={packages}>
        {(data) => (
          <>
            <ResultPagination page={data} label="packages" />
            {data.items.length ? (
              <ul className="resource-list" aria-label="Packages">
                {data.items.map((item) => (
                  <li key={item.id}>
                    <Link to={`/vault/${item.id}`}>{item.name}</Link>
                    <p className="resource-facts">
                      {item.import_status} · {item.source_type} ·{' '}
                      {item.total_assets.toLocaleString()} assets
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="No imported packages."
                description="Your imported packages will appear here."
              />
            )}
          </>
        )}
      </QueryView>
      <section className="integration-section" aria-label="Source projects">
        <h2>Source projects</h2>
        <QueryView query={projects}>
          {(data) => (
            <>
              <p>
                {data.total.toLocaleString()} registered projects; showing up to {data.limit}.
              </p>
              {data.items.length ? (
                <ul className="resource-list">
                  {data.items.map((project) => (
                    <li key={project.id}>
                      <h3>{project.name}</h3>
                      <p>
                        {project.project_type} · Unity {project.unity_version ?? 'version unknown'}{' '}
                        · {project.render_pipeline ?? 'pipeline unknown'}
                      </p>
                      <ul>
                        {project.packages.map((item) => (
                          <li key={item.id}>
                            <Link to={`/vault/${item.id}`}>{item.name}</Link>
                          </li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="foundation-note">
                  No projects registered. Standalone packages can still contain assets.
                </p>
              )}
            </>
          )}
        </QueryView>
      </section>
    </>
  );
}
