import { useEffect, type RefObject } from 'react';
import { gsap } from 'gsap';
import { HORIZONTAL_MEDIA } from './scene';

/** Local art only; never writes the camera transform or owns document scrolling. */
export function useEntranceMotion(root: RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const element = root.current;
    if (!element || !window.matchMedia) return;
    const media = gsap.matchMedia();
    media.add(
      HORIZONTAL_MEDIA,
      () => {
        const arrivals = element.querySelectorAll('#entrance [data-arrival]');
        // Content is visible in CSS before JS, and never waits for API data.
        gsap.from(arrivals, {
          y: 18,
          opacity: 0,
          duration: 0.65,
          stagger: 0.055,
          ease: 'power2.out',
          clearProps: 'opacity,transform',
        });
        const entrance = element.querySelector<HTMLElement>('#entrance');
        const layers = [...element.querySelectorAll<HTMLElement>('#entrance [data-depth]')];
        const setters = layers.map((layer) => ({
          layer,
          x: gsap.quickTo(layer, 'x', { duration: 0.65, ease: 'power2.out' }),
          y: gsap.quickTo(layer, 'y', { duration: 0.65, ease: 'power2.out' }),
        }));
        let bounds: DOMRect | undefined;
        const enter = () => {
          bounds = element.getBoundingClientRect();
        };
        const move = (event: PointerEvent) => {
          if (event.pointerType !== 'mouse' || !bounds) return;
          const x = (event.clientX - bounds.left) / bounds.width - 0.5;
          const y = (event.clientY - bounds.top) / bounds.height - 0.5;
          for (const item of setters) {
            const depth = Number(item.layer.dataset.depth) || 1;
            item.x(x * 5 * depth);
            item.y(y * 3 * depth);
          }
        };
        const leave = () => {
          for (const item of setters) {
            item.x(0);
            item.y(0);
          }
          bounds = undefined;
        };
        // A few finite ambient motions; no permanent RAF loop or infinite tween.
        gsap.to(element.querySelectorAll('[data-float]'), {
          y: -5,
          duration: 2,
          yoyo: true,
          repeat: 1,
          ease: 'sine.inOut',
          delay: 1,
        });
        entrance?.addEventListener('pointerenter', enter);
        entrance?.addEventListener('pointermove', move);
        entrance?.addEventListener('pointerleave', leave);
        window.addEventListener('scroll', leave, { passive: true });
        window.addEventListener('resize', leave);
        return () => {
          entrance?.removeEventListener('pointerenter', enter);
          entrance?.removeEventListener('pointermove', move);
          entrance?.removeEventListener('pointerleave', leave);
          window.removeEventListener('scroll', leave);
          window.removeEventListener('resize', leave);
        };
      },
      element,
    );
    return () => media.revert();
  }, [root]);
}
