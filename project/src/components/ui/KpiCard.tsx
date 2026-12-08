import { Card } from './Card';
import { TrendIndicator } from './TrendIndicator';
import { Sparkline } from '@/components/charts/Sparkline';
import { useI18n } from '@/lib/i18n';
import type { Kpi as KpiType } from '@/types';

export function KpiCard({ kpi }: { kpi: KpiType }) {
  const { tx } = useI18n();
  return (
    <Card padding="md" className="group min-w-0">
      <div className="flex items-start justify-between gap-2 mb-1.5 min-w-0">
        <span className="text-xs font-medium text-ink-500 truncate">{tx(kpi.label)}</span>
        {kpi.spark && (
          <div className="w-14 h-6 flex-shrink-0 opacity-75 group-hover:opacity-100 transition-opacity">
            <Sparkline data={kpi.spark} direction={kpi.direction} />
          </div>
        )}
      </div>
      <div
        className="text-xl xl:text-[22px] font-semibold text-ink-950 tracking-tight tabular-nums mb-1.5 truncate"
        title={kpi.value}
      >
        {kpi.value}
      </div>
      <TrendIndicator
        change={kpi.change}
        direction={kpi.direction}
        sublabel={kpi.sublabel ? tx(kpi.sublabel) : undefined}
      />
    </Card>
  );
}

export function KpiGrid({ kpis }: { kpis: KpiType[] }) {
  const { tx } = useI18n();
  return (
    <div className="bg-white border border-ink-200 rounded-lg shadow-card overflow-hidden">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fit,minmax(170px,1fr))] divide-y sm:divide-y-0 sm:divide-x divide-ink-200">
        {kpis.map((kpi) => (
          <div
            key={kpi.id}
            className="p-4 sm:px-5 sm:py-4 min-w-0 hover:bg-ink-50/40 transition-colors group"
          >
            <div className="flex items-center justify-between gap-2 mb-1.5 min-w-0">
              <span className="text-xs font-medium text-ink-500 truncate">{tx(kpi.label)}</span>
              {kpi.spark && (
                <div className="w-14 h-5 flex-shrink-0 opacity-75 group-hover:opacity-100 transition-opacity">
                  <Sparkline data={kpi.spark} direction={kpi.direction} />
                </div>
              )}
            </div>
            <div
              className="text-xl xl:text-[22px] font-semibold text-ink-950 tracking-tight tabular-nums mb-1.5 truncate"
              title={kpi.value}
            >
              {kpi.value}
            </div>
            <TrendIndicator
              change={kpi.change}
              direction={kpi.direction}
              sublabel={kpi.sublabel ? tx(kpi.sublabel) : undefined}
            />
          </div>
        ))}
      </div>
    </div>
  );
}
