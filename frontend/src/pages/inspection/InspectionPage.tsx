import { useLocation, useNavigate, useParams, Link } from 'react-router';
import { Button } from '@/components/ui';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { PageFoundation } from '@/components/navigation/PageFoundation';
import { QueryView } from '@/components/ui/QueryView';
import { useAsset } from '@/hooks/useLibraryQueries';
import { AssetRelationships } from '@/features/asset-inspection/AssetRelationships';
export default function InspectionPage() {
  const { assetId } = useParams();
  const asset = useAsset(assetId);
  const { state } = useLocation();
  const navigate = useNavigate();
  return (
    <PageFoundation title="Inspection Room" room="A closer look">
      <dl className="foundation-identity">
        <dt>Requested asset</dt>
        <dd>{assetId}</dd>
      </dl>
      <QueryView query={asset}>
        {(data) => (
          <>
            <h2>{data.name}</h2>
            <dl className="foundation-identity">
              <dt>Original path</dt>
              <dd>{data.original_path}</dd>
              <dt>Category</dt>
              <dd>{data.category.name}</dd>
              <dt>Size</dt>
              <dd>{data.file_size.toLocaleString()} bytes</dd>
              <dt>Package</dt>
              <dd>
                <Link to={`/vault/${data.package_id}`}>{data.package_id}</Link>
              </dd>
              <dt>Unity GUID</dt>
              <dd>{data.unity_guid ?? 'Not available'}</dd>
              <dt>SHA-256</dt>
              <dd>{data.sha256 ?? 'Not calculated'}</dd>
            </dl>
            <details className="integration-section">
              <summary>Unity metadata and annotations</summary>
              <pre className="api-json">{JSON.stringify(data.metadata, null, 2)}</pre>
            </details>
            <AssetRelationships id={data.id} />
          </>
        )}
      </QueryView>
      {state?.collectionReturn ? (
        <Button onClick={() => navigate(-1)} variant="secondary">
          Back to All Assets
        </Button>
      ) : (
        <ButtonLink to="/assets" variant="secondary">
          Back to All Assets
        </ButtonLink>
      )}
    </PageFoundation>
  );
}
