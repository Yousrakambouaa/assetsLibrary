import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import type { Package, Project } from '@/types/api';
import { VaultCover } from './VaultCover';
import { projectAssetCount, projectTypeLabel, readableLabel, sourceLabel } from './vault-model';

const importDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export function ImportStatus({ status }: { status: string }) {
  return (
    <span className="vault-status" data-status={status}>
      {readableLabel(status)}
    </span>
  );
}

function RecordedDate({ value }: { value: string }) {
  const stamp = Date.parse(value);
  return Number.isNaN(stamp) ? (
    'Unavailable'
  ) : (
    <time dateTime={value}>{importDate.format(stamp)}</time>
  );
}

export function PackageFacts({ item, project }: { item: Package; project?: ReactNode }) {
  return (
    <dl className="vault-facts">
      <div>
        <dt>Source type</dt>
        <dd>{sourceLabel(item.source_type)}</dd>
      </div>
      <div>
        <dt>Original filename</dt>
        <dd>{item.original_filename || 'Unavailable'}</dd>
      </div>
      <div>
        <dt>Version</dt>
        <dd>{item.version || 'Unavailable'}</dd>
      </div>
      <div>
        <dt>Import registered</dt>
        <dd>
          <RecordedDate value={item.created_at} />
        </dd>
      </div>
      <div>
        <dt>Project</dt>
        <dd>{!item.project_id ? 'Standalone package' : (project ?? 'Project name unavailable')}</dd>
      </div>
    </dl>
  );
}

export function VaultPackageLink({ item, describedBy }: { item: Package; describedBy?: string }) {
  return (
    <Link
      to={'/vault/' + encodeURIComponent(item.id)}
      state={{ fromVault: true }}
      aria-describedby={describedBy}
    >
      {item.name}
    </Link>
  );
}

export function PackageCard({ item, project }: { item: Package; project?: Project }) {
  const summary = useId();
  return (
    <article className="vault-package-card">
      <VaultCover id={item.id} />
      <div className="vault-package-card__body">
        <h3>
          <VaultPackageLink item={item} describedBy={summary} />
        </h3>
        <div id={summary} className="vault-flags">
          <ImportStatus status={item.import_status} />
          <span>{item.total_assets.toLocaleString()} indexed assets</span>
        </div>
        {item.description && <p className="vault-description">{item.description}</p>}
        <PackageFacts item={item} project={project?.name} />
      </div>
    </article>
  );
}

function installedDeclarations(project: Project) {
  return project.installed_packages.flatMap(({ name, version }) =>
    typeof name === 'string' && name.trim()
      ? [{ name, version: typeof version === 'string' ? version : undefined }]
      : [],
  );
}

export function ProjectCard({ project }: { project: Project }) {
  const [expanded, setExpanded] = useState(false);
  const declarations = expanded ? installedDeclarations(project) : [];
  return (
    <article className="vault-project-card">
      <VaultCover id={project.id} project />
      <div className="vault-project-card__body">
        <p className="vault-project-card__type">{projectTypeLabel(project.project_type)}</p>
        <h3>{project.name}</h3>
        {project.description && <p className="vault-description">{project.description}</p>}
        <dl className="vault-facts">
          <div>
            <dt>Source registered</dt>
            <dd>
              <RecordedDate value={project.created_at} />
            </dd>
          </div>
          <div>
            <dt>Indexed assets</dt>
            <dd>{projectAssetCount(project).toLocaleString()}</dd>
          </div>
          <div>
            <dt>Unity version</dt>
            <dd>{project.unity_version || 'Unavailable'}</dd>
          </div>
          <div>
            <dt>Render pipeline</dt>
            <dd>
              {project.render_pipeline
                ? project.render_pipeline === 'builtin'
                  ? 'Built-in'
                  : readableLabel(project.render_pipeline)
                : 'Unavailable'}
            </dd>
          </div>
        </dl>
        <details onToggle={(event) => setExpanded(event.currentTarget.open)}>
          <summary>Packages ({project.packages.length.toLocaleString()}) and manifest</summary>
          {expanded && (
            <div className="vault-project-card__packages">
              <h4>Imported packages</h4>
              {project.packages.length ? (
                <ul>
                  {project.packages.map((item) => (
                    <li key={item.id}>
                      <VaultPackageLink item={item} /> <ImportStatus status={item.import_status} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No packages are associated with this project.</p>
              )}
              <h4>Packages declared in the Unity manifest</h4>
              {declarations.length ? (
                <ul>
                  {declarations.map(({ name, version }, index) => (
                    <li key={name + ':' + index}>
                      {name}
                      {version ? ' · ' + version : ''}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No package declarations are available.</p>
              )}
            </div>
          )}
        </details>
      </div>
    </article>
  );
}
