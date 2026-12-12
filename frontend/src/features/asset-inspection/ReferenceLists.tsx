import { Link } from 'react-router';
import { FileSize } from '@/features/asset-library/AssetFilePresentation';
import type { AssetDuplicatePage, DependencyAsset, DependencyPage } from '@/types/api';
import { RelatedAssetLink, StatusBadge } from './InspectionControls';
import { scanStatus, technicalLabel, unresolved } from './inspection-model';

export function ReferenceProvenance({ asset }: { asset: DependencyAsset }) {
  return (
    <span className="inspection-reference__context">
      <span>{asset.category.name}</span>
      <Link to={'/vault/' + encodeURIComponent(asset.package.id)}>{asset.package.name}</Link>
      {asset.package.project && <span>{asset.package.project.name}</span>}
    </span>
  );
}

export function DependencyReferences({ data }: { data: DependencyPage }) {
  const reverse = data.direction === 'dependents';
  const coverage = scanStatus(data.asset.scan);
  return (
    <>
      <p className="inspection-note">
        {reverse
          ? 'Dependents are indexed assets with resolved references to this asset.'
          : 'Dependencies are references detected in this asset and its sidecar.'}
      </p>
      <p>
        {data.total.toLocaleString()} {reverse ? 'incoming references' : 'direct references'}. Scan:{' '}
        <StatusBadge value={coverage} />
      </p>
      {!data.items.length && (
        <p>
          {data.total
            ? 'No references on this page.'
            : reverse
              ? 'No indexed dependents detected.'
              : 'No direct dependencies detected.'}
        </p>
      )}
      {data.items.length > 0 && (
        <ul
          className="inspection-reference-list"
          aria-label={reverse ? 'Incoming references' : 'Direct references'}
        >
          {data.items.map((reference) => {
            const related = reverse ? reference.source : reference.target;
            return (
              <li key={reference.id}>
                <div className="inspection-reference__heading">
                  {related ? (
                    <RelatedAssetLink asset={related} currentId={data.asset.id} />
                  ) : (
                    <strong>GUID reference</strong>
                  )}
                  <StatusBadge value={reference.resolution_status} />
                </div>
                {related && <ReferenceProvenance asset={related} />}
                <div className="inspection-reference__facts">
                  <span>{technicalLabel(reference.dependency_type)}</span>
                  <code>{reference.referenced_guid}</code>
                </div>
                {!related && unresolved(reference.resolution_status) && (
                  <small>The index has no resolved target for this reference.</small>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <p className="inspection-note">{data.coverage_note}</p>
    </>
  );
}

export function DuplicateMatches({ data }: { data: AssetDuplicatePage }) {
  return (
    <>
      {data.fingerprint_status === 'not_calculated' ? (
        <p>Duplicate inspection is unavailable until a SHA-256 fingerprint exists.</p>
      ) : (
        <>
          <p>
            {data.total.toLocaleString()} other matching {data.total === 1 ? 'asset.' : 'assets.'}
          </p>
          {data.sha256 && (
            <p className="inspection-reference__facts">
              Matching SHA-256 <code>{data.sha256}</code>
            </p>
          )}
          {data.items.length > 0 && (
            <ul className="inspection-reference-list" aria-label="Binary matches">
              {data.items.map((asset) => (
                <li key={asset.id}>
                  <div className="inspection-reference__heading">
                    <RelatedAssetLink currentId={data.asset_id} asset={asset} />
                    <FileSize bytes={asset.file_size} />
                  </div>
                  <div className="inspection-reference__context">
                    <Link to={'/vault/' + encodeURIComponent(asset.package_id)}>
                      {asset.package.name}
                    </Link>
                    {asset.package.project && <span>{asset.package.project.name}</span>}
                  </div>
                  <code className="inspection-path">{asset.original_path}</code>
                  <div className="inspection-reference__facts">
                    Unity GUID {asset.unity_guid ? <code>{asset.unity_guid}</code> : 'unavailable'}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <p className="inspection-note">{data.compatibility_note}</p>
    </>
  );
}
