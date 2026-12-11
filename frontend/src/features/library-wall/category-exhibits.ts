import type { CategorySlug } from '@/features/asset-library/category-visuals';

export type ExhibitArtifactKind =
  | 'book'
  | 'record'
  | 'collectible'
  | 'prefab'
  | 'flipbook'
  | 'print'
  | 'type-poster'
  | 'interface'
  | 'material'
  | 'shader'
  | 'diorama'
  | 'data-blocks'
  | 'mystery';

export const CATEGORY_STATIONS = {
  scripts: { area: 'bookshelf', kind: 'book', x: 42, y: 340, width: 300, tilt: -3 },
  documentation: {
    area: 'bookshelf',
    kind: 'book',
    x: 400,
    y: 370,
    width: 280,
    tilt: 2,
  },
  configuration: {
    area: 'bookshelf',
    kind: 'book',
    x: 730,
    y: 345,
    width: 300,
    tilt: -1,
  },
  audio: { area: 'record-corner', kind: 'record', x: 250, y: 300, width: 390, tilt: -5 },
  '3d-models': {
    area: 'collectibles',
    kind: 'collectible',
    x: 110,
    y: 310,
    width: 330,
    tilt: -2,
  },
  prefabs: { area: 'collectibles', kind: 'prefab', x: 620, y: 365, width: 350, tilt: 2 },
  animations: { area: 'motion-studio', kind: 'flipbook', x: 220, y: 300, width: 470, tilt: 2 },
  'textures-images': { area: 'art-wall', kind: 'print', x: 45, y: 325, width: 345, tilt: -3 },
  fonts: { area: 'art-wall', kind: 'type-poster', x: 440, y: 205, width: 340, tilt: 2 },
  ui: { area: 'art-wall', kind: 'interface', x: 860, y: 365, width: 345, tilt: -1 },
  materials: { area: 'material-lab', kind: 'material', x: 90, y: 330, width: 350, tilt: -3 },
  shaders: { area: 'material-lab', kind: 'shader', x: 555, y: 385, width: 350, tilt: 3 },
  scenes: { area: 'world-builder', kind: 'diorama', x: 75, y: 340, width: 455, tilt: -2 },
  'unity-data': {
    area: 'world-builder',
    kind: 'data-blocks',
    x: 650,
    y: 365,
    width: 415,
    tilt: 2,
  },
  other: { area: 'mystery-box', kind: 'mystery', x: 235, y: 315, width: 430, tilt: -2 },
} as const satisfies Record<
  CategorySlug,
  {
    area: string;
    kind: ExhibitArtifactKind;
    x: number;
    y: number;
    width: number;
    tilt: number;
  }
>;

export const CATEGORY_EXHIBITS = [
  {
    id: 'bookshelf',
    title: 'The Bookshelf',
    edition: '01 / READ · WRITE · BUILD',
    note: 'Code, guides and setup notes.',
    slugs: ['scripts', 'documentation', 'configuration'],
  },
  {
    id: 'record-corner',
    title: 'Record Corner',
    edition: '02 / SOUND ON',
    note: 'Loops, scores and sound effects.',
    slugs: ['audio'],
  },
  {
    id: 'collectibles',
    title: 'The Collectibles',
    edition: '03 / OBJECTS & WORLDS',
    note: 'Models ready to make a scene.',
    slugs: ['3d-models', 'prefabs'],
  },
  {
    id: 'motion-studio',
    title: 'Motion Studio',
    edition: '04 / FRAME BY FRAME',
    note: 'Tiny moments, ready to move.',
    slugs: ['animations'],
  },
  {
    id: 'art-wall',
    title: 'The Art Wall',
    edition: '05 / IMAGE · TYPE · INTERFACE',
    note: 'Visuals, lettering and UI pieces.',
    slugs: ['textures-images', 'fonts', 'ui'],
  },
  {
    id: 'material-lab',
    title: 'Material Lab',
    edition: '06 / SURFACE STUDIES',
    note: 'Materials with a little magic.',
    slugs: ['materials', 'shaders'],
  },
  {
    id: 'world-builder',
    title: 'World Builder',
    edition: '07 / PUT THE PIECES TOGETHER',
    note: 'Scenes and the data inside them.',
    slugs: ['scenes', 'unity-data'],
  },
  {
    id: 'mystery-box',
    title: 'Mystery Box',
    edition: '08 / OPEN WHEN CURIOUS',
    note: 'A good place for the unexpected.',
    slugs: ['other'],
  },
] as const satisfies readonly {
  id: string;
  title: string;
  edition: string;
  note: string;
  slugs: readonly CategorySlug[];
}[];
