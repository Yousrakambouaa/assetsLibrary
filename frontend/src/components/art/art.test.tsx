import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import {
  Annotation,
  Book,
  Bookshelf,
  Doodle,
  FramedPoster,
  LoopSculpture,
  MaterialSample,
  Pedestal,
  Sticker,
  VinylRecord,
} from '@/components/art';
import { CategoryLabel } from '@/components/brand/CategoryLabel';
import { CATEGORY_VISUALS, categoryVisual } from '@/features/asset-library/category-visuals';

describe('category identity', () => {
  it('retains all 15 existing backend category slugs', () => {
    expect(Object.keys(CATEGORY_VISUALS)).toEqual([
      'scripts',
      '3d-models',
      'textures-images',
      'audio',
      'animations',
      'materials',
      'prefabs',
      'scenes',
      'shaders',
      'fonts',
      'unity-data',
      'ui',
      'documentation',
      'configuration',
      'other',
    ]);
  });
  it('shows category names alongside color and handles unknown categories safely', () => {
    render(
      <>
        <CategoryLabel slug="3d-models" />
        <CategoryLabel slug="__proto__" />
      </>,
    );
    expect(screen.getByText('3D Models')).toHaveAttribute('data-tone', 'tangerine');
    expect(screen.getByText('Other')).toHaveAttribute('data-tone', 'gallery-white');
    expect(categoryVisual('unknown')).toEqual(CATEGORY_VISUALS.other);
  });
});

describe('artistic primitives', () => {
  it('provides captions or accessible names for meaningful objects', () => {
    render(
      <>
        <FramedPoster title="A print study">
          <p>Make it again.</p>
        </FramedPoster>
        <Bookshelf title="An edition study">
          <Book title="Small worlds" />
        </Bookshelf>
        <VinylRecord title="A sound study" />
        <Pedestal title="A shape study">
          <LoopSculpture />
        </Pedestal>
        <MaterialSample title="A surface study" />
      </>,
    );
    expect(screen.getByText('A print study')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Book: Small worlds' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Vinyl record: A sound study' })).toBeInTheDocument();
    expect(
      screen.getByRole('img', { name: 'Original looping turquoise sculpture' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('img', { name: 'A surface study, grid material sample' }),
    ).toBeInTheDocument();
  });
  it('keeps decorative graphics out of the accessibility tree', () => {
    const { container } = render(
      <>
        <Doodle kind="spark" />
        <Doodle kind="arrow" />
        <Doodle kind="flower" />
        <Doodle kind="loop" />
      </>,
    );
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    for (const svg of container.querySelectorAll('svg'))
      expect(svg).toHaveAttribute('aria-hidden', 'true');
  });
  it('preserves readable sticker and annotation content without fake button semantics', () => {
    render(
      <>
        <Sticker tone="bubblegum">Made to be remade.</Sticker>
        <Annotation>Keep the good bits.</Annotation>
      </>,
    );
    expect(screen.getByText('Made to be remade.')).toHaveAttribute('data-tone', 'bubblegum');
    expect(screen.getByText('Keep the good bits.')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
