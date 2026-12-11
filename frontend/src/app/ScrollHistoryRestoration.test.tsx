import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { Link, MemoryRouter, useLocation, useNavigate } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ScrollHistoryRestoration } from './ScrollHistoryRestoration';

function HistoryPages() {
  const location = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="path">{location.pathname}</output>
      <Link to="/assets">Collection</Link>
      <button type="button" onClick={() => navigate(-1)}>
        Back
      </button>
    </>
  );
}

afterEach(() => vi.restoreAllMocks());

describe('browser-history scroll restoration', () => {
  it('restores the exhibition camera position when returning through history', async () => {
    Object.defineProperty(window, 'scrollY', { configurable: true, writable: true, value: 0 });
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation((_x, y) => {
      window.scrollY = y ?? 0;
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <ScrollHistoryRestoration />
        <HistoryPages />
      </MemoryRouter>,
    );
    window.scrollY = 1380;
    fireEvent.click(screen.getByRole('link', { name: 'Collection' }));
    await waitFor(() => expect(screen.getByTestId('path')).toHaveTextContent('/assets'));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 0);

    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    await waitFor(() => expect(screen.getByTestId('path')).toHaveTextContent('/'));
    expect(scrollTo).toHaveBeenLastCalledWith(0, 1380);
  });
});
