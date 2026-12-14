import { lazy, Suspense, useEffect, useRef } from 'react';
import { Link } from 'react-router';
import { ArrowUpRight, Check, Plus } from 'lucide-react';
import { LogicalPreview } from './LogicalPreview';
import explodudeCrate from './studio-media/explodude-crate.png';
import { kindLabel, logicalHref, type Logical } from './logical-api';

const ModelPreview = lazy(() => import('@/features/asset-preview/ModelPreview'));

export function AssetCard({
  item,
  selected,
  toggle,
  returning,
  studio = false,
  rotating,
  onRotate,
}: {
  item: Logical;
  selected: boolean;
  toggle: () => void;
  returning: string;
  studio?: boolean;
  rotating: boolean;
  onRotate: (id: string | null) => void;
}) {
  const crate = studio && item.entry.id === 'bf041ab5-1a2f-4b76-bbf4-addc0aa0cff0';
  const media = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const canRotate =
    studio && item.kind === 'model' && item.entry.extension.toLowerCase() === '.fbx';
  useEffect(() => () => window.clearTimeout(timer.current), []);
  useEffect(() => {
    if (!rotating || !media.current || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) onRotate(null);
    });
    observer.observe(media.current);
    return () => observer.disconnect();
  }, [onRotate, rotating]);

  return (
    <li className="curated-card" data-selected={selected} data-kind={item.kind}>
      <div
        ref={media}
        className="curated-card__media"
        onPointerEnter={(event) => {
          if (
            !canRotate ||
            event.pointerType !== 'mouse' ||
            window.matchMedia('(prefers-reduced-motion: reduce)').matches
          )
            return;
          timer.current = window.setTimeout(() => onRotate(item.id), 420);
        }}
        onPointerLeave={() => {
          window.clearTimeout(timer.current);
          if (rotating) onRotate(null);
        }}
      >
        {crate ? (
          <div className="curated-card__art" data-preview="studio-model">
            <img src={explodudeCrate} alt={item.name} loading="lazy" decoding="async" />
            <span className="logical-preview__badge">Partial appearance</span>
          </div>
        ) : (
          <LogicalPreview item={item} />
        )}
        {rotating && canRotate && (
          <div className="curated-card__rotation" aria-hidden="true">
            <Suspense fallback={null}>
              <ModelPreview
                id={item.entry.id}
                extension=".fbx"
                compact
                initialAppearance={crate ? 0 : -1}
              />
            </Suspense>
          </div>
        )}
      </div>
      <div className="curated-card__body">
        <div className="curated-card__title">
          <h2>
            <Link to={logicalHref(item.id)} state={{ collectionReturn: returning }}>
              {item.name} <ArrowUpRight size={15} aria-hidden="true" />
            </Link>
          </h2>
          <label className="curated-card__select">
            <input
              aria-label={'Select ' + item.name}
              type="checkbox"
              checked={selected}
              onChange={toggle}
            />
            <span aria-hidden="true">{selected ? <Check size={17} /> : <Plus size={17} />}</span>
          </label>
        </div>
        <div className="curated-card__facts">
          <strong className="curated-card__sticker">{kindLabel(item.kind)}</strong>
          <span>{item.source.package_name}</span>
        </div>
      </div>
    </li>
  );
}
