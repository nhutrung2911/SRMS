import { cn } from '@/lib/utils';
import { useI18n } from '@/lib/i18n';

type BadgeVariant =
  | 'neutral'
  | 'success'
  | 'danger'
  | 'warning'
  | 'info'
  | 'brand'
  | 'excellent'
  | 'good'
  | 'average'
  | 'at-risk'
  | 'high'
  | 'medium'
  | 'low'
  | 'critical';

interface BadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  className?: string;
  dot?: boolean;
}

const variantStyles: Record<BadgeVariant, string> = {
  neutral: 'bg-ink-100/80 text-ink-700 border-ink-200',
  success: 'bg-success-50 text-success-700 border-success-200/80',
  danger: 'bg-danger-50 text-danger-700 border-danger-200/80',
  warning: 'bg-warning-50 text-warning-700 border-warning-200/80',
  info: 'bg-ink-50 text-ink-700 border-ink-200',
  brand: 'bg-brand-50 text-brand-700 border-brand-200/80',
  excellent: 'bg-success-50 text-success-700 border-success-200/80',
  good: 'bg-ink-50 text-ink-700 border-ink-200',
  average: 'bg-warning-50 text-warning-700 border-warning-200/80',
  'at-risk': 'bg-danger-50 text-danger-700 border-danger-200/80',
  high: 'bg-danger-50 text-danger-700 border-danger-200/80',
  medium: 'bg-warning-50 text-warning-700 border-warning-200/80',
  low: 'bg-ink-100/80 text-ink-600 border-ink-200',
  critical: 'bg-danger-600 text-white border-danger-700',
};

const dotColors: Record<BadgeVariant, string> = {
  neutral: 'bg-ink-400',
  success: 'bg-success-600',
  danger: 'bg-danger-600',
  warning: 'bg-warning-500',
  info: 'bg-ink-500',
  brand: 'bg-brand-600',
  excellent: 'bg-success-600',
  good: 'bg-ink-600',
  average: 'bg-warning-500',
  'at-risk': 'bg-danger-600',
  high: 'bg-danger-600',
  medium: 'bg-warning-500',
  low: 'bg-ink-400',
  critical: 'bg-white',
};

export function Badge({ variant = 'neutral', children, className, dot }: BadgeProps) {
  const { tx } = useI18n();
  const content = typeof children === 'string' ? tx(children) : children;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[11px] leading-4 font-medium border whitespace-nowrap',
        variantStyles[variant],
        className,
      )}
    >
      {dot && <span className={cn('w-1.5 h-1.5 rounded-full flex-shrink-0', dotColors[variant])} />}
      {content}
    </span>
  );
}
