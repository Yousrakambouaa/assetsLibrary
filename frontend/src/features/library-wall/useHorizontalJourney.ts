import { useLayoutEffect, type RefObject } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { EXHIBITION, HORIZONTAL_MEDIA } from './scene';
import type { JourneyController } from './journey-context';
import {
  clamp,
  focusDistance,
  horizontalTravel,
  sceneMetrics,
  scrollForPosition,
} from './journey-math';

/** ScrollTrigger is the only owner of camera x and pinning. Native document scroll stays intact. */
export function useHorizontalJourney(
  root: RefObject<HTMLDivElement | null>,
  controller: RefObject<JourneyController | null>,
) {
  useLayoutEffect(() => {
    const element = root.current;
    if (!element || !window.matchMedia) return;
    gsap.registerPlugin(ScrollTrigger);
    const media = gsap.matchMedia();
    media.add(
      HORIZONTAL_MEDIA,
      () => {
        const viewport = element.querySelector<HTMLElement>('[data-camera-viewport]')!;
        const camera = element.querySelector<HTMLElement>('[data-camera-track]')!;
        const world = element.querySelector<HTMLElement>('.exhibition-world')!;
        const header = document.querySelector<HTMLElement>('.app-header');
        const meter = element.querySelector<HTMLElement>('[role="progressbar"]')!;
        const fill = element.querySelector<HTMLElement>('[data-journey-fill]')!;
        let disposed = false;
        let frame = 0;
        let intentionalFocus = false;
        let deferredRefresh = false;
        let headerHeight = 0;
        let travel = 0;
        let lastSize = '';
        let lastPercent = -1;
        const oldViewportStyle = viewport.getAttribute('style');
        const oldWorldStyle = world.getAttribute('style');
        element.dataset.mode = 'horizontal';
        const measure = () => {
          headerHeight = header?.getBoundingClientRect().height ?? 0;
          const size = sceneMetrics(
            viewport.clientWidth,
            window.innerHeight,
            headerHeight,
            EXHIBITION.width,
            EXHIBITION.height,
          );
          viewport.style.height = `${size.height}px`;
          world.style.width = `${size.width}px`;
          world.style.height = `${size.sceneHeight}px`;
          world.style.marginTop = '0';
          travel = horizontalTravel(world.scrollWidth, viewport.clientWidth);
          lastSize = `${window.innerWidth}/${window.innerHeight}/${headerHeight}`;
          element.dataset.travel = String(travel);
        };
        measure();
        const paintProgress = (progress: number) => {
          fill.style.transform = `scaleX(${progress})`;
          const percent = Math.round(progress * 100);
          if (percent !== lastPercent) {
            meter.setAttribute('aria-valuenow', String(percent));
            lastPercent = percent;
          }
        };
        const tween = gsap.to(camera, {
          x: () => -travel,
          ease: 'none',
          scrollTrigger: {
            id: 'arca-library-journey',
            trigger: element,
            pin: viewport,
            start: () => `top top+=${headerHeight}`,
            end: () => `+=${Math.max(1, travel)}`,
            scrub: true,
            invalidateOnRefresh: true,
            anticipatePin: 1,
            onRefreshInit: measure,
            onUpdate: (trigger) => paintProgress(trigger.progress),
            onRefresh: (trigger) => paintProgress(trigger.progress),
          },
        });
        const trigger = tween.scrollTrigger!;
        const scheduleRefresh = () => {
          if (disposed) return;
          if (document.querySelector('dialog[open]')) {
            deferredRefresh = true;
            return;
          }
          if (frame) cancelAnimationFrame(frame);
          frame = requestAnimationFrame(() => {
            frame = 0;
            if (!disposed) {
              deferredRefresh = false;
              trigger.refresh();
            }
          });
        };
        const observer =
          typeof ResizeObserver === 'undefined'
            ? undefined
            : new ResizeObserver(() => {
                const current = `${window.innerWidth}/${window.innerHeight}/${header?.getBoundingClientRect().height ?? 0}`;
                if (current !== lastSize) scheduleRefresh();
              });
        if (header) observer?.observe(header);
        observer?.observe(viewport);
        const place = (distance: number, animate: boolean) => {
          const top = scrollForPosition(distance, travel, trigger.start, trigger.end);
          window.scrollTo({ top, behavior: animate ? 'smooth' : 'auto' });
          if (!animate) {
            ScrollTrigger.update();
            tween.progress(travel ? distance / travel : 0);
          }
        };
        controller.current = {
          reveal(target, animate = false) {
            const left = target.getBoundingClientRect().left - world.getBoundingClientRect().left;
            place(clamp(left - Math.min(60, viewport.clientWidth * 0.05), 0, travel), animate);
            intentionalFocus = true;
            target.focus({ preventScroll: true });
            intentionalFocus = false;
          },
        };
        const focus = (event: FocusEvent) => {
          if (deferredRefresh && !document.querySelector('dialog[open]')) scheduleRefresh();
          const target = event.target;
          if (intentionalFocus || !(target instanceof HTMLElement) || !world.contains(target))
            return;
          const box = target.getBoundingClientRect();
          const worldBox = world.getBoundingClientRect();
          const left = box.left - worldBox.left;
          const current = clamp(-Number(gsap.getProperty(camera, 'x')), 0, travel);
          const desired = focusDistance(
            left,
            left + box.width,
            current,
            viewport.clientWidth,
            travel,
          );
          if (Math.abs(desired - current) > 1) place(desired, false);
        };
        document.addEventListener('focusin', focus);
        window.addEventListener('resize', scheduleRefresh, { passive: true });
        window.addEventListener('orientationchange', scheduleRefresh);
        void document.fonts?.ready.then(() => {
          if (!disposed) scheduleRefresh();
        });
        scheduleRefresh();
        return () => {
          disposed = true;
          if (frame) cancelAnimationFrame(frame);
          observer?.disconnect();
          document.removeEventListener('focusin', focus);
          window.removeEventListener('resize', scheduleRefresh);
          window.removeEventListener('orientationchange', scheduleRefresh);
          controller.current = null;
          delete element.dataset.mode;
          delete element.dataset.travel;
          if (oldViewportStyle === null) viewport.removeAttribute('style');
          else viewport.setAttribute('style', oldViewportStyle);
          if (oldWorldStyle === null) world.removeAttribute('style');
          else world.setAttribute('style', oldWorldStyle);
          fill.style.removeProperty('transform');
          meter.setAttribute('aria-valuenow', '0');
        };
      },
      element,
    );
    return () => media.revert();
  }, [root, controller]);
}
