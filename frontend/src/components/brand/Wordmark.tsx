import { classes } from '@/utils/classes';

interface WordmarkProps {
  className?: string;
  size?: 'small' | 'large';
}

export function Wordmark({ className, size = 'small' }: WordmarkProps) {
  return (
    <span
      className={classes('arca-wordmark', `arca-wordmark--${size}`, className)}
      role="img"
      aria-label="ARCA!"
    >
      <span aria-hidden="true">
        ARCA<span className="arca-wordmark__bang">!</span>
      </span>
    </span>
  );
}
