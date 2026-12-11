import { useSearchParams } from 'react-router';
import { Button } from '@/components/ui';
import type { Page } from '@/types/api';
export function ResultPagination({
  page,
  label = 'results',
}: {
  page: Omit<Page<unknown>, 'items'>;
  label?: string;
}) {
  const [parameters, setParameters] = useSearchParams();
  const move = (offset: number) => {
    const next = new URLSearchParams(parameters);
    next.set('offset', String(offset));
    next.set('limit', String(page.limit));
    setParameters(next);
  };
  return (
    <nav className="result-pagination" aria-label={`${label} pagination`}>
      <p aria-live="polite">
        {page.total === 0
          ? '0'
          : page.offset >= page.total
            ? '0 on this page'
            : `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)}`}{' '}
        of {page.total.toLocaleString()} {label}
      </p>
      <div className="control-row">
        <Button
          variant="secondary"
          disabled={page.offset === 0}
          onClick={() => move(Math.max(0, page.offset - page.limit))}
        >
          Previous
        </Button>
        <Button
          variant="secondary"
          disabled={page.offset + page.limit >= page.total}
          onClick={() => move(page.offset + page.limit)}
        >
          Next
        </Button>
      </div>
    </nav>
  );
}
