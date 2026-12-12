import type { ReactNode } from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import { apiErrorMessage, ApiError } from '@/services/api/client';
import { ErrorState, LoadingIndicator } from './Feedback';

export function ApiValidationIssues({ error }: { error: unknown }) {
  if (!(error instanceof ApiError) || error.issues.length === 0) return null;
  return (
    <ul className="api-validation-errors" aria-label="Invalid request fields">
      {error.issues.map((issue, index) => (
        <li key={index}>
          {issue.loc.join('.')} — {issue.msg}
        </li>
      ))}
    </ul>
  );
}

export function QueryView<T>({
  query,
  children,
  label = 'Loading library data…',
}: {
  query: UseQueryResult<T, Error>;
  children: (data: T) => ReactNode;
  label?: string;
}) {
  if (query.isPending)
    return (
      <LoadingIndicator label={query.isPaused ? 'Waiting for a network connection…' : label} />
    );
  if (query.isError && query.data === undefined)
    return (
      <>
        <ErrorState
          description={apiErrorMessage(query.error)}
          onRetry={() => void query.refetch()}
        />
        <ApiValidationIssues error={query.error} />
      </>
    );
  return (
    <>
      {query.isError && (
        <ErrorState
          title="Showing the last loaded data."
          description={apiErrorMessage(query.error)}
          onRetry={() => void query.refetch()}
        />
      )}
      {query.isFetching && (
        <p className="foundation-note" role="status">
          Refreshing library data…
        </p>
      )}
      {children(query.data as T)}
    </>
  );
}
