import { useCallback, useState } from 'react';
import { useLocation } from 'react-router';

/** Reset transient UI at a route commit, including a later POP to the same key. */
export function useRouteDisclosure() {
  const { key } = useLocation();
  const [state, setState] = useState({ key, open: false });
  // A guarded adjustment keeps the persistent header mounted while discarding
  // old disclosure state before children render. No effect or scroll listener.
  if (state.key !== key) setState({ key, open: false });
  const setOpen = useCallback((open: boolean) => setState({ key, open }), [key]);
  return [state.key === key && state.open, setOpen] as const;
}
