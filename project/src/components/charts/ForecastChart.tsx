import { useState, useMemo } from 'react';
import type { ForecastPoint } from '@/types';
import { formatCurrency } from '@/data';

interface ForecastChartProps {
  data: ForecastPoint[];
  height?: number;
}

export function ForecastChart({ data, height = 360 }: ForecastChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const padding = { top: 24, right: 20, bottom: 36, left: 68 };
  const width = 900;
  const innerW = width - padding.left - padding.right;
  const innerH = height - padding.top - padding.bottom;

  const { maxVal, minVal, xPositions, scaleX } = useMemo(() => {
    const allVals = data.flatMap((d) => [d.actual, d.forecast, d.lower, d.upper].filter((v): v is number => v !== null));
    const max = Math.max(...allVals) * 1.08;
    const min = Math.min(...allVals) * 0.85;
    const stepX = innerW / Math.max(1, data.length - 1);
    const xPs = data.map((_, i) => padding.left + i * stepX);
    const sc = (val: number) => padding.top + innerH - ((val - min) / (max - min)) * innerH;
    return { maxVal: max, minVal: min, xPositions: xPs, scaleX: sc };
  }, [data, innerW, innerH]);

  const yTicks = 4;
  const tickValues = Array.from({ length: yTicks + 1 }, (_, i) => minVal + ((maxVal - minVal) / yTicks) * i);

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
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

  const actualData = data.filter((d) => d.actual !== null);
  const actualPath = actualData
    .map((d, i) => {
      const dataIdx = data.indexOf(d);
      return `${i === 0 ? 'M' : 'L'} ${xPositions[dataIdx].toFixed(1)} ${scaleX(d.actual!).toFixed(1)}`;
    })
    .join(' ');

  const forecastData = data.filter((d) => d.forecast !== null);
  const lastActual = actualData[actualData.length - 1];
  const lastActualIdx = data.indexOf(lastActual);
  const forecastStart = `M ${xPositions[lastActualIdx].toFixed(1)} ${scaleX(lastActual.actual!).toFixed(1)} `;
  const forecastPath =
    forecastStart +
    forecastData
      .map((d) => {
        const dataIdx = data.indexOf(d);
        return `L ${xPositions[dataIdx].toFixed(1)} ${scaleX(d.forecast!).toFixed(1)}`;
      })
      .join(' ');

  const upperPath = forecastData
    .map((d, i) => {
      const dataIdx = data.indexOf(d);
      return `${i === 0 ? 'M' : 'L'} ${xPositions[dataIdx].toFixed(1)} ${scaleX(d.upper!).toFixed(1)}`;
    })
    .join(' ');
  const lowerPath = forecastData
    .slice()
    .reverse()
    .map((d) => {
      const dataIdx = data.indexOf(d);
      return `L ${xPositions[dataIdx].toFixed(1)} ${scaleX(d.lower!).toFixed(1)}`;
    })
    .join(' ');
  const bandPath = `${upperPath} ${lowerPath} Z`;

  const dividerX = xPositions[lastActualIdx];
  const labelInterval = Math.max(1, Math.ceil(data.length / 10));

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
        <defs>
          <linearGradient id="forecast-band" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#635BFF" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#635BFF" stopOpacity="0.03" />
          </linearGradient>
        </defs>

        {tickValues.map((tv, i) => {
          const y = scaleX(tv);
          return (
            <g key={i}>
              <line x1={padding.left} y1={y} x2={width - padding.right} y2={y} stroke="#E4E4E7" strokeWidth={1} />
              <text x={padding.left - 10} y={y + 4} textAnchor="end" fontSize="11" fill="#71717A" fontFamily="Inter, sans-serif">
                {formatCurrency(tv)}
              </text>
            </g>
          );
        })}

        <rect x={dividerX} y={padding.top} width={width - padding.right - dividerX} height={innerH} fill="#FAFAFA" />

        <line
          x1={dividerX}
          y1={padding.top}
          x2={dividerX}
          y2={padding.top + innerH}
          stroke="#D4D4D8"
          strokeWidth={1}
          strokeDasharray="4 3"
        />
        <text x={dividerX + 8} y={padding.top + 14} fontSize="11" fill="#71717A" fontFamily="Inter, sans-serif" fontWeight="500">
          Projection →
        </text>

        <path d={bandPath} fill="url(#forecast-band)" />
        <path d={actualPath} fill="none" stroke="#18181B" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
        <path
          d={forecastPath}
          fill="none"
          stroke="#635BFF"
          strokeWidth={2}
          strokeDasharray="5 4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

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

        {hoverIdx !== null && (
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
            {data[hoverIdx].actual !== null && (
              <circle
                cx={xPositions[hoverIdx]}
                cy={scaleX(data[hoverIdx].actual!)}
                r={4}
                fill="white"
                stroke="#18181B"
                strokeWidth={2}
              />
            )}
            {data[hoverIdx].forecast !== null && (
              <circle
                cx={xPositions[hoverIdx]}
                cy={scaleX(data[hoverIdx].forecast!)}
                r={4}
                fill="white"
                stroke="#635BFF"
                strokeWidth={2}
              />
            )}
          </g>
        )}
      </svg>

      {hoverIdx !== null && (
        <div
          className="absolute bg-ink-950 text-white text-xs rounded-md px-3 py-2 pointer-events-none shadow-pop z-10 whitespace-nowrap border border-ink-800"
          style={{
            left: `${(xPositions[hoverIdx] / width) * 100}%`,
            top: 4,
            transform: 'translateX(-50%)',
          }}
        >
          <div className="font-medium text-ink-300 mb-1 text-[11px]">{data[hoverIdx].label}</div>
          {data[hoverIdx].actual !== null && (
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-xs bg-white" />
                <span className="text-ink-300">Actual</span>
              </div>
              <span className="font-semibold">{formatCurrency(data[hoverIdx].actual!)}</span>
            </div>
          )}
          {data[hoverIdx].forecast !== null && (
            <>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-xs bg-brand-400" />
                  <span className="text-ink-300">Forecast</span>
                </div>
                <span className="font-semibold">{formatCurrency(data[hoverIdx].forecast!)}</span>
              </div>
              <div className="text-ink-400 mt-1 text-[11px]">
                90% CI: {formatCurrency(data[hoverIdx].lower!)} – {formatCurrency(data[hoverIdx].upper!)}
              </div>
            </>
          )}
        </div>
      )}

      <div className="absolute top-0 right-0 flex items-center gap-4 text-xs text-ink-500">
        <div className="flex items-center gap-1.5">
          <span className="w-3.5 h-0.5 bg-ink-900 rounded" />
          <span>Actual</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-3.5 h-0.5 border-t-2 border-dashed border-brand-500" />
          <span>Projected</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-3.5 h-2.5 bg-brand-100 rounded-xs" />
          <span>90% Band</span>
        </div>
      </div>
    </div>
  );
}
