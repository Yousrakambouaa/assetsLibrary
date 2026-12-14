import { useRef, useState, useSyncExternalStore, type FormEvent } from 'react';
import { Boxes, FolderArchive, FolderOpen, History, PackageOpen, Upload } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useImportMutations } from '@/hooks/useImportMutations';
import { usePackages, useProjects } from '@/hooks/useLibraryQueries';
import { apiRequest, ApiError } from '@/services/api/client';
import type { Package, Project } from '@/types/api';
import { HealthChecks } from '@/features/validation/HealthChecks';
import { notifyUser } from '@/components/ui/notifications';
import { WorkshopResult } from './WorkshopResult';
import './workshop.css';

const choices = [
  {
    id: 'pack',
    title: 'Import Asset Pack',
    hint: 'ZIP or RAR',
    accept: '.zip,.rar',
    icon: Boxes,
    tone: 'sunshine',
  },
  {
    id: 'unity',
    title: 'Import Unity Package',
    hint: 'Native .unitypackage',
    accept: '.unitypackage',
    icon: PackageOpen,
    tone: 'turquoise',
  },
  {
    id: 'archive',
    title: 'Import Complete Unity Project',
    hint: 'Project in ZIP or RAR',
    accept: '.zip,.rar',
    icon: FolderArchive,
    tone: 'lavender',
  },
  {
    id: 'local',
    title: 'Import Local Unity Project',
    hint: 'Authorized server path',
    accept: '',
    icon: FolderOpen,
    tone: 'lime-pop',
  },
] as const;

type ImportState =
  | { stage: 'idle' }
  | { stage: 'uploading' | 'processing'; name: string }
  | { stage: 'completed'; record: Package | Project }
  | { stage: 'failed'; error: unknown };

let current: ImportState = { stage: 'idle' };
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
function notify(state: ImportState) {
  current = state;
  listeners.forEach((listener) => listener());
}
const snapshot = () => current;

type Capabilities = { max_upload_bytes: number; local_projects_enabled: boolean };

function ImportHistory() {
  const [kind, setKind] = useState<'packages' | 'projects'>('packages');
  const [offset, setOffset] = useState(0);
  const pageSize = 8;
  const packages = usePackages(
    { offset: kind === 'packages' ? offset : 0, limit: pageSize },
    kind === 'packages',
  );
  const projects = useProjects(
    { offset: kind === 'projects' ? offset : 0, limit: pageSize },
    kind === 'projects',
  );
  const query = kind === 'packages' ? packages : projects;
  const items = query.data?.items ?? [];
  return (
    <section
      className="workshop-history"
      id="import-history"
      aria-labelledby="import-history-title"
    >
      <div className="workshop-history__heading">
        <h2 id="import-history-title">
          <History aria-hidden="true" /> Import History
        </h2>
        <div role="group" aria-label="History records">
          {(['packages', 'projects'] as const).map((option) => (
            <button
              type="button"
              key={option}
              aria-pressed={option === kind}
              onClick={() => {
                setKind(option);
                setOffset(0);
              }}
            >
              {option === 'packages' ? 'Packages' : 'Unity projects'}
            </button>
          ))}
        </div>
      </div>
      {query.isPending && <p role="status">Loading import records…</p>}
      {query.isError && (
        <p role="status">
          Import history is unavailable.{' '}
          <button type="button" onClick={() => void query.refetch()}>
            Try again
          </button>
        </p>
      )}
      {query.isSuccess && !items.length && <p>No import records on this page.</p>}
      {!!items.length && (
        <ul className="workshop-history__records">
          {items.map((item) => {
            const pkg = 'packages' in item ? item.packages[0] : item;
            return (
              <li key={item.id}>
                <div>
                  {pkg ? (
                    <Link to={'/vault/' + encodeURIComponent(pkg.id)}>{item.name}</Link>
                  ) : (
                    <strong>{item.name}</strong>
                  )}
                  <small>{new Date(item.created_at).toLocaleString()}</small>
                </div>
                {pkg && (
                  <span data-status={pkg.import_status}>
                    {pkg.import_status.replaceAll('_', ' ')}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {(offset > 0 || (query.data?.total ?? 0) > pageSize) && (
        <div className="workshop-actions">
          <button type="button" disabled={!offset} onClick={() => setOffset(offset - pageSize)}>
            Previous
          </button>
          <span>Page {Math.floor(offset / pageSize) + 1}</span>
          <button
            type="button"
            disabled={offset + pageSize >= (query.data?.total ?? 0)}
            onClick={() => setOffset(offset + pageSize)}
          >
            Next
          </button>
        </div>
      )}
    </section>
  );
}

export default function WorkshopPage() {
  const [method, setMethod] = useState<(typeof choices)[number]['id']>('pack');
  const [file, setFile] = useState<File>();
  const [path, setPath] = useState('');
  const [validation, setValidation] = useState('');
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const state = useSyncExternalStore(subscribe, snapshot);
  const mutations = useImportMutations();
  const capabilities = useQuery({
    queryKey: ['workshop-import-capabilities'],
    queryFn: ({ signal }) => apiRequest<Capabilities>('/packages/import-capabilities', { signal }),
    retry: false,
  });
  const selection = choices.find((choice) => choice.id === method)!;
  const limit = capabilities.data?.max_upload_bytes;
  const busy = state.stage === 'uploading' || state.stage === 'processing';
  const error = state.stage === 'failed' ? state.error : null;
  const uncertain =
    error instanceof ApiError && ['network', 'timeout', 'protocol'].includes(error.kind);

  function checkFile(candidate?: File) {
    if (!candidate) return 'Choose an archive to import.';
    if (
      !selection.accept
        .split(',')
        .some((extension) => candidate.name.toLowerCase().endsWith(extension))
    )
      return `Choose a supported file (${selection.hint}).`;
    if (candidate.size === 0) return 'The selected archive is empty.';
    if (limit != null && candidate.size > limit)
      return 'This archive exceeds the server’s upload limit.';
    return '';
  }

  function chooseFiles(files?: FileList | null) {
    if (!files?.length || busy) return;
    const candidate = files.length === 1 ? files[0] : undefined;
    const message = candidate ? checkFile(candidate) : 'Import one archive at a time.';
    setFile(message ? undefined : candidate);
    setValidation(message);
    if (input.current) input.current.value = '';
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (
      current.stage === 'uploading' ||
      current.stage === 'processing' ||
      uncertain ||
      !capabilities.data
    )
      return;
    const source = path.trim();
    const message =
      method === 'local'
        ? /^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+|\/)/.test(source) &&
          !source.split(/[\\/]/).includes('..')
          ? ''
          : 'Enter an absolute project folder path without parent-directory segments.'
        : checkFile(file);
    if (message) {
      setValidation(message);
      return;
    }
    setValidation('');
    const name = file?.name ?? source.split(/[\\/]/).filter(Boolean).at(-1) ?? 'Unity project';
    notify({ stage: method === 'local' ? 'processing' : 'uploading', name });
    try {
      const onUploaded = () => notify({ stage: 'processing', name });
      const record =
        method === 'local'
          ? await mutations.localProjectImport.mutateAsync({ body: { path: source } })
          : method === 'archive'
            ? await mutations.projectArchiveImport.mutateAsync({ file: file!, onUploaded })
            : await mutations.packageImport.mutateAsync({ file: file!, onUploaded });
      setFile(undefined);
      setPath('');
      notify({ stage: 'completed', record });
      if (!window.location.pathname.endsWith('/workshop'))
        notifyUser({ tone: 'success', message: `Imported ${record.name}.`, to: '/workshop' });
    } catch (failure) {
      notify({ stage: 'failed', error: failure });
      if (!window.location.pathname.endsWith('/workshop')) {
        const connection =
          failure instanceof ApiError && ['network', 'timeout', 'protocol'].includes(failure.kind);
        notifyUser({
          tone: connection ? 'warning' : 'error',
          message: connection ? 'The import status is unknown.' : 'The import failed.',
          to: '/workshop',
        });
      }
    }
  }

  return (
    <section className="workshop" aria-labelledby="workshop-title">
      <div className="workshop-hero">
        <div>
          <p className="specimen-label">ARCA! / Intake desk</p>
          <h1 id="workshop-title">Workshop</h1>
        </div>
        <a href="#import-history">
          <History aria-hidden="true" size={18} /> Import History
        </a>
      </div>
      <div className="workshop-methods" role="group" aria-label="Import method">
        {choices.map(({ id, title, hint, tone, icon: Icon }) => (
          <button
            key={id}
            type="button"
            data-tone={tone}
            aria-pressed={method === id}
            disabled={busy}
            onClick={() => {
              setMethod(id);
              setFile(undefined);
              setValidation('');
            }}
          >
            <Icon aria-hidden="true" size={24} />
            <strong>{title}</strong>
            <small>{hint}</small>
          </button>
        ))}
      </div>
      <form className="workshop-form" onSubmit={submit} aria-labelledby="workshop-form-title">
        <div>
          <h2 id="workshop-form-title">{selection.title}</h2>
          {method === 'local' ? (
            <p>
              Enter the absolute project folder on the computer running ARCA’s backend. It must be
              under a configured import root and contain <code>Assets</code> and{' '}
              <code>ProjectSettings</code>.
            </p>
          ) : method === 'archive' ? (
            <p>
              Include one Unity project with its <code>Assets</code> and{' '}
              <code>ProjectSettings</code> folders, at the archive root or inside one wrapper
              folder.
            </p>
          ) : (
            <p>
              {method === 'unity'
                ? 'Bring a native Unity package into the library.'
                : 'Bring a ZIP or RAR asset archive into the library.'}
            </p>
          )}
          {method !== 'local' && limit != null && (
            <p className="workshop-fine">
              Server upload limit · {Number((limit / 1048576).toFixed(2)).toLocaleString()} MiB
            </p>
          )}
        </div>
        <div className="workshop-form__input">
          {method === 'local' ? (
            <label>
              Project folder path
              <input
                value={path}
                disabled={busy}
                onChange={(event) => {
                  setPath(event.target.value);
                  setValidation('');
                }}
                placeholder="C:\Studio\UnityProjects\MyGame"
                maxLength={4096}
                spellCheck={false}
              />
            </label>
          ) : (
            <div
              className="workshop-drop"
              data-dragging={dragging}
              onDragOver={(event) => {
                event.preventDefault();
                if (!busy) setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                chooseFiles(event.dataTransfer.files);
              }}
            >
              <Upload aria-hidden="true" />
              <p>{file ? file.name : 'Drop an archive here'}</p>
              <input
                ref={input}
                type="file"
                hidden
                aria-label="Archive file"
                accept={selection.accept}
                disabled={busy}
                onChange={(event) => chooseFiles(event.currentTarget.files)}
              />
              <button type="button" disabled={busy} onClick={() => input.current?.click()}>
                {file ? 'Replace file' : 'Choose file'}
              </button>
            </div>
          )}
          {capabilities.isError && (
            <p role="status">
              Could not load import settings.{' '}
              <button type="button" onClick={() => void capabilities.refetch()}>
                Retry connection
              </button>
            </p>
          )}
          {method === 'local' && capabilities.data?.local_projects_enabled === false && (
            <p>
              Local imports are disabled on this server. An administrator can configure{' '}
              <code>UNITY_IMPORT_ALLOWED_ROOTS</code>.
            </p>
          )}
          {validation && <p role="alert">{validation}</p>}
          <button
            className="workshop-submit"
            type="submit"
            disabled={
              busy ||
              uncertain ||
              !capabilities.data ||
              (method === 'local' && !capabilities.data.local_projects_enabled)
            }
          >
            {busy ? 'Import in progress' : 'Start import'}
          </button>
        </div>
      </form>
      {busy && (
        <section className="workshop-result" aria-live="polite">
          <h2>{state.stage === 'uploading' ? 'Uploading' : 'Processing import'}</h2>
          <progress aria-label="Import in progress" />
          <p>{state.name}</p>
          <p>
            {state.stage === 'uploading'
              ? 'Sending the archive to ARCA.'
              : 'ARCA is reading and indexing the source, classifying assets, and analyzing dependencies. The server reports the result when processing finishes.'}
          </p>
          <p>You can browse ARCA in this tab while the request runs. Keep the tab open.</p>
          <Link to="/assets">Browse Full Collection</Link>
        </section>
      )}
      {state.stage === 'completed' && <WorkshopResult record={state.record} />}
      {state.stage === 'failed' && (
        <section className="workshop-result" role="alert">
          <h2>{uncertain ? 'Import status unknown' : 'Import failed'}</h2>
          <p>
            {error instanceof ApiError
              ? error.message
              : 'The request failed. Review your source and try again.'}
          </p>
          {error instanceof ApiError && error.packageId && (
            <Link to={'/vault/' + encodeURIComponent(error.packageId)}>View package record</Link>
          )}
          {uncertain ? (
            <>
              <p>
                The server may still finish this import. Check history before submitting the same
                source again.
              </p>
              <div className="workshop-actions">
                <a href="#import-history">Check Import History</a>
                <button type="button" onClick={() => notify({ stage: 'idle' })}>
                  Dismiss and enable a new import
                </button>
              </div>
            </>
          ) : (
            <p>Correct the problem above, then submit the import again.</p>
          )}
        </section>
      )}
      <ImportHistory />
      <HealthChecks />
      <footer className="workshop-fine">
        Export and integrations are planned for a later release.
      </footer>
    </section>
  );
}
