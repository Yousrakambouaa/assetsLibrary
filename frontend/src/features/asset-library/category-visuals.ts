import { type ColorTone } from '@/types/design-system';

// Display configuration mirrors existing backend slugs. It creates no categories.
export const CATEGORY_VISUALS = {
  scripts: { name: 'Scripts', tone: 'turquoise' },
  '3d-models': { name: '3D Models', tone: 'tangerine' },
  'textures-images': { name: 'Textures and Images', tone: 'bubblegum' },
  audio: { name: 'Audio', tone: 'lavender' },
  animations: { name: 'Animations', tone: 'sunshine' },
  materials: { name: 'Materials', tone: 'lime-pop' },
  prefabs: { name: 'Prefabs', tone: 'turquoise' },
  scenes: { name: 'Scenes', tone: 'lavender' },
  shaders: { name: 'Shaders', tone: 'tangerine' },
  fonts: { name: 'Fonts', tone: 'bubblegum' },
  'unity-data': { name: 'Unity Data', tone: 'lime-pop' },
  ui: { name: 'UI', tone: 'sunshine' },
  documentation: { name: 'Documentation', tone: 'gallery-white' },
  configuration: { name: 'Configuration', tone: 'turquoise' },
  other: { name: 'Other', tone: 'gallery-white' },
} as const satisfies Record<string, { name: string; tone: ColorTone }>;

export type CategorySlug = keyof typeof CATEGORY_VISUALS;

export function categoryVisual(slug: string) {
  return Object.hasOwn(CATEGORY_VISUALS, slug)
    ? CATEGORY_VISUALS[slug as CategorySlug]
    : CATEGORY_VISUALS.other;
}
