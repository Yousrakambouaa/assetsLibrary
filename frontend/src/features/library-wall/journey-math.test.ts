import { describe, expect, it } from 'vitest';
import {
  clamp,
  sceneMetrics,
  horizontalTravel,
  focusDistance,
  scrollForPosition,
} from './journey-math';
import { EXHIBITION } from './scene';
describe('measured horizontal journey', () => {
  it.each([
    [1440, 900, 98],
    [1280, 720, 98],
    [1024, 768, 98],
    [1920, 1080, 98],
  ])('fits the complete scene height at %s × %s', (width, height, header) => {
    const metrics = sceneMetrics(width, height, header, EXHIBITION.width, EXHIBITION.height);
    expect(metrics.height).toBe(height - header);
    expect(metrics.sceneHeight + 80).toBeLessThanOrEqual(metrics.height);
    expect(metrics.width).toBeCloseTo(EXHIBITION.width * metrics.scale);
    expect(metrics.scale).toBeLessThanOrEqual(width / 1740);
  });
  it('remeasures scale and distance for browser resizing', () => {
    const wide = sceneMetrics(1920, 1080, 98, EXHIBITION.width, EXHIBITION.height);
    const laptop = sceneMetrics(1280, 720, 98, EXHIBITION.width, EXHIBITION.height);
    expect(laptop.scale).toBeLessThan(wide.scale);
    expect(horizontalTravel(laptop.width, 1280)).not.toBe(horizontalTravel(wide.width, 1920));
  });
  it('uses actual world width and never creates negative travel', () => {
    expect(horizontalTravel(3400, 1400)).toBe(2000);
    expect(horizontalTravel(800, 1400)).toBe(0);
  });
  it.each([
    [0, 100],
    [500, 600],
    [1000, 1100],
    [1500, 1100],
    [-20, 100],
  ])('maps bounded camera distance %s to document scrolling', (distance, expected) => {
    expect(scrollForPosition(distance, 1000, 100, 1100)).toBe(expected);
  });
  it('handles a world with no horizontal travel', () => {
    expect(scrollForPosition(200, 0, 30, 30)).toBe(30);
  });
  it('leaves an already visible focus target in place', () => {
    expect(focusDistance(250, 400, 100, 1000, 2000)).toBe(100);
  });
  it('reveals right/left offscreen targets without exceeding world boundaries', () => {
    expect(focusDistance(1500, 1700, 0, 1000, 2000)).toBe(1100);
    expect(focusDistance(10, 100, 1800, 1000, 2000)).toBe(0);
    expect(focusDistance(3000, 3200, 0, 1000, 2000)).toBe(2000);
    expect(clamp(-1, 0, 1)).toBe(0);
  });
});
