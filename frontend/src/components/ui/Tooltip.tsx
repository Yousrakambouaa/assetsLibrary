import { cloneElement, type ReactElement, useId, useState } from 'react';

interface TooltipProps {
  content: string;
  children: ReactElement<{ 'aria-describedby'?: string }>;
}

export function Tooltip({ content, children }: TooltipProps) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <span
      className="arca-tooltip"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocusCapture={() => setOpen(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
      onKeyDownCapture={(event) => {
        if (event.key === 'Escape' && open) {
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
        }
      }}
    >
      {cloneElement(children, {
        'aria-describedby':
          [children.props['aria-describedby'], open ? id : ''].filter(Boolean).join(' ') ||
          undefined,
      })}
      {open && (
        <span className="arca-tooltip__bubble" id={id} role="tooltip">
          {content}
        </span>
      )}
    </span>
  );
}
