import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import {
  asset,
  facets,
  itemPackage,
  jsonResponse,
  mockLibraryFetch,
  page,
  searchPage,
} from '@/test/api-fixtures';
function openAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}
beforeEach(() => vi.stubGlobal('fetch', mockLibraryFetch()));
afterEach(() => vi.unstubAllGlobals());
describe('temporary screens with API data', () => {
  it('loads search and matching facets from the same criteria', async () => {
    openAt(
      '/assets?q=player&category_slug=scripts&has_duplicates=false&limit=5&sort=file_size&order=desc',
    );
    expect(
      await screen.findByRole('link', { name: 'Player.cs' }, { timeout: 10000 }),
    ).toHaveAttribute('href', `/assets/${asset.id}`);
    expect(
      await within(screen.getByLabelText('Category', { selector: 'select' })).findByRole('option', {
        name: 'Scripts (1)',
      }),
    ).toBeInTheDocument();
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url)));
    const listing = urls.find((url) => url.pathname.endsWith('/assets'))!;
    const counts = urls.find((url) => url.pathname.endsWith('/facets'))!;
    expect(listing.searchParams.get('limit')).toBe('5');
    expect(listing.searchParams.get('sort')).toBe('file_size');
    expect(counts.searchParams.get('q')).toBe('player');
    expect(counts.searchParams.get('category_slug')).toBe('scripts');
    expect(counts.searchParams.get('has_duplicates')).toBe('false');
    expect(counts.searchParams.has('limit')).toBe(false);
    expect(counts.searchParams.has('sort')).toBe(false);
  });
  it('paginates results while preserving URL filters', async () => {
    vi.stubGlobal(
      'fetch',
      mockLibraryFetch().mockImplementation(async (input) => {
        const url = new URL(String(input));
        if (url.pathname.endsWith('/assets'))
          return jsonResponse({
            ...searchPage,
            total: 4,
            offset: Number(url.searchParams.get('offset') || 0),
            limit: 2,
            has_more: true,
          });
        if (url.pathname.endsWith('/facets')) return jsonResponse(facets);
        if (url.pathname.endsWith('/categories')) return jsonResponse([]);
        return jsonResponse({ ...page([]), compatibility_note: 'Binary content only.' });
      }),
    );
    openAt('/assets?q=player&category_slug=scripts&limit=2');
    const nav = await screen.findByRole('navigation', { name: 'assets pagination' });
    expect(within(nav).getByRole('button', { name: 'Previous' })).toBeDisabled();
    fireEvent.click(within(nav).getByRole('button', { name: 'Next' }));
    await waitFor(() =>
      expect(
        vi.mocked(fetch).mock.calls.some(([url]) => {
          const query = new URL(String(url)).searchParams;
          return (
            query.get('offset') === '2' &&
            query.get('q') === 'player' &&
            query.get('category_slug') === 'scripts'
          );
        }),
      ).toBe(true),
    );
    expect(await screen.findByText('3–4 of 4 assets')).toBeVisible();
  });
  it('opens package contents in the filtered Full Collection and preserves them on inspection return', async () => {
    openAt('/vault');
    fireEvent.click((await screen.findAllByRole('link', { name: itemPackage.name }))[0]);
    await screen.findByRole('heading', { name: 'Package contents', level: 1 });
    expect(await screen.findByRole('heading', { name: itemPackage.name })).toBeVisible();
    expect(await screen.findByRole('link', { name: 'Browse All Assets' })).toHaveAttribute(
      'href',
      `/assets?package_id=${itemPackage.id}`,
    );
    const category = await screen.findByRole('link', { name: 'Scripts, 1 asset' });
    expect(category).toHaveAttribute(
      'href',
      `/assets?package_id=${itemPackage.id}&category_slug=scripts`,
    );
    fireEvent.click(category);
    fireEvent.click(await screen.findByRole('link', { name: asset.name }));
    expect(await screen.findByRole('heading', { name: 'Inspection Room' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Back to All Assets' }));
    expect(await screen.findByRole('link', { name: asset.name })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Remove Category filter Scripts' })).toBeVisible();
    const requests = vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url)));
    expect(
      requests.some(
        (url) =>
          url.pathname.endsWith('/assets') &&
          url.searchParams.get('package_id') === itemPackage.id &&
          url.searchParams.get('category_slug') === 'scripts',
      ),
    ).toBe(true);
    expect(
      requests.some((url) => url.pathname.endsWith(`/packages/${itemPackage.id}/assets`)),
    ).toBe(false);
  });
  it('shows asset metadata, duplicate and dependency coverage data', async () => {
    openAt(`/assets/${asset.id}`);
    expect(await screen.findByRole('heading', { name: asset.name })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Advanced Details' }));
    expect(screen.getByText('Not available')).toBeVisible();
    fireEvent.click(screen.getByText('Unity metadata and annotations'));
    expect(screen.getByText(/Keep this annotation/)).toBeVisible();
    expect(await screen.findByText('0 other matching assets.')).toBeVisible();
    const direct = screen.getByRole('region', { name: 'Direct dependencies' });
    expect(await within(direct).findByText('No direct dependencies detected.')).toBeVisible();
    expect(within(direct).getByText('Unsupported')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Asset Universe' }));
    expect(await screen.findByText(/1 nodes · 0 edges/)).toBeVisible();
  });
  it('shows both backend and real database health results on Workshop', async () => {
    openAt('/workshop');
    expect(await screen.findByText('Backend: ok', {}, { timeout: 10000 })).toBeVisible();
    expect(await screen.findByText('PostgreSQL: connected')).toBeVisible();
  });
  it('shows a genuine empty result without fabricated assets', async () => {
    const mock = mockLibraryFetch();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input, init) =>
        String(input).includes('/assets?')
          ? jsonResponse({ ...searchPage, ...page([]) })
          : mock(input, init),
      ),
    );
    openAt('/assets?q=no-match&view=files');
    expect(await screen.findByText('No matching assets.')).toBeVisible();
    expect(screen.queryByRole('link', { name: asset.name })).toBeNull();
  });
  it('shows field-level backend validation errors without retrying 422s', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () =>
      jsonResponse(
        {
          detail: [
            { loc: ['query', 'unity_guid'], msg: 'Must be hexadecimal', type: 'value_error' },
          ],
        },
        422,
      ),
    );
    vi.stubGlobal('fetch', fetch);
    openAt('/assets?unity_guid=bad');
    const messages = await screen.findAllByRole('list', { name: 'Invalid request fields' });
    expect(messages[0]).toHaveTextContent('query.unity_guid');
    expect(screen.queryByRole('list', { name: 'Assets' })).toBeNull();
    expect(
      fetch.mock.calls.filter(([url]) => new URL(String(url)).pathname.endsWith('/assets')),
    ).toHaveLength(1);
  });
  it('handles a network outage and allows a manual retry', async () => {
    const mock = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    vi.stubGlobal('fetch', mock);
    openAt('/workshop');
    expect((await screen.findAllByText(/Cannot reach the library/))[0]).toBeVisible();
    mock.mockResolvedValue(jsonResponse({ status: 'ok' }));
    fireEvent.click(screen.getAllByRole('button', { name: 'Try again' })[0]);
    expect(await screen.findByText('Backend: ok', {}, { timeout: 10000 })).toBeVisible();
  });
  it('does not submit searches with invalid URL pagination', async () => {
    openAt('/assets?limit=500');
    expect(await screen.findByText('Check the URL filters.')).toBeVisible();
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(([url]) => new URL(String(url)).pathname.endsWith('/assets')),
    ).toBe(false);
  });
});
