import { describe, expect, it } from 'vitest';
import tokens from './tokens.css?raw';
import globals from './globals.css?raw';
import fonts from './fonts.css?raw';
import retro from './retro-pop.css?raw';

const palette = Object.fromEntries(
  [...tokens.matchAll(/--color-([a-z-]+):\s*(#[\da-f]{6})/g)].map((match) => [match[1], match[2]]),
);

function luminance(hex: string) {
  return hex
    .slice(1)
    .match(/../g)!
    .map((value) => parseInt(value, 16) / 255)
    .map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4))
    .reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
}
function contrast(a: string, b: string) {
  const values = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

describe('design token accessibility contracts', () => {
  it('preserves the exact requested brand palette', () => {
    expect(palette).toEqual({
      'gallery-white': '#f2f0e9',
      'soft-black': '#202020',
      bubblegum: '#ff70a6',
      'hot-pink': '#e52b91',
      sunshine: '#ffd23f',
      turquoise: '#13c4cf',
      'lime-pop': '#c4f04d',
      tangerine: '#ff633c',
      lavender: '#b69cff',
      'studio-mist': '#eae6f2',
      'arcade-blue': '#008dc4',
      'comic-green': '#42ad53',
      'cherry-red': '#ef4050',
    });
  });
  it('assigns at least 4.5:1 normal text contrast to every solid tone', () => {
    for (const [tone, background] of Object.entries(palette)) {
      const foreground =
        tone === 'soft-black'
          ? palette['gallery-white']
          : ['hot-pink', 'arcade-blue', 'cherry-red'].includes(tone)
            ? '#000000'
            : palette['soft-black'];
      expect(contrast(background, foreground), tone).toBeGreaterThanOrEqual(4.5);
    }
  });
  it('uses dark foregrounds on turquoise and readable teal ink on Studio Mist', () => {
    expect(tokens).toContain('--on-accent: var(--color-soft-black)');
    expect(tokens).toContain('--surface: var(--color-studio-mist)');
    expect(tokens.replace(/\s+/g, ' ')).toMatch(
      /--ink-accent: color-mix\(\s*in srgb, var\(--color-turquoise\) 30%, var\(--color-soft-black\)\s*\)/,
    );
    const mixed =
      '#' +
      [0, 1, 2]
        .map((index) =>
          Math.round(
            parseInt(palette['turquoise'].slice(1 + index * 2, 3 + index * 2), 16) * 0.3 + 32 * 0.7,
          )
            .toString(16)
            .padStart(2, '0'),
        )
        .join('');
    expect(contrast(mixed, palette['studio-mist'])).toBeGreaterThanOrEqual(4.5);
  });
  it('provides reduced motion, visible focus and forced-color rules', () => {
    expect(globals).toContain('@media (prefers-reduced-motion: reduce)');
    expect(globals).toContain('animation-iteration-count: 1');
    expect(globals).toContain(':focus-visible');
    expect(globals).toContain('@media (forced-colors: active)');
  });
  it('self-hosts fonts with swap rendering instead of remote browser requests', () => {
    for (const name of [
      'Bricolage Grotesque',
      'Bowlby One SC',
      'Pixelify Sans',
      'Space Grotesk',
      'Permanent Marker',
      'JetBrains Mono',
    ])
      expect(fonts).toContain(name);
    expect(fonts).not.toMatch(/https?:/);
    expect(fonts.match(/font-display: swap/g)?.length).toBe(11);
    expect(fonts).toContain('../assets/fonts/');
  });
  it('pairs saturated supporting tones with their measured readable foregrounds', () => {
    expect(tokens).toContain('--ink-deep: #000000');
    for (const color of ['hot-pink', 'arcade-blue', 'cherry-red']) {
      expect(tokens).toContain(`--on-${color}: var(--ink-deep)`);
      expect(tokens).toContain(`--on-tone: var(--on-${color})`);
      expect(contrast(palette[color], '#000000')).toBeGreaterThanOrEqual(4.5);
    }
    expect(contrast(palette['studio-mist'], palette['soft-black'])).toBeGreaterThan(13);
  });
  it('keeps headline and paper effects readable in fallback and forced-color modes', () => {
    expect(retro).toContain('@supports (-webkit-text-stroke: 1px black)');
    expect(retro).toContain('paint-order: stroke fill');
    expect(retro).toContain('@media (forced-colors: active)');
    expect(retro).toContain('-webkit-text-stroke: 0');
    expect(retro).toContain('background-image: none');
    expect(retro).not.toContain('position: fixed');
  });
  it('uses Pixelify selectively and preserves the handwritten and functional stacks', () => {
    expect(tokens).toContain("--font-pixel: 'Pixelify Sans', 'Courier New', monospace");
    expect(tokens).toContain("--font-handwritten: 'Permanent Marker', 'Comic Sans MS', cursive");
    expect(tokens).toContain("--font-interface: 'Space Grotesk', 'Segoe UI', sans-serif");
    expect(tokens).toContain("--font-mono: 'JetBrains Mono', Consolas, monospace");
    expect(retro).toContain('.pixel-specimen');
  });
});
