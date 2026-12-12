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
  type LucideProps,
} from 'lucide-react';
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

export function FileSize({ bytes }: { bytes: number }) {
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
  const unit = bytes > 0 ? Math.min(Math.floor(Math.log2(bytes) / 10), units.length - 1) : 0;
  const amount = (bytes / 1024 ** unit).toLocaleString(undefined, { maximumFractionDigits: 1 });
  return (
    <span title={bytes.toLocaleString() + ' bytes'}>
      {amount} {units[unit]}
    </span>
  );
}

export function AssetCategoryIcon({ slug, ...props }: LucideProps & { slug: string }) {
  const Icon = Object.hasOwn(categoryIcons, slug)
    ? categoryIcons[slug as keyof typeof categoryIcons]
    : File;
  return <Icon {...props} />;
}
