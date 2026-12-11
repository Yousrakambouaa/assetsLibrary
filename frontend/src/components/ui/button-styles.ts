import { classes } from '@/utils/classes';

export function buttonClasses(variant: 'primary' | 'secondary' = 'primary', className?: string) {
  return classes('arca-button', `arca-button--${variant}`, className);
}
