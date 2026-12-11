import {
  lazy,
  Suspense,
  type CSSProperties,
  type ReactNode,
  useEffect,
  useMemo,
  useRef,
  useState,
  useContext,
} from 'react';
import { EXHIBITION, type WallPlacement } from './scene';
import { useEntranceMotion } from './useEntranceMotion';
import { JourneyContext, ZoneCoordinates, type JourneyController } from './journey-context';
import { useHorizontalJourney } from './useHorizontalJourney';
import { JourneyProgress } from './JourneyProgress';
import { useAssetFacets, useCategories } from '@/hooks/useLibraryQueries';
import { ExhibitionCatalogContext } from './exhibition-catalog';
import { Exhibition3DContext } from './exhibition-3d';

const ExhibitionCanvas = lazy(() =>
  import('./ExhibitionCanvas').then((module) => ({ default: module.ExhibitionCanvas })),
);

export function ExhibitionEnvironment({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const controller = useRef<JourneyController | null>(null);
  const [webglEnabled, setWebglEnabled] = useState(false);
  const [webglReady, setWebglReady] = useState(false);
  const categories = useCategories();
  const facets = useAssetFacets({ facet_limit: 100 });
  const catalog = useMemo(
    () => ({
      categories: categories.data ?? [],
      counts: new Map(facets.data?.categories?.items.map((item) => [item.slug, item.count]) ?? []),
      categoriesLoading: categories.isPending,
      categoriesError: categories.isError,
      countsReady: facets.data?.categories?.items !== undefined,
      countsLoading: facets.isPending,
      countsError: facets.isError,
    }),
    [
      categories.data,
      categories.isPending,
      categories.isError,
      facets.data,
      facets.isPending,
      facets.isError,
    ],
  );
  useHorizontalJourney(root, controller);
  useEntranceMotion(root);
  useEffect(() => {
    const query =
      '(min-width: 1024px) and (min-height: 600px) and (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)';
    if (!window.matchMedia) return;
    const media = window.matchMedia(query);
    const change = () => {
      setWebglEnabled(media.matches);
      if (!media.matches) setWebglReady(false);
    };
    change();
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);
  return (
    <JourneyContext.Provider value={controller}>
      <ExhibitionCatalogContext.Provider value={catalog}>
        <Exhibition3DContext.Provider value={{ enabled: webglEnabled, ready: webglReady }}>
          <div
            ref={root}
            className="exhibition"
            data-exhibition="library"
            data-webgl-ready={webglReady ? 'true' : undefined}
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
              {webglEnabled && (
                <Suspense fallback={null}>
                  <ExhibitionCanvas onReady={setWebglReady} />
                </Suspense>
              )}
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
        </Exhibition3DContext.Provider>
      </ExhibitionCatalogContext.Provider>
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
