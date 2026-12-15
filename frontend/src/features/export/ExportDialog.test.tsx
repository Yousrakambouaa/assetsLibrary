import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ExportDialog } from './ExportDialog';

const request = vi.fn();
vi.mock('@/services/api/client', () => ({
  apiRequest: (...args: unknown[]) => request(...args),
  apiErrorMessage: (error: unknown) => String(error),
}));

function view() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ExportDialog
        open
        onClose={() => undefined}
        selected={[['asset-1', 'Blast.prefab']]}
        selectionType="physical"
      />
    </QueryClientProvider>,
  );
}

describe('ExportDialog', () => {
  beforeEach(() => request.mockReset());

  it('inspects a real plan, generates an export and offers its download', async () => {
    request
      .mockResolvedValueOnce({
        plan_id: null,
        plan: {
          ready_for_packaging: true,
          selected_assets: [
            { asset_id: 'asset-1', name: 'Blast.prefab', original_path: 'Assets/Blast.prefab' },
          ],
          required_dependencies: [],
          file_count: 2,
          estimated_size_bytes: 2048,
          blocking_issues: [],
          warnings: [],
          compatibility_assessment: 'not_assessed',
          dependency_coverage_note: 'Serialized references only.',
        },
      })
      .mockResolvedValueOnce({
        export_id: 'export-1',
        status: 'completed',
        filename: 'arca-export-export-1.zip',
      });

    view();
    expect(await screen.findByText('2 files')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /generate export/i }));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(request.mock.calls[1][0]).toBe('/exports');
    expect(await screen.findByRole('link', { name: /download export/i })).toHaveAttribute(
      'href',
      expect.stringContaining('/exports/export-1/download'),
    );
  });

  it('does not enable generation while validation reports a blocking issue', async () => {
    request.mockResolvedValueOnce({
      plan_id: null,
      plan: {
        ready_for_packaging: false,
        selected_assets: [],
        required_dependencies: [],
        file_count: 0,
        estimated_size_bytes: 0,
        blocking_issues: [{ type: 'missing', message: 'A required file is missing.' }],
        warnings: [],
        compatibility_assessment: 'not_assessed',
        dependency_coverage_note: 'Unknown.',
      },
    });
    view();
    expect(await screen.findByText('A required file is missing.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /generate export/i })).toBeDisabled();
  });
});
