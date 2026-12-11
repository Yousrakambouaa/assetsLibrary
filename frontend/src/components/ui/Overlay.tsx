import { X } from 'lucide-react';
import { type ReactNode, type RefObject, useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { IconButton } from '@/components/ui/Button';
import { lockBodyScroll } from '@/utils/scroll-lock';

export interface OverlayProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  initialFocusRef?: RefObject<HTMLElement | null>;
}

function Overlay({
  open,
  onClose,
  title,
  description,
  children,
  variant,
  initialFocusRef,
}: OverlayProps & { variant: 'modal' | 'drawer' }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!open || !dialog) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const releaseScroll = lockBodyScroll();
    if (!dialog.open) dialog.showModal();
    (initialFocusRef?.current || headingRef.current)?.focus();
    return () => {
      if (dialog.open) dialog.close();
      releaseScroll();
      if (previous?.isConnected) previous.focus();
    };
  }, [open, initialFocusRef]);

  return createPortal(
    <dialog
      ref={dialogRef}
      className={`arca-overlay arca-overlay--${variant}`}
      aria-modal="true"
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (
          event.clientX < rect.left ||
          event.clientX > rect.right ||
          event.clientY < rect.top ||
          event.clientY > rect.bottom
        )
          onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault();
          onClose();
          return;
        }
        if (event.key !== 'Tab') return;
        const elements = [
          ...event.currentTarget.querySelectorAll<HTMLElement>(
            'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex="0"]',
          ),
        ].filter((element) => !element.closest('[hidden], [inert]'));
        const first = elements[0];
        const last = elements.at(-1);
        if (
          event.shiftKey &&
          (document.activeElement === first || document.activeElement === headingRef.current)
        ) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }}
    >
      <div className="arca-overlay__header">
        <p className="specimen-label">ARCA! / a closer look</p>
        <IconButton label={`Close ${variant}`} onClick={onClose}>
          <X aria-hidden="true" size={22} />
        </IconButton>
      </div>
      <h2 id={titleId} ref={headingRef} tabIndex={-1}>
        {title}
      </h2>
      {description && (
        <p id={descriptionId} className="arca-overlay__description">
          {description}
        </p>
      )}
      <div className="arca-overlay__body">{children}</div>
    </dialog>,
    document.body,
  );
}

export function Modal(props: OverlayProps) {
  return <Overlay {...props} variant="modal" />;
}
export function Drawer(props: OverlayProps) {
  return <Overlay {...props} variant="drawer" />;
}
