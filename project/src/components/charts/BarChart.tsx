import { useState } from 'react';
import { formatCurrency } from '@/data';

interface BarChartProps {
  data: { label: string; value: number; color?: string }[];
  height?: number;
  formatValue?: (v: number) => string;
  maxBars?: number;
}

export function BarChart({
  data,
  height = 280,
  formatValue = (v) => formatCurrency(v),
  maxBars = 12,
}: BarChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const visible = data.slice(0, maxBars);
  if (visible.length === 0) {
    return (
      <div className="flex items-center justify-center text-xs text-ink-400" style={{ height }}>
        No data available
      </div>
    );
  }
  const max = Math.max(1, ...visible.map((d) => Number(d.value || 0)));
  const barHeight = Math.max(24, Math.min(32, Math.floor((height - 20) / visible.length)));

  return (
    <div className="w-full space-y-2 min-w-0 overflow-hidden tabular-nums" style={{ minHeight: height }}>
      {visible.map((d, i) => {
        const val = Number(d.value || 0);
        const pct = Math.max(0, Math.min(100, (val / max) * 100));
        const isHover = hoverIdx === i;
        return (
          <div
            key={d.label}
            className="group flex items-center gap-2.5 sm:gap-3 min-w-0"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
            style={{ height: barHeight }}
          >
            <div
              className="w-24 sm:w-32 text-xs text-ink-600 truncate flex-shrink-0 text-right font-medium"
              title={d.label}
            >
              {d.label}
            </div>
            <div className="flex-1 relative h-full flex items-center min-w-0">
              <div className="absolute inset-0 bg-ink-100/80 rounded" />
              <div
                className="relative h-full rounded transition-all duration-300 flex items-center justify-end px-2 overflow-hidden"
                style={{
                  width: `${Math.max(pct, 2)}%`,
                  backgroundColor: d.color ?? '#27272A',
                  opacity: isHover ? 1 : 0.88,
                }}
              >
                {pct >= 28 && (
                  <span className="text-[11px] font-medium text-white whitespace-nowrap">{formatValue(val)}</span>
                )}
              </div>
              {pct < 28 && (
                <span className="ml-2 text-[11px] font-medium text-ink-700 whitespace-nowrap relative z-10">
                  {formatValue(val)}
                </span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
