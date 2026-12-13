import { env } from '@/app/env';
import { apiRequest, ApiError } from '@/services/api/client';

export type Capability = {
  status: 'available' | 'limited' | 'unsupported' | 'unavailable' | 'oversized' | 'invalid';
  kind: 'image' | 'audio' | 'font' | 'model' | 'text' | 'unity' | null;
  message?: string;
  width?: number;
  height?: number;
  source?: string;
  truncated?: boolean;
};

export function previewUrl(id: string, resource: 'content' | 'thumbnail') {
  return env.apiBaseUrl + '/assets/' + encodeURIComponent(id) + '/' + resource;
}

export function previewCapability(id: string, signal: AbortSignal) {
  return apiRequest<Capability>('/assets/' + encodeURIComponent(id) + '/preview', { signal });
}

export async function readPreviewBytes(id: string, maxBytes: number, signal: AbortSignal) {
  const response = await fetch(previewUrl(id, 'content'), {
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    credentials: 'omit',
  });
  if (!response.ok || !response.body)
    throw new ApiError('Preview content is unavailable.', 'http', response.status);
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maxBytes) throw new Error('The browser preview size limit was exceeded.');
      chunks.push(value);
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  const result = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    result.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return result.buffer;
}
