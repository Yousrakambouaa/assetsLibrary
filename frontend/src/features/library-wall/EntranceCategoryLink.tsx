import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { categoryHref } from './category-link';
import { useExhibitionCatalog } from './exhibition-catalog';

export function EntranceCategoryLink({
  slug,
  action,
  className,
  children,
}: {
  slug: string;
  action: string;
  className?: string;
  children: ReactNode;
}) {
  const { categories } = useExhibitionCatalog();
  const category = categories.find((item) => item.slug === slug);
  if (!category)
    return (
      <span className={className} aria-disabled="true" title="Category catalog unavailable">
        {children}
      </span>
    );

  return (
    <Link
      className={className}
      to={categoryHref(category)}
      aria-label={`${action}: ${category.name}`}
      title={`${action}: ${category.name}`}
    >
      {children}
    </Link>
  );
}
