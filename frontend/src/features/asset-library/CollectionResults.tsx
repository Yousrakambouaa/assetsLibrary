import {
  AudioLines,
  Box,
  Braces,
  Brush,
  Clapperboard,
  File,
  FileText,
  Folder,
  Image,
  Layers3,
  LayoutTemplate,
  Map,
  Palette,
  Settings,
  Type,
} from 'lucide-react';
import { Link, useLocation } from 'react-router';
import { categoryVisual } from './category-visuals';
import type { AssetSearchItem } from '@/types/api';

const categoryIcons = {
  scripts: Braces,
  '3d-models': Box,
  'textures-images': Image,
  audio: AudioLines,
  animations: Clapperboard,
  materials: Palette,
  prefabs: Layers3,
  scenes: Map,
  shaders: Brush,
  fonts: Type,
  'unity-data': Folder,
  ui: LayoutTemplate,
  documentation: FileText,
  configuration: Settings,
};

function FileSize({ bytes }: { bytes: number }) {
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
  const unit = bytes > 0 ? Math.min(Math.floor(Math.log2(bytes) / 10), units.length - 1) : 0;
  const amount = (bytes / 1024 ** unit).toLocaleString(undefined, { maximumFractionDigits: 1 });
  return (
    <span title={bytes.toLocaleString() + ' bytes'}>
      {amount} {units[unit]}
    </span>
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
        const slug = asset.category.slug;
        const Icon = Object.hasOwn(categoryIcons, slug)
          ? categoryIcons[slug as keyof typeof categoryIcons]
          : File;
        const tone = categoryVisual(asset.category.slug).tone;
        return (
          <li
            className="collection-item"
            key={asset.id}
            data-tone={tone}
            data-selected={selected.has(asset.id)}
          >
            <div className="collection-item__art" aria-hidden="true">
              <Icon strokeWidth={1.7} />
              <span>{asset.extension || 'FILE'}</span>
            </div>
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
