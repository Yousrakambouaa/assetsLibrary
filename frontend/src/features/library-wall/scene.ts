/** One logical world. Zones extend it; object and camera transforms have separate owners. */
export const EXHIBITION = {
  width: 11550,
  height: 1100,
  floorY: 710,
  entranceEndX: 1600,
  wallAnchor: 'bookshelf',
} as const;
export const EXHIBITION_AREAS = [
  { id: 'entrance', label: 'Entrance', x: 0, width: 1600 },
  { id: 'bookshelf', label: 'The Bookshelf', x: 1600, width: 1100 },
  { id: 'record-corner', label: 'Record Corner', x: 2700, width: 900 },
  { id: 'collectibles', label: 'The Collectibles', x: 3600, width: 1100 },
  { id: 'motion-studio', label: 'Motion Studio', x: 4700, width: 950 },
  { id: 'art-wall', label: 'The Art Wall', x: 5650, width: 1250 },
  { id: 'material-lab', label: 'Material Lab', x: 6900, width: 1000 },
  { id: 'world-builder', label: 'World Builder', x: 7900, width: 1150 },
  { id: 'mystery-box', label: 'Mystery Box', x: 9050, width: 900 },
  { id: 'collection-workshop', label: 'Collection & Workshop', x: 9950, width: 1600 },
] as const;
/** A few useful camera jumps stay compact; all 15 categories live in the directory. */
export const ZONES = [
  { id: 'entrance', label: 'Entrance', x: 0, width: 1600 },
  { id: 'bookshelf', label: 'Exhibitions', x: 1600, width: 1100 },
  { id: 'collection-workshop', label: 'Collection & Workshop', x: 9950, width: 1600 },
] as const;
export const HORIZONTAL_MEDIA =
  '(min-width: 1024px) and (min-height: 600px) and (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)';
export interface WallPlacement {
  x: number;
  y: number;
  width: number;
  depth?: number;
  tilt?: number;
}
