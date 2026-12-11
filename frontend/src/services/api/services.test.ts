import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assetsApi } from './assets';
import { healthApi } from './health';
import { packagesApi } from './packages';
import { projectsApi } from './projects';
import { dependenciesApi } from './dependencies';
import { mockLibraryFetch, asset, project, itemPackage } from '@/test/api-fixtures';
beforeEach(() => vi.stubGlobal('fetch', mockLibraryFetch()));
afterEach(() => vi.unstubAllGlobals());
describe('backend endpoint services', () => {
  it.each([
    ['health', '/health', () => healthApi.backend()],
    ['database', '/health/db', () => healthApi.database()],
    ['categories', '/categories', () => assetsApi.categories()],
    [
      'search',
      '/assets',
      () =>
        assetsApi.search({
          q: 'player',
          limit: 5,
          offset: 5,
          sort: 'file_size',
          order: 'desc',
          has_duplicates: false,
        }),
    ],
    [
      'facets',
      '/assets/facets',
      () =>
        assetsApi.facets({
          q: 'player',
          category_slug: 'scripts',
          facet_offset: 0,
          facet_limit: 5,
        }),
    ],
    ['asset', `/assets/${asset.id}`, () => assetsApi.detail(asset.id)],
    [
      'groups',
      '/assets/duplicates',
      () => assetsApi.duplicates({ limit: 2, member_limit: 3, member_offset: 1 }),
    ],
    [
      'matches',
      `/assets/${asset.id}/duplicates`,
      () => assetsApi.assetDuplicates(asset.id, { offset: 2, limit: 4 }),
    ],
    ['packages', '/packages', () => packagesApi.list({ offset: 20, limit: 20 })],
    ['package', `/packages/${itemPackage.id}`, () => packagesApi.detail(itemPackage.id)],
    [
      'contents',
      `/packages/${itemPackage.id}/assets`,
      () => packagesApi.assets(itemPackage.id, { limit: 5 }),
    ],
    ['projects', '/projects', () => projectsApi.list({ project_type: 'archived_game', limit: 5 })],
    ['project', `/projects/${project.id}`, () => projectsApi.detail(project.id)],
    [
      'direct',
      `/assets/${asset.id}/dependencies`,
      () => dependenciesApi.direct(asset.id, { offset: 1, limit: 5 }),
    ],
    [
      'recursive',
      `/assets/${asset.id}/dependencies/recursive`,
      () => dependenciesApi.recursive(asset.id, { max_depth: 2, max_nodes: 10 }),
    ],
    [
      'reverse',
      `/assets/${asset.id}/dependents`,
      () => dependenciesApi.dependents(asset.id, { limit: 5 }),
    ],
    [
      'graph',
      `/assets/${asset.id}/dependency-graph`,
      () => dependenciesApi.graph(asset.id, { max_depth: 0, max_nodes: 1 }),
    ],
  ])('requests the actual %s endpoint', async (_name, path, run) => {
    await run();
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(new URL(String(url)).pathname).toBe('/api/v1' + path);
    expect(init?.method).toBe('GET');
    expect(init?.signal).toBeInstanceOf(AbortSignal);
  });
  it('forwards pagination and graph bounds without changing their names', async () => {
    await dependenciesApi.graph(asset.id, { max_depth: 0, max_nodes: 1 });
    expect(new URL(String(vi.mocked(fetch).mock.calls[0][0])).search).toBe(
      '?max_depth=0&max_nodes=1',
    );
    await assetsApi.duplicates({ offset: 5, limit: 2, member_offset: 3, member_limit: 4 });
    expect(
      Object.fromEntries(new URL(String(vi.mocked(fetch).mock.calls[1][0])).searchParams),
    ).toEqual({ offset: '5', limit: '2', member_offset: '3', member_limit: '4' });
  });
  it.each([
    ['/packages/import', (file: File, signal: AbortSignal) => packagesApi.import(file, signal)],
    [
      '/projects/import/archive',
      (file: File, signal: AbortSignal) => projectsApi.importArchive(file, signal),
    ],
  ])('prepares one-file multipart import at %s', async (path, run) => {
    const controller = new AbortController();
    const file = new File(['test'], 'fixture.rar');
    await run(file, controller.signal);
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(new URL(String(url)).pathname).toBe('/api/v1' + path);
    expect(init?.method).toBe('POST');
    const body = init?.body as FormData;
    expect([...body.keys()]).toEqual(['file']);
    expect(body.get('file')).toBe(file);
    expect(init?.headers).not.toHaveProperty('Content-Type');
  });
  it('prepares local project import as JSON with no extra fields', async () => {
    await projectsApi.importLocal({ path: 'C:\\Allowed\\Project' });
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toMatch(/\/projects\/import$/);
    expect(JSON.parse(String(init?.body))).toEqual({ path: 'C:\\Allowed\\Project' });
  });
});
