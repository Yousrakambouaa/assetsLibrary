import { useMemo } from 'react';
import { EXHIBITION_AREAS } from './scene';
import { CATEGORY_EXHIBITS, CATEGORY_STATIONS } from './category-exhibits';
import { ExhibitionZone } from './ExhibitionZone';
import { WallObject } from './ExhibitionEnvironment';
import { CategoryArtifact } from './CategoryArtifact';
import { useExhibitionCatalog } from './exhibition-catalog';

export function CategoryExhibitions() {
  const catalog = useExhibitionCatalog();
  const categories = useMemo(
    () => new Map(catalog.categories.map((category) => [category.slug, category])),
    [catalog.categories],
  );

  return (
    <>
      {CATEGORY_EXHIBITS.map((exhibit) => {
        const area = EXHIBITION_AREAS.find((item) => item.id === exhibit.id)!;
        return (
          <ExhibitionZone
            id={area.id}
            key={area.id}
            x={area.x}
            width={area.width}
            labelledBy={`${area.id}-title`}
            className={`category-zone category-zone--${area.id}`}
          >
            <WallObject
              id={`${area.id}-heading`}
              placement={{ x: 54, y: 75, width: area.width - 108 }}
              className="category-zone__heading"
            >
              <p className="category-zone__edition">{exhibit.edition}</p>
              <h2 id={`${area.id}-title`}>{exhibit.title}</h2>
              <p>{exhibit.note}</p>
            </WallObject>
            {exhibit.slugs.map((slug) => {
              const station = CATEGORY_STATIONS[slug];
              const category = categories.get(slug);
              const count = category ? catalog.counts.get(slug) : undefined;
              const actualCount = count ?? (category && catalog.countsReady ? 0 : undefined);
              return (
                <WallObject
                  id={`category-${slug}`}
                  key={slug}
                  placement={{
                    x: station.x,
                    y: station.y,
                    width: station.width,
                    tilt: station.tilt,
                    depth: 1.1,
                  }}
                  className={`category-placement category-placement--${station.kind} category-placement--${slug}`}
                >
                  <CategoryArtifact
                    category={category}
                    fallbackSlug={slug}
                    count={actualCount}
                    countLoading={catalog.countsLoading}
                    kind={station.kind}
                  />
                </WallObject>
              );
            })}
          </ExhibitionZone>
        );
      })}
    </>
  );
}
