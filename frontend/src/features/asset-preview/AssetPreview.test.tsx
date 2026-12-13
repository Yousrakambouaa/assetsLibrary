import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { AppProviders } from '@/app/providers';
import { asset, jsonResponse } from '@/test/api-fixtures';
import { AssetPreview } from './AssetPreview';

function open(capability: object) {
  const fetch = vi.fn(async () => jsonResponse(capability));
  vi.stubGlobal('fetch', fetch);
  render(
    <MemoryRouter>
      <AppProviders>
        <AssetPreview asset={asset} fallback={<p>File-type illustration</p>} />
      </AppProviders>
    </MemoryRouter>,
  );
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('renders a bounded Unity excerpt as structured objects and inert source', async () => {
  open({
    status: 'limited',
    kind: 'unity',
    truncated: true,
    source:
      '%YAML 1.1\n--- !u!1 &101\nGameObject:\n  m_Name: Preview Example\n  m_TagString: <script>alert(1)</script>',
  });
  expect(await screen.findByText('GameObject · Preview Example')).toBeVisible();
  expect(screen.getByText(/Only the beginning/)).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Source' }));
  expect(screen.getByRole('list', { name: 'Read-only source' })).toHaveTextContent(
    '<script>alert(1)</script>',
  );
  expect(document.querySelector('script')).toBeNull();
});

it('loads an image by asset ID and fits or zooms the decoded image', async () => {
  open({ status: 'available', kind: 'image', width: 1024, height: 512 });
  const image = (await screen.findByRole('img', { name: asset.name })) as HTMLImageElement;
  expect(image.src).toMatch(new RegExp('/assets/' + asset.id + '/content$'));
  Object.defineProperties(image, { naturalWidth: { value: 1024 }, naturalHeight: { value: 512 } });
  fireEvent.load(image);
  fireEvent.click(screen.getByRole('button', { name: 'Original size' }));
  expect(image.style.width).toBe('1024px');
  fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }));
  expect(image.style.width).toBe('1536px');
  fireEvent.click(screen.getByRole('button', { name: 'Fit' }));
  expect(image.style.width).toBe('');
  fireEvent.error(image);
  expect(screen.getByRole('alert')).toHaveTextContent('could not decode');
});

it('keeps model bytes unloaded until requested', async () => {
  const fetch = open({ status: 'limited', kind: 'model', message: 'Geometry only' });
  expect(await screen.findByRole('button', { name: 'Load 3D model' })).toBeVisible();
  expect(screen.getByText('File-type illustration')).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(document.querySelector('canvas')).toBeNull();
});
