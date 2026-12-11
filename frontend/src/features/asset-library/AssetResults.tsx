import { Link } from 'react-router';
import { CategoryLabel } from '@/components/brand/CategoryLabel';
import { EmptyState } from '@/components/ui';
import type { Asset, AssetSearchItem } from '@/types/api';
export function AssetResults({ assets }: { assets: (Asset | AssetSearchItem)[] }) {
  if (!assets.length)
    return (
      <EmptyState
        title="No matching assets."
        description="Try another phrase or adjust the URL filters."
      />
    );
  return (
    <ul className="resource-list" aria-label="Assets">
      {assets.map((asset) => (
        <li key={asset.id}>
          <div className="resource-list__title">
            <Link to={`/assets/${asset.id}`}>{asset.name}</Link>
            <CategoryLabel slug={asset.category.slug} />
          </div>
          <p className="resource-path">{asset.original_path}</p>
          <p className="resource-facts">
            {asset.extension || 'No extension'} · {asset.file_size.toLocaleString()} bytes
            {'package' in asset
              ? ` · ${asset.package.name}${asset.package.project ? ` / ${asset.package.project.name}` : ''}`
              : ''}
          </p>
          {'metadata_status' in asset && (
            <p className="resource-facts">
              Metadata: {asset.metadata_status}
              {asset.has_duplicates ? ' · Identical content exists' : ''}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}
