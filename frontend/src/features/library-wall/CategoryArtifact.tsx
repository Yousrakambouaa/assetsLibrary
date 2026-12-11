import { useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import type { Category } from '@/types/api';
import type { ExhibitArtifactKind } from './category-exhibits';
import { CategoryArtwork } from './CategoryArtwork';
import { categoryHref } from './category-link';
import { useExhibition3D } from './exhibition-3d';

export function CategoryArtifact({
  category,
  fallbackSlug,
  count,
  countLoading,
  kind,
}: {
  category: Category | undefined;
  fallbackSlug: string;
  count: number | undefined;
  countLoading: boolean;
  kind: ExhibitArtifactKind;
}) {
  const visual = categoryVisual(category?.slug ?? fallbackSlug);
  const name = category?.name ?? visual.name;
  const countText =
    count !== undefined
      ? `${count.toLocaleString()} ${count === 1 ? 'asset' : 'assets'}`
      : countLoading
        ? 'Loading count'
        : 'Count unavailable';
  const illustration = (
    <span className="category-artifact__art" aria-hidden="true" data-webgl-ready="false">
      <CategoryArtwork kind={kind} name={name} tone={visual.tone} active={false} />
    </span>
  );
  const label = (
    <span className="category-artifact__label">
      <span className="category-artifact__name">{name}</span>
      <span className="category-artifact__meta">
        <span>{countText}</span>
        {category && <ArrowUpRight size={18} aria-hidden="true" />}
      </span>
    </span>
  );

  if (!category)
    return (
      <span
        className="category-artifact"
        data-kind={kind}
        data-tone={visual.tone}
        aria-disabled="true"
      >
        {illustration}
        {label}
      </span>
    );

  return (
    <LinkedArtifact
      category={category}
      name={name}
      countText={countText}
      kind={kind}
      visual={visual}
    />
  );
}

function LinkedArtifact({
  category,
  name,
  countText,
  kind,
  visual,
}: {
  category: Category;
  name: string;
  countText: string;
  kind: ExhibitArtifactKind;
  visual: ReturnType<typeof categoryVisual>;
}) {
  const [active, setActive] = useState(false);
  const { ready } = useExhibition3D();
  const illustration = (
    <span className="category-artifact__art" aria-hidden="true" data-webgl-ready={ready}>
      <CategoryArtwork kind={kind} name={name} tone={visual.tone} active={active} />
    </span>
  );
  const label = (
    <span className="category-artifact__label">
      <span className="category-artifact__name">{name}</span>
      <span className="category-artifact__meta">
        <span>{countText}</span>
        <ArrowUpRight size={18} aria-hidden="true" />
      </span>
    </span>
  );

  return (
    <Link
      className="category-artifact"
      data-kind={kind}
      data-tone={visual.tone}
      data-category-link={category.slug}
      to={categoryHref(category)}
      aria-label={`${name}, ${countText}. Browse this category in Full Collection.`}
      title={`Browse ${name} in Full Collection`}
      onPointerEnter={() => setActive(true)}
      onPointerLeave={() => setActive(false)}
      onFocus={() => setActive(true)}
      onBlur={() => setActive(false)}
    >
      {illustration}
      {label}
    </Link>
  );
}
