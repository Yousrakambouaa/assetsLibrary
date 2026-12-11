import { useLayoutEffect, useRef } from 'react';
import { useLocation, useNavigationType } from 'react-router';

/** Keeps camera progress attached to its browser-history entry across category navigation. */
export function ScrollHistoryRestoration() {
  const location = useLocation();
  const navigationType = useNavigationType();
  const currentKey = useRef(location.key);
  const positions = useRef(new Map<string, number>());

  useLayoutEffect(() => {
    const previousKey = currentKey.current;
    positions.current.set(previousKey, window.scrollY);
    if (previousKey === location.key) return;

    currentKey.current = location.key;
    const top = navigationType === 'POP' ? (positions.current.get(location.key) ?? 0) : 0;
    window.scrollTo(0, top);
  }, [location.key, navigationType]);

  useLayoutEffect(() => {
    const previous = window.history.scrollRestoration;
    window.history.scrollRestoration = 'manual';
    return () => {
      window.history.scrollRestoration = previous;
    };
  }, []);

  return null;
}
