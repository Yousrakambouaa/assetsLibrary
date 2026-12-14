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
  const retry = () => void query.refetch();
  const error = query.error instanceof ApiError ? query.error : undefined;
  const status = error?.status;
  const title =
    status === 404
      ? 'This item is unavailable.'
      : error?.kind === 'network'
        ? 'The library could not be reached.'
        : error?.kind === 'timeout'
          ? 'The request timed out.'
          : status !== undefined && status >= 500
            ? 'The library service is unavailable.'
            : undefined;
  if (query.isPending && query.isPaused)
    return (
      <ErrorState
        title="Waiting for a connection."
        description="Reconnect to continue loading this page."
      />
    );
  if (query.isPending) return <LoadingIndicator label={label} skeleton />;
  if (query.isError && query.data === undefined)
    return (
      <>
        <ErrorState
          title={title}
          description={apiErrorMessage(query.error)}
          onRetry={status === 404 || status === 403 || status === 422 ? undefined : retry}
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
