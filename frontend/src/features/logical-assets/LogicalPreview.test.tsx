import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { AppProviders } from '@/app/providers';
import { LogicalPreview } from './LogicalPreview';
import type { Logical } from './logical-api';

const item: Logical = {
  id: 'logical-one',
  name: 'Walk',
  kind: 'animation',
  role: 'independent',
  confidence: 'high',
  entry: {
    id: 'entry',
    name: 'Walk.anim',
    original_path: 'Walk.anim',
    extension: '.anim',
    package_id: 'pack',
    dependency_scan: 'scanned',
  },
  source: { package_id: 'pack', package_name: 'Sample', project_id: null },
};

function show(...items: Logical[]) {
  render(
    <MemoryRouter>
      <AppProviders>
        {items.map((asset) => (
          <LogicalPreview key={asset.id} item={asset} />
        ))}
      </AppProviders>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it('displays the source poster and pauses sprite playback on request', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation(() =>
      Promise.resolve(
        Response.json({
          status: 'completed',
          kind: 'animation',
          image: '/first.png',
          duration: 20,
          loop: true,
          frames: [
            { time: 0, image: '/first.png' },
            { time: 10, image: '/second.png' },
          ],
        }),
      ),
    ),
  );
  show(item);
  const play = await screen.findByRole('button', { name: 'Play animation' });
  expect(screen.getByRole('img', { name: 'Walk' })).toHaveAttribute(
    'src',
    expect.stringContaining('/first.png'),
  );
  fireEvent.click(play);
  fireEvent.click(screen.getByRole('button', { name: 'Pause animation' }));
  expect(screen.getByRole('button', { name: 'Play animation' })).toBeVisible();
});

it('stops the previous card audio before starting a second preview', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation(() =>
      Promise.resolve(
        Response.json({
          status: 'completed',
          kind: 'audio',
          asset_id: 'sound',
          duration: 2.304,
        }),
      ),
    ),
  );
  const pause = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined);
  const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue();
  show({ ...item, name: 'First' }, { ...item, id: 'logical-two', name: 'Second' });
  fireEvent.click(await screen.findByRole('button', { name: 'Play First' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Play Second' }));
  expect(play).toHaveBeenCalledTimes(2);
  expect(pause.mock.contexts[0]).toBe(play.mock.contexts[0]);
  expect(screen.getAllByText('2.3 s')).toHaveLength(2);
});
