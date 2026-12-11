import { type ReactNode } from 'react';
import { type ColorTone } from '@/types/design-system';
import { classes } from '@/utils/classes';

export function Sticker({
  children,
  tone = 'sunshine',
  shape = 'burst',
  className,
}: {
  children: ReactNode;
  tone?: ColorTone;
  shape?: 'burst' | 'round' | 'tape';
  className?: string;
}) {
  return (
    <span data-tone={tone} className={classes('arca-sticker', `arca-sticker--${shape}`, className)}>
      {children}
    </span>
  );
}

export function Annotation({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={classes('arca-annotation', className)}>{children}</span>;
}

export function Doodle({
  kind = 'spark',
  className,
}: {
  kind?: 'spark' | 'arrow' | 'loop' | 'flower';
  className?: string;
}) {
  return (
    <svg
      className={classes('arca-doodle', className)}
      viewBox="0 0 120 120"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      {kind === 'spark' && (
        <path
          d="M60 8 66 44 93 20 78 53 114 58 79 68 100 99 67 81 61 115 51 80 20 100 38 67 6 60 41 51 22 20 52 39Z"
          fill="currentColor"
        />
      )}
      {kind === 'arrow' && (
        <path
          d="M10 25C98 0 107 58 41 77M41 77l23-28M41 77l34 8"
          stroke="currentColor"
          strokeWidth="4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
      {kind === 'loop' && (
        <path
          d="M93 91C18 130-18 47 34 24c56-26 106 32 60 59C46 111 11 61 53 39c29-16 50 10 38 29"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
        />
      )}
      {kind === 'flower' && (
        <>
          <path
            d="M60 46C13-1 5 60 43 59 0 92 55 120 60 76c26 49 64-1 18-16 51-22 1-65-18-14Z"
            fill="currentColor"
          />
          <circle cx="61" cy="60" r="9" fill="var(--on-tone, var(--color-gallery-white))" />
        </>
      )}
    </svg>
  );
}
