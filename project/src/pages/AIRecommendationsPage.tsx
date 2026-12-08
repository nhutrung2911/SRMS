import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { Tabs } from '@/components/ui/Tabs';
import { RecommendationCard } from '@/components/InsightCard';
import { SlidersHorizontal, RefreshCw } from 'lucide-react';
import api from '@/services/api';
import { getCurrentUser } from '@/lib/auth';

export function AIRecommendationsPage({ addToast }: PageProps) {
  const user = getCurrentUser();
  const canManage = user?.role_id === 1 || user?.role_id === 2;
  const [tab, setTab] = useState('all');
  const [recommendations, setRecommendations] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [applying, setApplying] = useState(false);
  const [applyRec, setApplyRec] = useState<any>(null);
  const [dismissRec, setDismissRec] = useState<any>(null);

  const fetchRecommendations = async () => {
    try {
      const res = await api.get('/recommendations');
      setRecommendations(res.data);
    } catch (error) {
      console.error('Failed to load recommendations', error);
      addToast?.({ type: 'error', title: 'Error', message: 'Failed to load recommendations' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecommendations();
  }, []);

  const handleRunScan = async () => {
    setScanning(true);
    try {
      const res = await api.post('/recommendations/generate');
      addToast?.({
        type: 'success',
        title: 'AI Engine Scan Complete',
        message: res.data.message || `Generated ${res.data.generated ?? 0} new recommendations.`,
      });
      await fetchRecommendations();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Scan Failed', message: err.response?.data?.detail || 'Could not run AI scan.' });
    } finally {
      setScanning(false);
    }
  };

  const filtered = tab === 'all' ? recommendations : recommendations.filter((r) => r.type === tab);

  const counts = {
    all: recommendations.length,
    pricing: recommendations.filter((r) => r.type === 'pricing').length,
    promotion: recommendations.filter((r) => r.type === 'promotion').length,
    inventory: recommendations.filter((r) => r.type === 'inventory').length,
    customer: recommendations.filter((r) => r.type === 'customer').length,
  };

  const highPriority = recommendations.filter((r) => r.priority === 'high' && r.status === 'pending').length;
  const pending = recommendations.filter((r) => r.status === 'pending').length;
  const applied = recommendations.filter((r) => r.status === 'applied').length;

  const confirmApply = async () => {
    if (!applyRec) return;
    setApplying(true);
    try {
      const res = await api.post(`/recommendations/${applyRec.id}/apply`);
      addToast?.({
        type: 'success',
        title: 'Action Executed',
        message: res.data.execution_summary || res.data.message || 'The recommendation has been applied.',
      });
      setApplyRec(null);
      fetchRecommendations();
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: 'Action failed',
        message: err.response?.data?.detail || err.response?.data?.message || 'Could not apply recommendation.',
      });
    } finally {
      setApplying(false);
    }
  };

  const confirmDismiss = async () => {
    if (!dismissRec) return;
    try {
      await api.post(`/recommendations/${dismissRec.id}/dismiss`);
      addToast?.({ type: 'success', title: 'Dismissed', message: 'The recommendation has been dismissed.' });
      setDismissRec(null);
      fetchRecommendations();
    } catch (error) {
      console.error(error);
      addToast?.({ type: 'error', title: 'Action failed', message: 'Could not dismiss recommendation.' });
    }
  };

  if (loading) {
    return <div className="h-full flex items-center justify-center p-12 text-ink-500">Loading recommendations...</div>;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title="Recommendations"
        subtitle="Rule-driven pricing, restock, and retention actions backed by live margin telemetry."
        actions={
          canManage ? (
            <Button
              variant="primary"
              size="md"
              loading={scanning}
              icon={<RefreshCw className="w-3.5 h-3.5" />}
              onClick={handleRunScan}
            >
              Run Ledger Scan
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white border border-ink-200 rounded-lg shadow-card grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-ink-200 tabular-nums">
        <div className="p-4 sm:px-5">
          <div className="text-xs font-medium text-ink-500">High Priority Open</div>
          <div className="text-xl font-semibold text-danger-600 mt-1">{highPriority}</div>
        </div>
        <div className="p-4 sm:px-5">
          <div className="text-xs font-medium text-ink-500">Awaiting Decision</div>
          <div className="text-xl font-semibold text-ink-950 mt-1">{pending}</div>
        </div>
        <div className="p-4 sm:px-5">
          <div className="text-xs font-medium text-ink-500">Executed & Benchmarked</div>
          <div className="text-xl font-semibold text-success-600 mt-1">{applied}</div>
        </div>
      </div>

      <Card padding="md">
        <Tabs
          tabs={[
            { id: 'all', label: 'All', count: counts.all },
            { id: 'pricing', label: 'Pricing', count: counts.pricing },
            { id: 'promotion', label: 'Promotion', count: counts.promotion },
            { id: 'inventory', label: 'Inventory', count: counts.inventory },
            { id: 'customer', label: 'Customer', count: counts.customer },
          ]}
          activeTab={tab}
          onTabChange={setTab}
        />
      </Card>

      {filtered.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((rec) => (
            <RecommendationCard
              key={rec.id}
              rec={rec}
              onDismiss={canManage ? () => setDismissRec(rec) : undefined}
              onApply={canManage ? () => setApplyRec(rec) : undefined}
            />
          ))}
        </div>
      ) : (
        <Card padding="lg">
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <div className="w-10 h-10 rounded-lg bg-ink-100 border border-ink-200 flex items-center justify-center mb-3">
              <SlidersHorizontal className="w-4 h-4 text-ink-500" />
            </div>
            <h3 className="text-[13px] font-semibold text-ink-900">No open recommendations</h3>
            <p className="text-xs text-ink-500 mt-1 max-w-sm">Click "Run Ledger Scan" to evaluate current inventory velocity, margins, and RFM segments.</p>
          </div>
        </Card>
      )}

      {/* Apply Modal */}
      <Modal
        open={!!applyRec}
        onClose={() => setApplyRec(null)}
        title="Execute Operational Action"
        footer={
          <>
            <Button variant="secondary" onClick={() => setApplyRec(null)}>Cancel</Button>
            <Button variant="primary" loading={applying} onClick={confirmApply}>Confirm & Execute</Button>
          </>
        }
      >
        <p className="text-sm text-ink-600 mb-4">Confirming this action will immediately apply changes to your live database:</p>
        {applyRec && (
          <div className="bg-ink-50 p-4 rounded-lg border border-ink-100">
            <div className="font-semibold text-ink-900 mb-1">{applyRec.title}</div>
            <div className="text-ink-700 text-sm">{applyRec.action}</div>
            <div className="mt-3 text-xs text-ink-700 font-medium bg-white border border-ink-200 p-2.5 rounded-md">
              {applyRec.type === 'pricing' && 'Updates SKU selling price (above cost floor) and records price audit entry.'}
              {applyRec.type === 'inventory' && 'Logs an automated IN restock transaction and increments warehouse stock.'}
              {(applyRec.type === 'promotion' || applyRec.type === 'customer') && 'Creates an active campaign in Campaigns with targeted discount rules.'}
            </div>
          </div>
        )}
      </Modal>

      {/* Dismiss Modal */}
      <Modal
        open={!!dismissRec}
        onClose={() => setDismissRec(null)}
        title="Dismiss Recommendation"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDismissRec(null)}>Cancel</Button>
            <Button variant="danger" onClick={confirmDismiss}>Dismiss</Button>
          </>
        }
      >
        <p className="text-sm text-ink-600">Are you sure you want to dismiss this recommendation? This decision will be recorded in the Activity Log.</p>
      </Modal>
    </div>
  );
}
