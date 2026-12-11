/** One logical world. Zones extend it; object and camera transforms have separate owners. */
export const EXHIBITION = {
  width: 4800,
  height: 1100,
  floorY: 710,
  entranceEndX: 1600,
  wallAnchor: 'library-wall',
} as const;
export const ZONES = [
  { id: 'entrance', label: 'Entrance', x: 0, width: 1600 },
  { id: 'library-wall', label: 'Wall studies', x: 1600, width: 1600 },
  { id: 'collection-workshop', label: 'Collection & Workshop', x: 3200, width: 1600 },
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
