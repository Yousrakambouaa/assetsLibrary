import type { FormEvent, ReactNode } from 'react';
import { useSearchParams } from 'react-router';
import { ArrowDownToLine, Search } from 'lucide-react';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { Button, EmptyState } from '@/components/ui';
import { QueryView } from '@/components/ui/QueryView';
import { useAssetFacets } from '@/hooks/useLibraryQueries';
import { useVaultPackages, useVaultProjects } from '@/features/game-vault/vault-catalog';
import { PackageCard, ProjectCard } from '@/features/game-vault/VaultRecords';
import {
  importStatuses,
  projectAssetCount,
  projectTypeLabel,
  readableLabel,
  sortSources,
  sourceLabel,
  vaultSortOptions,
  type VaultSort,
} from '@/features/game-vault/vault-model';
import './vault.css';

const shelfSize = 12;

function Shelf<T extends { id: string }>({
  items,
  page,
  label,
  render,
  onMove,
}: {
  items: T[];
  page: string | null;
  label: string;
  render: (item: T) => ReactNode;
  onMove: (page: number) => void;
}) {
  const pageCount = Math.ceil(items.length / shelfSize);
  const numericPage = Number(page);
  const current = Number.isSafeInteger(numericPage)
    ? Math.max(1, Math.min(numericPage, pageCount))
    : 1;
  const start = (current - 1) * shelfSize;
  const visible = items.slice(start, start + shelfSize);

  return (
    <>
      <ul
        className={'vault-shelf vault-shelf--' + label}
        aria-label={label === 'packages' ? 'Packages' : 'Imported projects'}
      >
        {visible.map((item) => (
          <li key={item.id}>{render(item)}</li>
        ))}
      </ul>
      {pageCount > 1 && (
        <nav className="vault-page-controls" aria-label={label + ' pagination'}>
          <Button variant="secondary" disabled={current === 1} onClick={() => onMove(current - 1)}>
            Previous
          </Button>
          <span>
            {start + 1}–{start + visible.length} of {items.length.toLocaleString()} {label}
          </span>
          <Button
            variant="secondary"
            disabled={current === pageCount}
            onClick={() => onMove(current + 1)}
          >
            Next
          </Button>
        </nav>
      )}
    </>
  );
}

export default function VaultPage() {
  const [parameters, setParameters] = useSearchParams();
  const packages = useVaultPackages();
  const projects = useVaultProjects();
  const totals = useAssetFacets({ facet_limit: 1 });
  const packageRecords = packages.data ?? [];
  const projectRecords = projects.data ?? [];
  const projectNames = new Map(projectRecords.map((project) => [project.id, project]));
  const query = parameters.get('q') ?? '';
  const source = parameters.get('source') ?? '';
  const projectType = source.startsWith('project:') ? source.slice('project:'.length) : '';
  const archiveType = projectType ? '' : source;
  const status = parameters.get('status') ?? '';
  const association = parameters.get('association') ?? '';
  const rawSort = parameters.get('sort') ?? 'date';
  const sort = Object.hasOwn(vaultSortOptions, rawSort) ? (rawSort as VaultSort) : 'date';
  const phrase = query.trim().toLocaleLowerCase();
  const matches = (name: string | undefined) =>
    !phrase || (name?.toLocaleLowerCase().includes(phrase) ?? false);
  const sourceTypes = [
    ...new Set([
      ...packageRecords.map((item) => item.source_type),
      ...(archiveType ? [archiveType] : []),
    ]),
  ].sort();
  const projectTypes = [
    ...new Set([
      ...projectRecords.map((project) => project.project_type),
      ...(projectType ? [projectType] : []),
    ]),
  ].sort();
  const statuses = [
    ...new Set([
      ...importStatuses,
      ...packageRecords.map((item) => item.import_status),
      ...(status ? [status] : []),
    ]),
  ];
  const statusCounts = new Map<string, number>();
  for (const item of packageRecords) {
    statusCounts.set(item.import_status, (statusCounts.get(item.import_status) ?? 0) + 1);
  }

  const matchesPackageFilters = (item: (typeof packageRecords)[number]) =>
    (!archiveType || item.source_type === archiveType) &&
    (!status || item.import_status === status);
  const matchedPackages = sortSources(
    packageRecords.filter(
      (item) =>
        matchesPackageFilters(item) &&
        (!projectType ||
          (!!item.project_id && projectNames.get(item.project_id)?.project_type === projectType)) &&
        (!association ||
          (association === 'standalone'
            ? !item.project_id
            : association === 'linked'
              ? !!item.project_id
              : item.project_id === association)) &&
        (matches(item.name) ||
          (!!item.project_id && matches(projectNames.get(item.project_id)?.name))),
    ),
    sort,
    (item) => item.total_assets,
  );
  const matchedProjects = sortSources(
    projectRecords.filter(
      (project) =>
        association !== 'standalone' &&
        (!association || association === 'linked' || association === project.id) &&
        (association !== 'linked' || project.packages.length > 0) &&
        (!projectType || project.project_type === projectType) &&
        (archiveType || status
          ? project.packages.some(
              (item) =>
                matchesPackageFilters(item) && (matches(project.name) || matches(item.name)),
            )
          : matches(project.name) || project.packages.some((item) => matches(item.name))),
    ),
    sort,
    projectAssetCount,
  );
  const hasFilters = Boolean(phrase || source || status || association);

  function update(key: string, value: string) {
    const next = new URLSearchParams(parameters);
    if (value) next.set(key, value);
    else next.delete(key);
    if (parameters.toString() === next.toString()) return;
    if (key !== 'package_page' && key !== 'project_page') {
      next.delete('package_page');
      next.delete('project_page');
    }
    setParameters(next);
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update('q', String(new FormData(event.currentTarget).get('source-search') ?? '').trim());
  }

  const clear = () => setParameters(new URLSearchParams(sort === 'date' ? {} : { sort }));
  const unknownAssociation =
    association &&
    !['standalone', 'linked'].includes(association) &&
    !projectNames.has(association);

  return (
    <section className="game-vault" aria-labelledby="vault-title">
      <div className="vault-heading">
        <h1 id="vault-title">Game Vault</h1>
        <ButtonLink to="/workshop">
          <ArrowDownToLine aria-hidden="true" size={18} /> Import New Source
        </ButtonLink>
      </div>

      <dl className="vault-totals" aria-label="Vault totals">
        <div>
          <dt>Imported projects</dt>
          <dd>{projects.data?.length.toLocaleString() ?? '—'}</dd>
        </div>
        <div>
          <dt>Imported packages</dt>
          <dd>{packages.data?.length.toLocaleString() ?? '—'}</dd>
        </div>
        <div>
          <dt>Indexed assets</dt>
          <dd>{totals.data?.total_assets.toLocaleString() ?? '—'}</dd>
        </div>
      </dl>
      {totals.isError && (
        <div className="vault-inline-error">
          <span>Library asset total is unavailable.</span>
          <Button variant="secondary" onClick={() => void totals.refetch()}>
            Retry asset total
          </Button>
        </div>
      )}
      {packages.data && (
        <ul className="vault-status-totals" aria-label="Package import totals">
          {statuses
            .filter((value) => importStatuses.includes(value) || statusCounts.has(value))
            .map((value) => (
              <li key={value} data-status={value}>
                <strong>{(statusCounts.get(value) ?? 0).toLocaleString()}</strong>{' '}
                {readableLabel(value)}
              </li>
            ))}
        </ul>
      )}

      <section className="vault-filters" aria-label="Source search and filters">
        <form onSubmit={search} className="vault-search">
          <label>
            <Search aria-hidden="true" size={19} />
            <input
              key={query}
              type="search"
              name="source-search"
              defaultValue={query}
              aria-label="Search package or project names"
              placeholder="Search package or project names"
              maxLength={255}
            />
          </label>
          <Button type="submit">Search sources</Button>
        </form>
        <div className="vault-filter-fields">
          <label>
            Source type
            <select value={source} onChange={(event) => update('source', event.target.value)}>
              <option value="">All source types</option>
              {sourceTypes.length > 0 && (
                <optgroup label="Package formats">
                  {sourceTypes.map((type) => (
                    <option key={type} value={type}>
                      {sourceLabel(type)}
                    </option>
                  ))}
                </optgroup>
              )}
              {projectTypes.length > 0 && (
                <optgroup label="Project types">
                  {projectTypes.map((type) => (
                    <option key={type} value={'project:' + type}>
                      {projectTypeLabel(type)}
                    </option>
                  ))}
                </optgroup>
              )}
            </select>
          </label>
          <label>
            Import status
            <select value={status} onChange={(event) => update('status', event.target.value)}>
              <option value="">All statuses</option>
              {statuses.map((value) => (
                <option key={value} value={value}>
                  {readableLabel(value)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Project association
            <select
              value={association}
              onChange={(event) => update('association', event.target.value)}
            >
              <option value="">All sources</option>
              <option value="standalone">Standalone packages</option>
              <option value="linked">Project-linked packages</option>
              {projectRecords.map((project) => (
                <option value={project.id} key={project.id}>
                  {project.name}
                </option>
              ))}
              {unknownAssociation && <option value={association}>Selected project</option>}
            </select>
          </label>
          <label>
            Sort sources
            <select value={sort} onChange={(event) => update('sort', event.target.value)}>
              {Object.entries(vaultSortOptions).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {hasFilters && (
            <Button variant="secondary" onClick={clear}>
              Clear filters
            </Button>
          )}
        </div>
      </section>

      <section className="vault-section" aria-labelledby="vault-packages">
        <div className="vault-section-heading">
          <h2 id="vault-packages">Imported packages</h2>
          {packages.data && (
            <span>
              {matchedPackages.length.toLocaleString()} matching of{' '}
              {packageRecords.length.toLocaleString()}
            </span>
          )}
        </div>
        <QueryView query={packages} label="Loading the package shelf…">
          {(items) =>
            !items.length ? (
              <EmptyState
                title="No imported packages yet"
                description="Source archives and Unity packages will appear here after import."
              />
            ) : !matchedPackages.length ? (
              <EmptyState
                title="No matching packages"
                description="Try another source name or change the archive filters."
                action={{ label: 'Reset package filters', onClick: clear }}
              />
            ) : (
              <Shelf
                items={matchedPackages}
                label="packages"
                page={parameters.get('package_page')}
                onMove={(page) => update('package_page', page > 1 ? String(page) : '')}
                render={(item) => (
                  <PackageCard
                    item={item}
                    project={item.project_id ? projectNames.get(item.project_id) : undefined}
                  />
                )}
              />
            )
          }
        </QueryView>
      </section>

      <section className="vault-section" aria-labelledby="vault-projects">
        <div className="vault-section-heading">
          <h2 id="vault-projects">Source projects</h2>
          {projects.data && (
            <span>
              {matchedProjects.length.toLocaleString()} shown from{' '}
              {projectRecords.length.toLocaleString()}
            </span>
          )}
        </div>
        <QueryView query={projects} label="Loading the source project archive…">
          {(items) =>
            !items.length ? (
              <EmptyState
                title="No imported source projects yet"
                description="Archived games and Unity source snapshots will appear here when imported."
              />
            ) : !matchedProjects.length ? (
              <EmptyState
                title="No matching source projects"
                description="Change the source name, package filters or project association."
                action={{ label: 'Reset project filters', onClick: clear }}
              />
            ) : (
              <Shelf
                items={matchedProjects}
                label="projects"
                page={parameters.get('project_page')}
                onMove={(page) => update('project_page', page > 1 ? String(page) : '')}
                render={(project) => <ProjectCard project={project} />}
              />
            )
          }
        </QueryView>
      </section>
    </section>
  );
}
