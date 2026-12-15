import { useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Download, PackageOpen } from 'lucide-react';
import { Button } from '@/components/ui';
import { Modal } from '@/components/ui/Overlay';
import { env } from '@/app/env';
import { apiErrorMessage, apiRequest } from '@/services/api/client';
import './export-dialog.css';

type ExportFormat = 'zip' | 'unitypackage';
type Issue = { type: string; message: string; path?: string; count?: number };
type ExportPlan = {
  ready_for_packaging: boolean;
  selected_assets: { asset_id: string; name: string; original_path: string }[];
  required_dependencies: { asset_id: string; name: string; original_path: string }[];
  file_count: number;
  estimated_size_bytes: number;
  blocking_issues: Issue[];
  warnings: Issue[];
  compatibility_assessment: string;
  dependency_coverage_note: string;
};
type PlanResponse = { plan_id: string | null; plan: ExportPlan };
type ExportResult = {
  export_id: string;
  status: 'completed' | 'blocked' | 'failed' | 'generating' | 'validating';
  filename?: string;
  error?: string;
  validation?: ExportPlan;
};

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let value = size;
  let unit = -1;
  do {
    value /= 1024;
    unit += 1;
  } while (value >= 1024 && unit < units.length - 1);
  return `${value.toFixed(value >= 10 ? 1 : 2)} ${units[unit]}`;
}

export function ExportDialog({
  open,
  onClose,
  selected,
  selectionType,
}: {
  open: boolean;
  onClose: () => void;
  selected: [string, string][];
  selectionType: 'logical' | 'physical';
}) {
  const [format, setFormat] = useState<ExportFormat>('zip');
  const [allowNewGuid, setAllowNewGuid] = useState(false);
  const request = useMemo(
    () => ({
      logical_asset_ids: selectionType === 'logical' ? selected.map(([id]) => id) : [],
      asset_ids: selectionType === 'physical' ? selected.map(([id]) => id) : [],
      export_format: format,
      allow_new_unity_guid: format === 'zip' && allowNewGuid,
    }),
    [allowNewGuid, format, selected, selectionType],
  );
  const plan = useQuery({
    queryKey: ['export-plan', request],
    queryFn: ({ signal }) =>
      apiRequest<PlanResponse>('/exports/plans', {
        method: 'POST',
        body: request,
        signal,
        timeoutMs: 10 * 60_000,
      }),
    enabled: open && selected.length > 0,
    retry: false,
  });
  const generate = useMutation({
    mutationFn: () =>
      apiRequest<ExportResult>('/exports', {
        method: 'POST',
        body: request,
        timeoutMs: 30 * 60_000,
      }),
  });
  const validation = generate.data?.validation ?? plan.data?.plan;
  const close = () => {
    generate.reset();
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={close}
      title="Prepare an export"
      description="ARCA gathers the selected assets, their resolved dependencies and original Unity metadata."
    >
      <div className="export-dialog">
        <section aria-label="Selected assets">
          <h3>Selected · {selected.length}</h3>
          <ul className="export-dialog__assets">
            {selected.slice(0, 20).map(([id, name]) => (
              <li key={id}>{name}</li>
            ))}
          </ul>
          {selected.length > 20 && <p>And {selected.length - 20} more selected assets.</p>}
        </section>

        <label className="export-dialog__field">
          Export format
          <select
            value={format}
            onChange={(event) => {
              setFormat(event.target.value as ExportFormat);
              generate.reset();
            }}
          >
            <option value="zip">Unity-ready ZIP</option>
            <option value="unitypackage">Native Unity Package</option>
          </select>
        </label>

        {format === 'zip' && (
          <label className="export-dialog__consent">
            <input
              type="checkbox"
              checked={allowNewGuid}
              onChange={(event) => setAllowNewGuid(event.target.checked)}
            />
            Allow ZIP assets without an original .meta file. Unity will assign a new GUID when
            imported; ARCA will not create one.
          </label>
        )}

        {plan.isPending && <p role="status">Checking files, metadata and dependencies…</p>}
        {plan.isError && (
          <p className="export-dialog__error" role="alert">
            {apiErrorMessage(plan.error)}
          </p>
        )}

        {validation && (
          <>
            <section aria-label="Export estimate" className="export-dialog__estimate">
              <strong>{validation.file_count.toLocaleString()} files</strong>
              <span>{formatBytes(validation.estimated_size_bytes)}</span>
              <span>{validation.required_dependencies.length.toLocaleString()} dependencies</span>
            </section>
            {!!validation.blocking_issues.length && (
              <section className="export-dialog__issues" aria-label="Blocking issues">
                <h3>Resolve before export · {validation.blocking_issues.length}</h3>
                <ul>
                  {validation.blocking_issues.map((issue, index) => (
                    <li key={`${issue.type}-${issue.path ?? index}`}>
                      {issue.message} {issue.path && <code>{issue.path}</code>}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {!!validation.warnings.length && (
              <section className="export-dialog__warnings" aria-label="Export warnings">
                <h3>Review these notes · {validation.warnings.length}</h3>
                <ul>
                  {validation.warnings.map((issue, index) => (
                    <li key={`${issue.type}-${index}`}>{issue.message}</li>
                  ))}
                </ul>
              </section>
            )}
            {!!validation.required_dependencies.length && (
              <details className="export-dialog__dependency-list">
                <summary>Automatically included dependencies</summary>
                <ul>
                  {validation.required_dependencies.slice(0, 30).map((dependency) => (
                    <li key={dependency.asset_id}>
                      {dependency.name} <code>{dependency.original_path}</code>
                    </li>
                  ))}
                </ul>
                {validation.required_dependencies.length > 30 && (
                  <p>And {validation.required_dependencies.length - 30} more.</p>
                )}
              </details>
            )}
            <p className="export-dialog__coverage">{validation.dependency_coverage_note}</p>
          </>
        )}

        {generate.isError && (
          <p className="export-dialog__error" role="alert">
            {apiErrorMessage(generate.error)}
          </p>
        )}
        {generate.data?.status === 'failed' && (
          <p className="export-dialog__error" role="alert">
            {generate.data.error ?? 'Export generation failed.'}
          </p>
        )}
        {generate.data?.status === 'completed' && (
          <p className="export-dialog__success" role="status">
            Export ready · {generate.data.filename}
          </p>
        )}

        <div className="export-dialog__actions">
          {generate.data?.status === 'completed' ? (
            <a
              className="arca-button arca-button--primary"
              href={`${env.apiBaseUrl}/exports/${generate.data.export_id}/download`}
              download={generate.data.filename}
            >
              <Download size={17} aria-hidden="true" /> Download export
            </a>
          ) : (
            <Button
              disabled={!validation?.ready_for_packaging || plan.isPending}
              busy={generate.isPending}
              onClick={() => generate.mutate()}
            >
              <PackageOpen size={17} aria-hidden="true" /> Generate export
            </Button>
          )}
          <Button variant="secondary" onClick={close}>
            Close
          </Button>
        </div>
      </div>
    </Modal>
  );
}
