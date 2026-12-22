import { useState, useEffect, useRef } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader } from '@/components/ui/Card';
import { Tabs } from '@/components/ui/Tabs';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Progress } from '@/components/ui/Progress';
import {
  Upload,
  Trash2,
  Eye,
  EyeOff,
  CheckCircle2,
  Globe,
  Hash,
  Calendar,
  PanelLeftClose,
  ShieldCheck,
  Database,
  LogOut,
  Loader2,
  Store,
  Search,
} from 'lucide-react';
import api from '@/services/api';
import { getCurrentUser, getRoleDisplayName, updateStoredUser } from '@/lib/auth';
import { useI18n, type AppLanguage, type NumberFormatMode, type DefaultDateRange } from '@/lib/i18n';
import { LanguageFlag } from '@/components/ui/LanguageFlag';

function Toggle({ on, onChange }: { on: boolean; onChange: () => void }) {
  return (
    <button
      type="button"
      onClick={onChange}
      className={`relative rounded-full transition-colors flex-shrink-0 ${on ? 'bg-ink-900' : 'bg-ink-200'}`}
      style={{ height: 20, width: 36 }}
    >
      <span
        className="absolute top-0.5 rounded-full bg-white shadow-sm transition-transform"
        style={{ width: 16, height: 16, transform: on ? 'translateX(18px)' : 'translateX(2px)' }}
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
    geminiApiKeyConfigured?: boolean;
    telegramBotTokenConfigured?: boolean;
    geminiApiKey?: string;
    telegramBotToken?: string;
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
    companyName: 'SRMS Workspace',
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
    geminiApiKeyConfigured: false,
    telegramBotTokenConfigured: false,
    geminiApiKey: '',
    telegramBotToken: '',
    telegramChatId: '',
  },
};

function resizeAvatarToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Could not read image file'));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('Invalid image format'));
      img.onload = () => {
        const size = 192;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          reject(new Error('Canvas context unavailable'));
          return;
        }
        const minSide = Math.min(img.width, img.height);
        const sx = (img.width - minSide) / 2;
        const sy = (img.height - minSide) / 2;
        ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
        resolve(canvas.toDataURL('image/jpeg', 0.86));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}

export function SettingsPage({ navigate, addToast }: Partial<PageProps>) {
  const { lang, languages, prefs, setLang, updatePrefs, t } = useI18n();
  const isVi = lang === 'vi';
  const [langQuery, setLangQuery] = useState('');

  const [user, setUser] = useState(() => getCurrentUser());
  const isAdmin = user?.role_id === 1;

  const [tab, setTab] = useState<'account' | 'preferences' | 'security' | 'workspace' | 'channels' | 'integrations'>(
    'account',
  );

  // --- Account Profile State ---
  const [profileName, setProfileName] = useState(user?.name || '');
  const [profileEmail, setProfileEmail] = useState(user?.email || '');
  const [avatarUrl, setAvatarUrl] = useState<string>(user?.avatar_url || '');
  const [savingProfile, setSavingProfile] = useState(false);
  const avatarFileRef = useRef<HTMLInputElement>(null);

  // --- Password Security State ---
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrentPass, setShowCurrentPass] = useState(false);
  const [showNewPass, setShowNewPass] = useState(false);
  const [updatingPassword, setUpdatingPassword] = useState(false);

  // --- Admin Workspace Settings State ---
  const [loadingWs, setLoadingWs] = useState(false);
  const [savingWs, setSavingWs] = useState(false);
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

  // Refresh latest user details from /api/user on mount
  useEffect(() => {
    let active = true;
    api
      .get('/user')
      .then((res) => {
        if (!active || !res.data) return;
        const merged = updateStoredUser(res.data);
        if (merged) {
          setUser(merged);
          setProfileName(merged.name || '');
          setProfileEmail(merged.email || '');
          setAvatarUrl(merged.avatar_url || '');
        }
      })
      .catch(() => {
        // fallback to cached user
      });
    return () => {
      active = false;
    };
  }, []);

  // Load workspace-level settings only if Admin
  useEffect(() => {
    if (!isAdmin) return;
    let active = true;
    const loadSettings = async () => {
      try {
        setLoadingWs(true);
        const res = await api.get('/settings');
        if (!active) return;
        if (res.data.settings) {
          setSettings(res.data.settings);
          setGeneralForm(res.data.settings.general);
          if (res.data.settings.payment) setPaymentForm(res.data.settings.payment);
          if (res.data.settings.integrations) {
            setIntegrationsForm({
              geminiApiKeyConfigured: Boolean(res.data.settings.integrations.geminiApiKeyConfigured),
              telegramBotTokenConfigured: Boolean(res.data.settings.integrations.telegramBotTokenConfigured),
              geminiApiKey: '',
              telegramBotToken: '',
              telegramChatId: res.data.settings.integrations.telegramChatId || '',
            });
          }
        }
        if (res.data.telemetry) {
          setTelemetry(res.data.telemetry);
        }
      } catch {
        addToast?.({
          type: 'error',
          title: isVi ? 'Lỗi tải cấu hình' : 'Failed to load settings',
          message: isVi ? 'Không thể tải cấu hình cửa hàng từ máy chủ.' : 'Could not load workspace configuration.',
        });
      } finally {
        if (active) setLoadingWs(false);
      }
    };
    loadSettings();
    return () => {
      active = false;
    };
  }, [isAdmin]);

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Định dạng không hợp lệ' : 'Invalid file',
        message: isVi ? 'Vui lòng chọn tệp hình ảnh (JPG, PNG, WebP).' : 'Please select an image file (JPG, PNG, WebP).',
      });
      return;
    }
    try {
      const dataUrl = await resizeAvatarToDataUrl(file);
      setAvatarUrl(dataUrl);
    } catch {
      addToast?.({
        type: 'error',
        title: isVi ? 'Lỗi xử lý ảnh' : 'Image error',
        message: isVi ? 'Không thể đọc tệp ảnh đã chọn.' : 'Could not process the selected image.',
      });
    } finally {
      if (avatarFileRef.current) avatarFileRef.current.value = '';
    }
  };

  const handleSaveAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profileName.trim() || !profileEmail.trim()) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Thiếu thông tin' : 'Validation',
        message: isVi ? 'Họ tên và email không được để trống.' : 'Full name and email cannot be empty.',
      });
      return;
    }
    setSavingProfile(true);
    try {
      const res = await api.put('/user/profile', {
        name: profileName.trim(),
        email: profileEmail.trim(),
        avatar_url: avatarUrl.trim(),
      });
      const updatedUser = updateStoredUser(res.data.user);
      if (updatedUser) setUser(updatedUser);
      addToast?.({
        type: 'success',
        title: isVi ? 'Đã lưu hồ sơ' : 'Profile Saved',
        message: isVi
          ? 'Thông tin tài khoản đã được cập nhật thành công.'
          : 'Your account information has been updated.',
      });
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: isVi ? 'Cập nhật thất bại' : 'Update Failed',
        message: err.response?.data?.detail || err.response?.data?.message || 'Could not update profile.',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleUpdatePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentPassword) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Thiếu mật khẩu hiện tại' : 'Validation',
        message: isVi ? 'Vui lòng nhập mật khẩu hiện tại.' : 'Please enter your current password.',
      });
      return;
    }
    if (newPassword.length < 6) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Mật khẩu quá ngắn' : 'Validation',
        message: isVi ? 'Mật khẩu mới cần tối thiểu 6 ký tự.' : 'New password must be at least 6 characters.',
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Xác nhận không khớp' : 'Validation',
        message: isVi ? 'Mật khẩu xác nhận không khớp.' : 'Password confirmation does not match.',
      });
      return;
    }

    setUpdatingPassword(true);
    try {
      await api.put('/user/password', {
        current_password: currentPassword,
        new_password: newPassword,
        new_password_confirmation: confirmPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      addToast?.({
        type: 'success',
        title: isVi ? 'Đã đổi mật khẩu' : 'Password Updated',
        message: isVi ? 'Mật khẩu của bạn đã được cập nhật an toàn.' : 'Your password has been updated.',
      });
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: isVi ? 'Không thể đổi mật khẩu' : 'Password Error',
        message: err.response?.data?.detail || err.response?.data?.message || 'Incorrect current password.',
      });
    } finally {
      setUpdatingPassword(false);
    }
  };

  const persistToBackend = async (nextSettings: WorkspaceSettings, successMsg: string) => {
    setSavingWs(true);
    try {
      const res = await api.put('/settings', nextSettings);
      if (res.data.settings) {
        setSettings(res.data.settings);
        if (res.data.settings.general?.companyName) {
          const merged = updateStoredUser({ workspace_name: res.data.settings.general.companyName });
          if (merged) setUser(merged);
        }
      }
      addToast?.({
        type: 'success',
        title: isVi ? 'Đã lưu cấu hình' : 'Settings Saved',
        message: successMsg,
      });
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: isVi ? 'Lưu thất bại' : 'Save Failed',
        message: err.response?.data?.detail || 'Failed to persist workspace settings.',
      });
    } finally {
      setSavingWs(false);
    }
  };

  const handleSaveGeneral = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!generalForm.companyName.trim()) {
      addToast?.({
        type: 'warning',
        title: isVi ? 'Thiếu tên cửa hàng' : 'Validation',
        message: isVi ? 'Tên cửa hàng không được để trống.' : 'Workspace name cannot be empty.',
      });
      return;
    }
    const next = { ...settings, general: generalForm };
    await persistToBackend(
      next,
      isVi ? 'Đã cập nhật thông tin cửa hàng & định mức tồn kho.' : 'Workspace identity and defaults saved.',
    );
  };

  const toggleNotif = async (key: keyof WorkspaceSettings['notifications'], label: string) => {
    const nextVal = !settings.notifications[key];
    const next = {
      ...settings,
      notifications: { ...settings.notifications, [key]: nextVal },
    };
    setSettings(next);
    await persistToBackend(next, `${label}: ${nextVal ? 'ON' : 'OFF'}`);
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
    await persistToBackend(
      next,
      isVi ? `Đã cập nhật cấu hình kênh ${name}.` : `Updated "${name}" channel parameters.`,
    );
  };

  const handleLanguageSelect = (nextLang: AppLanguage) => {
    const meta = languages.find((l) => l.code === nextLang);
    setLang(nextLang);
    addToast?.({
      type: 'success',
      title: meta ? `${meta.nativeName} (${meta.tag})` : nextLang.toUpperCase(),
      message:
        nextLang === 'vi'
          ? 'Ngôn ngữ giao diện đã được áp dụng tức thì.'
          : `Interface language switched to ${meta?.englishName || nextLang}.`,
    });
  };

  const handleNumberFormatSelect = (mode: NumberFormatMode) => {
    updatePrefs({ numberFormat: mode });
    addToast?.({
      type: 'info',
      title: isVi ? 'Đã đổi định dạng số' : 'Number format updated',
      message:
        mode === 'compact'
          ? isVi
            ? 'Hiển thị dạng rút gọn (₫14.5M).'
            : 'Using compact notation (₫14.5M).'
          : isVi
          ? 'Hiển thị đầy đủ chữ số kế toán (₫14,500,000).'
          : 'Using full accounting figures (₫14,500,000).',
    });
  };

  const roleName = getRoleDisplayName(user?.role_id, user?.role);
  const initials = (() => {
    const n = (profileName || user?.name || 'U').trim();
    const parts = n.split(/\s+/);
    return parts.length > 1
      ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
      : n.substring(0, 2).toUpperCase();
  })();

  const inputClass =
    'w-full h-9 px-3 rounded-md border border-ink-200 bg-white text-[13px] text-ink-900 placeholder:text-ink-400 focus:outline-none focus:border-ink-500 transition-colors';
  const labelClass = 'block text-xs font-medium text-ink-700 mb-1.5';

  const visibleTabs = [
    { id: 'account', label: t('settings.tab.account') },
    { id: 'preferences', label: t('settings.tab.preferences') },
    { id: 'security', label: t('settings.tab.security') },
    ...(isAdmin
      ? [
          { id: 'workspace', label: t('settings.tab.workspace') },
          { id: 'channels', label: t('settings.tab.channels') },
          { id: 'integrations', label: t('settings.tab.integrations') },
        ]
      : []),
  ];

  return (
    <div className="space-y-5 animate-fade-in">
      <PageHeader title={t('settings.title')} subtitle={t('settings.subtitle')} />

      <Card padding="sm">
        <Tabs tabs={visibleTabs} activeTab={tab} onTabChange={(id) => setTab(id as any)} />
      </Card>

      {/* ==================== TAB 1: MY ACCOUNT ==================== */}
      {tab === 'account' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <Card padding="lg" className="lg:col-span-8">
            <CardHeader
              title={isVi ? 'Thông tin cá nhân & Ảnh đại diện' : 'Personal Profile & Avatar'}
              subtitle={
                isVi
                  ? 'Cập nhật tên hiển thị, địa chỉ email đăng nhập và ảnh đại diện trên thanh điều hướng.'
                  : 'Update your display name, sign-in email address, and profile avatar.'
              }
            />

            <form onSubmit={handleSaveAccount} className="space-y-5">
              {/* Avatar Row */}
              <div className="flex flex-col sm:flex-row sm:items-center gap-4 pb-5 border-b border-ink-100">
                {avatarUrl ? (
                  <img
                    src={avatarUrl}
                    alt={profileName}
                    className="w-16 h-16 rounded-full object-cover border border-ink-200 flex-shrink-0"
                    referrerPolicy="no-referrer"
                  />
                ) : (
                  <div className="w-16 h-16 rounded-full bg-ink-900 text-white flex items-center justify-center text-lg font-semibold flex-shrink-0">
                    {initials}
                  </div>
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      ref={avatarFileRef}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={handleAvatarUpload}
                    />
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      icon={<Upload className="w-3.5 h-3.5" />}
                      onClick={() => avatarFileRef.current?.click()}
                    >
                      {isVi ? 'Tải ảnh từ máy' : 'Upload photo'}
                    </Button>
                    {avatarUrl && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        icon={<Trash2 className="w-3.5 h-3.5 text-danger-600" />}
                        onClick={() => setAvatarUrl('')}
                      >
                        {isVi ? 'Xoá ảnh' : 'Remove'}
                      </Button>
                    )}
                  </div>
                  <p className="text-xs text-ink-400 mt-1.5">
                    {isVi
                      ? 'Hỗ trợ JPG, PNG, WebP (tự động căn vuông 192×192px) hoặc dán URL ảnh bên dưới.'
                      : 'JPG, PNG, or WebP (auto-cropped to 192×192px) or paste an external image URL below.'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className={labelClass}>{isVi ? 'Họ và tên hiển thị *' : 'Display Name *'}</label>
                  <input
                    type="text"
                    required
                    value={profileName}
                    onChange={(e) => setProfileName(e.target.value)}
                    placeholder="Alex Nguyen"
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className={labelClass}>{isVi ? 'Địa chỉ Email *' : 'Email Address *'}</label>
                  <input
                    type="email"
                    required
                    value={profileEmail}
                    onChange={(e) => setProfileEmail(e.target.value)}
                    placeholder="name@company.com"
                    className={inputClass}
                  />
                </div>
              </div>

              <div>
                <label className={labelClass}>{isVi ? 'URL ảnh đại diện (tuỳ chọn)' : 'Avatar Image URL (optional)'}</label>
                <input
                  type="text"
                  value={avatarUrl.startsWith('data:image/') ? '' : avatarUrl}
                  onChange={(e) => setAvatarUrl(e.target.value)}
                  placeholder={
                    avatarUrl.startsWith('data:image/')
                      ? isVi
                        ? '(Đang dùng ảnh tải lên từ thiết bị)'
                        : '(Using uploaded photo from device)'
                      : 'https://example.com/avatar.jpg'
                  }
                  className={inputClass}
                />
              </div>

              <div className="pt-1 flex items-center gap-3">
                <Button type="submit" variant="primary" loading={savingProfile}>
                  {isVi ? 'Lưu thông tin tài khoản' : 'Save Account Changes'}
                </Button>
              </div>
            </form>
          </Card>

          {/* Workspace Membership Summary */}
          <Card padding="lg" className="lg:col-span-4 h-fit">
            <CardHeader
              title={isVi ? 'Thông tin định danh' : 'Account Membership'}
              subtitle={isVi ? 'Quyền hạn và liên kết đăng nhập hiện tại' : 'Workspace scope and sign-in linkage'}
            />
            <div className="divide-y divide-ink-100 text-[13px]">
              <div className="py-2.5 flex items-center justify-between gap-2">
                <span className="text-ink-500">{isVi ? 'Cửa hàng' : 'Workspace'}</span>
                <span className="font-medium text-ink-900 truncate max-w-[170px]">
                  {user?.workspace_name || 'SRMS Workspace'}
                </span>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <span className="text-ink-500">{isVi ? 'Vai trò RBAC' : 'Assigned Role'}</span>
                <Badge variant="neutral" dot>
                  {roleName}
                </Badge>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <span className="text-ink-500">Google OAuth</span>
                {user?.google_linked ? (
                  <Badge variant="success" dot>
                    {isVi ? 'Đã liên kết Gmail' : 'Connected'}
                  </Badge>
                ) : (
                  <Badge variant="neutral">{isVi ? 'Chưa liên kết' : 'Email Auth'}</Badge>
                )}
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <span className="text-ink-500">Account ID</span>
                <span className="font-mono text-xs text-ink-700">#{user?.id}</span>
              </div>
              {user?.last_login_at && (
                <div className="py-2.5 flex items-center justify-between gap-2">
                  <span className="text-ink-500">{isVi ? 'Đăng nhập gần nhất' : 'Last Sign-In'}</span>
                  <span className="text-xs text-ink-600 tabular-nums">
                    {new Date(user.last_login_at).toLocaleDateString(isVi ? 'vi-VN' : 'en-US', {
                      month: 'short',
                      day: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
              )}
            </div>
          </Card>
        </div>
      )}

      {/* ==================== TAB 2: LANGUAGE & DISPLAY ==================== */}
      {tab === 'preferences' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-8 space-y-5">
            {/* 10-Language Selector Grid with Search */}
            <Card padding="lg">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                <div className="flex items-start gap-3">
                  <div className="w-8 h-8 rounded-md bg-ink-100 border border-ink-200 flex items-center justify-center flex-shrink-0">
                    <Globe className="w-4 h-4 text-ink-800" />
                  </div>
                  <div>
                    <h3 className="text-[15px] font-semibold text-ink-950">
                      {isVi ? 'Ngôn ngữ giao diện (10 ngôn ngữ quốc tế)' : 'Interface Language (10 Global Locales)'}
                    </h3>
                    <p className="text-xs text-ink-500 mt-0.5">
                      {isVi
                        ? 'Áp dụng tức thì trên toàn hệ thống mà không cần tải lại trang.'
                        : 'Switches navigation, pages, tables, statuses, and controls immediately.'}
                    </p>
                  </div>
                </div>

                <div className="relative sm:w-52">
                  <Search className="w-3.5 h-3.5 text-ink-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    value={langQuery}
                    onChange={(e) => setLangQuery(e.target.value)}
                    placeholder={isVi ? 'Tìm ngôn ngữ...' : 'Filter languages...'}
                    className="w-full h-8 pl-8 pr-3 rounded-md border border-ink-200 bg-ink-50 focus:bg-white text-xs text-ink-800 focus:outline-none focus:border-ink-400"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {languages
                  .filter((opt) => {
                    const q = langQuery.trim().toLowerCase();
                    if (!q) return true;
                    return (
                      opt.nativeName.toLowerCase().includes(q) ||
                      opt.englishName.toLowerCase().includes(q) ||
                      opt.code.toLowerCase().includes(q) ||
                      opt.region.toLowerCase().includes(q)
                    );
                  })
                  .map((opt) => {
                    const active = lang === opt.code;
                    return (
                      <button
                        key={opt.code}
                        type="button"
                        onClick={() => handleLanguageSelect(opt.code)}
                        className={`text-left p-3.5 rounded-lg border transition-all flex items-start justify-between gap-2.5 ${
                          active
                            ? 'border-ink-900 bg-ink-50/80 ring-1 ring-ink-900'
                            : 'border-ink-200 hover:border-ink-300 bg-white'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <LanguageFlag code={opt.code} />
                            <span
                              className={`font-mono text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                                active ? 'bg-ink-900 text-white' : 'bg-ink-100 text-ink-700 border border-ink-200'
                              }`}
                            >
                              {opt.tag}
                            </span>
                            <span className="text-[13px] font-semibold text-ink-950">{opt.nativeName}</span>
                            <span className="text-[11px] text-ink-400">· {opt.region}</span>
                          </div>
                          <p className="text-xs text-ink-500 mt-1 line-clamp-1">{opt.desc}</p>
                        </div>
                        {active && <CheckCircle2 className="w-4 h-4 text-ink-900 flex-shrink-0 mt-0.5" />}
                      </button>
                    );
                  })}
              </div>
            </Card>

            {/* Currency & Number Notation */}
            <Card padding="lg">
              <div className="flex items-start gap-3 mb-4">
                <div className="w-8 h-8 rounded-md bg-ink-100 border border-ink-200 flex items-center justify-center flex-shrink-0">
                  <Hash className="w-4 h-4 text-ink-800" />
                </div>
                <div>
                  <h3 className="text-[15px] font-semibold text-ink-950">
                    {isVi ? 'Định dạng số liệu tài chính' : 'Financial Number Formatting'}
                  </h3>
                  <p className="text-xs text-ink-500 mt-0.5">
                    {isVi
                      ? 'Chọn cách hiển thị doanh thu và lợi nhuận trên thẻ KPI và biểu đồ.'
                      : 'Choose how currency figures render across KPI strips and analytics charts.'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {[
                  {
                    id: 'compact' as NumberFormatMode,
                    sample: '₫24.8M',
                    title: isVi ? 'Rút gọn (Compact)' : 'Compact Notation',
                    desc: isVi
                      ? 'Gọn gàng, dễ quét nhanh xu hướng trên màn hình nhỏ.'
                      : 'Clean abbreviated values ideal for executive scanning.',
                  },
                  {
                    id: 'full' as NumberFormatMode,
                    sample: '₫24,850,000',
                    title: isVi ? 'Đầy đủ kế toán (Full)' : 'Full Accounting Precision',
                    desc: isVi
                      ? 'Hiển thị chính xác từng đồng cho đối soát sổ sách.'
                      : 'Exact integer figures for detailed ledger reconciliation.',
                  },
                ].map((opt) => {
                  const active = prefs.numberFormat === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => handleNumberFormatSelect(opt.id)}
                      className={`text-left p-4 rounded-lg border transition-all ${
                        active
                          ? 'border-ink-900 bg-ink-50/70 ring-1 ring-ink-900'
                          : 'border-ink-200 hover:border-ink-300 bg-white'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[13px] font-semibold text-ink-950">{opt.title}</span>
                        <span className="font-mono text-xs font-semibold text-ink-800 bg-ink-100 px-2 py-0.5 rounded border border-ink-200 tabular-nums">
                          {opt.sample}
                        </span>
                      </div>
                      <p className="text-xs text-ink-500 leading-relaxed">{opt.desc}</p>
                    </button>
                  );
                })}
              </div>
            </Card>
          </div>

          {/* Workspace Experience Defaults */}
          <Card padding="lg" className="lg:col-span-4 h-fit space-y-4">
            <CardHeader
              title={isVi ? 'Tuỳ chọn thao tác' : 'Workspace Defaults'}
              subtitle={isVi ? 'Lưu trên trình duyệt của bạn' : 'Persisted locally for this browser'}
            />

            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-ink-700 mb-2">
                <Calendar className="w-3.5 h-3.5 text-ink-400" />
                {isVi ? 'Chu kỳ biểu đồ mặc định' : 'Default Chart Horizon'}
              </label>
              <div className="grid grid-cols-3 bg-ink-100 p-0.5 rounded-md border border-ink-200/70">
                {(
                  [
                    { id: '7_days', label: isVi ? '7 ngày' : '7 Days' },
                    { id: '30_days', label: isVi ? '30 ngày' : '30 Days' },
                    { id: '90_days', label: isVi ? '90 ngày' : '90 Days' },
                  ] as { id: DefaultDateRange; label: string }[]
                ).map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => updatePrefs({ defaultRange: r.id })}
                    className={`py-1.5 text-xs font-medium rounded-[5px] transition-all ${
                      prefs.defaultRange === r.id
                        ? 'bg-white text-ink-950 shadow-btn-secondary font-semibold'
                        : 'text-ink-500 hover:text-ink-800'
                    }`}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="pt-3 border-t border-ink-100 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 text-[13px] font-medium text-ink-900">
                  <PanelLeftClose className="w-3.5 h-3.5 text-ink-500" />
                  {isVi ? 'Thu gọn Sidebar mặc định' : 'Compact Sidebar'}
                </div>
                <p className="text-xs text-ink-500 mt-0.5">
                  {isVi ? 'Mở rộng tối đa diện tích bảng dữ liệu.' : 'Maximize horizontal space for wide tables.'}
                </p>
              </div>
              <Toggle
                on={prefs.compactSidebar}
                onChange={() => updatePrefs({ compactSidebar: !prefs.compactSidebar })}
              />
            </div>
          </Card>
        </div>
      )}

      {/* ==================== TAB 3: SECURITY & PASSWORD ==================== */}
      {tab === 'security' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <Card padding="lg" className="lg:col-span-7">
            <CardHeader
              title={isVi ? 'Đổi mật khẩu đăng nhập' : 'Change Account Password'}
              subtitle={
                isVi
                  ? 'Sử dụng mật khẩu tối thiểu 6 ký tự. Mật khẩu được băm một chiều chuẩn bcrypt.'
                  : 'Passwords are encrypted with 12-round bcrypt hashing.'
              }
            />
            <form onSubmit={handleUpdatePassword} className="space-y-4 max-w-md">
              <div>
                <label className={labelClass}>{isVi ? 'Mật khẩu hiện tại *' : 'Current Password *'}</label>
                <div className="relative">
                  <input
                    type={showCurrentPass ? 'text' : 'password'}
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="••••••••"
                    className={inputClass}
                  />
                  <button
                    type="button"
                    onClick={() => setShowCurrentPass(!showCurrentPass)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700"
                  >
                    {showCurrentPass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label className={labelClass}>{isVi ? 'Mật khẩu mới *' : 'New Password *'}</label>
                <div className="relative">
                  <input
                    type={showNewPass ? 'text' : 'password'}
                    required
                    minLength={6}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder={isVi ? 'Tối thiểu 6 ký tự' : 'Minimum 6 characters'}
                    className={inputClass}
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPass(!showNewPass)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700"
                  >
                    {showNewPass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label className={labelClass}>{isVi ? 'Xác nhận mật khẩu mới *' : 'Confirm New Password *'}</label>
                <input
                  type="password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="••••••••"
                  className={inputClass}
                />
              </div>

              <div className="p-3 rounded-md bg-ink-50 border border-ink-200/80 text-xs text-ink-600 space-y-1">
                <div className="flex items-center gap-2">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      newPassword.length >= 6 ? 'bg-success-600' : 'bg-ink-300'
                    }`}
                  />
                  <span>{isVi ? 'Độ dài tối thiểu 6 ký tự' : 'At least 6 characters long'}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      newPassword && newPassword === confirmPassword ? 'bg-success-600' : 'bg-ink-300'
                    }`}
                  />
                  <span>{isVi ? 'Mật khẩu xác nhận trùng khớp' : 'Confirmation matches new password'}</span>
                </div>
              </div>

              <Button type="submit" variant="primary" loading={updatingPassword}>
                {isVi ? 'Cập nhật mật khẩu' : 'Update Password'}
              </Button>
            </form>
          </Card>

          <Card padding="lg" className="lg:col-span-5 h-fit space-y-4">
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 text-success-600 mt-0.5 flex-shrink-0" />
              <div>
                <h3 className="text-[14px] font-semibold text-ink-950">
                  {isVi ? 'Phiên đăng nhập & Kiểm soát truy cập' : 'Active Session & Access Control'}
                </h3>
                <p className="text-xs text-ink-500 mt-0.5 leading-relaxed">
                  {isVi
                    ? `Tài khoản của bạn đang hoạt động với quyền "${roleName}". Mọi yêu cầu API đều được kiểm tra chéo theo workspace_id và danh sách thu hồi JWT.`
                    : `Signed in under the "${roleName}" security group. Every request is isolated by workspace_id and revocable JWT jti claims.`}
                </p>
              </div>
            </div>

            <div className="pt-3 border-t border-ink-100">
              <Button
                variant="secondary"
                size="md"
                icon={<LogOut className="w-3.5 h-3.5 text-danger-600" />}
                onClick={async () => {
                  try {
                    await api.post('/logout');
                  } catch {
                    // ignore
                  } finally {
                    localStorage.removeItem('token');
                    localStorage.removeItem('user');
                    navigate?.('login');
                  }
                }}
              >
                {isVi ? 'Đăng xuất khỏi thiết bị này' : 'Revoke Token & Sign Out'}
              </Button>
            </div>
          </Card>
        </div>
      )}

      {/* ==================== TAB 4: STORE & WORKSPACE (ADMIN) ==================== */}
      {isAdmin && tab === 'workspace' && (
        <Card padding="lg">
          {loadingWs ? (
            <div className="py-12 flex items-center justify-center gap-2 text-xs text-ink-500">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Loading workspace parameters...</span>
            </div>
          ) : (
            <>
              <CardHeader
                title={isVi ? 'Thông tin Cửa hàng & Định mức Tồn kho' : 'Store Identity & Inventory Defaults'}
                subtitle={
                  isVi
                    ? 'Áp dụng chung cho toàn bộ nhân sự trong không gian làm việc này.'
                    : 'Shared across all team members inside this workspace.'
                }
              />
              <form onSubmit={handleSaveGeneral}>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-2xl">
                  <div>
                    <label className={labelClass}>
                      {isVi ? 'Tên Cửa hàng / Workspace *' : 'Store / Workspace Name *'}
                    </label>
                    <input
                      type="text"
                      value={generalForm.companyName}
                      onChange={(e) => setGeneralForm((p) => ({ ...p, companyName: e.target.value }))}
                      className={inputClass}
                      required
                    />
                  </div>
                  <div>
                    <label className={labelClass}>{isVi ? 'Đơn vị tiền tệ báo cáo' : 'Reporting Currency'}</label>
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
                    <label className={labelClass}>
                      {isVi ? 'Ngưỡng cảnh báo nhập hàng mặc định (SKU)' : 'Default Reorder Threshold (Units)'}
                    </label>
                    <input
                      type="number"
                      min={1}
                      value={generalForm.defaultReorderLevel}
                      onChange={(e) =>
                        setGeneralForm((p) => ({ ...p, defaultReorderLevel: Number(e.target.value) || 10 }))
                      }
                      className={inputClass}
                    />
                  </div>
                  <div>
                    <label className={labelClass}>
                      {isVi ? 'Thời gian chờ nhà cung cấp (Ngày)' : 'Supplier Lead Time (Days)'}
                    </label>
                    <input
                      type="number"
                      min={1}
                      value={generalForm.supplierLeadTimeDays}
                      onChange={(e) =>
                        setGeneralForm((p) => ({ ...p, supplierLeadTimeDays: Number(e.target.value) || 7 }))
                      }
                      className={inputClass}
                    />
                  </div>
                  <div>
                    <label className={labelClass}>{isVi ? 'Múi giờ' : 'Timezone'}</label>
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
                    <label className={labelClass}>{isVi ? 'Định dạng ngày' : 'Date Format'}</label>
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
                <div className="mt-5">
                  <Button type="submit" variant="primary" loading={savingWs}>
                    {isVi ? 'Lưu cấu hình cửa hàng' : 'Save Workspace Settings'}
                  </Button>
                </div>
              </form>
            </>
          )}
        </Card>
      )}

      {/* ==================== TAB 5: CHANNELS & ALERTS (ADMIN) ==================== */}
      {isAdmin && tab === 'channels' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {Object.entries(settings.channels).map(([name, cfg]) => (
              <Card key={name} padding="md">
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-md bg-ink-100 border border-ink-200 flex items-center justify-center">
                      <Store className="w-4 h-4 text-ink-800" />
                    </div>
                    <div>
                      <div className="text-[14px] font-semibold text-ink-950">{name}</div>
                      <div className="text-xs text-ink-500">
                        {isVi ? 'Phí sàn ước tính:' : 'Fallback fee rate:'} {cfg.defaultFeePercent}%
                      </div>
                    </div>
                  </div>
                  <Badge variant={cfg.enabled ? 'success' : 'neutral'} dot>
                    {cfg.enabled ? (isVi ? 'Đang bật' : 'Active') : isVi ? 'Tắt' : 'Disabled'}
                  </Badge>
                </div>
                <div className="flex items-end gap-3">
                  <div className="flex-1">
                    <label className="block text-[11px] font-medium text-ink-500 mb-1">
                      {isVi ? 'Phí sàn mặc định khi file thiếu cột phí (%)' : 'Default Platform Fee (%)'}
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      min="0"
                      max="50"
                      value={cfg.defaultFeePercent}
                      onChange={(e) => updateChannel(name, { defaultFeePercent: parseFloat(e.target.value) || 0 })}
                      className="w-full h-8 px-2.5 rounded-md border border-ink-200 text-xs tabular-nums"
                    />
                  </div>
                  <Button
                    variant={cfg.enabled ? 'secondary' : 'primary'}
                    size="sm"
                    onClick={() => updateChannel(name, { enabled: !cfg.enabled })}
                  >
                    {cfg.enabled ? (isVi ? 'Tắt kênh' : 'Disable') : isVi ? 'Kích hoạt' : 'Enable'}
                  </Button>
                </div>
              </Card>
            ))}
          </div>

          <Card padding="lg">
            <CardHeader
              title={isVi ? 'Quy tắc cảnh báo tự động' : 'Automated Alert Triggers'}
              subtitle={
                isVi
                  ? 'Bật/tắt các cảnh báo sinh tự động vào biểu tượng chuông trên thanh công cụ.'
                  : 'Configure which operational events generate workspace notifications.'
              }
            />
            <div className="divide-y divide-ink-100 max-w-2xl">
              {[
                {
                  key: 'lowStock' as const,
                  label: isVi ? 'Cảnh báo sắp hết hàng (Low Stock)' : 'Low Stock & Stockout Alerts',
                  desc: isVi
                    ? 'Thông báo ngay khi tồn kho SKU chạm hoặc thấp hơn ngưỡng đặt hàng lại.'
                    : 'Trigger alert when an active SKU drops to or below its reorder level.',
                },
                {
                  key: 'aiRecs' as const,
                  label: isVi ? 'Đề xuất tối ưu biên lãi & xả kho' : 'Optimization Scan Alerts',
                  desc: isVi
                    ? 'Thông báo khi phát hiện cơ hội điều chỉnh giá hoặc xả hàng chậm luân chuyển.'
                    : 'Notify managers when new pricing, restock, or clearance actions are generated.',
                },
                {
                  key: 'atRiskCustomers' as const,
                  label: isVi ? 'Cảnh báo khách VIP có nguy cơ rời bỏ' : 'VIP At-Risk Churn Alerts',
                  desc: isVi
                    ? 'Báo động khi khách hàng chi tiêu cao rơi vào nhóm At-Risk RFM.'
                    : 'Alert when high-LTV buyers slip into the At-Risk RFM cohort.',
                },
                {
                  key: 'revenueSummary' as const,
                  label: isVi ? 'Tổng hợp doanh thu ngày' : 'Daily Revenue Digest',
                  desc: isVi
                    ? 'Theo dõi cột mốc lợi nhuận ròng và lượng đơn hoàn tất mỗi ngày.'
                    : 'Track daily completed revenue and net profit milestones.',
                },
                {
                  key: 'weeklyReport' as const,
                  label: isVi ? 'Báo cáo hiệu suất hàng tuần' : 'Weekly Performance Snapshot',
                  desc: isVi
                    ? 'Tổng hợp tăng trưởng tuần vào sáng thứ Hai.'
                    : 'Compile week-over-week margin performance summary.',
                },
              ].map((item) => (
                <div key={item.key} className="flex items-center justify-between gap-4 py-3">
                  <div>
                    <div className="text-[13px] font-medium text-ink-900">{item.label}</div>
                    <div className="text-xs text-ink-500 mt-0.5">{item.desc}</div>
                  </div>
                  <Toggle on={settings.notifications[item.key]} onChange={() => toggleNotif(item.key, item.label)} />
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      {/* ==================== TAB 6: VIETQR & INTEGRATIONS (ADMIN) ==================== */}
      {isAdmin && tab === 'integrations' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card padding="lg">
              <CardHeader
                title={isVi ? 'Tài khoản nhận tiền VietQR' : 'VietQR Settlement Account'}
                subtitle={
                  isVi
                    ? 'Tự động sinh mã QR chuyển khoản đúng số tiền trong chi tiết đơn hàng POS.'
                    : 'Generates dynamic payment QR codes inside POS Order Details.'
                }
              />
              <div className="space-y-3">
                <div>
                  <label className={labelClass}>{isVi ? 'Ngân hàng' : 'Bank'}</label>
                  <select
                    value={paymentForm.bankBin}
                    onChange={(e) => {
                      const b = VIETQR_BANKS.find((x) => x.bin === e.target.value);
                      setPaymentForm((p) => ({ ...p, bankBin: e.target.value, bankName: b?.name || p.bankName }));
                    }}
                    className={inputClass}
                  >
                    {VIETQR_BANKS.map((b) => (
                      <option key={b.bin} value={b.bin}>
                        {b.name} ({b.bin})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={labelClass}>{isVi ? 'Số tài khoản' : 'Account Number'}</label>
                  <input
                    type="text"
                    value={paymentForm.accountNo}
                    onChange={(e) => setPaymentForm((p) => ({ ...p, accountNo: e.target.value }))}
                    className={`${inputClass} font-mono`}
                    placeholder="0987654321"
                  />
                </div>
                <div>
                  <label className={labelClass}>{isVi ? 'Tên chủ tài khoản (không dấu)' : 'Account Holder Name'}</label>
                  <input
                    type="text"
                    value={paymentForm.accountName}
                    onChange={(e) => setPaymentForm((p) => ({ ...p, accountName: e.target.value.toUpperCase() }))}
                    className={inputClass}
                    placeholder="NGUYEN VAN A"
                  />
                </div>
                <div className="pt-1">
                  <Button
                    variant="primary"
                    loading={savingWs}
                    onClick={() =>
                      persistToBackend(
                        { ...settings, payment: paymentForm },
                        isVi ? 'Đã lưu tài khoản VietQR.' : 'VietQR settlement account saved.',
                      )
                    }
                  >
                    {isVi ? 'Lưu cấu hình VietQR' : 'Save VietQR Account'}
                  </Button>
                </div>
              </div>
            </Card>

            <Card padding="lg">
              <CardHeader
                title={isVi ? 'Kết nối Gemini LLM & Cảnh báo Telegram' : 'Gemini LLM & Telegram Alerts'}
                subtitle={
                  isVi
                    ? 'Khoá API được che dấu (masked) an toàn sau khi lưu xuống cơ sở dữ liệu.'
                    : 'Secrets are masked at rest and never exposed in plaintext responses.'
                }
              />
              <div className="space-y-3">
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-xs font-medium text-ink-700">Google Gemini API Key (Optional)</label>
                    {integrationsForm.geminiApiKeyConfigured && (
                      <Badge variant="success" dot>{isVi ? 'Đã cấu hình' : 'Configured'}</Badge>
                    )}
                  </div>
                  <input
                    type="password"
                    value={integrationsForm.geminiApiKey || ''}
                    onChange={(e) => setIntegrationsForm((p) => ({ ...p, geminiApiKey: e.target.value }))}
                    className={inputClass}
                    placeholder={
                      integrationsForm.geminiApiKeyConfigured
                        ? isVi
                          ? 'Đã lưu an toàn — nhập khoá mới để thay thế'
                          : 'Stored securely — enter new key to replace'
                        : isVi
                        ? 'Để trống nếu dùng bộ phân tích SQL nội bộ'
                        : 'Leave blank to use built-in SQL Ledger Engine'
                    }
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-xs font-medium text-ink-700">Telegram Bot Token</label>
                    {integrationsForm.telegramBotTokenConfigured && (
                      <Badge variant="success" dot>{isVi ? 'Đã cấu hình' : 'Configured'}</Badge>
                    )}
                  </div>
                  <input
                    type="password"
                    value={integrationsForm.telegramBotToken || ''}
                    onChange={(e) => setIntegrationsForm((p) => ({ ...p, telegramBotToken: e.target.value }))}
                    className={inputClass}
                    placeholder={
                      integrationsForm.telegramBotTokenConfigured
                        ? isVi
                          ? 'Đã lưu an toàn — nhập token mới để thay thế'
                          : 'Stored securely — enter new token to replace'
                        : '123456:ABC-DEF...'
                    }
                  />
                </div>
                <div>
                  <label className={labelClass}>Telegram Chat ID</label>
                  <input
                    type="text"
                    value={integrationsForm.telegramChatId}
                    onChange={(e) => setIntegrationsForm((p) => ({ ...p, telegramChatId: e.target.value }))}
                    className={`${inputClass} font-mono`}
                    placeholder="-1001234567890"
                  />
                </div>
                <div className="flex items-center gap-2 flex-wrap pt-1">
                  <Button
                    variant="primary"
                    loading={savingWs}
                    onClick={() =>
                      persistToBackend(
                        { ...settings, integrations: integrationsForm },
                        isVi ? 'Đã lưu khoá tích hợp.' : 'Integration keys saved.',
                      )
                    }
                  >
                    {isVi ? 'Lưu tích hợp' : 'Save Integrations'}
                  </Button>
                  <Button
                    variant="secondary"
                    loading={testingTg}
                    onClick={async () => {
                      setTestingTg(true);
                      try {
                        const res = await api.post('/settings/test-telegram');
                        addToast?.({ type: 'success', title: 'Telegram', message: res.data.message });
                      } catch (err: any) {
                        addToast?.({
                          type: 'error',
                          title: 'Telegram Error',
                          message: err.response?.data?.detail || 'Check Bot Token and Chat ID.',
                        });
                      } finally {
                        setTestingTg(false);
                      }
                    }}
                  >
                    {isVi ? 'Gửi tin thử nghiệm' : 'Test Telegram'}
                  </Button>
                </div>
              </div>
            </Card>
          </div>

          <Card padding="lg">
            <div className="flex items-center gap-2.5 mb-4">
              <Database className="w-4 h-4 text-ink-700" />
              <div>
                <h3 className="text-[14px] font-semibold text-ink-950">
                  {isVi ? 'Số liệu bản ghi Workspace (MySQL trực tiếp)' : 'Workspace Database Telemetry'}
                </h3>
                <p className="text-xs text-ink-500">
                  {isVi
                    ? 'Tổng số bản ghi thuộc cửa hàng hiện tại trong cơ sở dữ liệu.'
                    : 'Live row counts scoped to your current multi-tenant workspace.'}
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 max-w-4xl tabular-nums">
              {[
                {
                  label: isVi ? 'Sản phẩm danh mục' : 'Catalog SKUs',
                  value: telemetry.products_count,
                  max: Math.max(200, telemetry.products_count),
                },
                {
                  label: isVi ? 'Tổng đơn hàng lịch sử' : 'Total Orders',
                  value: telemetry.orders_total,
                  max: Math.max(2000, telemetry.orders_total),
                },
                {
                  label: isVi ? 'Đơn hàng trong tháng' : 'Orders This Month',
                  value: telemetry.orders_this_month,
                  max: Math.max(500, telemetry.orders_this_month),
                },
                {
                  label: isVi ? 'Hồ sơ khách hàng RFM' : 'Customer Profiles',
                  value: telemetry.customers_count,
                  max: Math.max(500, telemetry.customers_count),
                },
                {
                  label: isVi ? 'Đề xuất tối ưu đã ghi nhận' : 'Logged Recommendations',
                  value: telemetry.recommendations_count,
                  max: Math.max(100, telemetry.recommendations_count),
                },
                {
                  label: isVi ? 'Tài khoản nhân sự' : 'Team Accounts',
                  value: telemetry.users_count,
                  max: Math.max(15, telemetry.users_count),
                },
              ].map((u) => (
                <div key={u.label} className="p-3 rounded-md border border-ink-200 bg-ink-50/40">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-xs text-ink-600">{u.label}</span>
                    <span className="text-xs font-semibold text-ink-950">{u.value.toLocaleString()}</span>
                  </div>
                  <Progress value={u.value} max={u.max} color="bg-ink-900" />
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
