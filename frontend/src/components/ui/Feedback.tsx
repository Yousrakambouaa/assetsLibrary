import { FolderOpen, RotateCcw, TriangleAlert } from 'lucide-react';
import { useId } from 'react';
import { Button } from '@/components/ui/Button';

export function LoadingIndicator({
  label = 'Gathering good things…',
  skeleton = false,
}: {
  label?: string;
  skeleton?: boolean;
}) {
  return (
    <div className="arca-loading" role="status">
      <span className="arca-spinner" aria-hidden="true" />
      <span>{label}</span>
      {skeleton && (
        <span className="arca-loading-skeleton" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      )}
    </div>
  );
}

export function EmptyState({
  title = 'A little room for possibility.',
  description = 'Nothing here yet. Every collection starts somewhere.',
  action,
}: {
  title?: string;
  description?: string;
  action?: { label: string; onClick: () => void };
}) {
  const id = useId();
  return (
    <section className="arca-feedback" aria-labelledby={id}>
      <FolderOpen aria-hidden="true" size={32} strokeWidth={1.5} />
      <h3 id={id}>{title}</h3>
      <p>{description}</p>
      {action && (
        <Button variant="secondary" onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </section>
  );
}

export function ErrorState({
  title = 'A small plot twist.',
  description = 'That didn’t quite work. Let’s give it another go.',
  onRetry,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
}) {
  const id = useId();
  return (
    <section className="arca-feedback arca-feedback--error" role="alert" aria-labelledby={id}>
      <TriangleAlert aria-hidden="true" size={32} strokeWidth={1.5} />
      <h3 id={id}>{title}</h3>
      <p>{description}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          <RotateCcw aria-hidden="true" size={17} />
          Try again
        </Button>
      )}
    </section>
  );
}
