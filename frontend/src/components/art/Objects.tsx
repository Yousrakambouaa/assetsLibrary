import { type ReactNode } from 'react';
import { Doodle } from '@/components/art/Marks';
import { type ColorTone } from '@/types/design-system';
import { classes } from '@/utils/classes';

interface ObjectProps {
  title: string;
  className?: string;
}

export function FramedPoster({
  title,
  children,
  tone = 'turquoise',
  className,
}: ObjectProps & { children: ReactNode; tone?: ColorTone }) {
  return (
    <figure className={classes('arca-poster', className)}>
      <div className="arca-poster__frame">
        <div className="arca-poster__print" data-tone={tone}>
          {children}
        </div>
      </div>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

export function Book({
  title,
  tone = 'tangerine',
  number = '01',
  className,
}: ObjectProps & { tone?: ColorTone; number?: string }) {
  return (
    <div
      className={classes('arca-book', className)}
      data-tone={tone}
      role="img"
      aria-label={`Book: ${title}`}
    >
      <div className="arca-book__cover" aria-hidden="true">
        <span className="arca-book__edition">ARCA EDITIONS / {number}</span>
        <span className="arca-book__title">{title}</span>
        <Doodle kind="spark" />
        <span className="arca-book__footer">a collection of possibilities</span>
      </div>
    </div>
  );
}

export function Bookshelf({
  children,
  title = 'Bookshelf study',
}: {
  children: ReactNode;
  title?: string;
}) {
  return (
    <figure className="arca-bookshelf">
      <div className="arca-bookshelf__objects">{children}</div>
      <div className="arca-bookshelf__shelf" aria-hidden="true" />
      <figcaption>{title}</figcaption>
    </figure>
  );
}

export function VinylRecord({
  title,
  tone = 'bubblegum',
  className,
}: ObjectProps & { tone?: ColorTone }) {
  return (
    <figure className={classes('arca-vinyl', className)}>
      <div className="arca-vinyl__disc" role="img" aria-label={`Vinyl record: ${title}`}>
        <div className="arca-vinyl__label" data-tone={tone} aria-hidden="true">
          <span>ARCA! RECORDS</span>
          <strong>
            PLAY
            <br />
            IT AGAIN.
          </strong>
          <span>SIDE A · 33 RPM</span>
        </div>
      </div>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

export function Pedestal({ title, children, className }: ObjectProps & { children: ReactNode }) {
  return (
    <figure className={classes('arca-pedestal', className)}>
      <div className="arca-pedestal__object">{children}</div>
      <div className="arca-pedestal__plinth" aria-hidden="true">
        <span>ARCA / OBJECT STUDY</span>
      </div>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

export function MaterialSample({
  title,
  tone = 'lime-pop',
  texture = 'grid',
  className,
  children,
}: ObjectProps & {
  tone?: ColorTone;
  texture?: 'grid' | 'dots' | 'stripes';
  children?: ReactNode;
}) {
  return (
    <figure className={classes('arca-material', className)}>
      <div
        className={`arca-material__sample arca-material__sample--${texture}`}
        data-tone={tone}
        role="img"
        aria-label={`${title}, ${texture} material sample`}
      >
        <span aria-hidden="true">A—01</span>
        {children}
      </div>
      <figcaption>{title}</figcaption>
    </figure>
  );
}

export function LoopSculpture() {
  return (
    <svg
      className="arca-sculpture"
      viewBox="0 0 200 220"
      role="img"
      aria-label="Original looping turquoise sculpture"
      focusable="false"
    >
      <path
        d="M105 190C18 156 17 89 73 42 120 3 182 23 169 69c-15 52-113 24-124 76-6 29 30 48 64 27 54-34 30-89-8-75-37 14-1 64 31 46"
        fill="none"
        stroke="var(--color-turquoise)"
        strokeWidth="25"
        strokeLinecap="round"
      />
      <path
        d="M77 38c44-30 98-13 90 26"
        fill="none"
        stroke="var(--color-lavender)"
        strokeWidth="5"
        strokeLinecap="round"
      />
    </svg>
  );
}
