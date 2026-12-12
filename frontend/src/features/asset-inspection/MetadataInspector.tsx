import { useMemo, useState } from 'react';
import { Button } from '@/components/ui';
import type { Asset, JsonObject } from '@/types/api';
import { CopyValue, InspectionPager, StatusBadge } from './InspectionControls';
import { metadataExplanations, metadataStatus, record } from './inspection-model';

const fieldsPerPage = 24;
const parsedFields = new Set([
  'guid',
  'file_format_version',
  'importer_type',
  'importer_properties',
  'properties',
]);
const restrictedFields = new Set([
  'storagekey',
  'metastoragekey',
  'previewstoragekey',
  'localpath',
  'password',
  'secret',
  'apikey',
  'accesskey',
  'accesstoken',
  'refreshtoken',
  'authorization',
  'credentials',
]);

function publicMetadata(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(publicMetadata);
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, child]) => [
        key,
        restrictedFields.has(key.replace(/[_ -]/g, '').toLowerCase())
          ? '[Redacted]'
          : publicMetadata(child),
      ]),
    );
  }
  return value;
}

function NestedValue({ name, value }: { name: string; value: unknown }) {
  const [open, setOpen] = useState(false);
  if (value === null) return <code>null</code>;
  if (typeof value !== 'object') return <code className="metadata-value">{String(value)}</code>;
  const count = Array.isArray(value) ? value.length : Object.keys(record(value)).length;
  if (!count) return <code>{Array.isArray(value) ? '[]' : '{}'}</code>;
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        {Array.isArray(value) ? 'Array' : 'Object'} · {count.toLocaleString()}{' '}
        {count === 1 ? 'entry' : 'entries'}
      </summary>
      {open && <MetadataFields value={value as JsonObject | unknown[]} label={name} />}
    </details>
  );
}

function MetadataFields({ value, label }: { value: JsonObject | unknown[]; label: string }) {
  const [page, setPage] = useState(0);
  const array = Array.isArray(value);
  const entries = Object.entries(value);
  return (
    <>
      <dl className="metadata-fields">
        {entries.slice(page * fieldsPerPage, (page + 1) * fieldsPerPage).map(([key, child]) => (
          <div key={key}>
            <dt>
              <code>{array ? '[' + key + ']' : key}</code>
            </dt>
            <dd>
              <NestedValue name={key} value={child} />
            </dd>
          </div>
        ))}
      </dl>
      <InspectionPager
        label={label + ' fields'}
        page={page}
        lastPage={Math.max(0, Math.ceil(entries.length / fieldsPerPage) - 1)}
        onChange={setPage}
      />
    </>
  );
}

export function MetadataInspector({ asset }: { asset: Asset }) {
  const [raw, setRaw] = useState(false);
  const metadata = useMemo(() => record(publicMetadata(asset.metadata)), [asset.metadata]);
  const unity = record(metadata.unity_metadata);
  const parsed = Object.fromEntries(Object.entries(unity).filter(([key]) => parsedFields.has(key)));
  const extraction = Object.fromEntries(
    Object.entries(unity).filter(([key]) => !parsedFields.has(key)),
  );
  const indexing = {
    ...(Object.keys(extraction).length ? { 'Unity extraction': extraction } : {}),
    ...(metadata.dependency_scan !== undefined
      ? { 'Dependency scan': metadata.dependency_scan }
      : {}),
  };
  const annotations = Object.fromEntries(
    Object.entries(metadata).filter(
      ([key]) => key !== 'unity_metadata' && key !== 'dependency_scan',
    ),
  );
  const status = metadataStatus(asset);
  const json = () => JSON.stringify(metadata, null, 2);

  return (
    <div className="inspection-panel__body">
      <p>
        <StatusBadge value={status} /> {metadataExplanations[status]}
      </p>
      <p className="inspection-note">
        The API returns parsed fields and indexing records. Raw JSON shows that response with
        private fields redacted.
      </p>
      {Object.keys(metadata).length === 0 ? (
        <p>No metadata fields are available.</p>
      ) : (
        <>
          <div className="inspection-controls" role="group" aria-label="Metadata view">
            <Button variant="secondary" aria-pressed={!raw} onClick={() => setRaw(false)}>
              Structured
            </Button>
            <Button variant="secondary" aria-pressed={raw} onClick={() => setRaw(true)}>
              Raw JSON
            </Button>
            <CopyValue label="metadata JSON" value={json} />
          </div>
          {raw ? (
            <pre className="inspection-json" tabIndex={0} aria-label="Metadata JSON">
              {json()}
            </pre>
          ) : (
            <>
              {Object.keys(parsed).length > 0 && (
                <section aria-label="Parsed Unity sidecar">
                  <h3>Parsed Unity sidecar</h3>
                  <MetadataFields value={parsed} label="Unity sidecar" />
                </section>
              )}
              {Object.keys(indexing).length > 0 && (
                <section aria-label="ARCA indexing records">
                  <h3>ARCA indexing records</h3>
                  <MetadataFields value={indexing} label="Indexing" />
                </section>
              )}
              {Object.keys(annotations).length > 0 && (
                <section aria-label="Other metadata and annotations">
                  <h3>Other metadata and annotations</h3>
                  <MetadataFields value={annotations} label="Annotations" />
                </section>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
