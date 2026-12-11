import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CATEGORY_VISUALS } from '@/features/asset-library/category-visuals';
import { EntranceScene } from './EntranceScene';
import { categoryHref } from './category-link';
import { facets, jsonResponse, searchPage } from '@/test/api-fixtures';
import type { Category } from '@/types/api';

const apiCategories: Category[] = Object.entries(CATEGORY_VISUALS).map(([slug, visual], index) => ({
  id: `90000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
  name: visual.name,
  slug,
  description: null,
  icon: null,
  parent_id: null,
}));
const apiFacets = {
  ...facets,
  categories: {
    ...facets.categories,
    total: apiCategories.length,
    items: apiCategories.map((item, index) => ({ ...item, count: index === 0 ? 0 : index * 10 })),
  },
};

function openExhibition(fetchMock: typeof fetch) {
  vi.stubGlobal('fetch', fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <EntranceScene />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe('live category exhibitions', () => {
  it('renders all API categories as objects and a direct category directory using one facet read', async () => {
    const requests: URL[] = [];
    const fetchMock = vi.fn<typeof fetch>(async (input) => {
      const url = new URL(String(input));
      requests.push(url);
      if (url.pathname.endsWith('/categories')) return jsonResponse(apiCategories);
      if (url.pathname.endsWith('/assets/facets')) return jsonResponse(apiFacets);
      if (url.pathname.endsWith('/assets')) return jsonResponse(searchPage);
      throw new Error(`Unexpected request: ${url.pathname}`);
    });
    const { container } = openExhibition(fetchMock);
    const directory = container.querySelector<HTMLDetailsElement>('[data-category-directory]')!;
    fireEvent.click(within(directory).getByText('Browse categories'));
    await waitFor(() => expect(within(directory).getAllByRole('link')).toHaveLength(15));
    expect(container.querySelectorAll('[data-category-link]')).toHaveLength(15);
    const scripts = apiCategories.find((item) => item.slug === 'scripts')!;
    expect(within(directory).getByRole('link', { name: /Scripts, 0 assets/ })).toHaveAttribute(
      'href',
      categoryHref(scripts),
    );
    expect(screen.getByRole('region', { name: 'The Bookshelf' })).toBeInTheDocument();
    for (const heading of [
      'Record Corner',
      'The Collectibles',
      'Motion Studio',
      'The Art Wall',
      'Material Lab',
      'World Builder',
      'Mystery Box',
    ])
      expect(screen.getByRole('heading', { name: heading })).toBeVisible();
    expect(requests.filter((url) => url.pathname.endsWith('/categories'))).toHaveLength(1);
    expect(requests.filter((url) => url.pathname.endsWith('/assets/facets'))).toHaveLength(1);
    expect(
      requests
        .find((url) => url.pathname.endsWith('/assets/facets'))
        ?.searchParams.get('facet_limit'),
    ).toBe('100');
  });

  it('shows catalog failure clearly and does not present category art as clickable', async () => {
    const fetchMock = vi.fn<typeof fetch>(async (input) => {
      const url = new URL(String(input));
      if (url.pathname.endsWith('/categories')) throw new TypeError('offline');
      if (url.pathname.endsWith('/assets/facets')) return jsonResponse(apiFacets);
      if (url.pathname.endsWith('/assets')) return jsonResponse(searchPage);
      throw new Error(`Unexpected request: ${url.pathname}`);
    });
    const { container } = openExhibition(fetchMock);
    const directory = container.querySelector<HTMLDetailsElement>('[data-category-directory]')!;
    fireEvent.click(within(directory).getByText('Browse categories'));
    await waitFor(() =>
      expect(within(directory).getByText(/The category catalog is unavailable/)).toBeVisible(),
    );
    expect(container.querySelectorAll('[data-category-link]')).toHaveLength(0);
  });
});
