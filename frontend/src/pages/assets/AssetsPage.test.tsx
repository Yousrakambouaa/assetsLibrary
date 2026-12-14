import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppProviders } from '@/app/providers';
import { facets, jsonResponse, mockLibraryFetch, searchPage } from '@/test/api-fixtures';
import InspectionPage from '@/pages/inspection/InspectionPage';
import AssetsPage from './AssetsPage';

function Location() {
  return <output data-testid="collection-location">{useLocation().search}</output>;
}

function open(path = '/assets') {
  if (!path.includes('category_slug')) path += path.includes('?') ? '&view=files' : '?view=files';
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders>
        <Routes>
          <Route path="/assets" element={<AssetsPage />} />
          <Route path="/assets/:assetId" element={<InspectionPage />} />
        </Routes>
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  vi.stubGlobal('fetch', mockLibraryFetch());
});

afterEach(() => vi.unstubAllGlobals());

describe('Full Collection browsing', () => {
  it('restores the filtered collection and selection after opening the Inspection Room', async () => {
    open('/assets?category_slug=scripts&limit=48&offset=48&sort=file_size&order=desc');
    const link = await screen.findByRole('link', { name: 'Player.cs' });
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select Player.cs' }));
    fireEvent.click(screen.getByRole('button', { name: 'List' }));
    fireEvent.click(link);
    expect(await screen.findByRole('heading', { name: 'Inspection Room' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Back to All Assets' }));
    expect(await screen.findByRole('checkbox', { name: 'Select Player.cs' })).toBeChecked();
    expect(screen.getByRole('list', { name: 'Assets' })).toHaveAttribute('data-view', 'list');
    expect(screen.getByLabelText('Assets per page')).toHaveValue('48');
    expect(screen.getByLabelText('Sort by')).toHaveValue('file_size');
    expect(screen.getByLabelText('Order')).toHaveValue('desc');
    expect(screen.getByTestId('collection-location')).toHaveTextContent('offset=48');
    expect(screen.getByTestId('collection-location')).toHaveTextContent('category_slug=scripts');
  });

  it('offers a retry when a requested page returns an API error', async () => {
    const fallback = mockLibraryFetch();
    let fail = true;
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof globalThis.fetch>(async (input, init) => {
        if (new URL(String(input)).pathname.endsWith('/assets') && fail) {
          return jsonResponse({ detail: 'This page is temporarily unavailable.' }, 403);
        }
        return fallback(input, init);
      }),
    );
    open('/assets?offset=24');
    expect(await screen.findByText('Could not load this page')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Return to first page' })).toBeVisible();
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('link', { name: 'Player.cs' })).toBeVisible();
  });

  it('keeps selection across server pages and view changes, then lets users review and remove it', async () => {
    const first = searchPage.items[0];
    const second = { ...first, id: 'second-asset', name: 'Second.cs', has_duplicates: true };
    const fallback = mockLibraryFetch();
    const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
      const url = new URL(String(input));
      if (!url.pathname.endsWith('/assets')) return fallback(input, init);
      const offset = Number(url.searchParams.get('offset') ?? 0);
      return jsonResponse({
        ...searchPage,
        items: [offset ? second : first],
        offset,
        limit: 24,
        total: 25,
        has_more: offset === 0,
        next_offset: offset ? null : 24,
      });
    });
    vi.stubGlobal('fetch', fetch);
    open();

    const assetLink = await screen.findByRole('link', { name: first.name });
    expect(assetLink).toHaveAttribute('href', '/assets/' + first.id);
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select ' + first.name }));
    expect(screen.getByText('1 selected')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'List' }));
    expect(screen.getByRole('list', { name: 'Assets' })).toHaveAttribute('data-view', 'list');
    expect(localStorage.getItem('arca.collection.view')).toBe('list');

    fireEvent.click(
      within(screen.getByRole('navigation', { name: 'assets pagination' })).getByRole('button', {
        name: 'Next',
      }),
    );
    expect(await screen.findByRole('link', { name: second.name })).toBeVisible();
    expect(screen.getByText('Duplicate')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Select current page' }));
    expect(screen.getByText('2 selected')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Review selection' }));
    fireEvent.click(
      screen.getByRole('button', { name: 'Remove ' + first.name + ' from selection' }),
    );
    expect(screen.getByText('1 selected')).toBeVisible();
    expect(screen.getByRole('checkbox', { name: 'Select ' + second.name })).toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: 'Clear selection' }));
    const confirmation = screen.getByRole('dialog', { name: 'Clear selected assets?' });
    fireEvent.click(within(confirmation).getByRole('button', { name: 'Clear selection' }));
    expect(screen.getByText('0 selected')).toBeVisible();

    const paths = fetch.mock.calls.map(([url]) => new URL(String(url)).pathname);
    expect(paths.filter((path) => path.endsWith('/facets'))).toHaveLength(1);
    expect(paths.some((path) => /\/assets\/.+/.test(path) && !path.endsWith('/facets'))).toBe(
      false,
    );
  });

  it('debounces search, keeps its input focused and sends only the final phrase at the first page', async () => {
    const fetch = vi.mocked(globalThis.fetch);
    open('/assets?offset=24&category_slug=scripts');
    await screen.findByRole('link', { name: 'Player.cs' });
    const input = screen.getByRole('searchbox', { name: 'Search by asset name or path' });
    input.focus();
    fireEvent.change(input, { target: { value: 'pl' } });
    fireEvent.change(input, { target: { value: 'player' } });
    await waitFor(() =>
      expect(screen.getByTestId('collection-location')).toHaveTextContent('q=player'),
    );
    expect(screen.getByTestId('collection-location')).not.toHaveTextContent('offset=');
    expect(input).toHaveFocus();
    await waitFor(() =>
      expect(
        fetch.mock.calls.some(([url]) => new URL(String(url)).searchParams.get('q') === 'player'),
      ).toBe(true),
    );
    expect(
      fetch.mock.calls.some(([url]) => new URL(String(url)).searchParams.get('q') === 'pl'),
    ).toBe(false);
    fireEvent.click(screen.getByRole('button', { name: 'Remove Search filter player' }));
    expect(screen.getByTestId('collection-location')).not.toHaveTextContent('q=');
    expect(screen.getByTestId('collection-location')).toHaveTextContent('category_slug=scripts');
  });

  it('combines advanced filters with the exhibition category and shares the criteria with facets', async () => {
    const fetch = vi.mocked(globalThis.fetch);
    open('/assets?category_slug=scripts&offset=24');
    await screen.findByRole('link', { name: 'Player.cs' });
    const advanced = screen.getByText('Advanced filters');
    expect(advanced.closest('details')).not.toHaveAttribute('open');
    fireEvent.click(advanced);
    fireEvent.change(screen.getByLabelText('Minimum size (bytes)'), { target: { value: '1024' } });
    fireEvent.change(screen.getByLabelText('Duplicate status'), { target: { value: 'true' } });
    fireEvent.change(screen.getByLabelText('Dependency status'), { target: { value: 'missing' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply advanced filters' }));
    await waitFor(() => {
      const urls = fetch.mock.calls.map(([url]) => new URL(String(url)));
      for (const path of ['/assets', '/facets']) {
        expect(
          urls.some(
            (url) =>
              url.pathname.endsWith(path) &&
              url.searchParams.get('category_slug') === 'scripts' &&
              url.searchParams.get('min_file_size') === '1024' &&
              url.searchParams.get('has_duplicates') === 'true' &&
              url.searchParams.get('dependency_status') === 'missing' &&
              Number(url.searchParams.get('offset') ?? 0) === 0,
          ),
        ).toBe(true);
      }
    });
  });

  it('distinguishes an empty library from a search with no matches', async () => {
    const fallback = mockLibraryFetch();
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof globalThis.fetch>(async (input, init) => {
        const path = new URL(String(input)).pathname;
        if (path.endsWith('/assets')) return jsonResponse({ ...searchPage, items: [], total: 0 });
        if (path.endsWith('/facets')) return jsonResponse({ ...facets, total_assets: 0 });
        return fallback(input, init);
      }),
    );
    open('/assets?q=unknown');
    expect(await screen.findByText('No matching assets.')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    expect(await screen.findByText('No imported assets yet')).toBeVisible();
  });
});
