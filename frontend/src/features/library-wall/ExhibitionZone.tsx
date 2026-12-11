import type { CSSProperties, ReactNode } from 'react';
import { ZoneCoordinates } from './journey-context';
import { EXHIBITION } from './scene';
export function ExhibitionZone({
  id,
  x,
  width,
  labelledBy,
  children,
  className = '',
}: {
  id: string;
  x: number;
  width: number;
  labelledBy: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <ZoneCoordinates.Provider value={{ x, width }}>
      <section
        id={id}
        className={`exhibition-zone ${className}`}
        tabIndex={-1}
        aria-labelledby={labelledBy}
        data-zone-x={x}
        style={
          {
            '--zone-x': `${(x / EXHIBITION.width) * 100}%`,
            '--zone-width': `${(width / EXHIBITION.width) * 100}%`,
          } as CSSProperties
        }
      >
        {children}
      </section>
    </ZoneCoordinates.Provider>
  );
}
