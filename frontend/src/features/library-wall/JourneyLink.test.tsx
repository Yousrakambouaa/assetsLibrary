import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { JourneyContext } from './journey-context';
import { JourneyLink } from './JourneyLink';
import { ExhibitionZone } from './ExhibitionZone';
import { WallObject } from './ExhibitionEnvironment';
afterEach(() => vi.unstubAllGlobals());
describe('journey controls and zone ownership', () => {
  it('uses the camera controller while retaining a real anchor', () => {
    const reveal = vi.fn();
    render(
      <JourneyContext.Provider value={{ current: { reveal } }}>
        <JourneyLink target="target-room">Go to room</JourneyLink>
        <section id="target-room" tabIndex={-1}>
          Room
        </section>
      </JourneyContext.Provider>,
    );
    const link = screen.getByRole('link', { name: 'Go to room' });
    expect(link).toHaveAttribute('href', '#target-room');
    fireEvent.click(link);
    expect(reveal).toHaveBeenCalledWith(document.getElementById('target-room'), true);
  });
  it('preserves modified native navigation without moving the camera', () => {
    const reveal = vi.fn();
    render(
      <JourneyContext.Provider value={{ current: { reveal } }}>
        <JourneyLink target="target-room">Go to room</JourneyLink>
        <section id="target-room">Room</section>
      </JourneyContext.Provider>,
    );
    fireEvent.click(screen.getByRole('link'), { metaKey: true });
    expect(reveal).not.toHaveBeenCalled();
  });
  it('does not intercept an anchor whose target is absent', () => {
    const reveal = vi.fn();
    render(
      <JourneyContext.Provider value={{ current: { reveal } }}>
        <JourneyLink target="absent">Go to room</JourneyLink>
      </JourneyContext.Provider>,
    );
    fireEvent.click(screen.getByRole('link'));
    expect(reveal).not.toHaveBeenCalled();
  });
  it('converts local zone coordinates without changing object size between zones', () => {
    const { container } = render(
      <ExhibitionZone id="study" x={1600} width={1600} labelledBy="heading">
        <h2 id="heading">Study</h2>
        <WallObject id="book" placement={{ x: 200, y: 400, width: 300 }}>
          <span>A book</span>
        </WallObject>
      </ExhibitionZone>,
    );
    const object = container.querySelector<HTMLElement>('[data-wall-object]')!;
    expect(object.dataset.worldX).toBe('1800');
    expect(object.style.getPropertyValue('--object-x')).toBe('12.5%');
    expect(object.style.getPropertyValue('--object-width')).toBe('18.75%');
    expect(screen.getByRole('region', { name: 'Study' })).toHaveAttribute('tabindex', '-1');
  });
});
