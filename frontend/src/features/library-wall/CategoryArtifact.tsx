import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router';
import { categoryVisual } from '@/features/asset-library/category-visuals';
import type { Category } from '@/types/api';
import type { ExhibitArtifactKind } from './category-exhibits';
import { CategoryArtwork } from './CategoryArtwork';
import { categoryHref } from './category-link';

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
    <span className="category-artifact__art" aria-hidden="true">
      <CategoryArtwork kind={kind} name={name} tone={visual.tone} />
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
    <Link
      className="category-artifact"
      data-kind={kind}
      data-tone={visual.tone}
      data-category-link={category.slug}
      to={categoryHref(category)}
      aria-label={`${name}, ${countText}. Browse this category in Full Collection.`}
      title={`Browse ${name} in Full Collection`}
    >
      {illustration}
      {label}
    </Link>
  );
}
