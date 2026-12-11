import { createContext, useContext } from 'react';

export interface Exhibition3DState {
  enabled: boolean;
  ready: boolean;
}

export const Exhibition3DContext = createContext<Exhibition3DState>({
  enabled: false,
  ready: false,
});

export function useExhibition3D() {
  return useContext(Exhibition3DContext);
}
