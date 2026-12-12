import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppProviders } from '@/app/providers';
import {
  facets,
  itemPackage,
  jsonResponse,
  mockLibraryFetch,
  page,
  project,
} from '@/test/api-fixtures';
import PackagePage from './PackagePage';
import VaultPage from './VaultPage';

const linked = { ...itemPackage, project_id: project.id, name: 'Starter game snapshot' };
const failed = {
  ...itemPackage,
  id: 'failed-archive',
  name: 'Broken archive',
  import_status: 'failed',
  total_assets: 0,
};
const standalone = {
  ...itemPackage,
  id: 'standalone-archive',
  name: 'Color Kit',
  total_assets: 5,
  source_type: 'rar',
};
const imported = {
  ...project,
  packages: [linked],
  installed_packages: [{ name: 'com.unity.inputsystem', version: '1.7.0' }],
};

function open(path = '/vault', projects = [imported]) {
  const fallback = mockLibraryFetch();
  const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname.endsWith('/packages')) {
      const offset = Number(url.searchParams.get('offset') ?? '0');
      // Simulate a short server page to exercise metadata pagination without a large fixture.
      return jsonResponse(
        page([linked, standalone, failed].slice(offset, offset + 2), 3, offset, 100),
      );
    }
    if (url.pathname.endsWith('/projects')) return jsonResponse(page(projects));
    if (url.pathname.endsWith('/packages/' + failed.id)) return jsonResponse(failed);
    if (url.pathname.endsWith('/packages/missing'))
      return jsonResponse({ detail: 'Package not found.' }, 404);
    if (url.pathname.endsWith('/packages/' + linked.id)) return jsonResponse(linked);
    if (url.pathname.endsWith('/projects/' + imported.id)) return jsonResponse(imported);
    if (url.pathname.endsWith('/assets/facets') && !url.searchParams.has('package_id')) {
      return jsonResponse({ ...facets, total_assets: 7 });
    }
    return fallback(input, init);
  });
  vi.stubGlobal('fetch', fetch);
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders>
        <Routes>
          <Route path="/vault" element={<VaultPage />} />
          <Route path="/vault/:packageId" element={<PackagePage />} />
        </Routes>
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
  return fetch;
}

function Location() {
  return <output data-testid="vault-path">{useLocation().pathname + useLocation().search}</output>;
}

afterEach(() => vi.unstubAllGlobals());

describe('Game Vault', () => {
  it('pages through only source metadata and keeps project-linked assets out of duplicate totals', async () => {
    const fetch = open();
    const shelf = await screen.findByRole('list', { name: 'Packages' });
    expect(within(shelf).getAllByRole('link')).toHaveLength(3);
    const totals = within(screen.getByLabelText('Vault totals')).getByText('Indexed assets');
    expect(totals.parentElement).toHaveTextContent('7');
    expect(screen.getByRole('link', { name: 'Import New Source' })).toHaveAttribute(
      'href',
      '/workshop',
    );
    fireEvent.change(screen.getByLabelText('Sort sources'), { target: { value: 'assets' } });
    expect(within(shelf).getAllByRole('link')[0]).toHaveTextContent('Color Kit');
    fireEvent.change(screen.getByLabelText('Source type'), { target: { value: 'rar' } });
    expect(within(shelf).getAllByRole('link')).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    fireEvent.change(screen.getByLabelText('Import status'), { target: { value: 'failed' } });
    expect(within(shelf).getAllByRole('link')[0]).toHaveTextContent('Broken archive');
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    fireEvent.change(screen.getByLabelText('Project association'), {
      target: { value: imported.id },
    });
    expect(within(shelf).getAllByRole('link')).toHaveLength(1);
    expect(within(shelf).getByRole('link', { name: linked.name })).toBeVisible();
    fireEvent.change(screen.getByLabelText('Source type'), {
      target: { value: 'project:archived_game' },
    });
    expect(within(shelf).getByRole('link', { name: linked.name })).toBeVisible();
    const catalogRequests = fetch.mock.calls.map(([url]) => new URL(String(url)));
    expect(
      catalogRequests
        .filter((url) => url.pathname.endsWith('/packages'))
        .map((url) => url.searchParams.get('offset')),
    ).toEqual(['0', '2']);
    expect(catalogRequests.some((url) => /\/packages\/.+|\/assets$/.test(url.pathname))).toBe(
      false,
    );
  });

  it('finds a project by name and returns from its package to the filtered Vault', async () => {
    open();
    const search = screen.getByRole('searchbox', { name: 'Search package or project names' });
    fireEvent.change(search, { target: { value: imported.name } });
    fireEvent.click(screen.getByRole('button', { name: 'Search sources' }));
    const sources = await screen.findByRole('list', { name: 'Imported projects' });
    fireEvent.click(within(sources).getByText('Packages (1) and manifest'));
    expect(await within(sources).findByText('com.unity.inputsystem · 1.7.0')).toBeVisible();
    fireEvent.click(within(sources).getByRole('link', { name: linked.name }));
    expect(await screen.findByRole('heading', { name: linked.name })).toBeVisible();
    expect(await screen.findByRole('link', { name: imported.name })).toHaveAttribute(
      'href',
      '/vault?association=' + imported.id,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Back to Vault' }));
    expect(await screen.findByRole('heading', { name: 'Game Vault' })).toBeVisible();
    expect(screen.getByRole('searchbox', { name: 'Search package or project names' })).toHaveValue(
      imported.name,
    );
  });

  it('shows an empty source project shelf without hiding standalone packages', async () => {
    open('/vault', []);
    expect(await screen.findByText('No imported source projects yet')).toBeVisible();
    expect(await screen.findByRole('link', { name: 'Color Kit' })).toBeVisible();
  });

  it('shows a failed import with no assets and skips asset requests', async () => {
    const fetch = open('/vault/' + failed.id);
    expect(await screen.findByRole('heading', { name: 'Import failed' })).toBeVisible();
    expect(screen.getByText('0 indexed assets')).toBeVisible();
    expect(screen.queryByRole('link', { name: 'Browse All Assets' })).not.toBeInTheDocument();
    expect(
      fetch.mock.calls.every(([url]) => !new URL(String(url)).pathname.includes('/assets')),
    ).toBe(true);
  });

  it('reports a missing package without loading its contents', async () => {
    const fetch = open('/vault/missing');
    expect(await screen.findByRole('heading', { name: 'Package not found' })).toBeVisible();
    expect(screen.getByRole('link', { name: 'Back to Vault' })).toBeVisible();
    expect(fetch.mock.calls).toHaveLength(1);
  });
});
