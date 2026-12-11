import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { App } from '@/app/App';
import { MemoryRouter } from 'react-router';

describe('ARCA frontend', () => {
  it('preserves the studio showcase at its dedicated route without requiring a backend', async () => {
    render(
      <MemoryRouter initialEntries={['/studio-studies']}>
        <App />
      </MemoryRouter>,
    );
    await screen.findByRole('heading', { name: /Old assets\.\s*New stories\./, level: 1 });

    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { name: /Old assets\.\s*New stories\./, level: 1 }),
    ).toBeVisible();
    expect(screen.getAllByRole('img', { name: 'ARCA!' })).toHaveLength(3);
    expect(screen.getByText('Old assets. New stories.')).toBeVisible();
    expect(screen.getByRole('region', { name: 'Artistic object studies' })).toBeInTheDocument();
    expect(screen.getByText('Six voices. One curious mind.')).toBeVisible();
    expect(screen.getByText('INSERT A NEW IDEA.')).toBeVisible();
    for (const name of ['Arcade Blue', 'Comic Green', 'Cherry Red'])
      expect(screen.getByText(name)).toBeVisible();
  });
});
