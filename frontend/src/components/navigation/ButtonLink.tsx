import { Link, type LinkProps } from 'react-router';
import { buttonClasses } from '@/components/ui/button-styles';

export function ButtonLink({
  variant = 'primary',
  className,
  ...props
}: LinkProps & { variant?: 'primary' | 'secondary' }) {
  return <Link {...props} className={buttonClasses(variant, className)} />;
}
