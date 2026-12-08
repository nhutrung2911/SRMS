import { useState, useMemo } from 'react';
import type { TrendPoint } from '@/types';
import { formatCurrency } from '@/data';

interface LineChartProps {
  data: TrendPoint[];
  series: ('revenue' | 'profit' | 'orders')[];
  height?: number;
  formatValue?: (v: number) => string;
}

const seriesConfig = {
  revenue: { color: '#18181B', label: 'Revenue' },
  profit: { color: '#16A34A', label: 'Net Profit' },
  orders: { color: '#635BFF', label: 'Orders' },
};

export function LineChart({
  data = [],
  series,
  height = 320,
  formatValue = (v) => formatCurrency(v),
}: LineChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const padding = { top: 20, right: 16, bottom: 32, left: 64 };
  const width = 800;
  const innerW = width - padding.left - padding.right;
  const innerH = height - padding.top - padding.bottom;

  if (!data || data.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center text-ink-400 text-sm h-full" style={{ height }}>
        <p className="font-medium text-ink-600 text-[13px]">No ledger entries in range</p>
        <p className="text-xs text-ink-400 mt-0.5">Import or complete orders to populate trend history.</p>
      </div>
    );
  }

  const { maxVal, scales, xPositions } = useMemo(() => {
    const allValues = data.flatMap((d) => series.map((s) => Number(d[s]) || 0));
    const rawMax = allValues.length > 0 ? Math.max(...allValues) : 0;
    const max = rawMax > 0 ? rawMax * 1.1 : 100;
    const min = 0;
    const stepX = data.length > 1 ? innerW / (data.length - 1) : innerW / 2;
    const xPs = data.map((_, i) => (data.length === 1 ? padding.left + innerW / 2 : padding.left + i * stepX));
    const sc = series.reduce((acc, s) => {
      acc[s] = (val: number) => {
        const safeVal = Number(val) || 0;
        return padding.top + innerH - ((safeVal - min) / (max - min)) * innerH;
      };
      return acc;
    }, {} as Record<string, (val: number) => number>);
    return { maxVal: max, scales: sc, xPositions: xPs };
  }, [data, series, innerW, innerH]);

  const yTicks = 4;
  const tickValues = Array.from({ length: yTicks + 1 }, (_, i) => (maxVal / yTicks) * i);

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!xPositions.length) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * width;
    let closest = 0;
    let minDist = Infinity;
    xPositions.forEach((xp, i) => {
      const dist = Math.abs(xp - x);
      if (dist < minDist) {
        minDist = dist;
        closest = i;
      }
    });
    setHoverIdx(closest);
  };

  const labelInterval = Math.max(1, Math.ceil(data.length / 9));

  return (
    <div className="relative w-full tabular-nums" style={{ height }}>
      <svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverIdx(null)}
      >
        {/* Crisp horizontal hairlines */}
        {tickValues.map((tv, i) => {
          const y = padding.top + innerH - (tv / maxVal) * innerH;
          return (
            <g key={i}>
              <line
                x1={padding.left}
                y1={y}
                x2={width - padding.right}
                y2={y}
                stroke="#E4E4E7"
                strokeWidth={1}
              />
              <text
                x={padding.left - 10}
                y={y + 4}
                textAnchor="end"
                fontSize="11"
                fill="#71717A"
                fontFamily="Inter, sans-serif"
              >
                {formatValue(tv)}
              </text>
            </g>
          );
        })}

        {/* X labels */}
        {data.map((d, i) => {
          if (i % labelInterval !== 0 && i !== data.length - 1) return null;
          return (
            <text
              key={i}
              x={xPositions[i]}
              y={height - padding.bottom + 20}
              textAnchor="middle"
              fontSize="11"
              fill="#71717A"
              fontFamily="Inter, sans-serif"
            >
              {d.label}
            </text>
          );
        })}

        {/* Series lines */}
        {series.map((s) => {
          const cfg = seriesConfig[s];
          if (!scales[s] || data.length === 0) return null;
          const path = data
            .map(
              (d, i) =>
                `${i === 0 ? 'M' : 'L'} ${(xPositions[i] ?? 0).toFixed(1)} ${(
                  scales[s](d[s]) ?? 0
                ).toFixed(1)}`,
            )
            .join(' ');
          const lastX = (xPositions[data.length - 1] ?? padding.left + innerW).toFixed(1);
          const firstX = (xPositions[0] ?? padding.left).toFixed(1);
          const areaPath = `${path} L ${lastX} ${padding.top + innerH} L ${firstX} ${padding.top + innerH} Z`;
          const gradId = `line-grad-${s}`;
          return (
            <g key={s}>
              <defs>
                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={cfg.color} stopOpacity="0.08" />
                  <stop offset="100%" stopColor={cfg.color} stopOpacity="0" />
                </linearGradient>
              </defs>
              {series.length === 1 && <path d={areaPath} fill={`url(#${gradId})`} />}
              <path
                d={path}
                fill="none"
                stroke={cfg.color}
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </g>
          );
        })}

        {/* Hover crosshair */}
        {hoverIdx !== null && data[hoverIdx] && (
          <g>
            <line
              x1={xPositions[hoverIdx]}
              y1={padding.top}
              x2={xPositions[hoverIdx]}
              y2={padding.top + innerH}
              stroke="#A1A1AA"
              strokeWidth={1}
              strokeDasharray="3 3"
            />
            {series.map((s) => (
              <circle
                key={s}
                cx={xPositions[hoverIdx]}
                cy={scales[s](data[hoverIdx][s])}
                r={4}
                fill="white"
                stroke={seriesConfig[s].color}
                strokeWidth={2}
              />
            ))}
          </g>
        )}
      </svg>

      {/* Tooltip */}
      {hoverIdx !== null && data[hoverIdx] && (
        <div
          className="absolute bg-ink-950 text-white text-xs rounded-md px-3 py-2 pointer-events-none shadow-pop z-10 whitespace-nowrap border border-ink-800"
          style={{
            left: `${(xPositions[hoverIdx] / width) * 100}%`,
            top: 4,
            transform: 'translateX(-50%)',
          }}
        >
          <div className="font-medium text-ink-300 mb-1 text-[11px]">{data[hoverIdx].label}</div>
          {series.map((s) => (
            <div key={s} className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-xs" style={{ backgroundColor: seriesConfig[s].color }} />
                <span className="text-ink-300">{seriesConfig[s].label}</span>
              </div>
              <span className="font-semibold tabular-nums">{formatValue(data[hoverIdx][s])}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
