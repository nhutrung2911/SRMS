import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { InsightCard } from '@/components/InsightCard';
import { Info, Loader2 } from 'lucide-react';
import api from '@/services/api';
import type { Insight } from '@/types';

export function AIInsightDetailPage({ navigate, addToast }: PageProps & { addToast?: (t: any) => void }) {
  const [insights, setInsights] = useState<Insight[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchInsights = async () => {
    try {
      setLoading(true);
      const res = await api.get('/insights');
      setInsights(res.data);
    } catch (error) {
      console.error('Failed to load AI insights:', error);
      addToast?.({ type: 'error', title: 'Error', message: 'Failed to load AI business insights.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInsights();
  }, []);

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title="Margin & Risk Signals"
        subtitle="Quantitative operational anomalies detected across SKU velocity, platform fees, and customer cohorts."
      />

      <Card padding="md">
        <div className="flex items-start gap-3">
          <div className="w-7 h-7 rounded-md bg-ink-100 border border-ink-200 flex items-center justify-center flex-shrink-0">
            <Info className="w-3.5 h-3.5 text-ink-700" />
          </div>
          <div>
            <h3 className="text-[13px] font-semibold text-ink-900 mb-0.5">Signal methodology</h3>
            <p className="text-xs text-ink-500 leading-relaxed">
              Signals are computed directly from completed order margins, warehouse turnover horizons, RFM churn scores, and active discount ratios — surfacing concrete anomalies before they erode cash flow.
            </p>
          </div>
        </div>
      </Card>

      {loading ? (
        <div className="flex flex-col items-center justify-center min-h-[300px] text-ink-400 gap-2">
          <Loader2 className="w-8 h-8 animate-spin text-brand-500" />
          <span className="text-sm">Synthesizing real-time business insights...</span>
        </div>
      ) : insights.length === 0 ? (
        <div className="text-center py-12 text-ink-400 text-sm">
          No critical anomalies or action-required insights detected at this moment.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {insights.map((insight) => (
            <InsightCard
              key={insight.id}
              insight={insight}
              onView={() =>
                insight.relatedProduct &&
                navigate('product-detail', { productId: insight.relatedProduct })
              }
              onAction={() => navigate('ai-recommendations')}
            />
          ))}
        </div>
      )}
    </div>
  );
}
