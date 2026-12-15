import { ArrowLeft, PackageOpen } from 'lucide-react';
import { useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { Button, ErrorState } from '@/components/ui';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { QueryView } from '@/components/ui/QueryView';
import { useAsset, useDependencies } from '@/hooks/useLibraryQueries';
import { useCollectionSelection } from '@/features/asset-library/useCollectionPreferences';
import { AssetIdentity, TechnicalIdentity } from '@/features/asset-inspection/AssetIdentity';
import { AssetRelationships } from '@/features/asset-inspection/AssetRelationships';
import { InspectionDisclosure } from '@/features/asset-inspection/InspectionControls';
import { MetadataInspector } from '@/features/asset-inspection/MetadataInspector';
import { scanStatus, technicalLabel } from '@/features/asset-inspection/inspection-model';
import type { Asset } from '@/types/api';
import '@/features/asset-preview/preview.css';
import { ApiError } from '@/services/api/client';
import { ExportDialog } from '@/features/export/ExportDialog';
import './inspection.css';

function DependencyAtAGlance({ asset }: { asset: Asset }) {
  const query = useDependencies(asset.id, { offset: 0, limit: 12 });
  const data = query.data;
  const scan = data ? scanStatus(data.asset.scan) : undefined;
  return (
    <aside className="inspection-panel preview-overview" aria-label="Dependency summary">
      {data ? (
        <>
          <strong>
            {data.total
              ? data.total.toLocaleString() + ' detected direct references'
              : 'No direct dependencies detected'}
          </strong>
          {scan !== 'scanned' && (
            <span>Scan coverage: {technicalLabel(scan ?? 'not_scanned')}</span>
          )}
          {data.items.some((row) =>
            ['missing', 'ambiguous', 'unresolved'].includes(row.resolution_status),
          ) && <span>Unresolved references appear in the indexed results.</span>}
        </>
      ) : query.isError ? (
        <span>Dependency summary unavailable. Open Advanced Details to retry.</span>
      ) : (
        <span role="status">Checking dependency summary?</span>
      )}
    </aside>
  );
}

export default function InspectionPage() {
  const [exporting, setExporting] = useState(false);
  const { assetId } = useParams();
  const asset = useAsset(assetId);
  const selection = useCollectionSelection();
  const { state } = useLocation();
  const navigate = useNavigate();
  const notFound = asset.error instanceof ApiError && asset.error.status === 404;
  const back = <ArrowLeft aria-hidden="true" size={17} />;

  return (
    <section className="inspection-room" aria-labelledby="inspection-title">
      <div className="inspection-heading">
        <h1 id="inspection-title">Inspection Room</h1>
        {state?.fromInspection || state?.collectionReturn ? (
          <Button onClick={() => navigate(-1)} variant="secondary">
            {back}
            {state.fromInspection ? 'Back to previous asset' : 'Back to All Assets'}
          </Button>
        ) : (
          <ButtonLink to="/assets" variant="secondary">
            {back} Back to All Assets
          </ButtonLink>
        )}
      </div>

      {notFound ? (
        <>
          <ErrorState
            title="Asset not found."
            description="This asset is unavailable in the library."
          />
          <dl className="foundation-identity">
            <dt>Requested asset</dt>
            <dd>{assetId}</dd>
          </dl>
        </>
      ) : (
        <QueryView query={asset} label="Loading the asset identity…">
          {(data) => (
            <div key={data.id} className="inspection-content">
              <AssetIdentity
                asset={data}
                selected={selection.selected.has(data.id)}
                onSelect={() => selection.change([data])}
              />
              <div className="inspection-panel__body">
                <Button onClick={() => setExporting(true)}>
                  <PackageOpen size={17} aria-hidden="true" /> Export this asset
                </Button>
              </div>
              <ExportDialog
                open={exporting}
                onClose={() => setExporting(false)}
                selected={[[data.id, data.name]]}
                selectionType="physical"
              />
              <DependencyAtAGlance asset={data} />
              <InspectionDisclosure title="Advanced Details">
                <div className="inspection-panel__body inspection-content">
                  <TechnicalIdentity asset={data} />
                  <InspectionDisclosure
                    title="Metadata inspector"
                    label="Unity metadata and annotations"
                  >
                    <MetadataInspector asset={data} />
                  </InspectionDisclosure>
                  <AssetRelationships asset={data} />
                </div>
              </InspectionDisclosure>
            </div>
          )}
        </QueryView>
      )}
    </section>
  );
}
