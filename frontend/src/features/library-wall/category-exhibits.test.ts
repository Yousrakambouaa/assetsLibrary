import { describe, expect, it } from 'vitest';
import { CATEGORY_VISUALS } from '@/features/asset-library/category-visuals';
import { CATEGORY_EXHIBITS, CATEGORY_STATIONS } from './category-exhibits';
import { EXHIBITION, EXHIBITION_AREAS } from './scene';

const expectedSlugs = [
  '3d-models',
  'animations',
  'audio',
  'configuration',
  'documentation',
  'fonts',
  'materials',
  'other',
  'prefabs',
  'scenes',
  'scripts',
  'shaders',
  'textures-images',
  'ui',
  'unity-data',
].sort();

describe('category exhibition map', () => {
  it('places every existing backend slug exactly once across the visual groupings', () => {
    const mapped = CATEGORY_EXHIBITS.flatMap((exhibit) => exhibit.slugs).sort();
    expect(mapped).toEqual(expectedSlugs);
    expect(Object.keys(CATEGORY_STATIONS).sort()).toEqual(expectedSlugs);
    expect(Object.keys(CATEGORY_VISUALS).sort()).toEqual(expectedSlugs);
    expect(mapped).not.toContain('characters');
  });

  it('extends one continuous world from entrance through exhibits to the real routes', () => {
    expect(EXHIBITION_AREAS[0]).toMatchObject({ id: 'entrance', x: 0, width: 1600 });
    for (let index = 1; index < EXHIBITION_AREAS.length; index += 1) {
      expect(EXHIBITION_AREAS[index].x).toBe(
        EXHIBITION_AREAS[index - 1].x + EXHIBITION_AREAS[index - 1].width,
      );
    }
    const last = EXHIBITION_AREAS.at(-1)!;
    expect(last.x + last.width).toBe(EXHIBITION.width);
  });

  it('keeps every original artwork placement inside its assigned area', () => {
    for (const [slug, station] of Object.entries(CATEGORY_STATIONS)) {
      const area = EXHIBITION_AREAS.find(({ id }) => id === station.area)!;
      expect(station.x, slug).toBeGreaterThanOrEqual(0);
      expect(station.x + station.width, slug).toBeLessThanOrEqual(area.width);
      expect(station.y, slug).toBeGreaterThanOrEqual(0);
      expect(station.y, slug).toBeLessThan(EXHIBITION.height);
    }
  });
});
