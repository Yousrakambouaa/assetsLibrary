import { apiRequest } from '@/services/api/client';
import type { Page } from '@/types/api';

export const kinds = {
  character: 'Characters',
  prop: 'Props and objects',
  equipment: 'Weapons and equipment',
  environment: 'Environments and scenes',
  vfx: 'Visual effects',
  animation: 'Animations',
  gameplay_data: 'Gameplay data and items',
  ui: 'UI and HUD',
  audio: 'Audio',
  sprite: 'Sprites',
  texture: 'Textures',
  material: 'Materials',
  physics_material: 'Physics materials',
  model: 'Models',
  font: 'Fonts',
} as const;

export const kindLabel = (value: string) =>
  Object.hasOwn(kinds, value) ? kinds[value as keyof typeof kinds] : value.replaceAll('_', ' ');

export type Physical = {
  id: string;
  name: string;
  original_path: string;
  extension: string;
  package_id: string;
  dependency_scan: string;
  depth?: number;
};

export type Logical = {
  id: string;
  name: string;
  kind: string;
  role: string;
  confidence: string;
  classification?: string;
  direct_resource_count?: number | null;
  entry: Physical;
  preview?: { kind: string | null; status: string } | null;
  source: { package_id: string; package_name: string; project_id: string | null };
  documentation?: { id: string; path: string; kind: string; association: string }[];
};

export type Coverage = {
  truncated: boolean;
  limits_reached: string[];
  resolution_statuses: Record<string, number>;
  scan_statuses: Record<string, number>;
  coverage_note: string;
};

export type LogicalReference = {
  reference_id: string | null;
  source_id: string;
  target_id: string | null;
  status: string;
  guid: string;
  type: string;
  origin: string;
};

const url = (id: string) => '/logical-assets/' + encodeURIComponent(id);
export const logicalApi = {
  list: (params: object, signal: AbortSignal) =>
    apiRequest<Page<Logical>>('/logical-assets', { params, signal }),
  detail: (id: string, signal: AbortSignal) => apiRequest<Logical>(url(id), { signal }),
  files: (id: string, offset: number, signal: AbortSignal) =>
    apiRequest<Page<Physical> & { coverage: Coverage }>(url(id) + '/files', {
      params: { offset, limit: 48 },
      signal,
    }),
  references: (id: string, offset: number, signal: AbortSignal) =>
    apiRequest<Page<LogicalReference> & { coverage: Coverage }>(url(id) + '/references', {
      params: { offset, limit: 48 },
      signal,
    }),
  evidence: (id: string, signal: AbortSignal) =>
    apiRequest<{ evidence: Record<string, unknown> }>(url(id) + '/evidence', { signal }),
};

export const logicalHref = (id: string) => '/assets/logical/' + encodeURIComponent(id);
