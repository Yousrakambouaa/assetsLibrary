import { useAssets, useCategories } from '@/hooks/useLibraryQueries';
export function LibraryTally() {
  const assets = useAssets({ limit: 1 });
  const categories = useCategories();
  const hasData = assets.data !== undefined && categories.data !== undefined;
  return (
    <p className="entrance-tally" role="status" aria-live="polite">
      {hasData ? (
        <>
          <strong>{assets.data.total.toLocaleString()}</strong> assets.{' '}
          <strong>{categories.data.length.toLocaleString()}</strong> categories.
          <span>
            {assets.isError || categories.isError
              ? 'Last loaded library totals.'
              : 'A whole lot of possibility.'}
          </span>
        </>
      ) : assets.isError || categories.isError ? (
        <>
          The library is still here.<span>Live totals are temporarily unavailable.</span>
        </>
      ) : (
        <>
          Counting the good bits…<span>You can explore while we connect.</span>
        </>
      )}
    </p>
  );
}
