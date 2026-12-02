import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { LineChart } from '@/components/charts/LineChart';
import { RecommendationCard } from '@/components/InsightCard';
import { formatCurrency } from '@/data';
import { getCurrentUser } from '@/lib/auth';
import api from '@/services/api';
import type { TrendPoint } from '@/types';
import { Package, DollarSign, Percent, Boxes, Activity, TrendingUp, ArrowLeft, Pencil, Loader2 } from 'lucide-react';

export function ProductDetailPage({ navigate, productId, addToast }: PageProps & { productId: string }) {
  const user = getCurrentUser();
  const isAdmin = user?.role_id === 1;
  const [product, setProduct] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const loadProduct = async () => {
      try {
        setLoading(true);
        const res = await api.get(`/products/${productId}`);
        setProduct(res.data);
      } catch (err) {
        addToast?.({ type: 'error', title: 'Error', message: 'Failed to load product analytics.' });
      } finally {
        setLoading(false);
      }
    };
    if (productId) loadProduct();
  }, [productId]);

  if (loading) {
    return (
      <div className="min-h-[360px] flex flex-col items-center justify-center gap-2 text-ink-400">
        <Loader2 className="w-7 h-7 animate-spin text-brand-500" />
        <span className="text-sm">Loading real-time SKU analytics...</span>
      </div>
    );
  }

  if (!product) {
    return (
      <div className="py-12 text-center space-y-3">
        <div className="text-base font-semibold text-ink-900">Product not found</div>
        <Button variant="secondary" onClick={() => navigate('products')}>Back to Products</Button>
      </div>
    );
  }

  const analytics = product.analytics || {};
  const price = Number(product.current_price || 0);
  const cost = Number(product.cost_price || 0);
  const stock = Number(product.stock_quantity || 0);
  const reorderLevel = Number(product.reorder_level || 10);
  const margin = Number(analytics.margin ?? 0);
  const velocity = Number(analytics.sales_velocity ?? 0);
  const daysRemaining = Number(analytics.days_remaining ?? 999);
  const riskLevel = (analytics.risk_level || 'low') as 'critical' | 'high' | 'medium' | 'low';
  const trendData: TrendPoint[] = analytics.weekly_trend || [];
  const relatedRecs: any[] = analytics.recommendations || [];

  const kpis = [
    { icon: DollarSign, label: 'Lifetime Revenue', value: formatCurrency(analytics.revenue || 0), color: 'text-brand-600 bg-brand-50' },
    { icon: Activity, label: 'Units Sold', value: Number(analytics.units_sold || 0).toLocaleString(), color: 'text-info-600 bg-info-50' },
    { icon: TrendingUp, label: 'Gross Profit', value: formatCurrency(analytics.profit || 0), color: 'text-success-600 bg-success-50' },
    { icon: Percent, label: 'Margin', value: `${margin}%`, color: 'text-success-600 bg-success-50' },
    { icon: Boxes, label: 'Stock', value: stock.toString(), color: stock < reorderLevel ? 'text-danger-600 bg-danger-50' : 'text-ink-600 bg-ink-100' },
    { icon: Package, label: '30d Velocity', value: `${velocity}/day`, color: 'text-warning-600 bg-warning-50' },
  ];

  const riskBadge = { critical: 'critical', high: 'high', medium: 'medium', low: 'low' } as const;

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title={product.name}
        subtitle={`${product.sku} · ${product.category_name || 'Uncategorized'} · ${product.brand_name || 'Generic'}`}
        breadcrumbs={[
          { label: 'Commerce', page: 'products-analytics' },
          { label: 'Product Analytics', page: 'products-analytics' },
          { label: product.name },
        ]}
        onNavigate={navigate}
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="md" icon={<ArrowLeft className="w-4 h-4" />} onClick={() => navigate('products-analytics')}>
              Back
            </Button>
            {isAdmin && (
              <Button variant="primary" size="md" icon={<Pencil className="w-4 h-4" />} onClick={() => navigate('product-edit', { productId: String(product.id) })}>
                Edit SKU
              </Button>
            )}
          </div>
        }
      />

      <Card padding="lg">
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center text-white">
              <Package className="w-7 h-7" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-ink-900">{product.name}</h2>
              <div className="flex items-center gap-2 mt-1">
                <Badge variant="brand">{product.category_name || 'Uncategorized'}</Badge>
                <Badge variant="neutral">{product.brand_name || 'Generic'}</Badge>
                <Badge variant={product.status === 'Active' ? 'success' : 'warning'} dot>{product.status}</Badge>
              </div>
            </div>
          </div>
          <div className="text-right">
            <div className="text-sm text-ink-400">Current Selling Price</div>
            <div className="text-xl font-bold text-ink-900">{formatCurrency(price, false)}</div>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {kpis.map((kpi) => (
          <Card key={kpi.label} padding="md" hover>
            <div className={`w-8 h-8 rounded-lg flex items-center justify-center mb-3 ${kpi.color}`}>
              <kpi.icon className="w-4 h-4" />
            </div>
            <div className="text-xs font-medium text-ink-500 mb-1">{kpi.label}</div>
            <div className="text-lg font-bold text-ink-900">{kpi.value}</div>
          </Card>
        ))}
      </div>

      <Card padding="lg">
        <CardHeader title="12-Week Sales Trend" subtitle="Verified completed order revenue and gross profit over the past 12 weeks" />
        <LineChart data={trendData} series={['revenue', 'profit']} height={320} />
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card padding="lg">
          <CardHeader title="Pricing Structure" subtitle="Unit economics from catalog" />
          <div className="space-y-3">
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Current Price</span>
              <span className="text-sm font-semibold text-ink-900">{formatCurrency(price, false)}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Unit Cost (COGS)</span>
              <span className="text-sm font-semibold text-ink-900">{formatCurrency(cost, false)}</span>
            </div>
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Gross Margin</span>
              <span className="text-sm font-semibold text-success-600">{margin}%</span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-sm text-ink-500">Unit Profit</span>
              <span className="text-sm font-semibold text-ink-900">{formatCurrency(price - cost, false)}</span>
            </div>
          </div>
        </Card>

        <Card padding="lg">
          <CardHeader title="Inventory Health" subtitle="Stock velocity and depletion estimate" />
          <div className="space-y-3">
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Current Stock</span>
              <span className={`text-sm font-semibold ${stock === 0 ? 'text-danger-600' : stock < reorderLevel ? 'text-warning-600' : 'text-ink-900'}`}>{stock} units</span>
            </div>
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Reorder Level</span>
              <span className="text-sm font-semibold text-ink-900">{reorderLevel} units</span>
            </div>
            <div className="flex justify-between py-2 border-b border-ink-100">
              <span className="text-sm text-ink-500">Estimated Days Remaining</span>
              <span className={`text-sm font-semibold ${daysRemaining <= 3 ? 'text-danger-600' : daysRemaining <= 7 ? 'text-warning-600' : 'text-ink-900'}`}>
                {daysRemaining > 900 ? '90+ days (Slow)' : `${daysRemaining} days`}
              </span>
            </div>
            <div className="flex justify-between py-2">
              <span className="text-sm text-ink-500">Risk Assessment</span>
              <Badge variant={riskBadge[riskLevel]} dot>{riskLevel}</Badge>
            </div>
          </div>
        </Card>
      </div>

      {relatedRecs.length > 0 && (
        <div>
          <h2 className="text-base font-semibold text-ink-900 mb-4">AI Recommendations for this SKU</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {relatedRecs.map((rec) => (
              <RecommendationCard
                key={rec.id}
                rec={rec}
                onView={() => navigate('ai-recommendations')}
                onApply={() => navigate('ai-recommendations')}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
