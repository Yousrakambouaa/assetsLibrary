import { ArrowDown, ArrowRight } from 'lucide-react';
import { Link } from 'react-router';
import { categoryHref } from './category-link';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import { useExhibitionCatalog } from './exhibition-catalog';
import { JourneyLink } from './JourneyLink';
import { ZONES } from './scene';
export function JourneyProgress() {
  const catalog = useExhibitionCatalog();
  return (
    <nav className="journey-guidance" aria-label="Exhibition journey">
      <p className="journey-direction">
        <ArrowDown aria-hidden="true" size={15} />
        <span>Scroll to explore</span>
        <ArrowRight aria-hidden="true" size={17} />
      </p>
      <div
        className="journey-meter"
        role="progressbar"
        aria-label="Exhibition progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={0}
      >
        <span data-journey-fill />
      </div>
      <div className="journey-stops">
        {ZONES.map((zone, index) => (
          <JourneyLink target={zone.id} key={zone.id}>
            <span aria-hidden="true">0{index + 1}</span> {zone.label}
          </JourneyLink>
        ))}
      </div>
      <details className="category-directory" data-category-directory>
        <summary>
          <span>Browse categories</span>
          <span className="category-directory__total">
            {catalog.categoriesLoading ? 'Loading' : catalog.categories.length}
          </span>
        </summary>
        <div className="category-directory__panel">
          <p className="category-directory__heading">Choose a shelf, sound or surface.</p>
          {catalog.categoriesError ? (
            <p className="category-directory__status" aria-live="polite">
              The category catalog is unavailable. Try again when the library reconnects.
            </p>
          ) : catalog.categoriesLoading ? (
            <p className="category-directory__status" aria-live="polite">
              Loading the live category catalog…
            </p>
          ) : (
            <ul>
              {catalog.categories.map((category) => {
                const count = catalog.counts.get(category.slug);
                const countText =
                  count !== undefined
                    ? `${count.toLocaleString()} ${count === 1 ? 'asset' : 'assets'}`
                    : catalog.countsLoading
                      ? 'Loading count'
                      : catalog.countsError || !catalog.countsReady
                        ? 'Count unavailable'
                        : '0 assets';
                const visual = categoryVisual(category.slug);
                return (
                  <li key={category.id}>
                    <Link to={categoryHref(category)} aria-label={`${category.name}, ${countText}`}>
                      <span className="category-directory__swatch" data-tone={visual.tone} />
                      <span>{category.name}</span>
                      <span className="category-directory__count">{countText}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
          {catalog.countsError && !catalog.categoriesError && (
            <p className="category-directory__status" aria-live="polite">
              Live category counts are temporarily unavailable.
            </p>
          )}
        </div>
      </details>
    </nav>
  );
}
