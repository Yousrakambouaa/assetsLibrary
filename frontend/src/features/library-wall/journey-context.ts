import { createContext, useContext, type RefObject } from 'react';
import { EXHIBITION } from './scene';
export interface JourneyController {
  reveal: (target: HTMLElement, animate?: boolean) => void;
}
export const JourneyContext = createContext<RefObject<JourneyController | null> | null>(null);
export function useJourneyController() {
  return useContext(JourneyContext);
}
export const ZoneCoordinates = createContext<{ x: number; width: number }>({
  x: 0,
  width: EXHIBITION.width,
});
