import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { KpiGrid } from '@/components/ui/KpiCard';
import { LineChart } from '@/components/charts/LineChart';
import { DonutChart } from '@/components/charts/DonutChart';
import { formatCurrency } from '@/data';
import { useI18n } from '@/lib/i18n';
import { Download } from 'lucide-react';
import api from '@/services/api';

export function DashboardPage({ addToast }: PageProps) {
  const { prefs, t } = useI18n();
  const [kpiGranularity, setKpiGranularity] = useState<'today' | 'month' | 'year'>('month');
  const [chartGranularity, setChartGranularity] = useState<'7_days' | '30_days' | '90_days'>(() => prefs.defaultRange);
  const [loading, setLoading] = useState(true);
  const [rawKpiData, setRawKpiData] = useState<any>(null);
  const [chartData, setChartData] = useState<any[]>([]);
  const [segmentData, setSegmentData] = useState<any[]>([]);

  useEffect(() => {
    const fetchDashboardData = async () => {
      setLoading(true);
      try {
        const [kpiRes, chartRes] = await Promise.all([
          api.get(`/dashboard/kpis?type=${kpiGranularity}`),
          api.get(`/dashboard/chart?type=${chartGranularity}`)
        ]);

        const data = kpiRes.data.kpis;
        setRawKpiData(data);

        // Segment data for Donut Chart (Stripe / Polaris muted-editorial palette)
        const colorMap: Record<string, string> = {
          'Champions': '#18181B',
          'Loyal': '#4F46E5',
          'Recent': '#16A34A',
          'Average': '#D97706',
          'At Risk': '#EA580C',
          'Lost': '#E11D48',
          'Inactive': '#A1A1AA'
        };

        const totalSegments = kpiRes.data.customer_segments.reduce((acc: number, cur: any) => acc + cur.count, 0);
        
        const segmentsMapped = kpiRes.data.customer_segments.map((s: any) => ({
          label: s.segment_name,
          value: s.count,
          share: totalSegments > 0 ? Math.round((s.count / totalSegments) * 100) : 0,
          color: colorMap[s.segment_name] || '#CBD5E1'
        }));
        setSegmentData(segmentsMapped);

        // Chart Data Mapping
        const formattedChart = Array.isArray(chartRes.data)
          ? chartRes.data.map((d: any) => {
              let label = d.label || d.name;
              if (!label && d.date) {
                const parsed = new Date(d.date);
                label = isNaN(parsed.getTime())
                  ? String(d.date)
                  : parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
              }
              return {
                label: label || 'N/A',
                revenue: Number(d.revenue ?? d.total_revenue ?? 0),
                profit: Number(d.profit ?? d.total_profit ?? 0),
                orders: Number(d.orders ?? d.total_orders ?? 0),
              };
            })
          : [];
        setChartData(formattedChart);

      } catch (error) {
        console.error('Error fetching dashboard data:', error);
        addToast?.({ type: 'error', title: 'Data load failed', message: 'Could not fetch dashboard metrics.' });
      } finally {
        setLoading(false);
      }
    };

    fetchDashboardData();
  }, [kpiGranularity, chartGranularity]);

  const kpis = rawKpiData
    ? (() => {
        const profitMargin = rawKpiData.revenue > 0 ? (rawKpiData.profit / rawKpiData.revenue) * 100 : 0;
        const vsPrev = t('dash.vsPrev');
        const noPrior = t('dash.noPrior');
        return [
          {
            id: 'revenue',
            label: t('dash.kpi.revenue'),
            value: formatCurrency(rawKpiData.revenue),
            change: rawKpiData.revenue_growth !== null ? Number(rawKpiData.revenue_growth.toFixed(1)) : null,
            direction: rawKpiData.revenue_growth > 0 ? 'up' : rawKpiData.revenue_growth < 0 ? 'down' : 'flat',
            sublabel: rawKpiData.revenue_growth !== null ? vsPrev : noPrior,
          },
          {
            id: 'profit',
            label: t('dash.kpi.profit'),
            value: formatCurrency(rawKpiData.profit),
            change: rawKpiData.profit_growth !== null ? Number(rawKpiData.profit_growth.toFixed(1)) : null,
            direction: rawKpiData.profit_growth > 0 ? 'up' : rawKpiData.profit_growth < 0 ? 'down' : 'flat',
            sublabel: rawKpiData.profit_growth !== null ? vsPrev : noPrior,
          },
          {
            id: 'margin',
            label: t('dash.kpi.margin'),
            value: `${profitMargin.toFixed(1)}%`,
          },
          {
            id: 'orders',
            label: t('dash.kpi.orders'),
            value: Number(rawKpiData.orders || 0).toLocaleString('en-US'),
            change: rawKpiData.orders_growth !== null ? Number(rawKpiData.orders_growth.toFixed(1)) : null,
            direction: rawKpiData.orders_growth > 0 ? 'up' : rawKpiData.orders_growth < 0 ? 'down' : 'flat',
            sublabel: rawKpiData.orders_growth !== null ? vsPrev : noPrior,
          },
          {
            id: 'aov',
            label: t('dash.kpi.aov'),
            value: formatCurrency(rawKpiData.average_order_value),
            change: rawKpiData.aov_growth !== null ? Number(rawKpiData.aov_growth.toFixed(1)) : null,
            direction: rawKpiData.aov_growth > 0 ? 'up' : rawKpiData.aov_growth < 0 ? 'down' : 'flat',
            sublabel: rawKpiData.aov_growth !== null ? vsPrev : noPrior,
          },
        ] as any[];
      })()
    : [];

  const granularityLabel: Record<'today' | 'month' | 'year', string> = {
    today: t('dash.today'),
    month: t('dash.month'),
    year: t('dash.year'),
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title={t('dash.title')}
        subtitle={t('dash.subtitle')}
        actions={
          <div className="flex items-center gap-2.5">
            <div className="flex items-center bg-ink-100 border border-ink-200/80 rounded-md p-0.5">
              {(['today', 'month', 'year'] as const).map((g) => (
                <button
                  key={g}
                  onClick={() => setKpiGranularity(g)}
                  className={`px-2.5 py-1 text-xs font-medium rounded-[5px] transition-colors ${
                    kpiGranularity === g ? 'bg-white text-ink-950 shadow-btn-secondary font-semibold' : 'text-ink-500 hover:text-ink-800'
                  }`}
                >
                  {granularityLabel[g]}
                </button>
              ))}
            </div>
            <Button
              variant="secondary"
              size="md"
              icon={<Download className="w-3.5 h-3.5" />}
              onClick={() => {
                if (chartData.length === 0) {
                  addToast?.({ type: 'warning', title: 'Export', message: 'No data to export yet.' });
                  return;
                }
                const csv = [
                  'Date,Revenue,Profit,Orders',
                  ...chartData.map((r) => `${r.label},${r.revenue},${r.profit},${r.orders}`),
                ].join('\n');
                const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `srms_dashboard_${chartGranularity}.csv`;
                a.click();
                URL.revokeObjectURL(url);
                addToast?.({ type: 'success', title: 'Report Exported', message: `Downloaded srms_dashboard_${chartGranularity}.csv` });
              }}
            >
              {t('dash.exportCsv')}
            </Button>
          </div>
        }
      />

      {/* KPIs */}
      {loading ? (
        <div className="h-24 flex items-center justify-center text-ink-500">Loading metrics...</div>
      ) : (
        <KpiGrid kpis={kpis} />
      )}

      {/* Main Content Area (Responsive 8:4 on xl+, clean stacked on smaller/zoomed viewports) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 lg:gap-6">
        
        {/* Revenue & Profit Trend */}
        <div className="xl:col-span-8 min-w-0">
          <Card padding="lg" className="h-full min-w-0">
            <CardHeader
              title={t('dash.trendTitle')}
              subtitle={t('dash.trendSubtitle')}
              action={
                <div className="flex items-center gap-2 flex-wrap">
                  <div className="hidden sm:flex items-center gap-3 mr-2 text-xs text-ink-500">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-xs bg-ink-900" />
                      Revenue
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-xs bg-success-500" />
                      Net Profit
                    </span>
                  </div>
                  <div className="flex items-center bg-ink-100 border border-ink-200/80 rounded-md p-0.5 flex-shrink-0">
                    {([
                      { value: '7_days', label: '7D' },
                      { value: '30_days', label: '30D' },
                      { value: '90_days', label: '90D' },
                    ] as const).map((g) => (
                      <button
                        key={g.value}
                        onClick={() => setChartGranularity(g.value)}
                        className={`px-2.5 py-1 text-xs font-medium rounded-[5px] transition-colors whitespace-nowrap ${
                          chartGranularity === g.value ? 'bg-white text-ink-950 shadow-btn-secondary font-semibold' : 'text-ink-500 hover:text-ink-800'
                        }`}
                      >
                        {g.label}
                      </button>
                    ))}
                  </div>
                </div>
              }
            />
            <div className="w-full overflow-hidden">
              {loading ? (
                <div className="h-[320px] flex items-center justify-center text-sm text-ink-400">Loading chart...</div>
              ) : (
                <LineChart
                  data={chartData}
                  series={['revenue', 'profit']}
                  height={320}
                  formatValue={formatCurrency}
                />
              )}
            </div>
          </Card>
        </div>

        {/* Customer Segments (RFM) */}
        <div className="xl:col-span-4 min-w-0">
          <Card padding="lg" className="h-full min-w-0">
            <CardHeader
              title={t('dash.segmentsTitle')}
              subtitle={t('dash.segmentsSubtitle')}
            />
            <div className="mt-2">
              {loading ? (
                <div className="h-[260px] flex items-center justify-center text-sm text-ink-400">Loading...</div>
              ) : (
                <DonutChart
                  data={segmentData}
                  size={200}
                  formatValue={(v) => v.toLocaleString()}
                />
              )}
            </div>
          </Card>
        </div>
        
      </div>
    </div>
  );
}
