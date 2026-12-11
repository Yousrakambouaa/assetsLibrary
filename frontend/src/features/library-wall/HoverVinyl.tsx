import { useRef } from 'react';
import { VinylRecord } from '@/components/art';
import { useVinylHover } from './useVinylHover';
export function HoverVinyl() {
  const root = useRef<HTMLDivElement>(null);
  useVinylHover(root);
  return (
    <div ref={root} className="hover-vinyl">
      <VinylRecord title="The replay collection / Side A" tone="cherry-red" />
    </div>
  );
}
