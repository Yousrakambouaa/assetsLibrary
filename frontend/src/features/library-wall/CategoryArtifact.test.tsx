import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import { category } from '@/test/api-fixtures';
import { CategoryArtifact } from './CategoryArtifact';
import { categoryHref } from './category-link';

describe('category object navigation', () => {
  it('uses the API id and slug in a real collection filter link', () => {
    render(
      <MemoryRouter>
        <CategoryArtifact
          category={category}
          fallbackSlug="scripts"
          count={1106}
          countLoading={false}
          kind="book"
        />
      </MemoryRouter>,
    );
    const link = screen.getByRole('link', { name: /Scripts, 1,106 assets/ });
    expect(link).toHaveAttribute('href', categoryHref(category));
    expect(link).toHaveAttribute('data-category-link', 'scripts');
    expect(link).toHaveTextContent('1,106 assets');
  });

  it('displays returned zero distinctly from an unavailable count', () => {
    const { rerender } = render(
      <MemoryRouter>
        <CategoryArtifact
          category={category}
          fallbackSlug="scripts"
          count={0}
          countLoading={false}
          kind="book"
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link')).toHaveTextContent('0 assets');
    rerender(
      <MemoryRouter>
        <CategoryArtifact
          category={category}
          fallbackSlug="scripts"
          count={undefined}
          countLoading={false}
          kind="book"
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link')).toHaveTextContent('Count unavailable');
  });

  it('keeps an unavailable API category visibly disabled instead of making a dead link', () => {
    const { container } = render(
      <MemoryRouter>
        <CategoryArtifact
          category={undefined}
          fallbackSlug="scripts"
          count={undefined}
          countLoading
          kind="book"
        />
      </MemoryRouter>,
    );
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    expect(container.querySelector('.category-artifact__name')).toHaveTextContent('Scripts');
    expect(screen.getByText('Loading count')).toBeVisible();
  });

  it('keeps a complete static collectible fallback when the shared WebGL scene is disabled', () => {
    const { container } = render(
      <MemoryRouter>
        <CategoryArtifact
          category={category}
          fallbackSlug="scripts"
          count={1}
          countLoading={false}
          kind="collectible"
        />
      </MemoryRouter>,
    );
    expect(container.querySelector('.collectible-figure')).toBeInTheDocument();
    expect(container.querySelector('[data-webgl-fallback]')).toBeInTheDocument();
    expect(container.querySelector('.exhibition-webgl-view')).not.toBeInTheDocument();
  });
});
