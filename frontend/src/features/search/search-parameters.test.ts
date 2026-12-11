import { describe, expect, it } from 'vitest';
import {
  facetsFromSearch,
  paginationFromUrl,
  readParameters,
  searchFromUrl,
} from './search-parameters';
describe('URL to backend criteria', () => {
  it('preserves all combinable filters, sorting and pagination', () => {
    const values = {
      q: 'rock & roll',
      category_id: 'id',
      category_slug: 'scripts',
      extension: '',
      package_id: 'package',
      project_id: 'project',
      min_file_size: '0',
      max_file_size: '100',
      unity_guid: 'a'.repeat(32),
      sha256: 'f'.repeat(64),
      metadata_status: 'missing',
      has_duplicates: 'false',
      dependency_status: 'ambiguous',
      created_from: '2026-01-01T00:00:00Z',
      created_to: '2026-12-31T00:00:00Z',
      imported_from: '2026-01-01T00:00:00Z',
      imported_to: '2026-12-31T00:00:00Z',
      offset: '20',
      limit: '10',
      sort: 'relevance',
      order: 'desc',
    };
    expect(searchFromUrl(new URLSearchParams(values))).toEqual({
      ...values,
      min_file_size: 0,
      max_file_size: 100,
      has_duplicates: false,
      offset: 20,
      limit: 10,
    });
  });
  it('strips listing-only fields from facets and keeps active filters', () => {
    expect(
      facetsFromSearch({
        q: 'hello',
        has_duplicates: false,
        offset: 20,
        limit: 20,
        sort: 'name',
        order: 'asc',
      }),
    ).toEqual({ q: 'hello', has_duplicates: false, facet_limit: 100 });
  });
  it('provides bounded defaults and ignores unrelated UI query keys', () => {
    expect(paginationFromUrl(new URLSearchParams())).toEqual({ offset: 0, limit: 20 });
    expect(searchFromUrl(new URLSearchParams('view=list'))).not.toHaveProperty('view');
  });
  it.each([
    'limit=0',
    'limit=101',
    'offset=-1',
    'offset=1000001',
    'offset=1.2',
    'limit=',
    'min_file_size=9007199254740992',
    'min_file_size=2&max_file_size=1',
    'sort=random',
    'order=up',
    'has_duplicates=yes',
    'metadata_status=unknown',
    'dependency_status=unknown',
    'q=' + 'a'.repeat(257),
  ])('rejects invalid criteria %s', (query) => {
    expect(() => searchFromUrl(new URLSearchParams(query))).toThrow();
  });
  it('provides an error instead of silently querying a fallback', () => {
    expect(readParameters(() => searchFromUrl(new URLSearchParams('limit=101')), {})).toMatchObject(
      { parameters: {}, error: expect.stringContaining('limit') },
    );
  });
});
