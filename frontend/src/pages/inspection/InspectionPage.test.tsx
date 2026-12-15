import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppProviders } from '@/app/providers';
import {
  asset,
  dependencyAsset,
  graph,
  itemPackage,
  jsonResponse,
  mockLibraryFetch,
  page,
} from '@/test/api-fixtures';
import type { DependencyGraph, DependencyReference } from '@/types/api';
import AssetsPage from '../assets/AssetsPage';
import InspectionPage from './InspectionPage';

const root = {
  ...asset,
  unity_guid: '1'.repeat(32),
  metadata: {
    unity_metadata: {
      status: 'valid',
      importer_type: 'MonoImporter',
      properties: { flags: [true, false] },
    },
    dependency_scan: { status: 'partial' },
    note: '<script data-test-injected>unsafe text</script>',
    storage_key: 'private/internal/key',
  },
};
const target = {
  ...dependencyAsset,
  id: 'material-target',
  name: 'Paint.mat',
  category: { id: 'materials-id', name: 'Materials', slug: 'materials' },
};
const missingGuid = '2'.repeat(32);
const directRows: DependencyReference[] = [
  {
    id: 'resolved-edge',
    source: dependencyAsset,
    target,
    referenced_guid: '3'.repeat(32),
    dependency_type: 'serialized_guid',
    resolution_status: 'resolved',
  },
  {
    id: 'missing-edge',
    source: dependencyAsset,
    target: null,
    referenced_guid: missingGuid,
    dependency_type: 'serialized_guid',
    resolution_status: 'missing',
  },
  {
    id: 'ambiguous-edge',
    source: dependencyAsset,
    target: null,
    referenced_guid: '4'.repeat(32),
    dependency_type: 'meta_guid',
    resolution_status: 'ambiguous',
  },
  {
    id: 'builtin-edge',
    source: dependencyAsset,
    target: null,
    referenced_guid: '5'.repeat(32),
    dependency_type: 'serialized_guid',
    resolution_status: 'builtin',
  },
];
const graphData: DependencyGraph = {
  ...graph,
  nodes: [
    ...graph.nodes,
    {
      id: target.id,
      asset: target,
      kind: 'asset',
      depth: 1,
      referenced_guid: null,
      resolution_status: null,
    },
    {
      id: 'missing-node',
      asset: null,
      kind: 'reference',
      depth: 1,
      referenced_guid: missingGuid,
      resolution_status: 'missing',
    },
  ],
  edges: [
    { ...directRows[0], source: root.id, target: target.id, cyclic: true },
    { ...directRows[0], id: 'cycle-return', source: target.id, target: root.id, cyclic: true },
    { ...directRows[0], id: 'repeated-edge', source: root.id, target: target.id, cyclic: true },
    { ...directRows[1], source: root.id, target: 'missing-node', cyclic: false },
  ],
  cycles: [[root.id, target.id]],
  cycle_detected: true,
  truncated: true,
  limits_reached: ['nodes'],
};

function Location() {
  const location = useLocation();
  return (
    <output data-testid="inspection-location">
      {location.pathname}
      {location.search}
    </output>
  );
}

function open(fromCollection = false, initialError = false) {
  let fail = initialError;
  const fallback = mockLibraryFetch();
  const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
    const url = new URL(String(input));
    if (url.pathname.endsWith('/assets/' + root.id)) return jsonResponse(root);
    if (url.pathname.endsWith('/assets/' + target.id))
      return jsonResponse({ ...root, ...target, package_id: itemPackage.id });
    if (url.pathname.endsWith('/dependencies')) {
      if (fail) return jsonResponse({ detail: 'Dependency lookup unavailable.' }, 503);
      const offset = Number(url.searchParams.get('offset') ?? 0);
      return jsonResponse({
        ...page(offset ? directRows.slice(0, 1) : directRows, 13, offset, 12),
        asset: dependencyAsset,
        direction: 'dependencies',
        coverage_note: graph.coverage_note,
      });
    }
    if (url.pathname.endsWith('/dependents'))
      return jsonResponse({
        ...page([{ ...directRows[0], source: target, target: dependencyAsset }]),
        asset: dependencyAsset,
        direction: 'dependents',
        coverage_note: graph.coverage_note,
      });
    if (
      url.pathname.endsWith('/dependencies/recursive') ||
      url.pathname.endsWith('/dependency-graph')
    )
      return jsonResponse(graphData);
    if (url.pathname.endsWith('/duplicates'))
      return jsonResponse({
        ...page([
          {
            id: target.id,
            name: 'Another.cs',
            package_id: itemPackage.id,
            package: target.package,
            original_path: 'Assets/Backup/Another.cs',
            file_size: asset.file_size,
            unity_guid: '6'.repeat(32),
          },
        ]),
        asset_id: root.id,
        sha256: root.sha256,
        fingerprint_status: 'available',
        compatibility_note: 'Identical bytes do not establish Unity compatibility.',
      });
    return fallback(input, init);
  });
  vi.stubGlobal('fetch', fetch);
  const from = '/assets?category_slug=scripts&limit=48';
  const pathname = '/assets/' + root.id;
  const entries = fromCollection
    ? [from, { pathname, state: { collectionReturn: from } }]
    : [pathname];
  render(
    <MemoryRouter initialEntries={entries}>
      <AppProviders>
        <Routes>
          <Route path="/assets" element={<AssetsPage />} />
          <Route path="/assets/:assetId" element={<InspectionPage />} />
        </Routes>
        <Location />
      </AppProviders>
    </MemoryRouter>,
  );
  return {
    fetch,
    restoreDependencies: () => {
      fail = false;
    },
  };
}

let originalClipboard: PropertyDescriptor | undefined;
beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  originalClipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
});
afterEach(() => {
  if (originalClipboard) Object.defineProperty(navigator, 'clipboard', originalClipboard);
  else Reflect.deleteProperty(navigator, 'clipboard');
  vi.unstubAllGlobals();
});

describe('Inspection Room', () => {
  it('shows provenance and copies technical identifiers and redacted metadata', async () => {
    const writeText = vi.fn<(value: string) => Promise<void>>().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    open();
    expect(await screen.findByRole('heading', { name: root.name })).toBeVisible();
    const identity = screen.getByRole('article', { name: 'Asset DNA' });
    expect(await within(identity).findByRole('link', { name: itemPackage.name })).toHaveAttribute(
      'href',
      '/vault/' + itemPackage.id,
    );
    expect(screen.getByRole('link', { name: 'Scripts' })).toHaveAttribute(
      'href',
      '/assets?category_slug=scripts',
    );
    expect(screen.getByText(/preview placeholder/)).toBeVisible();
    fireEvent.click(await screen.findByRole('button', { name: 'Advanced Details' }));
    for (const [label, value] of [
      ['Unity GUID', root.unity_guid],
      ['SHA-256', root.sha256],
      ['original path', root.original_path],
    ]) {
      fireEvent.click(screen.getByRole('button', { name: 'Copy ' + label }));
      await waitFor(() => expect(writeText).toHaveBeenCalledWith(value));
    }
    fireEvent.click(screen.getByRole('button', { name: 'Unity metadata and annotations' }));
    expect(screen.getByText('MonoImporter')).toBeVisible();
    expect(screen.getByText(root.metadata.note)).toBeVisible();
    expect(document.querySelector('script[data-test-injected]')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Raw JSON' }));
    expect(screen.getByLabelText('Metadata JSON')).toHaveTextContent('[Redacted]');
    expect(screen.getByLabelText('Metadata JSON')).not.toHaveTextContent('private/internal/key');
    fireEvent.click(screen.getByRole('button', { name: 'Copy metadata JSON' }));
    await waitFor(() =>
      expect(writeText).toHaveBeenLastCalledWith(expect.stringContaining('[Redacted]')),
    );
  });

  it('paginates direct references, opens bounded traversal views only on demand and supports keyboard map controls', async () => {
    const { fetch } = open();
    fireEvent.click(await screen.findByRole('button', { name: 'Advanced Details' }));
    const direct = await screen.findByRole('region', { name: 'Direct dependencies' });
    expect(await within(direct).findByText('Ambiguous')).toBeVisible();
    expect(within(direct).getByText('Missing')).toBeVisible();
    expect(within(direct).getByText('Built-in')).toBeVisible();
    expect(await screen.findByRole('link', { name: 'Another.cs' })).toBeVisible();
    const requests = () => fetch.mock.calls.map(([url]) => new URL(String(url)));
    expect(
      requests().some((url) => /dependents|recursive|dependency-graph/.test(url.pathname)),
    ).toBe(false);
    fireEvent.click(within(direct).getByRole('button', { name: 'Next' }));
    await waitFor(() =>
      expect(
        requests().some(
          (url) =>
            url.pathname.endsWith('/dependencies') && url.searchParams.get('offset') === '12',
        ),
      ).toBe(true),
    );

    fireEvent.click(screen.getByRole('button', { name: 'Recursive dependencies' }));
    const tree = screen.getByRole('region', { name: 'Recursive dependencies' });
    expect(await within(tree).findByText(/Traversal truncated at nodes/)).toBeVisible();
    expect(within(tree).getByText(/Paint\.mat.*Repeated.*Cycle/)).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Dependents' }));
    const dependents = screen.getByRole('region', { name: 'Dependents' });
    expect(await within(dependents).findByRole('link', { name: 'Paint.mat' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Asset Universe' }));
    const map = await screen.findByRole('region', { name: 'Dependency map' });
    const svg = map.querySelector('svg')!;
    const initial = svg.getAttribute('viewBox');
    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }));
    expect(screen.getByText('125% zoom')).toBeVisible();
    fireEvent.keyDown(map, { key: 'ArrowRight' });
    expect(svg.getAttribute('viewBox')).not.toBe(initial);
    fireEvent.click(screen.getByRole('button', { name: 'Reset view' }));
    expect(svg.getAttribute('viewBox')).toBe(initial);
    fireEvent.click(screen.getByText('Dependency list and keyboard selection'));
    const universe = screen.getByRole('region', { name: 'Asset Universe' });
    fireEvent.click(await within(universe).findByText(/Paint\.mat.*Repeated.*Cycle/));
    fireEvent.click(await within(universe).findByRole('button', { name: 'Select on map' }));
    expect(
      within(screen.getByRole('region', { name: 'Selected map node' })).getByRole('heading', {
        name: 'Paint.mat',
      }),
    ).toBeVisible();
    expect(
      requests().filter((url) => url.pathname.endsWith('/dependencies/recursive')),
    ).toHaveLength(1);
    expect(requests().filter((url) => url.pathname.endsWith('/dependency-graph'))).toHaveLength(0);
  });

  it('shares selection with the collection and returns from linked asset inspections', async () => {
    open(true);
    const checkbox = await screen.findByRole('checkbox', { name: 'Select for collection' });
    fireEvent.click(checkbox);
    expect(checkbox).toBeChecked();
    fireEvent.click(await screen.findByRole('button', { name: 'Advanced Details' }));
    const direct = await screen.findByRole('region', { name: 'Direct dependencies' });
    fireEvent.click(await within(direct).findByRole('link', { name: 'Paint.mat' }));
    expect(await screen.findByRole('heading', { name: 'Paint.mat' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Back to previous asset' }));
    expect(await screen.findByRole('checkbox', { name: 'Select for collection' })).toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: 'Back to All Assets' }));
    expect(await screen.findByRole('checkbox', { name: 'Select Player.cs' })).toBeChecked();
    expect(screen.getByTestId('inspection-location')).toHaveTextContent(
      '/assets?category_slug=scripts&limit=48',
    );
  });

  it('retries a secondary endpoint without hiding the identity', async () => {
    const { fetch, restoreDependencies } = open(false, true);
    fireEvent.click(await screen.findByRole('button', { name: 'Advanced Details' }));
    const direct = await screen.findByRole('region', { name: 'Direct dependencies' });
    expect(
      await within(direct).findByText(
        'The library service is unavailable. Please try again shortly.',
      ),
    ).toBeVisible();
    expect(screen.getByRole('heading', { name: root.name })).toBeVisible();
    restoreDependencies();
    fireEvent.click(within(direct).getByRole('button', { name: 'Try again' }));
    expect(await within(direct).findByRole('link', { name: 'Paint.mat' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Asset Universe' }));
    expect(await screen.findByRole('region', { name: 'Dependency map' })).toBeVisible();
    expect(
      fetch.mock.calls.filter(([url]) => String(url).includes('/dependency-graph?')),
    ).toHaveLength(1);
  });
});
