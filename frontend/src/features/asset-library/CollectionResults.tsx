import { useState } from 'react';
import { previewUrl } from '@/features/asset-preview/preview-api';
import './collection-thumbnails.css';
import { Link, useLocation } from 'react-router';
import { categoryVisual } from './category-visuals';
import { AssetCategoryIcon, FileSize } from './AssetFilePresentation';
import type { AssetSearchItem } from '@/types/api';

const thumbnailFormats = new Set(['.png', '.jpg', '.jpeg', '.webp']);

function CollectionArt({ asset, grid }: { asset: AssetSearchItem; grid: boolean }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="collection-item__art" aria-hidden="true">
      <AssetCategoryIcon slug={asset.category.slug} strokeWidth={1.7} />
      <span>{asset.extension || 'FILE'}</span>
      {grid && thumbnailFormats.has(asset.extension.toLowerCase()) && !failed && (
        <img
          className="collection-real-thumbnail"
          src={previewUrl(asset.id, 'thumbnail')}
          alt=""
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
        />
      )}
    </div>
  );
}

export function CollectionResults({
  assets,
  view,
  selected,
  onToggle,
}: {
  assets: AssetSearchItem[];
  view: 'grid' | 'list';
  selected: ReadonlyMap<string, string>;
  onToggle: (asset: AssetSearchItem) => void;
}) {
  const location = useLocation();
  const returnTo = location.pathname + location.search;
  return (
    <ul className="collection-results" data-view={view} aria-label="Assets">
      {assets.map((asset) => {
        const tone = categoryVisual(asset.category.slug).tone;
        return (
          <li
            className="collection-item"
            key={asset.id}
            data-tone={tone}
            data-selected={selected.has(asset.id)}
          >
            <CollectionArt asset={asset} grid={view === 'grid'} />
            <div className="collection-item__identity">
              <Link to={'/assets/' + asset.id} state={{ collectionReturn: returnTo }}>
                {asset.name}
              </Link>
              <span className="collection-item__path" title={asset.original_path}>
                {asset.original_path}
              </span>
            </div>
            <span className="arca-category-label">{asset.category.name}</span>
            <div className="collection-item__facts">
              <span>{asset.extension || 'No extension'}</span>
              <FileSize bytes={asset.file_size} />
              <span className="collection-item__package" title={asset.package.name}>
                {asset.package.name}
              </span>
            </div>
            {asset.has_duplicates && <span className="collection-item__duplicate">Duplicate</span>}
            <label className="collection-item__select">
              <input
                type="checkbox"
                checked={selected.has(asset.id)}
                onChange={() => onToggle(asset)}
                aria-label={'Select ' + asset.name}
              />
            </label>
          </li>
        );
      })}
    </ul>
  );
}
