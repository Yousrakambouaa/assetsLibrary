import type { Category } from '@/types/api';

/** Gallery IDs still scope the collection by the entry file category. */
export function categoryHref(category: Category) {
  const parameters = new URLSearchParams({
    category_id: category.id,
    category_slug: category.slug,
  });
  return `/assets?${parameters.toString()}`;
}
