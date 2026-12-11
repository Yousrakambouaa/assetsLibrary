import { useParams, useSearchParams } from 'react-router';
import { ButtonLink } from '@/components/navigation/ButtonLink';
import { PageFoundation } from '@/components/navigation/PageFoundation';
import { ResultPagination } from '@/components/navigation/ResultPagination';
import { QueryView } from '@/components/ui/QueryView';
import { ErrorState } from '@/components/ui';
import { AssetResults } from '@/features/asset-library/AssetResults';
import { paginationFromUrl, readParameters } from '@/features/search/search-parameters';
import { usePackage, usePackageAssets } from '@/hooks/useLibraryQueries';
export default function PackagePage() {
  const { packageId } = useParams();
  const [parameters] = useSearchParams();
  const parsed = readParameters(() => paginationFromUrl(parameters), { offset: 0, limit: 20 });
  const item = usePackage(packageId);
  const assets = usePackageAssets(parsed.error ? undefined : packageId, parsed.parameters);
  return (
    <PageFoundation title="Package contents" room="Inside the vault">
      <dl className="foundation-identity">
        <dt>Requested package</dt>
        <dd>{packageId}</dd>
      </dl>
      <QueryView query={item}>
        {(data) => (
          <>
            <h2>{data.name}</h2>
            <p>
              {data.import_status} · {data.source_type} · {data.total_assets.toLocaleString()}{' '}
              indexed assets
            </p>
            <p className="foundation-note">{data.description ?? 'No package description.'}</p>
          </>
        )}
      </QueryView>
      {parsed.error ? (
        <ErrorState description={parsed.error} />
      ) : (
        <QueryView query={assets}>
          {(data) => (
            <>
              <ResultPagination page={data} label="package assets" />
              <AssetResults assets={data.items} />
            </>
          )}
        </QueryView>
      )}
      <ButtonLink to="/vault" variant="secondary">
        Back to Vault
      </ButtonLink>
    </PageFoundation>
  );
}
