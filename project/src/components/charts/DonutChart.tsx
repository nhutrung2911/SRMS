import { useState } from 'react';
import { formatCurrency } from '@/data';

interface DonutChartProps {
  data: { label: string; value: number; color: string; share: number }[];
  size?: number;
  thickness?: number;
  formatValue?: (v: number) => string;
}

export function DonutChart({
  data,
  size = 190,
  thickness = 26,
  formatValue = (v) => formatCurrency(v),
}: DonutChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const total = data.reduce((sum, d) => sum + Number(d.value || 0), 0);
  const viewBoxSize = 200;
  const radius = viewBoxSize / 2 - thickness / 2 - 4;
  const cx = viewBoxSize / 2;
  const cy = viewBoxSize / 2;
  const circumference = 2 * Math.PI * radius;

  let offset = 0;
  const segments = data.map((d) => {
    const fraction = total > 0 ? Number(d.value || 0) / total : 0;
    const length = fraction * circumference;
    const seg = {
      ...d,
      dashArray: `${length} ${Math.max(0, circumference - length)}`,
      dashOffset: -offset,
      fraction,
    };
    offset += length;
    return seg;
  });

  const hovered = hoverIdx !== null ? data[hoverIdx] : null;
  const maxPx = Math.min(size, 195);

  return (
    <div className="flex flex-col items-center gap-4 w-full min-w-0 tabular-nums">
      <div className="relative flex-shrink-0 w-full aspect-square mx-auto" style={{ maxWidth: maxPx }}>
        <svg className="w-full h-full" viewBox={`0 0 ${viewBoxSize} ${viewBoxSize}`}>
          <circle cx={cx} cy={cy} r={radius} fill="none" stroke="#F4F4F5" strokeWidth={thickness} />
          {segments.map((seg, i) => (
            <circle
              key={seg.label}
              cx={cx}
              cy={cy}
              r={radius}
              fill="none"
              stroke={seg.color}
              strokeWidth={hoverIdx === i ? thickness + 3 : thickness}
              strokeDasharray={seg.dashArray}
              strokeDashoffset={seg.dashOffset}
              strokeLinecap="butt"
              transform={`rotate(-90 ${cx} ${cy})`}
              style={{ transition: 'stroke-width 0.15s', cursor: 'pointer' }}
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
            />
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none px-4 text-center">
          {hovered ? (
            <>
              <span className="text-[11px] text-ink-500 truncate max-w-full">{hovered.label}</span>
              <span className="text-lg font-semibold text-ink-950 leading-tight">{formatValue(hovered.value)}</span>
              <span className="text-[11px] text-ink-400">{Number(hovered.share || 0).toFixed(1)}%</span>
            </>
          ) : (
            <>
              <span className="text-[11px] text-ink-400">Total</span>
              <span className="text-lg font-semibold text-ink-950 leading-tight">{formatValue(total)}</span>
            </>
          )}
        </div>
      </div>

      <div className="divide-y divide-ink-100 border-t border-ink-100 w-full min-w-0">
        {data.map((d, i) => (
          <div
            key={d.label}
            className="flex items-center gap-2.5 px-1.5 py-1.5 cursor-pointer transition-colors hover:bg-ink-50 min-w-0"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
          >
            <span className="w-2 h-2 rounded-xs flex-shrink-0" style={{ backgroundColor: d.color }} />
            <span className="text-xs text-ink-700 flex-1 truncate min-w-0" title={d.label}>
              {d.label}
            </span>
            <span className="text-xs font-medium text-ink-950 flex-shrink-0">{Number(d.share || 0).toFixed(1)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}
