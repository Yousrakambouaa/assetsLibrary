import { ArrowLeft } from 'lucide-react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { Button, ErrorState } from '@/components/ui';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { QueryView } from '@/components/ui/QueryView';
import { useAsset } from '@/hooks/useLibraryQueries';
import { useCollectionSelection } from '@/features/asset-library/useCollectionPreferences';
import { AssetIdentity } from '@/features/asset-inspection/AssetIdentity';
import { AssetRelationships } from '@/features/asset-inspection/AssetRelationships';
import { InspectionDisclosure } from '@/features/asset-inspection/InspectionControls';
import { MetadataInspector } from '@/features/asset-inspection/MetadataInspector';
import { ApiError } from '@/services/api/client';
import './inspection.css';

export default function InspectionPage() {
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
              <InspectionDisclosure
                title="Metadata inspector"
                label="Unity metadata and annotations"
              >
                <MetadataInspector asset={data} />
              </InspectionDisclosure>
              <AssetRelationships asset={data} />
            </div>
          )}
        </QueryView>
      )}
    </section>
  );
}
