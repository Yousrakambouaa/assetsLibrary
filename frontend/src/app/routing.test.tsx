import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { BrowserRouter, MemoryRouter, useLocation, useNavigate } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '@/app/App';
import { mockLibraryFetch, jsonResponse } from '@/test/api-fixtures';

beforeEach(() => vi.stubGlobal('fetch', mockLibraryFetch()));
afterEach(() => vi.unstubAllGlobals());

function HistoryProbe() {
  const location = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="location">
        {location.pathname}
        {location.search}
      </output>
      <button onClick={() => navigate(-1)}>History back</button>
      <button onClick={() => navigate(1)}>History forward</button>
    </>
  );
}

function openAt(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <HistoryProbe />
    </MemoryRouter>,
  );
}

async function searchDialog(query = '') {
  const trigger = screen.getByRole('button', { name: 'Search assets' });
  trigger.focus();
  fireEvent.click(trigger);
  const dialog = await screen.findByRole('dialog', { name: 'Find your next story.' });
  const input = within(dialog).getByRole('searchbox', { name: 'Search the library' });
  if (query) fireEvent.change(input, { target: { value: query } });
  return { dialog, input, trigger };
}

describe('route foundations', () => {
  it.each([
    ['/', 'ARCA!', 'Explore'],
    ['/assets', 'Full Collection', 'Full Collection'],
    ['/assets/asset-123', 'Inspection Room', 'Inspection Room'],
    ['/vault', 'Game Vault', 'Game Vault'],
    ['/vault/package-123', 'Package contents', 'Package contents'],
    ['/workshop', 'Workshop', 'Workshop'],
    ['/collections', 'Saved collections', 'Saved collections'],
    ['/studio-studies', /Old assets\.\s*New stories\./, 'Studio studies'],
  ])('renders direct route %s with its document title', async (path, heading, title) => {
    openAt(path as string);
    expect(
      await screen.findByRole('heading', { name: heading, level: 1 }, { timeout: 10000 }),
    ).toBeVisible();
    expect(document.title).toBe(`${title} — ARCA!`);
    expect(screen.getAllByRole('main')).toHaveLength(1);
    expect(screen.getByRole('banner')).toBeInTheDocument();
  });

  it('opens the full collection using the shared search URL', async () => {
    openAt('/assets?q=player');
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByRole('searchbox', { name: 'Search reusable assets' })).toHaveValue('player');
    expect(await screen.findByRole('link', { name: 'Player' })).toHaveAttribute(
      'href',
      '/assets/logical/logical-player',
    );
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(
          ([url]) =>
            String(url).includes('/logical-assets?') &&
            new URL(String(url)).searchParams.get('q') === 'player',
        ),
    ).toBe(true);
  });

  it('shows route identifiers without claiming an asset or package exists', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ detail: 'Asset not found.' }, 404)),
    );
    openAt('/assets/unknown-id');
    await screen.findByRole('heading', { name: 'Inspection Room' });
    expect(await screen.findByText('unknown-id')).toBeVisible();
    expect(await screen.findByText('Asset not found.')).toBeVisible();
  });

  it('uses active parent states on asset and vault detail routes', async () => {
    openAt('/assets/asset-123');
    await screen.findByRole('heading', { name: 'Inspection Room' });
    const navigation = screen.getByRole('navigation', { name: 'Primary navigation' });
    expect(within(navigation).getByRole('link', { name: 'All Assets' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(within(navigation).getByRole('link', { name: 'Explore' })).not.toHaveAttribute(
      'aria-current',
    );
    fireEvent.click(within(navigation).getByRole('link', { name: 'Vault' }));
    await screen.findByRole('heading', { name: 'Game Vault' });
    expect(within(navigation).getByRole('link', { name: 'Vault' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('makes wordmark, collection and Workshop real links', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    expect(screen.getByRole('link', { name: 'ARCA! — Explore' })).toHaveAttribute('href', '/');
    fireEvent.click(screen.getByRole('link', { name: 'Workshop' }));
    await screen.findByRole('heading', { name: 'Workshop' });
    expect(screen.getByRole('link', { name: 'Workshop' })).toHaveAttribute('aria-current', 'page');
    fireEvent.click(screen.getByRole('link', { name: 'Saved collections' }));
    await screen.findByRole('heading', { name: 'Saved collections' });
    fireEvent.click(screen.getByRole('link', { name: 'ARCA! — Explore' }));
    await screen.findByRole('heading', { name: 'ARCA!' });
  });

  it('provides a creative catch-all with working recovery links', async () => {
    openAt('/no-such-room/deeper');
    await screen.findByRole('heading', { name: 'A little off the wall.' });
    expect(document.title).toBe('Off the map — ARCA!');
    fireEvent.click(screen.getByRole('link', { name: 'Back to Explore' }));
    await screen.findByRole('heading', { name: 'ARCA!' });
  });

  it('includes one skip link and a focusable main destination', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute(
      'href',
      '#app-main',
    );
    expect(screen.getByRole('main')).toHaveAttribute('tabindex', '-1');
  });
});

describe('global search', () => {
  it('opens with immediate input focus and Escape closes even a nonempty query', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const { input, trigger } = await searchDialog('player');
    expect(input).toHaveFocus();
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it.each([{ ctrlKey: true }, { metaKey: true }])(
    'supports global shortcut %j',
    async (modifiers) => {
      openAt('/vault');
      await screen.findByRole('heading', { name: 'Game Vault' });
      fireEvent.keyDown(document, { key: 'k', ...modifiers });
      const input = await screen.findByRole('searchbox', { name: 'Search the library' });
      expect(input).toHaveFocus();
      fireEvent.keyDown(document, { key: 'K', ...modifiers });
      expect(screen.getAllByRole('dialog')).toHaveLength(1);
      expect(input).toHaveFocus();
    },
  );

  it('does not intercept plain K, composing, repeating or alternate shortcuts', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    for (const event of [
      { key: 'k' },
      { key: 'k', ctrlKey: true, altKey: true },
      { key: 'k', ctrlKey: true, repeat: true },
      { key: 'k', ctrlKey: true, isComposing: true },
    ]) {
      fireEvent.keyDown(document, event);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    }
  });

  it('does not stack global search over a studio modal', async () => {
    openAt('/studio-studies');
    await screen.findByRole('heading', { name: /Old assets\.\s*New stories\./ });
    fireEvent.click(screen.getByRole('button', { name: 'Make something' }));
    const modal = screen.getByRole('dialog', { name: 'Every good thing starts somewhere.' });
    fireEvent.keyDown(document, { key: 'k', ctrlKey: true });
    expect(screen.getAllByRole('dialog')).toEqual([modal]);
  });

  it('submits a trimmed query using encoded URL parameters', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const query = '  rock & roll / café + 100%  ';
    const { dialog } = await searchDialog(query);
    fireEvent.submit(within(dialog).getByRole('search'));
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByTestId('location').textContent).toBe(
      '/assets?' + new URLSearchParams({ q: query.trim() }),
    );
    expect(screen.getByText(query.trim())).toBeVisible();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('preserves direct URL queries and prefills search when reopened', async () => {
    const query = '<script>alert("hello")</script> & stars';
    openAt('/assets?' + new URLSearchParams({ q: query }));
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByText(query)).toBeVisible();
    const { input } = await searchDialog();
    expect(input).toHaveValue(query);
    expect(document.querySelector('.query-phrase script')).toBeNull();
  });

  it('navigates to the plain listing for a whitespace search', async () => {
    openAt('/assets?q=old');
    await screen.findByRole('heading', { name: 'Full Collection' });
    const { dialog, input } = await searchDialog();
    fireEvent.change(input, { target: { value: '   ' } });
    fireEvent.submit(within(dialog).getByRole('search'));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/assets$/));
    expect(screen.queryByText('Your search phrase')).not.toBeInTheDocument();
  });

  it('clears with the button while preserving input focus', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const { input } = await searchDialog('hello');
    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(input).toHaveValue('');
    expect(input).toHaveFocus();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('rejects oversized direct-URL query submission without truncation', async () => {
    openAt('/assets?' + new URLSearchParams({ q: 'x'.repeat(257) }));
    await screen.findByRole('heading', { name: 'Full Collection' });
    const { dialog } = await searchDialog();
    fireEvent.submit(within(dialog).getByRole('search'));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('256 characters');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
});

describe('history and mobile navigation', () => {
  it('supports backward/forward history with query restoration', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const { dialog } = await searchDialog('Player.prefab');
    fireEvent.submit(within(dialog).getByRole('search'));
    await screen.findByRole('heading', { name: 'Full Collection' });
    fireEvent.click(screen.getByRole('button', { name: 'History back' }));
    await screen.findByRole('heading', { name: 'ARCA!' });
    fireEvent.click(screen.getByRole('button', { name: 'History forward' }));
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByText('Player.prefab')).toBeVisible();
  });

  it('reveals named mobile links and closes on navigation', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const toggle = screen.getByRole('button', { name: 'Open navigation' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('navigation', { name: 'Mobile navigation' })).not.toBeInTheDocument();
    fireEvent.click(toggle);
    const mobile = screen.getByRole('navigation', { name: 'Mobile navigation' });
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(within(mobile).getByRole('link', { name: 'Saved collections' }));
    await screen.findByRole('heading', { name: 'Saved collections' });
    expect(screen.queryByRole('navigation', { name: 'Mobile navigation' })).not.toBeInTheDocument();
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
  });

  it('closes mobile navigation on Escape and restores menu control focus', async () => {
    openAt('/');
    await screen.findByRole('heading', { name: 'ARCA!' });
    const toggle = screen.getByRole('button', { name: 'Open navigation' });
    fireEvent.click(toggle);
    const link = within(screen.getByRole('navigation', { name: 'Mobile navigation' })).getByRole(
      'link',
      { name: 'Vault' },
    );
    link.focus();
    fireEvent.keyDown(link, { key: 'Escape' });
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
  });

  it('closes search when history changes route', async () => {
    render(
      <MemoryRouter initialEntries={['/', '/assets?q=player']} initialIndex={1}>
        <App />
        <HistoryProbe />
      </MemoryRouter>,
    );
    await screen.findByRole('heading', { name: 'Full Collection' });
    await searchDialog();
    fireEvent.click(screen.getByRole('button', { name: 'History back' }));
    await screen.findByRole('heading', { name: 'ARCA!' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'History forward' }));
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('native browser URL wiring', () => {
  afterEach(() => window.history.replaceState(null, '', '/'));
  it('loads a direct browser URL and responds to history links', async () => {
    window.history.replaceState(null, '', '/assets?q=direct');
    render(
      <BrowserRouter>
        <App />
      </BrowserRouter>,
    );
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByText('direct')).toBeVisible();
    fireEvent.click(
      within(screen.getByRole('navigation', { name: 'Primary navigation' })).getByRole('link', {
        name: 'Vault',
      }),
    );
    await screen.findByRole('heading', { name: 'Game Vault' });
    expect(window.location.pathname).toBe('/vault');
    await act(async () => {
      window.history.replaceState(null, '', '/assets?q=direct');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await screen.findByRole('heading', { name: 'Full Collection' });
    expect(screen.getByText('direct')).toBeVisible();
  });
});
