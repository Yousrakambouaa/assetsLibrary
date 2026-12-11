import { type ComponentProps, type ReactNode } from 'react';
import { classes } from '@/utils/classes';
import { buttonClasses } from '@/components/ui/button-styles';

interface ButtonProps extends ComponentProps<'button'> {
  variant?: 'primary' | 'secondary';
  busy?: boolean;
}

export function Button({
  variant = 'primary',
  busy = false,
  disabled,
  className,
  children,
  type = 'button',
  ...props
}: ButtonProps) {
  return (
    <button
      {...props}
      type={type}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={buttonClasses(variant, className)}
    >
      {busy && <span className="arca-spinner arca-spinner--small" aria-hidden="true" />}
      {children}
    </button>
  );
}

interface IconButtonProps extends Omit<ComponentProps<'button'>, 'children' | 'aria-label'> {
  label: string;
  children: ReactNode;
}

export function IconButton({
  label,
  children,
  className,
  type = 'button',
  ...props
}: IconButtonProps) {
  return (
    <button
      {...props}
      type={type}
      aria-label={label}
      className={classes('arca-icon-button', className)}
    >
      {children}
    </button>
  );
}
