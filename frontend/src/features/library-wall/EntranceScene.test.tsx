import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { EntranceScene } from './EntranceScene';
import { category, jsonResponse, mockLibraryFetch, searchPage } from '@/test/api-fixtures';

const scroll = vi.fn();
const previousScroll = HTMLElement.prototype.scrollIntoView;
function openScene() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <EntranceScene />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
function media(reduced: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({
      matches: query === '(prefers-reduced-motion: reduce)' && reduced,
      media: query,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  );
}
beforeEach(() => {
  vi.stubGlobal('fetch', mockLibraryFetch());
  HTMLElement.prototype.scrollIntoView = scroll;
});
afterEach(() => {
  vi.unstubAllGlobals();
  HTMLElement.prototype.scrollIntoView = previousScroll;
});

describe('creative entrance', () => {
  it('presents ARCA identity and original named artwork without a temporary hero', async () => {
    openScene();
    expect(screen.getByRole('heading', { name: 'ARCA!', level: 1 })).toBeVisible();
    expect(screen.getByText(/Old assets\./)).toHaveTextContent('Old assets.New stories.');
    expect(screen.getByRole('img', { name: /Original ARCA Replay arcade cabinet/ })).toBeVisible();
    expect(
      screen.getByRole('img', { name: /Patch, ARCA’s original book-shaped collectible/ }),
    ).toBeVisible();
    expect(screen.getByRole('img', { name: /Original Second Life print/ })).toBeVisible();
    expect(screen.queryByText('Temporary page foundation')).toBeNull();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('A whole lot of possibility.'),
    );
  });
  it('uses actual API totals instead of a fixed asset count', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input) =>
        String(input).includes('/categories')
          ? jsonResponse([category, { ...category, id: 'another', slug: 'other' }])
          : jsonResponse({ ...searchPage, total: 27 }),
      ),
    );
    openScene();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('27 assets. 2 categories.'),
    );
    expect(screen.queryByText('3,691')).toBeNull();
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url)));
    expect(urls.find((url) => url.pathname.endsWith('/assets'))?.searchParams.get('limit')).toBe(
      '1',
    );
  });
  it('distinguishes an empty real library from an unavailable service', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input) =>
        String(input).includes('/categories')
          ? jsonResponse([])
          : jsonResponse({ ...searchPage, items: [], total: 0 }),
      ),
    );
    openScene();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('0 assets. 0 categories.'),
    );
  });
  it('keeps the entrance and start control usable while statistics load', () => {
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
    openScene();
    expect(screen.getByRole('status')).toHaveTextContent('Counting the good bits');
    fireEvent.click(screen.getByRole('link', { name: /Press Start/ }));
    expect(screen.getByRole('region', { name: 'The Library Wall' })).toHaveFocus();
  });
  it('handles unavailable totals without fabricated numbers or hiding navigation', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')));
    openScene();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(
        'Live totals are temporarily unavailable.',
      ),
    );
    expect(screen.getByRole('link', { name: /jump straight into All Assets/ })).toHaveAttribute(
      'href',
      '/assets',
    );
    expect(screen.getByRole('link', { name: 'Full Collection' })).toHaveAttribute(
      'href',
      '/assets',
    );
  });
  it.each([true, false])(
    'advances to the shared threshold with reduced motion = %s',
    async (reduced) => {
      media(reduced);
      openScene();
      const start = screen.getByRole('link', { name: /Press Start/ });
      expect(start).toHaveAttribute('href', '#library-wall');
      fireEvent.click(start);
      expect(scroll).toHaveBeenCalledWith({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'nearest',
        inline: 'nearest',
      });
      expect(screen.getByRole('region', { name: 'The Library Wall' })).toHaveFocus();
      expect(screen.getByText(/Category exhibitions are taking shape/)).toBeVisible();
      await waitFor(() =>
        expect(screen.getByRole('status')).toHaveTextContent('A whole lot of possibility.'),
      );
    },
  );
  it('preserves the native anchor behavior for modified clicks', async () => {
    openScene();
    fireEvent.click(screen.getByRole('link', { name: /Press Start/ }), { ctrlKey: true });
    expect(scroll).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('A whole lot of possibility.'),
    );
  });
  it('keeps decorative wall and floor surfaces outside the accessibility tree', async () => {
    const { container } = openScene();
    expect(container.querySelector('.exhibition-wall')).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelector('.exhibition-floor')).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelector('[data-camera-track]')).toContainElement(
      screen.getByRole('heading', { name: 'ARCA!' }),
    );
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('A whole lot of possibility.'),
    );
  });
});
