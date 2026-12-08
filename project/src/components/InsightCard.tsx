import type { Insight } from '@/types';
import { formatCurrency } from '@/data';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { AlertTriangle, Lightbulb, TrendingUp, Users, Tag, Package, Clock } from 'lucide-react';

const typeConfig = {
  inventory: {
    icon: Package,
    color: 'text-warning-600',
    accent: 'border-l-warning-500',
    label: 'Inventory Risk',
  },
  pricing: {
    icon: Tag,
    color: 'text-ink-700',
    accent: 'border-l-ink-700',
    label: 'Pricing Opportunity',
  },
  promotion: {
    icon: TrendingUp,
    color: 'text-success-600',
    accent: 'border-l-success-600',
    label: 'Campaign Efficiency',
  },
  customer: {
    icon: Users,
    color: 'text-brand-600',
    accent: 'border-l-brand-600',
    label: 'Cohort Retention',
  },
  revenue: {
    icon: AlertTriangle,
    color: 'text-danger-600',
    accent: 'border-l-danger-600',
    label: 'Margin Alert',
  },
};

export function InsightCard({
  insight,
  onView,
  onAction,
}: {
  insight: Insight;
  onView?: () => void;
  onAction?: () => void;
}) {
  const cfg = typeConfig[insight.type];
  const Icon = insight.type === 'inventory' ? AlertTriangle : insight.type === 'pricing' ? Lightbulb : cfg.icon;
  const impactVariant = insight.impact === 'high' ? 'high' : insight.impact === 'medium' ? 'medium' : 'low';

  return (
    <div
      className={`rounded-lg border border-ink-200 border-l-[3px] ${cfg.accent} bg-white p-4 sm:p-5 shadow-card transition-all hover:border-ink-300`}
    >
      <div className="flex items-start justify-between gap-3 mb-2">
        <div className="flex items-center gap-2 min-w-0">
          <Icon className={`w-4 h-4 flex-shrink-0 ${cfg.color}`} />
          <span className="text-xs font-medium text-ink-500">{cfg.label}</span>
        </div>
        <Badge variant={impactVariant} dot>
          {insight.impact} impact
        </Badge>
      </div>
      <h4 className="text-[14px] font-semibold text-ink-950 mb-1.5">{insight.title}</h4>
      <p className="text-[13px] text-ink-600 leading-relaxed mb-3">{insight.description}</p>
      <div className="bg-ink-50 border border-ink-200/70 rounded-md px-3 py-2.5 mb-3.5">
        <div className="text-[11px] font-semibold text-ink-500 uppercase tracking-wider mb-0.5">Suggested Action</div>
        <p className="text-[13px] text-ink-800">{insight.action}</p>
      </div>
      <div className="flex items-center gap-2">
        {insight.relatedProduct && (
          <Button variant="secondary" size="sm" onClick={onView}>
            Inspect SKU
          </Button>
        )}
        <Button variant="primary" size="sm" onClick={onAction}>
          Review Action
        </Button>
      </div>
    </div>
  );
}

export function RecommendationCard({
  rec,
  onDismiss,
  onApply,
}: {
  rec: any;
  onDismiss?: () => void;
  onApply?: () => void;
}) {
  const cfg = typeConfig[rec.type as keyof typeof typeConfig] || {
    icon: Lightbulb,
    color: 'text-ink-600',
    accent: 'border-l-ink-400',
    label: 'Signal',
  };
  const Icon = rec.type === 'inventory' ? AlertTriangle : rec.type === 'pricing' ? Lightbulb : cfg.icon;
  const priorityVariant = rec.priority === 'high' ? 'high' : rec.priority === 'medium' ? 'medium' : 'low';
  const statusConfig: Record<string, any> = {
    pending: { label: 'Open', variant: 'warning' },
    applied: { label: 'Executed', variant: 'success' },
    dismissed: { label: 'Dismissed', variant: 'neutral' },
  };

  const statusInfo = statusConfig[rec.status] || { label: rec.status, variant: 'neutral' };

  return (
    <div
      className={`rounded-lg border border-ink-200 border-l-[3px] ${cfg.accent} bg-white p-4 sm:p-5 shadow-card transition-all hover:border-ink-300`}
    >
      <div className="flex items-start justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-1.5 flex-wrap">
          <Badge variant={priorityVariant} dot>
            {rec.priority.toUpperCase()}
          </Badge>
          <Badge variant={statusInfo.variant}>{statusInfo.label}</Badge>
        </div>
        {rec.confidence && (
          <div className="flex items-center gap-1 text-xs text-ink-400 tabular-nums">
            <span>Confidence</span>
            <span className="font-semibold text-ink-800">{rec.confidence}%</span>
          </div>
        )}
      </div>

      <div className="flex items-start gap-2 mb-2.5">
        <Icon className={`w-4 h-4 flex-shrink-0 mt-0.5 ${cfg.color}`} />
        <h4 className="text-[14px] font-semibold text-ink-950 leading-snug">{rec.title}</h4>
      </div>

      <div className="space-y-2.5 text-[13px]">
        <div>
          <div className="text-[11px] font-medium text-ink-400 uppercase tracking-wider mb-0.5">Evidence</div>
          <p className="text-ink-600 leading-relaxed">{rec.reason}</p>
        </div>

        <div className="bg-ink-50/80 border border-ink-200/70 rounded-md px-3 py-2">
          <div className="text-[11px] font-medium text-ink-500 uppercase tracking-wider mb-0.5">Proposed Execution</div>
          <p className="text-ink-800 font-medium">{rec.action}</p>
        </div>
      </div>

      {rec.impactAnalysis && (
        <div className="mt-3 p-3 rounded-md bg-ink-50 border border-ink-200/80 tabular-nums">
          <div className="text-[11px] font-semibold text-ink-700 uppercase tracking-wider mb-2">
            Post-Execution Benchmark (Daily Avg)
          </div>
          {!rec.impactAnalysis.hasEnoughData ? (
            <div className="text-xs text-ink-500 flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5" />
              Collecting post-action ledger entries (min 2 days required)
            </div>
          ) : (
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between items-center">
                <span className="text-ink-500">Revenue</span>
                <div className="flex items-center gap-2">
                  <span className="text-ink-900 font-medium">
                    {formatCurrency(rec.impactAnalysis.before.revenue)} → {formatCurrency(rec.impactAnalysis.after.revenue)}
                  </span>
                  {rec.impactAnalysis.change.revenue !== null && (
                    <span
                      className={`font-semibold ${
                        rec.impactAnalysis.change.revenue > 0 ? 'text-success-600' : 'text-danger-600'
                      }`}
                    >
                      {rec.impactAnalysis.change.revenue > 0 ? '+' : ''}
                      {rec.impactAnalysis.change.revenue}%
                    </span>
                  )}
                </div>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-ink-500">Net Profit</span>
                <div className="flex items-center gap-2">
                  <span className="text-ink-900 font-medium">
                    {formatCurrency(rec.impactAnalysis.before.profit)} → {formatCurrency(rec.impactAnalysis.after.profit)}
                  </span>
                  {rec.impactAnalysis.change.profit !== null && (
                    <span
                      className={`font-semibold ${
                        rec.impactAnalysis.change.profit > 0 ? 'text-success-600' : 'text-danger-600'
                      }`}
                    >
                      {rec.impactAnalysis.change.profit > 0 ? '+' : ''}
                      {rec.impactAnalysis.change.profit}%
                    </span>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="flex items-center justify-between mt-4 pt-3 border-t border-ink-100">
        <div className="text-xs text-ink-400 font-mono truncate">
          {rec.createdDate && <span>{rec.createdDate}</span>}
          {rec.relatedProduct && <span> · {rec.relatedProduct}</span>}
        </div>
        <div className="flex items-center gap-2">
          {rec.status === 'pending' && (
            <>
              {onDismiss && (
                <Button variant="secondary" size="sm" onClick={onDismiss}>
                  Dismiss
                </Button>
              )}
              {onApply && (
                <Button variant="primary" size="sm" onClick={onApply}>
                  Execute
                </Button>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
