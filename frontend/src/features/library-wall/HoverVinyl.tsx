import { useRef } from 'react';
import { VinylRecord } from '@/components/art';
import { useVinylHover } from './useVinylHover';
import type { ColorTone } from '@/types/design-system';
export function HoverVinyl({
  title = 'The replay collection / Side A',
  tone = 'cherry-red',
}: {
  title?: string;
  tone?: ColorTone;
}) {
  const root = useRef<HTMLDivElement>(null);
  useVinylHover(root);
  return (
    <div ref={root} className="hover-vinyl">
      <VinylRecord title={title} tone={tone} />
    </div>
  );
}
