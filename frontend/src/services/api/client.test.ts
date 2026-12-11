import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, apiErrorMessage, createApiClient, queryString } from './client';
import { jsonResponse } from '@/test/api-fixtures';
const request = createApiClient('http://localhost:8000/api/v1/');
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
describe('typed HTTP client', () => {
  it('encodes phrases and preserves false, zero and an extensionless filter', async () => {
    const mock = vi.fn().mockResolvedValue(jsonResponse({ items: [] }));
    vi.stubGlobal('fetch', mock);
    await request('/assets', {
      params: {
        q: 'rock & caf\u00e9 / + %',
        offset: 0,
        has_duplicates: false,
        extension: '',
        unset: undefined,
        nothing: null,
      },
    });
    const [url, init] = mock.mock.calls[0];
    const parsed = new URL(url);
    expect(parsed.pathname).toBe('/api/v1/assets');
    expect(Object.fromEntries(parsed.searchParams)).toEqual({
      q: 'rock & caf\u00e9 / + %',
      offset: '0',
      has_duplicates: 'false',
      extension: '',
    });
    expect(init.credentials).toBe('omit');
    expect(init.headers).toEqual({ Accept: 'application/json' });
    expect(queryString({})).toBe('');
  });
  it('returns typed JSON without changing nullable fields', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ unity_guid: null })));
    expect(await request('/assets/id')).toEqual({ unity_guid: null });
  });
  it('posts JSON with the matching content type', async () => {
    const mock = vi.fn().mockResolvedValue(jsonResponse({ id: 'project' }));
    vi.stubGlobal('fetch', mock);
    await request('/projects/import', { method: 'POST', body: { path: 'C:\\Allowed\\Game' } });
    expect(mock.mock.calls[0][1]).toMatchObject({
      method: 'POST',
      body: JSON.stringify({ path: 'C:\\Allowed\\Game' }),
      headers: { 'Content-Type': 'application/json' },
    });
  });
  it('lets the browser set multipart boundaries', async () => {
    const mock = vi.fn().mockResolvedValue(jsonResponse({ id: 'package' }));
    vi.stubGlobal('fetch', mock);
    const body = new FormData();
    body.append('file', new File(['archive'], 'sample.zip'));
    await request('/packages/import', { method: 'POST', body });
    expect(mock.mock.calls[0][1].body).toBe(body);
    expect(mock.mock.calls[0][1].headers).not.toHaveProperty('Content-Type');
  });
  it('retains FastAPI validation locations without retaining submitted values', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            detail: [
              {
                loc: ['query', 'limit'],
                msg: 'Must be at most 100',
                type: 'less_than_equal',
                input: 'sensitive',
              },
            ],
          },
          422,
        ),
      ),
    );
    await expect(request('/assets')).rejects.toMatchObject({
      kind: 'validation',
      status: 422,
      issues: [{ loc: ['query', 'limit'], msg: 'Must be at most 100', type: 'less_than_equal' }],
    });
  });
  it('keeps import failure package IDs and a clear 4xx message', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse({ detail: 'Unsafe archive.', package_id: 'failed-id' }, 415),
        ),
    );
    await expect(request('/packages/import', { method: 'POST' })).rejects.toMatchObject({
      status: 415,
      packageId: 'failed-id',
      message: 'Unsafe archive.',
    });
  });
  it('does not expose server or proxy diagnostics on service failures', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ detail: 'postgresql://secret' }, 503)),
    );
    await expect(request('/health/db')).rejects.toMatchObject({
      status: 503,
      message: 'The library service is unavailable. Please try again shortly.',
    });
  });
  it.each([
    ['', 200],
    ['null', 200],
    ['<html>proxy</html>', 200],
    ['', 204],
  ])('rejects empty/unreadable success %s / %s', async (body, status) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(status === 204 ? null : body, { status })),
    );
    await expect(request('/assets')).rejects.toMatchObject({ kind: 'protocol' });
  });
  it('handles a non-JSON HTTP error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('<html>private proxy</html>', { status: 502 })),
    );
    await expect(request('/assets')).rejects.toMatchObject({ kind: 'http', status: 502 });
  });
  it('distinguishes a network outage from an empty result', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(request('/assets')).rejects.toMatchObject({ kind: 'network' });
    expect(apiErrorMessage(Error('internal detail'))).not.toContain('internal detail');
  });
  it('preserves caller cancellation without turning it into a network failure', async () => {
    const abortError = new DOMException('Aborted', 'AbortError');
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url, init) =>
          new Promise((_resolve, reject) =>
            init.signal.addEventListener('abort', () => reject(abortError)),
          ),
      ),
    );
    const controller = new AbortController();
    const pending = request('/assets', { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toBe(abortError);
  });
  it('bounds slow requests and releases timers', async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url, init) =>
          new Promise((_resolve, reject) =>
            init.signal.addEventListener('abort', () =>
              reject(new DOMException('Aborted', 'AbortError')),
            ),
          ),
      ),
    );
    const result = request('/assets', { timeoutMs: 50 }).catch((error) => error);
    await vi.advanceTimersByTimeAsync(50);
    expect(await result).toBeInstanceOf(ApiError);
    expect(await result).toMatchObject({ kind: 'timeout' });
    expect(vi.getTimerCount()).toBe(0);
  });
  it('rejects cross-origin paths before making a request', async () => {
    const mock = vi.fn();
    vi.stubGlobal('fetch', mock);
    await expect(request('//other.example/assets')).rejects.toThrow('API-relative');
    expect(mock).not.toHaveBeenCalled();
  });
});
