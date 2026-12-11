import type { AnchorHTMLAttributes, MouseEvent } from 'react';
import { useJourneyController } from './journey-context';
export function JourneyLink({
  target,
  children,
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement> & { target: string }) {
  const controller = useJourneyController();
  const activate = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const element = document.getElementById(target);
    if (!element) return;
    event.preventDefault();
    if (controller?.current) controller.current.reveal(element, true);
    else {
      const reduced =
        !window.matchMedia || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      element.scrollIntoView({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'nearest',
        inline: 'nearest',
      });
      element.focus({ preventScroll: true });
    }
  };
  return (
    <a {...props} href={`#${target}`} onClick={activate}>
      {children}
    </a>
  );
}
