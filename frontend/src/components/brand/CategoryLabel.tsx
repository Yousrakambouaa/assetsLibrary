import { categoryVisual } from '@/features/asset-library/category-visuals';

export function CategoryLabel({ slug }: { slug: string }) {
  const category = categoryVisual(slug);
  return (
    <span className="arca-category-label" data-tone={category.tone}>
      {category.name}
    </span>
  );
}
