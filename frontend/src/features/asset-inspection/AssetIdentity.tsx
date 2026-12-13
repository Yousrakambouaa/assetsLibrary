import { AssetPreview } from '@/features/asset-preview/AssetPreview';
import { Link } from 'react-router';
import { Button } from '@/components/ui';
import { usePackage, useProject } from '@/hooks/useLibraryQueries';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import { AssetCategoryIcon, FileSize } from '@/features/asset-library/AssetFilePresentation';
import type { Asset } from '@/types/api';
import { CopyValue, StatusBadge } from './InspectionControls';
import { metadataStatus } from './inspection-model';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function AssetDate({ value }: { value: string }) {
  const time = Date.parse(value);
  return Number.isNaN(time) ? (
    'Unavailable'
  ) : (
    <time dateTime={value}>{dateFormat.format(time)}</time>
  );
}

function IdentityValue({
  label,
  value,
  empty,
}: {
  label: string;
  value: string | null;
  empty: string;
}) {
  return (
    <div className="inspection-identity__wide">
      <dt>{label}</dt>
      <dd className="inspection-identity__copy">
        {value ? (
          <>
            <code>{value}</code>
            <CopyValue label={label} value={value} />
          </>
        ) : (
          empty
        )}
      </dd>
    </div>
  );
}

export function AssetPreviewFoundation({ asset }: { asset: Asset }) {
  return (
    <figure
      className="inspection-preview"
      data-tone={categoryVisual(asset.category.slug).tone}
      aria-label="Asset preview placeholder"
    >
      <div className="inspection-preview__plate" aria-hidden="true">
        <div className="inspection-preview__glyph">
          <AssetCategoryIcon slug={asset.category.slug} strokeWidth={1.5} />
        </div>
        <span className="inspection-preview__extension">{asset.extension || 'File'}</span>
      </div>
      <figcaption>File-type illustration · preview placeholder</figcaption>
    </figure>
  );
}

export function AssetIdentity({
  asset,
  selected,
  onSelect,
}: {
  asset: Asset;
  selected: boolean;
  onSelect: () => void;
}) {
  const provenance = usePackage(asset.package_id);
  const projectId = provenance.data?.project_id ?? undefined;
  const project = useProject(projectId);
  const categoryHref =
    '/assets?' + new URLSearchParams({ category_slug: asset.category.slug }).toString();

  return (
    <article className="inspection-desk" aria-label="Asset DNA">
      <AssetPreview asset={asset} fallback={<AssetPreviewFoundation asset={asset} />} />
      <div className="inspection-identity">
        <div className="inspection-identity__title">
          <p className="inspection-tag">Asset DNA</p>
          <h2>{asset.name}</h2>
          <label className="inspection-select">
            <input type="checkbox" checked={selected} onChange={onSelect} />
            Select for collection
          </label>
        </div>

        <dl>
          <div>
            <dt>Category</dt>
            <dd>
              <Link
                to={categoryHref}
                className="arca-category-label"
                data-tone={categoryVisual(asset.category.slug).tone}
              >
                {asset.category.name}
              </Link>
            </dd>
          </div>
          <div>
            <dt>File extension</dt>
            <dd>{asset.extension || 'No extension'}</dd>
          </div>
          <div>
            <dt>File size</dt>
            <dd>
              <FileSize bytes={asset.file_size} />
            </dd>
          </div>
          <div>
            <dt>Unity metadata</dt>
            <dd>
              <StatusBadge value={metadataStatus(asset)} />
            </dd>
          </div>
          <div>
            <dt>Source package</dt>
            <dd>
              <Link to={'/vault/' + encodeURIComponent(asset.package_id)}>
                {provenance.data?.name ?? 'Open source package'}
              </Link>
              {provenance.isFetching && !provenance.data && (
                <small role="status">Loading package name…</small>
              )}
              {provenance.isError && (
                <Button
                  className="inspection-button--small"
                  variant="secondary"
                  onClick={() => void provenance.refetch()}
                >
                  Retry package metadata
                </Button>
              )}
            </dd>
          </div>
          {projectId && (
            <div>
              <dt>Source project</dt>
              <dd>
                <Link to={'/vault?' + new URLSearchParams({ association: projectId }).toString()}>
                  {project.data?.name ?? 'Open linked project'}
                </Link>
                {project.isFetching && !project.data && (
                  <small role="status">Loading project name…</small>
                )}
                {project.isError && (
                  <Button
                    className="inspection-button--small"
                    variant="secondary"
                    onClick={() => void project.refetch()}
                  >
                    Retry project metadata
                  </Button>
                )}
              </dd>
            </div>
          )}
        </dl>
      </div>
    </article>
  );
}

export function TechnicalIdentity({ asset }: { asset: Asset }) {
  return (
    <section className="inspection-panel inspection-identity" aria-label="Technical identity">
      <dl>
        <div>
          <dt>Created</dt>
          <dd>
            <AssetDate value={asset.created_at} />
          </dd>
        </div>
        <div>
          <dt>Updated</dt>
          <dd>
            <AssetDate value={asset.updated_at} />
          </dd>
        </div>
        <IdentityValue label="original path" value={asset.original_path} empty="Not available" />
        <IdentityValue label="Unity GUID" value={asset.unity_guid} empty="Not available" />
        <IdentityValue label="SHA-256" value={asset.sha256} empty="Not calculated" />
      </dl>
    </section>
  );
}
