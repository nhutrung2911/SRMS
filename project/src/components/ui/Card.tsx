import { cn } from '@/lib/utils';
import { useI18n } from '@/lib/i18n';

interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  padding?: 'sm' | 'md' | 'lg' | 'none';
  hover?: boolean;
}

const paddingMap = {
  sm: 'p-3.5',
  md: 'p-4 sm:p-5',
  lg: 'p-5 sm:p-6',
  none: '',
};

export function Card({ children, className, padding = 'md', hover = false, ...props }: CardProps) {
  return (
    <div
      className={cn(
        'bg-white rounded-lg border border-ink-200 shadow-card min-w-0',
        hover && 'transition-all duration-150 hover:border-ink-300 hover:shadow-card-hover',
        paddingMap[padding],
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

interface CardHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  className?: string;
}

export function CardHeader({ title, subtitle, action, className }: CardHeaderProps) {
  const { tx } = useI18n();
  return (
    <div className={cn('flex flex-wrap items-start justify-between gap-2 sm:gap-4 mb-4 min-w-0', className)}>
      <div className="min-w-0 flex-1">
        <h3 className="text-[15px] font-semibold text-ink-900 tracking-tight truncate">{tx(title)}</h3>
        {subtitle && <p className="text-xs text-ink-500 mt-0.5 leading-relaxed">{tx(subtitle)}</p>}
      </div>
      {action && <div className="flex-shrink-0">{action}</div>}
    </div>
  );
}
