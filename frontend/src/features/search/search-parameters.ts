import type { AssetSearchParameters, AssetFacetParameters } from '@/types/api';
const textFilters = [
  'q',
  'category_id',
  'category_slug',
  'extension',
  'package_id',
  'project_id',
  'unity_guid',
  'sha256',
  'created_from',
  'created_to',
  'imported_from',
  'imported_to',
] as const;
function integer(parameters: URLSearchParams, key: string, minimum: number, maximum: number) {
  const raw = parameters.get(key);
  if (raw === null) return undefined;
  const value = Number(raw);
  if (!/^\d+$/.test(raw) || !Number.isSafeInteger(value) || value < minimum || value > maximum)
    throw new Error(`${key} must be an integer from ${minimum} to ${maximum}.`);
  return value;
}
function choice<T extends string>(parameters: URLSearchParams, key: string, choices: readonly T[]) {
  const value = parameters.get(key);
  if (value === null) return undefined;
  if (!choices.includes(value as T))
    throw new Error(`Invalid ${key}. Choose ${choices.join(', ')}.`);
  return value as T;
}
export function paginationFromUrl(parameters: URLSearchParams, defaultLimit = 20) {
  return {
    offset: integer(parameters, 'offset', 0, 1_000_000) ?? 0,
    limit: integer(parameters, 'limit', 1, 100) ?? defaultLimit,
  };
}
export function searchFromUrl(
  parameters: URLSearchParams,
  defaultLimit = 20,
): AssetSearchParameters {
  const result: AssetSearchParameters = { ...paginationFromUrl(parameters, defaultLimit) };
  for (const key of textFilters) if (parameters.has(key)) result[key] = parameters.get(key)!;
  if (result.q && result.q.length > 256)
    throw new Error('Keep your search to 256 characters or fewer.');
  result.min_file_size = integer(parameters, 'min_file_size', 0, Number.MAX_SAFE_INTEGER);
  result.max_file_size = integer(parameters, 'max_file_size', 0, Number.MAX_SAFE_INTEGER);
  if (
    result.min_file_size !== undefined &&
    result.max_file_size !== undefined &&
    result.min_file_size > result.max_file_size
  )
    throw new Error('Minimum file size must not exceed maximum file size.');
  result.sort = choice(parameters, 'sort', [
    'name',
    'relevance',
    'file_size',
    'created_at',
    'updated_at',
  ]);
  result.order = choice(parameters, 'order', ['asc', 'desc']);
  result.metadata_status = choice(parameters, 'metadata_status', [
    'valid',
    'missing',
    'malformed',
    'unsupported',
    'not_extracted',
  ]);
  result.dependency_status = choice(parameters, 'dependency_status', [
    'resolved',
    'missing',
    'ambiguous',
    'builtin',
    'unresolved',
    'none',
  ]);
  const duplicate = choice(parameters, 'has_duplicates', ['true', 'false']);
  if (duplicate !== undefined) result.has_duplicates = duplicate === 'true';
  return result;
}
export function facetsFromSearch(parameters: AssetSearchParameters): AssetFacetParameters {
  const filters = { ...parameters };
  delete filters.offset;
  delete filters.limit;
  delete filters.sort;
  delete filters.order;
  return { ...filters, facet_limit: 100 };
}
export function readParameters<T>(read: () => T, fallback: T): { parameters: T; error?: string } {
  try {
    return { parameters: read() };
  } catch (error) {
    return {
      parameters: fallback,
      error: error instanceof Error ? error.message : 'Invalid URL filters.',
    };
  }
}
