import { MeshStandardMaterial, NearestFilter, SRGBColorSpace, Texture, Vector2 } from 'three';
import { readPreviewBytes } from './preview-api';

type Appearance = {
  label: string;
  color?: [number, number, number];
  emissive?: [number, number, number];
  map?: string;
  normal?: string;
  roughness: number;
  pointSampled?: boolean;
  studioProfile?: 'low-fill';
  diffuseTint?: number;
};

const normal = '884bec4e-7ada-401a-8171-371e89519c48';
const reviewed: Record<string, { fingerprint: string; appearances: Appearance[] }> = {
  'f71f90ad-9070-49a5-8564-7ae296457b30': {
    fingerprint: 'fb6583b1623b63992e99aaf5e14b9b158a7f0fddc197e9ea77513e511df5ddf7',
    appearances: [
      { label: 'Minimal Character prefab', color: [0, 0.76249933, 1], roughness: 0.5 },
      {
        label: 'Start Screen green variant',
        color: [0.3750689, 1, 0],
        normal,
        emissive: [1.5107973, 2.1185474, 1.2644733],
        roughness: 0.5,
      },
    ],
  },
  'bf041ab5-1a2f-4b76-bbf4-addc0aa0cff0': {
    fingerprint: '93696d225a63eac6c116ecc5d964e53e41da82b966fd873823d6ed7d7b7f4e3c',
    appearances: [
      {
        label: 'Tanks scene diffuse (partial shader conversion)',
        map: '63960dcb-291e-4421-ac5d-28fc99a5b94e',
        pointSampled: true,
        studioProfile: 'low-fill',
        diffuseTint: 0.18867922,
        roughness: 1,
      },
    ],
  },
};

export function appearanceOptions(id: string) {
  return reviewed[id]?.appearances ?? [];
}

async function loadTexture(id: string, signal: AbortSignal, srgb: boolean) {
  const data = await readPreviewBytes(id, 4 * 1024 * 1024, signal);
  const bitmap = await createImageBitmap(new Blob([data], { type: 'image/png' }));
  try {
    if (bitmap.width * bitmap.height > 4_194_304) throw new Error('Studio texture is too large.');
    const bitmapCanvas = document.createElement('canvas');
    bitmapCanvas.width = bitmap.width;
    bitmapCanvas.height = bitmap.height;
    const context = bitmapCanvas.getContext('2d');
    if (!context) throw new Error('Studio texture could not be decoded.');
    context.drawImage(bitmap, 0, 0);
    const texture = new Texture(bitmapCanvas);
    if (srgb) texture.colorSpace = SRGBColorSpace;
    texture.needsUpdate = true;
    return texture;
  } finally {
    bitmap.close();
  }
}

export async function studioMaterial(
  id: string,
  selection: number,
  bytes: ArrayBuffer,
  signal: AbortSignal,
) {
  const record = reviewed[id];
  const source = record?.appearances[selection];
  if (!source) return;
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  const fingerprint = Array.from(new Uint8Array(hash), (part) =>
    part.toString(16).padStart(2, '0'),
  ).join('');
  if (fingerprint !== record.fingerprint) throw new Error('The reviewed mesh revision changed.');
  const material = new MeshStandardMaterial({ roughness: source.roughness });
  try {
    if (source.color) material.color.setRGB(...source.color, SRGBColorSpace);
    if (source.emissive) material.emissive.setRGB(...source.emissive);
    if (source.map) material.map = await loadTexture(source.map, signal, true);
    if (source.diffuseTint !== undefined) material.color.setScalar(source.diffuseTint);
    if (source.pointSampled && material.map) {
      material.map.magFilter = NearestFilter;
      material.map.minFilter = NearestFilter;
      material.map.generateMipmaps = false;
    }
    if (source.normal) {
      material.normalMap = await loadTexture(source.normal, signal, false);
      material.normalScale = new Vector2(1, 1);
    }
    return material;
  } catch (error) {
    material.map?.dispose();
    material.normalMap?.dispose();
    material.dispose();
    throw error;
  }
}
