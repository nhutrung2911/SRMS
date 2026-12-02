import { Card } from './Card';
import { TrendIndicator } from './TrendIndicator';
import { Sparkline } from '@/components/charts/Sparkline';
import type { Kpi as KpiType } from '@/types';

export function KpiCard({ kpi }: { kpi: KpiType }) {
  return (
    <Card padding="md" hover className="group min-w-0">
      <div className="flex items-start justify-between gap-2 mb-2.5 min-w-0">
        <span className="text-xs sm:text-sm font-medium text-ink-500 truncate">{kpi.label}</span>
        {kpi.spark && (
          <div className="w-16 h-7 flex-shrink-0 opacity-70 group-hover:opacity-100 transition-opacity">
            <Sparkline data={kpi.spark} direction={kpi.direction} />
          </div>
        )}
      </div>
      <div className="text-xl xl:text-2xl font-bold text-ink-900 tracking-tight mb-1.5 truncate" title={kpi.value}>
        {kpi.value}
      </div>
      <TrendIndicator change={kpi.change} direction={kpi.direction} sublabel={kpi.sublabel} />
    </Card>
  );
}

export function KpiGrid({ kpis }: { kpis: KpiType[] }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(175px,1fr))] gap-3 sm:gap-4 w-full">
      {kpis.map((kpi) => (
        <KpiCard key={kpi.id} kpi={kpi} />
      ))}
    </div>
  );
}
