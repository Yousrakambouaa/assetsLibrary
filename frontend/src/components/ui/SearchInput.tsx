import { Search, X } from 'lucide-react';
import { type ComponentPropsWithoutRef, type RefObject, useId, useRef } from 'react';
import { IconButton } from '@/components/ui/Button';
import { classes } from '@/utils/classes';

interface SearchInputProps extends Omit<
  ComponentPropsWithoutRef<'input'>,
  'type' | 'value' | 'onChange' | 'size'
> {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  hint?: string;
  error?: string;
  inputRef?: RefObject<HTMLInputElement | null>;
  clearOnEscape?: boolean;
}

export function SearchInput({
  label,
  value,
  onValueChange,
  hint,
  error,
  className,
  id,
  onKeyDown,
  inputRef: externalInputRef,
  clearOnEscape = true,
  ...props
}: SearchInputProps) {
  const generatedId = useId();
  const inputId = id || generatedId;
  const descriptionId = `${inputId}-description`;
  const localInputRef = useRef<HTMLInputElement>(null);
  const inputRef = externalInputRef || localInputRef;
  const clear = () => {
    onValueChange('');
    inputRef.current?.focus();
  };

  return (
    <div className={classes('arca-search', className)}>
      <label htmlFor={inputId} className="arca-field-label">
        {label}
      </label>
      <div className="arca-search__control" data-invalid={!!error}>
        <Search aria-hidden="true" size={21} />
        <input
          {...props}
          ref={inputRef}
          id={inputId}
          type="search"
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          aria-invalid={!!error}
          aria-describedby={error || hint ? descriptionId : undefined}
          onKeyDown={(event) => {
            onKeyDown?.(event);
            if (clearOnEscape && !event.defaultPrevented && event.key === 'Escape' && value) {
              event.preventDefault();
              event.stopPropagation();
              clear();
            }
          }}
        />
        {value && !props.disabled && (
          <IconButton label="Clear search" onClick={clear}>
            <X aria-hidden="true" size={18} />
          </IconButton>
        )}
      </div>
      {(error || hint) && (
        <p id={descriptionId} className="arca-field-hint" role={error ? 'alert' : undefined}>
          {error || hint}
        </p>
      )}
    </div>
  );
}
