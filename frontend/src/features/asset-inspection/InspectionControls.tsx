import { useId, useState, type ReactNode } from 'react';
import { Clipboard, ChevronDown } from 'lucide-react';
import { Link } from 'react-router';
import { Button } from '@/components/ui';
import { technicalLabel } from './inspection-model';

export function CopyValue({ label, value }: { label: string; value: string | (() => string) }) {
  const [announcement, setAnnouncement] = useState('');
  async function copy() {
    setAnnouncement('');
    try {
      await navigator.clipboard.writeText(typeof value === 'string' ? value : value());
      setAnnouncement(label + ' copied.');
    } catch {
      setAnnouncement('Clipboard unavailable. Select the value to copy it manually.');
    }
  }

  return (
    <span className="inspection-copy">
      <Button
        variant="secondary"
        className="inspection-button--small"
        aria-label={'Copy ' + label}
        onClick={() => void copy()}
      >
        <Clipboard size={15} aria-hidden="true" /> Copy
      </Button>
      <span className="inspection-copy__status" role="status">
        {announcement}
      </span>
    </span>
  );
}

export function InspectionDisclosure({
  title,
  label,
  onOpen,
  children,
}: {
  title: string;
  label?: string;
  onOpen?: () => void;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();

  return (
    <section className="inspection-panel inspection-disclosure" aria-label={title}>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => {
            if (!open) onOpen?.();
            setOpen(!open);
          }}
        >
          <span>{label ?? title}</span>
          <ChevronDown aria-hidden="true" size={19} />
        </button>
      </h2>
      <div id={id} hidden={!open}>
        {open ? children : null}
      </div>
    </section>
  );
}

export function StatusBadge({ value }: { value: string }) {
  return (
    <span className="inspection-status" data-status={value}>
      {technicalLabel(value)}
    </span>
  );
}

export function RelatedAssetLink({
  asset,
  currentId,
}: {
  asset: { id: string; name: string };
  currentId: string;
}) {
  return asset.id === currentId ? (
    <span>{asset.name} (current asset)</span>
  ) : (
    <Link to={'/assets/' + encodeURIComponent(asset.id)} state={{ fromInspection: true }}>
      {asset.name}
    </Link>
  );
}

export function InspectionPager({
  page,
  lastPage,
  label,
  onChange,
}: {
  page: number;
  lastPage: number;
  label: string;
  onChange: (page: number) => void;
}) {
  if (page === 0 && lastPage === 0) return null;
  return (
    <nav className="inspection-pager" aria-label={label + ' pagination'}>
      <Button
        variant="secondary"
        className="inspection-button--small"
        disabled={page === 0}
        onClick={() => onChange(page - 1)}
      >
        Previous
      </Button>
      <span>
        Page {page + 1} of {lastPage + 1}
      </span>
      <Button
        variant="secondary"
        className="inspection-button--small"
        disabled={page >= lastPage}
        onClick={() => onChange(page + 1)}
      >
        Next
      </Button>
    </nav>
  );
}
