import { useEffect, type RefObject } from 'react';
import { gsap } from 'gsap';
/** Velocity eases to rest without rewinding the record to its starting angle. */
export function useVinylHover(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const element = root.current;
    if (!element || !window.matchMedia) return;
    const media = gsap.matchMedia();
    media.add(
      '(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)',
      () => {
        const disc = element.querySelector<HTMLElement>('.arca-vinyl__disc');
        if (!disc) return;
        const spin = gsap.to(disc, {
          rotation: '+=360',
          duration: 5,
          ease: 'none',
          repeat: -1,
          paused: true,
        });
        spin.timeScale(0);
        const start = () => {
          spin.play();
          gsap.to(spin, { timeScale: 1, duration: 0.5, overwrite: true });
        };
        const stop = () => {
          gsap.to(spin, {
            timeScale: 0,
            duration: 0.65,
            overwrite: true,
            onComplete: () => spin.pause(),
          });
        };
        element.addEventListener('pointerenter', start);
        element.addEventListener('pointerleave', stop);
        return () => {
          element.removeEventListener('pointerenter', start);
          element.removeEventListener('pointerleave', stop);
          gsap.killTweensOf(spin);
          spin.kill();
        };
      },
      element,
    );
    return () => media.revert();
  }, [root]);
}
