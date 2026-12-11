import type { Category } from '@/types/api';

/** Build the existing Full Collection filter only from the category API record. */
export function categoryHref(category: Category) {
  const parameters = new URLSearchParams({
    category_id: category.id,
    category_slug: category.slug,
  });
  return `/assets?${parameters.toString()}`;
}
