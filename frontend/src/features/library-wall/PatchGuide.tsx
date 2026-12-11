import { X } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { PatchMascot } from './art/PatchMascot';

export function PatchGuide() {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const noteId = useId();

  useEffect(() => {
    if (!open) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      setOpen(false);
      requestAnimationFrame(() => trigger.current?.focus());
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [open]);

  const close = () => {
    setOpen(false);
    requestAnimationFrame(() => trigger.current?.focus());
  };

  return (
    <div className="patch-guide">
      <button
        ref={trigger}
        className="patch-guide__trigger"
        type="button"
        aria-expanded={open}
        aria-controls={noteId}
        aria-label="Ask Patch how to explore ARCA"
        title="Ask Patch how to explore ARCA"
        onClick={() => setOpen((value) => !value)}
      >
        <PatchMascot />
      </button>
      {open && (
        <aside id={noteId} className="patch-guide__note" aria-label="Patch's guide to ARCA">
          <button
            className="patch-guide__close"
            type="button"
            onClick={close}
            aria-label="Dismiss Patch's guide"
          >
            <X size={18} aria-hidden="true" />
          </button>
          <strong>Hey, explorer!</strong>
          <p>
            Scroll to travel along the wall. Choose an exhibit, or open Browse categories for a
            direct route.
          </p>
        </aside>
      )}
    </div>
  );
}
