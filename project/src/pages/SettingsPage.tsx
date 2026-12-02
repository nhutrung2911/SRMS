import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader } from '@/components/ui/Card';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import { Zap, Loader2, Database } from 'lucide-react';
import api from '@/services/api';

function Toggle({ on, onChange }: { on: boolean; onChange: () => void }) {
  return (
    <button
      type="button"
      onClick={onChange}
      className={`relative rounded-full transition-colors ${on ? 'bg-brand-600' : 'bg-ink-200'}`}
      style={{ height: 22, width: 40 }}
    >
      <span
        className="absolute top-0.5 rounded-full bg-white shadow-sm transition-transform"
        style={{ width: 18, height: 18, transform: on ? 'translateX(20px)' : 'translateX(2px)' }}
      />
    </button>
  );
}

interface WorkspaceSettings {
  general: {
    companyName: string;
    currency: string;
    timezone: string;
    dateFormat: string;
    defaultReorderLevel: number;
    supplierLeadTimeDays: number;
  };
  notifications: {
    lowStock: boolean;
    revenueSummary: boolean;
    aiRecs: boolean;
    weeklyReport: boolean;
    atRiskCustomers: boolean;
  };
  channels: Record<string, { enabled: boolean; defaultFeePercent: number }>;
  payment: {
    bankBin: string;
    bankName: string;
    accountNo: string;
    accountName: string;
    template: string;
  };
  integrations: {
    geminiApiKey: string;
    telegramBotToken: string;
    telegramChatId: string;
  };
}

const VIETQR_BANKS = [
  { bin: '970422', name: 'MB Bank' },
  { bin: '970436', name: 'Vietcombank' },
  { bin: '970407', name: 'Techcombank' },
  { bin: '970416', name: 'ACB' },
  { bin: '970418', name: 'BIDV' },
  { bin: '970432', name: 'VPBank' },
  { bin: '970423', name: 'TPBank' },
];

const FALLBACK_SETTINGS: WorkspaceSettings = {
  general: {
    companyName: 'SRMS Omnichannel Store',
    currency: 'VND',
    timezone: 'ICT',
    dateFormat: 'YYYY-MM-DD',
    defaultReorderLevel: 20,
    supplierLeadTimeDays: 7,
  },
  notifications: {
    lowStock: true,
    revenueSummary: true,
    aiRecs: true,
    weeklyReport: true,
    atRiskCustomers: true,
  },
  channels: {
    Shopee: { enabled: true, defaultFeePercent: 14.5 },
    'TikTok Shop': { enabled: true, defaultFeePercent: 12.0 },
    'Website / D2C': { enabled: true, defaultFeePercent: 2.5 },
    'KiotViet / POS': { enabled: false, defaultFeePercent: 0.0 },
  },
  payment: {
    bankBin: '970422',
    bankName: 'MB Bank',
    accountNo: '0987654321',
    accountName: 'SRMS STORE',
    template: 'compact2',
  },
  integrations: {
    geminiApiKey: '',
    telegramBotToken: '',
    telegramChatId: '',
  },
};

export function SettingsPage({ addToast }: Partial<PageProps>) {
  const [tab, setTab] = useState('general');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingTg, setTestingTg] = useState(false);

  const [settings, setSettings] = useState<WorkspaceSettings>(FALLBACK_SETTINGS);
  const [generalForm, setGeneralForm] = useState(FALLBACK_SETTINGS.general);
  const [paymentForm, setPaymentForm] = useState(FALLBACK_SETTINGS.payment);
  const [integrationsForm, setIntegrationsForm] = useState(FALLBACK_SETTINGS.integrations);
  const [telemetry, setTelemetry] = useState({
    products_count: 0,
    orders_total: 0,
    orders_this_month: 0,
    customers_count: 0,
    recommendations_count: 0,
    users_count: 0,
    updated_at: null as string | null,
  });

  useEffect(() => {
    const loadSettings = async () => {
      try {
        setLoading(true);
        const res = await api.get('/settings');
        if (res.data.settings) {
          setSettings(res.data.settings);
          setGeneralForm(res.data.settings.general);
          if (res.data.settings.payment) setPaymentForm(res.data.settings.payment);
          if (res.data.settings.integrations) setIntegrationsForm(res.data.settings.integrations);
        }
        if (res.data.telemetry) {
          setTelemetry(res.data.telemetry);
        }
      } catch (err: any) {
        addToast?.({ type: 'error', title: 'Error', message: 'Could not load workspace settings from server.' });
      } finally {
        setLoading(false);
      }
    };
    loadSettings();
  }, []);

  const persistToBackend = async (nextSettings: WorkspaceSettings, successMsg: string) => {
    setSaving(true);
    try {
      const res = await api.put('/settings', nextSettings);
      setSettings(res.data.settings);
      addToast?.({ type: 'success', title: 'Saved to Database', message: successMsg });
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Save Failed', message: err.response?.data?.detail || 'Failed to persist settings.' });
    } finally {
      setSaving(false);
    }
  };

  const handleSaveGeneral = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!generalForm.companyName.trim()) {
      addToast?.({ type: 'warning', title: 'Validation', message: 'Company name cannot be empty.' });
      return;
    }
    const next = { ...settings, general: generalForm };
    await persistToBackend(next, 'General workspace parameters saved.');
  };

  const toggleNotif = async (key: keyof WorkspaceSettings['notifications'], label: string) => {
    const nextVal = !settings.notifications[key];
    const next = {
      ...settings,
      notifications: { ...settings.notifications, [key]: nextVal },
    };
    setSettings(next);
    await persistToBackend(next, `${label} ${nextVal ? 'enabled' : 'disabled'}.`);
  };

  const updateChannel = async (name: string, patch: Partial<{ enabled: boolean; defaultFeePercent: number }>) => {
    const cur = settings.channels[name] || { enabled: false, defaultFeePercent: 0 };
    const next = {
      ...settings,
      channels: {
        ...settings.channels,
        [name]: { ...cur, ...patch },
      },
    };
    setSettings(next);
    await persistToBackend(next, `Channel "${name}" configuration updated.`);
  };

  const inputClass =
    'w-full h-9 px-3 rounded-lg border border-ink-200 bg-white text-sm text-ink-800 focus:outline-none focus:border-brand-500 transition-colors';
  const labelClass = 'block text-xs font-medium text-ink-500 mb-1.5';

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center gap-2 text-ink-400">
        <Loader2 className="w-6 h-6 animate-spin text-brand-500" />
        <span className="text-sm">Loading workspace configuration...</span>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title="Workspace Settings"
        subtitle="Database-persisted store parameters, omnichannel fee defaults, and live system telemetry."
        breadcrumbs={[{ label: 'System' }, { label: 'Settings' }]}
      />

      <Card padding="md">
        <Tabs
          tabs={[
            { id: 'general', label: 'General & Thresholds' },
            { id: 'channels', label: 'Sales Channels & Fees' },
            { id: 'integrations', label: 'VietQR, AI & Telegram' },
            { id: 'notifications', label: 'Alert Rules' },
            { id: 'telemetry', label: 'System Telemetry' },
          ]}
          activeTab={tab}
          onTabChange={setTab}
        />
      </Card>

      {tab === 'general' && (
        <Card padding="lg">
          <CardHeader title="General & Inventory Defaults" subtitle="Shared across all team members in this workspace" />
          <form onSubmit={handleSaveGeneral}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-2xl">
              <div>
                <label className={labelClass}>Store / Workspace Name</label>
                <input
                  type="text"
                  value={generalForm.companyName}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, companyName: e.target.value }))}
                  className={inputClass}
                  required
                />
              </div>
              <div>
                <label className={labelClass}>Reporting Currency</label>
                <select
                  value={generalForm.currency}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, currency: e.target.value }))}
                  className={inputClass}
                >
                  <option value="VND">Vietnamese Dong (₫)</option>
                  <option value="USD">US Dollar ($)</option>
                </select>
              </div>
              <div>
                <label className={labelClass}>Default Reorder Level (Units)</label>
                <input
                  type="number"
                  min={1}
                  value={generalForm.defaultReorderLevel}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, defaultReorderLevel: Number(e.target.value) || 10 }))}
                  className={inputClass}
                />
              </div>
              <div>
                <label className={labelClass}>Supplier Lead Time (Days)</label>
                <input
                  type="number"
                  min={1}
                  value={generalForm.supplierLeadTimeDays}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, supplierLeadTimeDays: Number(e.target.value) || 7 }))}
                  className={inputClass}
                />
              </div>
              <div>
                <label className={labelClass}>Timezone</label>
                <select
                  value={generalForm.timezone}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, timezone: e.target.value }))}
                  className={inputClass}
                >
                  <option value="ICT">Asia/Ho Chi Minh (ICT +07:00)</option>
                  <option value="SGT">Asia/Singapore (SGT +08:00)</option>
                  <option value="UTC">UTC</option>
                </select>
              </div>
              <div>
                <label className={labelClass}>Date Format</label>
                <select
                  value={generalForm.dateFormat}
                  onChange={(e) => setGeneralForm((p) => ({ ...p, dateFormat: e.target.value }))}
                  className={inputClass}
                >
                  <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                  <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                </select>
              </div>
            </div>
            <div className="mt-6">
              <Button type="submit" variant="primary" loading={saving}>
                Save Workspace Settings
              </Button>
            </div>
          </form>
        </Card>
      )}

      {tab === 'channels' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Object.entries(settings.channels).map(([name, cfg]) => (
            <Card key={name} padding="lg">
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className={`w-10 h-10 rounded-lg flex items-center justify-center ${cfg.enabled ? 'bg-brand-50 text-brand-600' : 'bg-ink-100 text-ink-500'}`}>
                    <Zap className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-ink-900">{name}</div>
                    <div className="text-xs text-ink-400">Default platform fee: {cfg.defaultFeePercent}%</div>
                  </div>
                </div>
                <Badge variant={cfg.enabled ? 'success' : 'neutral'} dot>
                  {cfg.enabled ? 'Active Channel' : 'Disabled'}
                </Badge>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex-1">
                  <label className="block text-[11px] text-ink-500 mb-1">Estimated Platform Fee (%)</label>
                  <input
                    type="number"
                    step="0.5"
                    min="0"
                    max="50"
                    value={cfg.defaultFeePercent}
                    onChange={(e) => updateChannel(name, { defaultFeePercent: parseFloat(e.target.value) || 0 })}
                    className="w-full h-8 px-2.5 rounded-md border border-ink-200 text-xs"
                  />
                </div>
                <div className="pt-4">
                  <Button
                    variant={cfg.enabled ? 'secondary' : 'primary'}
                    size="sm"
                    onClick={() => updateChannel(name, { enabled: !cfg.enabled })}
                  >
                    {cfg.enabled ? 'Disable' : 'Enable'}
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {tab === 'integrations' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card padding="lg">
            <CardHeader title="VietQR Bank Account" subtitle="Auto-generates dynamic transfer QR codes inside Order Details" />
            <div className="space-y-3">
              <div>
                <label className={labelClass}>Bank</label>
                <select
                  value={paymentForm.bankBin}
                  onChange={(e) => {
                    const b = VIETQR_BANKS.find((x) => x.bin === e.target.value);
                    setPaymentForm((p) => ({ ...p, bankBin: e.target.value, bankName: b?.name || p.bankName }));
                  }}
                  className={inputClass}
                >
                  {VIETQR_BANKS.map((b) => (
                    <option key={b.bin} value={b.bin}>{b.name} ({b.bin})</option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelClass}>Account Number</label>
                <input
                  type="text"
                  value={paymentForm.accountNo}
                  onChange={(e) => setPaymentForm((p) => ({ ...p, accountNo: e.target.value }))}
                  className={inputClass}
                  placeholder="0987654321"
                />
              </div>
              <div>
                <label className={labelClass}>Account Holder Name</label>
                <input
                  type="text"
                  value={paymentForm.accountName}
                  onChange={(e) => setPaymentForm((p) => ({ ...p, accountName: e.target.value }))}
                  className={inputClass}
                  placeholder="NGUYEN VAN A"
                />
              </div>
              <Button
                variant="primary"
                loading={saving}
                onClick={() => persistToBackend({ ...settings, payment: paymentForm }, 'VietQR payment settings saved.')}
              >
                Save VietQR Account
              </Button>
            </div>
          </Card>

          <Card padding="lg">
            <CardHeader title="Gemini AI Copilot & Telegram Alerts" subtitle="Optional free API keys for LLM chat and instant Telegram alerts" />
            <div className="space-y-3">
              <div>
                <label className={labelClass}>Google Gemini API Key (Optional — Free Tier)</label>
                <input
                  type="password"
                  value={integrationsForm.geminiApiKey}
                  onChange={(e) => setIntegrationsForm((p) => ({ ...p, geminiApiKey: e.target.value }))}
                  className={inputClass}
                  placeholder="Leave blank to use built-in Live SQL Analytics Engine"
                />
              </div>
              <div>
                <label className={labelClass}>Telegram Bot Token</label>
                <input
                  type="password"
                  value={integrationsForm.telegramBotToken}
                  onChange={(e) => setIntegrationsForm((p) => ({ ...p, telegramBotToken: e.target.value }))}
                  className={inputClass}
                  placeholder="123456:ABC-DEF..."
                />
              </div>
              <div>
                <label className={labelClass}>Telegram Chat ID</label>
                <input
                  type="text"
                  value={integrationsForm.telegramChatId}
                  onChange={(e) => setIntegrationsForm((p) => ({ ...p, telegramChatId: e.target.value }))}
                  className={inputClass}
                  placeholder="-1001234567890"
                />
              </div>
              <div className="flex items-center gap-2 flex-wrap pt-1">
                <Button
                  variant="primary"
                  loading={saving}
                  onClick={() => persistToBackend({ ...settings, integrations: integrationsForm }, 'AI & Telegram keys saved.')}
                >
                  Save Integrations
                </Button>
                <Button
                  variant="secondary"
                  loading={testingTg}
                  onClick={async () => {
                    setTestingTg(true);
                    try {
                      const res = await api.post('/settings/test-telegram');
                      addToast?.({ type: 'success', title: 'Telegram Sent', message: res.data.message });
                    } catch (err: any) {
                      addToast?.({ type: 'error', title: 'Telegram Error', message: err.response?.data?.detail || 'Check token & chat ID.' });
                    } finally {
                      setTestingTg(false);
                    }
                  }}
                >
                  Send Test Telegram Alert
                </Button>
              </div>
            </div>
          </Card>
        </div>
      )}

      {tab === 'notifications' && (
        <Card padding="lg">
          <CardHeader title="Automated Alert Triggers" subtitle="Control which operational anomalies generate bell notifications" />
          <div className="space-y-1 max-w-2xl">
            {[
              { key: 'lowStock' as const, label: 'Low Stock & Stockout Alerts', desc: 'Generate alert immediately when SKU falls below reorder level' },
              { key: 'aiRecs' as const, label: 'AI Recommendation Scans', desc: 'Notify managers when new pricing, restock, or clearance actions are detected' },
              { key: 'atRiskCustomers' as const, label: 'VIP At-Risk Churn Alerts', desc: 'Alert when Champions or Loyal customers drop into At-Risk RFM segment' },
              { key: 'revenueSummary' as const, label: 'Daily Revenue Digest', desc: 'Track daily gross profit and order volume milestones' },
              { key: 'weeklyReport' as const, label: 'Weekly Performance Snapshot', desc: 'Compile week-over-week growth summary every Monday' },
            ].map((item) => (
              <div key={item.key} className="flex items-center justify-between py-3 border-b border-ink-100 last:border-0">
                <div>
                  <div className="text-sm font-medium text-ink-900">{item.label}</div>
                  <div className="text-xs text-ink-400 mt-0.5">{item.desc}</div>
                </div>
                <Toggle on={settings.notifications[item.key]} onChange={() => toggleNotif(item.key, item.label)} />
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === 'telemetry' && (
        <Card padding="lg">
          <div className="flex items-center gap-2.5 mb-4">
            <Database className="w-5 h-5 text-brand-600" />
            <div>
              <h3 className="text-base font-semibold text-ink-900">Live MySQL Workspace Telemetry</h3>
              <p className="text-xs text-ink-500">Real-time record counts queried directly from your SRMS database</p>
            </div>
          </div>
          <div className="space-y-4 max-w-2xl">
            {[
              { label: 'Active Catalog SKUs', value: telemetry.products_count, max: Math.max(500, telemetry.products_count), color: 'bg-brand-600' },
              { label: 'Total Historical Orders', value: telemetry.orders_total, max: Math.max(5000, telemetry.orders_total), color: 'bg-success-600' },
              { label: 'Customer RFM Profiles', value: telemetry.customers_count, max: Math.max(1000, telemetry.customers_count), color: 'bg-info-600' },
              { label: 'AI Recommendations Logged', value: telemetry.recommendations_count, max: Math.max(100, telemetry.recommendations_count), color: 'bg-warning-600' },
              { label: 'Staff & Admin Accounts', value: telemetry.users_count, max: 25, color: 'bg-brand-600' },
            ].map((u) => (
              <div key={u.label}>
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-sm text-ink-600">{u.label}</span>
                  <span className="text-sm font-semibold text-ink-900">
                    {u.value.toLocaleString()} records
                  </span>
                </div>
                <Progress value={u.value} max={u.max} color={u.color} />
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
