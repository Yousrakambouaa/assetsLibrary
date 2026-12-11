import { type CSSProperties, type ReactNode, useRef, useContext } from 'react';
import { EXHIBITION, type WallPlacement } from './scene';
import { useEntranceMotion } from './useEntranceMotion';
import { JourneyContext, ZoneCoordinates, type JourneyController } from './journey-context';
import { useHorizontalJourney } from './useHorizontalJourney';
import { JourneyProgress } from './JourneyProgress';

export function ExhibitionEnvironment({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const controller = useRef<JourneyController | null>(null);
  useHorizontalJourney(root, controller);
  useEntranceMotion(root);
  return (
    <JourneyContext.Provider value={controller}>
      <div
        ref={root}
        className="exhibition"
        data-exhibition="library"
        style={
          {
            '--world-ratio': `${EXHIBITION.width} / ${EXHIBITION.height}`,
            '--world-width': EXHIBITION.width,
            '--floor-y': `${(EXHIBITION.floorY / EXHIBITION.height) * 100}%`,
          } as CSSProperties
        }
      >
        <JourneyProgress />
        <div className="exhibition-viewport" data-camera-viewport>
          <div className="exhibition-camera" data-camera-track>
            <div
              className="exhibition-world"
              data-world-width={EXHIBITION.width}
              data-entrance-end={EXHIBITION.entranceEndX}
            >
              <div className="exhibition-wall" aria-hidden="true">
                <div className="wall-light" />
              </div>
              <div className="exhibition-floor" aria-hidden="true">
                <div className="floor-grid" />
                <div className="floor-light" />
              </div>
              {children}
            </div>
          </div>
        </div>
      </div>
    </JourneyContext.Provider>
  );
}

/** Outer placement belongs to the world; inner motion never moves the camera. */
export function WallObject({
  id,
  placement,
  className = '',
  children,
}: {
  id: string;
  placement: WallPlacement;
  className?: string;
  children: ReactNode;
}) {
  const zone = useContext(ZoneCoordinates);
  const style = {
    '--object-x': `${(placement.x / zone.width) * 100}%`,
    '--object-y': `${(placement.y / EXHIBITION.height) * 100}%`,
    '--object-width': `${(placement.width / zone.width) * 100}%`,
    '--object-depth': Math.round((placement.depth ?? 1) * 10),
    '--object-tilt': `${placement.tilt ?? 0}deg`,
  } as CSSProperties;
  return (
    <div
      className={`wall-object ${className}`}
      data-wall-object={id}
      data-world-x={zone.x + placement.x}
      style={style}
    >
      <div className="object-arrival" data-arrival>
        <div className="object-parallax" data-depth={placement.depth ?? 1}>
          <div className="object-art">{children}</div>
        </div>
      </div>
    </div>
  );
}
