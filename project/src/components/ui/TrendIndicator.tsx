import { cn } from '@/lib/utils';
import type { TrendDirection } from '@/types';
import { ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';

interface TrendIndicatorProps {
  change: number;
  direction: TrendDirection;
  sublabel?: string;
  className?: string;
  showIcon?: boolean;
}

export function TrendIndicator({ change, direction, sublabel, className, showIcon = true }: TrendIndicatorProps) {
  const isUp = direction === 'up';
  const isDown = direction === 'down';
  const color = isUp ? 'text-success-700' : isDown ? 'text-danger-700' : 'text-ink-500';
  const Icon = isUp ? ArrowUpRight : isDown ? ArrowDownRight : Minus;
  const bgColor = isUp
    ? 'bg-success-50 border-success-200/70'
    : isDown
    ? 'bg-danger-50 border-danger-200/70'
    : 'bg-ink-100 border-ink-200';

  if (change === null || change === undefined) {
    return (
      <div className={cn('flex items-center gap-1.5', className)}>
        <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-medium text-ink-500 bg-ink-100 border border-ink-200/80">
          —
        </span>
        {sublabel && <span className="text-[11px] text-ink-400 truncate">{sublabel}</span>}
      </div>
    );
  }

  return (
    <div className={cn('flex items-center gap-1.5 tabular-nums', className)}>
      <span
        className={cn(
          'inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded border text-[11px] font-medium',
          color,
          bgColor,
        )}
      >
        {showIcon && <Icon className="w-3 h-3" />}
        {Math.abs(change)}%
      </span>
      {sublabel && <span className="text-[11px] text-ink-400 truncate">{sublabel}</span>}
    </div>
  );
}
