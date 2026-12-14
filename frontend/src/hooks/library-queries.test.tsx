import { QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { PropsWithChildren } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createQueryClient, retryRead } from '@/app/query-client';
import { ApiError } from '@/services/api/client';
import {
  useAssets,
  useAsset,
  useAssetFacets,
  useCategories,
  usePackageAssets,
  useProjects,
  useDependencies,
  useRecursiveDependencies,
  useBackendHealth,
  useDatabaseHealth,
} from './useLibraryQueries';
import { useImportMutations } from './useImportMutations';
import {
  asset,
  itemPackage,
  jsonResponse,
  mockLibraryFetch,
  page,
  searchAsset,
  searchPage,
} from '@/test/api-fixtures';
function setup() {
  const client = createQueryClient();
  client.setDefaultOptions({
    queries: { retry: false, gcTime: 0, staleTime: 30_000 },
    mutations: { retry: false },
  });
  function Wrapper({ children }: PropsWithChildren) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  }
  return { client, wrapper: Wrapper };
}
beforeEach(() => vi.stubGlobal('fetch', mockLibraryFetch()));
afterEach(() => vi.unstubAllGlobals());
describe('query hooks and lifecycle', () => {
  it('keys searches by all criteria and cancels the superseded request', async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url, init) =>
          new Promise((_resolve, reject) => {
            signals.push(init.signal);
            init.signal.addEventListener('abort', () =>
              reject(new DOMException('Aborted', 'AbortError')),
            );
          }),
      ),
    );
    const { result, rerender, unmount } = renderHook(({ q }) => useAssets({ q }), {
      ...setup(),
      initialProps: { q: 'old' },
    });
    await waitFor(() => expect(signals).toHaveLength(1));
    rerender({ q: 'new' });
    await waitFor(() => expect(signals).toHaveLength(2));
    expect(signals[0].aborted).toBe(true);
    expect(result.current.isError).toBe(false);
    unmount();
    expect(signals[1].aborted).toBe(true);
  });
  it('fetches another page and keeps filter criteria in its query key', async () => {
    const { result, rerender } = renderHook(
      ({ offset }) => useAssets({ q: 'player', offset, limit: 5 }),
      { ...setup(), initialProps: { offset: 0 } },
    );
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    rerender({ offset: 5 });
    await waitFor(() => expect(result.current.data?.offset).toBe(5));
    expect(
      vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url)).searchParams.get('q')),
    ).toEqual(['player', 'player']);
  });
  it('reuses fresh category data instead of fetching it twice', async () => {
    const config = setup();
    const first = renderHook(() => useCategories(), config);
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    first.unmount();
    const second = renderHook(() => useCategories(), config);
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it('does not request absent detail IDs or explicitly disabled searches', async () => {
    renderHook(() => {
      useAsset(undefined);
      usePackageAssets(undefined);
      useAssets({}, false);
      useAssetFacets({}, false);
    }, setup());
    expect(fetch).not.toHaveBeenCalled();
  });
  it('keeps missing metadata and nullable GUIDs in asset detail', async () => {
    const { result } = renderHook(() => useAsset(asset.id), setup());
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.unity_guid).toBeNull();
    expect(result.current.data?.metadata).toEqual(asset.metadata);
  });
  it('forwards project type and dependency traversal bounds', async () => {
    const { result } = renderHook(
      () => ({
        projects: useProjects({ project_type: 'archived_game' }),
        dependencies: useDependencies(asset.id, { limit: 3 }),
        recursive: useRecursiveDependencies(asset.id, { max_depth: 2, max_nodes: 8 }),
      }),
      setup(),
    );
    await waitFor(() =>
      expect(Object.values(result.current).every((query) => query.isSuccess)).toBe(true),
    );
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
    expect(urls.some((url) => url.includes('project_type=archived_game'))).toBe(true);
    expect(urls.some((url) => url.includes('max_depth=2&max_nodes=8'))).toBe(true);
  });
  it('exposes health failures without automatic retries', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'Unavailable' }, 503)));
    const { result } = renderHook(
      () => ({ backend: useBackendHealth(), database: useDatabaseHealth() }),
      setup(),
    );
    await waitFor(() =>
      expect(result.current.backend.isError && result.current.database.isError).toBe(true),
    );
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it('retains old data when a background refresh fails', async () => {
    const mock = vi.mocked(fetch);
    mock.mockResolvedValueOnce(jsonResponse(searchPage));
    const { result } = renderHook(() => useAssets(), setup());
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    mock.mockResolvedValue(jsonResponse({ detail: 'Unavailable' }, 503));
    await act(async () => {
      await result.current.refetch();
    });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.data?.items[0]).toEqual(searchAsset);
  });
  it('accepts a genuine empty page as success', async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse({ ...searchPage, ...page([]) }));
    const { result } = renderHook(() => useAssets(), setup());
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.items).toEqual([]);
    expect(result.current.data?.total).toBe(0);
  });
});
describe('retry policy and import preparation', () => {
  it('retries a transient read once and never retries validation, cancellation or protocol errors', () => {
    expect(retryRead(0, new ApiError('offline', 'network'))).toBe(true);
    expect(retryRead(1, new ApiError('offline', 'network'))).toBe(false);
    expect(retryRead(0, new ApiError('server', 'http', 503))).toBe(true);
    for (const error of [
      new ApiError('invalid', 'validation', 422),
      new ApiError('missing', 'http', 404),
      new ApiError('empty', 'protocol'),
      new DOMException('Aborted', 'AbortError'),
    ])
      expect(retryRead(0, error)).toBe(false);
    expect(createQueryClient().getDefaultOptions().mutations?.retry).toBe(false);
  });
  it('invalidates library reads after an explicit successful import mutation', async () => {
    const config = setup();
    const invalidate = vi.spyOn(config.client, 'invalidateQueries');
    const { result } = renderHook(() => useImportMutations(), config);
    await act(async () => {
      await result.current.packageImport.mutateAsync({ file: new File(['test'], 'test.zip') });
    });
    await waitFor(() => expect(result.current.packageImport.isSuccess).toBe(true));
    expect(invalidate).toHaveBeenCalledTimes(5);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['logical-assets'] });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it('does not retry failed mutations and invalidates failed import records too', async () => {
    vi.mocked(fetch).mockResolvedValue(
      jsonResponse({ detail: 'Unsafe archive', package_id: itemPackage.id }, 415),
    );
    const config = setup();
    const invalidate = vi.spyOn(config.client, 'invalidateQueries');
    const { result } = renderHook(() => useImportMutations(), config);
    await act(async () => {
      await expect(
        result.current.projectArchiveImport.mutateAsync({ file: new File(['test'], 'test.rar') }),
      ).rejects.toMatchObject({ packageId: itemPackage.id });
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(invalidate).toHaveBeenCalledTimes(5);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['logical-assets'] });
  });
});
