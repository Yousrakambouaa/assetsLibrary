import { Search, SlidersHorizontal, X } from 'lucide-react';
import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { useAssetFacets, useCategories } from '@/hooks/useLibraryQueries';
import { Button } from '@/components/ui';
import type { AssetFacets, AssetFacetParameters, AssetFilters } from '@/types/api';
import { readParameters, searchFromUrl } from '@/features/search/search-parameters';

export type FilterKey = keyof AssetFilters;
export type FilterChanges = Partial<Record<FilterKey, string | undefined>>;

type Choice = { value: string; label: string; count?: number };

const advancedFields = {
  min_file_size: 'Minimum size (bytes)',
  max_file_size: 'Maximum size (bytes)',
  has_duplicates: 'Duplicate status',
  dependency_status: 'Dependency status',
  metadata_status: 'Metadata status',
  created_from: 'Created from',
  created_to: 'Created to',
  imported_from: 'Imported from',
  imported_to: 'Imported to',
  unity_guid: 'Unity GUID',
  sha256: 'SHA-256',
} as const;

const dateFields = ['created_from', 'created_to', 'imported_from', 'imported_to'] as const;
const basicLabels = {
  q: 'Search',
  category_id: 'Category',
  category_slug: 'Category',
  extension: 'Extension',
  package_id: 'Source package',
  project_id: 'Source project',
} as const;
const labels = { ...basicLabels, ...advancedFields };
const statusLabels: Record<string, string> = {
  true: 'Has duplicates',
  false: 'No known duplicates',
  none: 'No outgoing rows',
  not_extracted: 'Not extracted',
  builtin: 'Built-in',
};

function displayValue(value: string) {
  return Object.hasOwn(statusLabels, value)
    ? statusLabels[value]
    : value.charAt(0).toUpperCase() + value.slice(1);
}

export function CollectionSearch({
  value,
  onCommit,
  label = 'Search by asset name or path',
}: {
  value: string;
  label?: string;
  onCommit: (value: string) => void;
}) {
  const [input, setInput] = useState({ committed: value, draft: value });
  if (input.committed !== value) {
    setInput({ committed: value, draft: input.draft.trim() === value ? input.draft : value });
  }
  const draft = input.draft;
  useEffect(() => {
    if (draft === value || draft.trim() === value) return;
    const timer = window.setTimeout(() => onCommit(draft.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [draft, onCommit, value]);

  return (
    <form
      className="collection-search"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onCommit(draft.trim());
      }}
    >
      <label>
        <Search aria-hidden="true" size={20} />
        <input
          aria-label={label}
          type="search"
          value={draft}
          maxLength={256}
          placeholder={label}
          onChange={(event) => setInput({ committed: value, draft: event.target.value })}
        />
      </label>
      <Button type="submit" variant="primary">
        Search
      </Button>
    </form>
  );
}

function FacetSelect({
  label,
  value,
  choices,
  onChange,
}: {
  label: string;
  value: string | undefined;
  choices: Choice[];
  onChange: (value?: string) => void;
}) {
  const missing = value !== undefined && !choices.some((choice) => choice.value === value);
  return (
    <label className="collection-field">
      <span>{label}</span>
      <select
        value={value === undefined ? '' : 'v:' + value}
        onChange={(event) => onChange(event.target.value ? event.target.value.slice(2) : undefined)}
      >
        <option value="">Any</option>
        {missing && <option value={'v:' + value}>{value || 'No extension'}</option>}
        {choices.map((choice) => (
          <option key={choice.value} value={'v:' + choice.value}>
            {choice.label}
            {choice.count === undefined ? '' : ' (' + choice.count.toLocaleString() + ')'}
          </option>
        ))}
      </select>
    </label>
  );
}

function dateInputValue(value: string | null) {
  const stamp = value ? Date.parse(value) : NaN;
  return Number.isNaN(stamp) ? '' : new Date(stamp).toISOString().slice(0, 23);
}

function AdvancedForm({
  parameters,
  onChange,
}: {
  parameters: URLSearchParams;
  onChange: (changes: FilterChanges) => void;
}) {
  const [error, setError] = useState('');
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const changes: FilterChanges = {};
    const validation = new URLSearchParams(parameters);
    for (const key of Object.keys(advancedFields) as (keyof typeof advancedFields)[]) {
      const raw = String(fields.get(key) ?? '').trim();
      let value = raw;
      if (raw && dateFields.some((field) => field === key)) {
        const timestamp = Date.parse(raw + 'Z');
        if (!/^\d{4}-/.test(raw) || Number.isNaN(timestamp)) {
          setError('Enter a valid UTC date for ' + labels[key].toLowerCase() + '.');
          return;
        }
        const original = parameters.get(key);
        value =
          original && Date.parse(original) === timestamp
            ? original
            : new Date(timestamp).toISOString();
      }
      changes[key] = value || undefined;
      if (value) validation.set(key, value);
      else validation.delete(key);
    }
    for (const [from, to] of [
      ['created_from', 'created_to'],
      ['imported_from', 'imported_to'],
    ] as const) {
      if (changes[from] && changes[to] && Date.parse(changes[from]) > Date.parse(changes[to])) {
        setError(labels[from] + ' must be on or before ' + labels[to].toLowerCase() + '.');
        return;
      }
    }
    const parsed = readParameters(() => searchFromUrl(validation), {});
    if (parsed.error) {
      setError(parsed.error);
      return;
    }
    setError('');
    onChange(changes);
  }

  const field = (key: keyof typeof advancedFields, control: ReactNode) => (
    <label key={key} className="collection-field">
      <span>{advancedFields[key]}</span>
      {control}
    </label>
  );
  const status = (
    key: 'has_duplicates' | 'dependency_status' | 'metadata_status',
    options: string[],
  ) =>
    field(
      key,
      <select name={key} defaultValue={parameters.get(key) ?? ''}>
        <option value="">Any</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {displayValue(option)}
          </option>
        ))}
      </select>,
    );

  return (
    <form className="collection-advanced" onSubmit={apply}>
      <div className="collection-fields">
        {(['min_file_size', 'max_file_size'] as const).map((key) =>
          field(
            key,
            <input
              name={key}
              inputMode="numeric"
              pattern="[0-9]+"
              defaultValue={parameters.get(key) ?? ''}
            />,
          ),
        )}
        {status('has_duplicates', ['true', 'false'])}
        {status('dependency_status', [
          'resolved',
          'missing',
          'ambiguous',
          'builtin',
          'unresolved',
          'none',
        ])}
        {status('metadata_status', [
          'valid',
          'missing',
          'malformed',
          'unsupported',
          'not_extracted',
        ])}
        {field(
          'unity_guid',
          <input
            name="unity_guid"
            pattern="[a-fA-F0-9]{32}"
            maxLength={32}
            title="32 hexadecimal characters"
            defaultValue={parameters.get('unity_guid') ?? ''}
          />,
        )}
        {field(
          'sha256',
          <input
            name="sha256"
            pattern="[a-fA-F0-9]{64}"
            maxLength={64}
            title="64 hexadecimal characters"
            defaultValue={parameters.get('sha256') ?? ''}
          />,
        )}
      </div>
      <fieldset>
        <legend>Dates (UTC)</legend>
        <div className="collection-fields">
          {dateFields.map((key) =>
            field(
              key,
              <input
                name={key}
                type="datetime-local"
                step="any"
                defaultValue={dateInputValue(parameters.get(key))}
              />,
            ),
          )}
        </div>
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" variant="secondary">
        Apply advanced filters
      </Button>
    </form>
  );
}

export function CollectionFilters({
  parameters,
  criteria,
  facets,
  onChange,
  onClear,
  facetError,
  facetPending,
  onRetryFacets,
}: {
  parameters: URLSearchParams;
  criteria: AssetFacetParameters;
  facets: AssetFacets | undefined;
  onChange: (changes: FilterChanges) => void;
  onClear: () => void;
  facetError: boolean;
  facetPending: boolean;
  onRetryFacets: () => void;
}) {
  const criteriaKey = JSON.stringify(criteria);
  const [facetPage, setFacetPage] = useState({ criteriaKey, offset: 0 });
  const offset = facetPage.criteriaKey === criteriaKey ? facetPage.offset : 0;
  const setOffset = (next: number) => setFacetPage({ criteriaKey, offset: next });
  const more = useAssetFacets({ ...criteria, facet_offset: offset }, offset > 0);
  const values = offset ? more.data : facets;
  const categories = useCategories();
  const categoryFacet = values?.categories.items ?? [];
  const categoryOptions = categories.data?.length
    ? categories.data.map((category) => ({
        value: category.slug,
        label: category.name,
        count: categoryFacet.find((item) => item.id === category.id)?.count,
      }))
    : categoryFacet.map((item) => ({ value: item.slug, label: item.name, count: item.count }));
  // Exhibition links include the category ID as well as its slug.
  const categorySlug =
    parameters.get('category_slug') ??
    categories.data?.find((item) => item.id === parameters.get('category_id'))?.slug ??
    categoryFacet.find((item) => item.id === parameters.get('category_id'))?.slug ??
    parameters.get('category_id') ??
    undefined;
  const active = (Object.keys(labels) as FilterKey[]).filter(
    (key) => parameters.has(key) && (key !== 'category_id' || !parameters.has('category_slug')),
  );
  const namedOptions = (items: AssetFacets['packages']['items'] | undefined) =>
    (items ?? []).map((item) => ({ value: item.id, label: item.name, count: item.count }));
  const packageOptions = namedOptions(values?.packages.items);
  const projectOptions = namedOptions(values?.projects.items);
  const optionsByKey: Partial<Record<FilterKey, Choice[]>> = {
    category_slug: categoryOptions,
    package_id: packageOptions,
    project_id: projectOptions,
  };
  const hasMore =
    values &&
    [values.extensions, values.packages, values.projects].some((group) => group?.has_more);
  const advancedKey = JSON.stringify(Object.keys(advancedFields).map((key) => parameters.get(key)));

  return (
    <>
      <div className="collection-fields">
        <FacetSelect
          label="Category"
          value={categorySlug}
          choices={categoryOptions}
          onChange={(category_slug) => onChange({ category_slug, category_id: undefined })}
        />
        <FacetSelect
          label="Extension"
          value={parameters.get('extension') ?? undefined}
          choices={(values?.extensions.items ?? []).map((item) => ({
            value: item.extension,
            label: item.extension || 'No extension',
            count: item.count,
          }))}
          onChange={(extension) => onChange({ extension })}
        />
        <FacetSelect
          label="Source package"
          value={parameters.get('package_id') ?? undefined}
          choices={packageOptions}
          onChange={(package_id) => onChange({ package_id })}
        />
        <FacetSelect
          label="Source project"
          value={parameters.get('project_id') ?? undefined}
          choices={projectOptions}
          onChange={(project_id) => onChange({ project_id })}
        />
      </div>
      {(offset > 0 || hasMore) && (
        <div className="collection-facet-pages" aria-label="Filter value pages">
          <Button
            variant="secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - 100))}
          >
            Previous filter values
          </Button>
          <Button
            variant="secondary"
            disabled={!hasMore || offset >= 1_000_000}
            onClick={() => setOffset(offset + 100)}
          >
            More filter values
          </Button>
        </div>
      )}
      {(facetPending || (offset > 0 && more.isFetching)) && (
        <small role="status">Loading filter values…</small>
      )}
      {(facetError || (offset > 0 && more.isError)) && (
        <p className="collection-filter-error">
          Filter values are unavailable.{' '}
          <Button variant="secondary" onClick={offset ? () => void more.refetch() : onRetryFacets}>
            Retry filters
          </Button>
        </p>
      )}
      <details className="collection-filter-details">
        <summary>
          <SlidersHorizontal aria-hidden="true" size={17} /> Advanced filters
        </summary>
        <AdvancedForm key={advancedKey} parameters={parameters} onChange={onChange} />
      </details>
      {active.length > 0 && (
        <div className="collection-chips" aria-label="Active filters">
          {active.map((key) => {
            const value = parameters.get(key)!;
            const choice =
              key === 'category_id'
                ? categoryOptions.find((option) => option.value === categorySlug)
                : optionsByKey[key]?.find((option) => option.value === value);
            const isStatus =
              key === 'has_duplicates' || key === 'dependency_status' || key === 'metadata_status';
            const text =
              choice?.label ?? (isStatus ? displayValue(value) : value || 'No extension');
            const isCategory = key === 'category_slug' || key === 'category_id';
            return (
              <button
                type="button"
                key={key}
                className="collection-chip"
                aria-label={'Remove ' + labels[key] + ' filter ' + text}
                onClick={() =>
                  onChange(
                    isCategory
                      ? { category_id: undefined, category_slug: undefined }
                      : { [key]: undefined },
                  )
                }
              >
                {labels[key]} <strong>{text}</strong>
                <X aria-hidden="true" size={14} />
              </button>
            );
          })}
          <Button variant="secondary" onClick={onClear}>
            Clear all
          </Button>
        </div>
      )}
    </>
  );
}
