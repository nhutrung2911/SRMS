import { cn } from '@/lib/utils';
import { Loader2 } from 'lucide-react';
import { useI18n } from '@/lib/i18n';

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
type ButtonSize = 'sm' | 'md' | 'lg';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  children: React.ReactNode;
  icon?: React.ReactNode;
  loading?: boolean;
}

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    'bg-ink-900 text-white border border-ink-950 hover:bg-ink-800 active:bg-ink-950 shadow-btn',
  secondary:
    'bg-white text-ink-800 border border-ink-200 hover:bg-ink-50 hover:border-ink-300 active:bg-ink-100 shadow-btn-secondary',
  ghost:
    'text-ink-600 hover:bg-ink-100/80 hover:text-ink-900 border border-transparent',
  danger:
    'bg-danger-600 text-white border border-danger-700 hover:bg-danger-700 active:bg-danger-800 shadow-btn',
  outline:
    'bg-white border border-ink-300 text-ink-800 hover:bg-ink-50 shadow-btn-secondary',
};

const sizeStyles: Record<ButtonSize, string> = {
  sm: 'h-7 px-2.5 text-xs gap-1.5 rounded-md',
  md: 'h-8.5 py-1.5 px-3.5 text-[13px] gap-1.5 rounded-md',
  lg: 'h-9.5 py-2 px-4 text-sm gap-2 rounded-md',
};

export function Button({
  variant = 'primary',
  size = 'md',
  children,
  icon,
  loading = false,
  disabled,
  className,
  ...props
}: ButtonProps) {
  const { tx } = useI18n();
  const content = typeof children === 'string' ? tx(children) : children;

  return (
    <button
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center font-medium transition-all duration-150 select-none',
        'focus:outline-none focus-visible:ring-2 focus-visible:ring-ink-900/15 focus-visible:ring-offset-1',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        variantStyles[variant],
        sizeStyles[size],
        className,
      )}
      {...props}
    >
      {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" /> : icon}
      {content}
    </button>
  );
}
