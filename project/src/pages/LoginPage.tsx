import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { TrendingUp, BarChart3, Sparkles, Shield, ArrowRight, Store, Play } from 'lucide-react';
import api from '@/services/api';

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: {
              theme?: 'outline' | 'filled_blue' | 'filled_black';
              size?: 'large' | 'medium' | 'small';
              shape?: 'rectangular' | 'pill' | 'circle' | 'square';
              text?: 'signin_with' | 'signup_with' | 'continue_with' | 'signin';
              width?: number;
            }
          ) => void;
        };
      };
    };
  }
}

const DEMO_ROLES = [
  { id: 'admin', label: 'Admin' },
  { id: 'director', label: 'Director' },
  { id: 'manager', label: 'Manager' },
  { id: 'staff', label: 'Staff' },
  { id: 'customer_service', label: 'CS' },
];

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('admin@srms.com');
  const [password, setPassword] = useState('password');
  const [storeName, setStoreName] = useState('');
  const [fullName, setFullName] = useState('');
  const [seedSample, setSeedSample] = useState(true);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleConfig, setGoogleConfig] = useState<{ enabled: boolean; client_id: string }>({
    enabled: false,
    client_id: '',
  });
  const [googleScriptReady, setGoogleScriptReady] = useState(false);
  const [demoLoading, setDemoLoading] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [infoMsg, setInfoMsg] = useState('');

  const googleBtnRef = useRef<HTMLDivElement | null>(null);
  const modeRef = useRef(mode);
  const storeNameRef = useRef(storeName);
  const seedSampleRef = useRef(seedSample);

  useEffect(() => {
    modeRef.current = mode;
    storeNameRef.current = storeName;
    seedSampleRef.current = seedSample;
  }, [mode, storeName, seedSample]);

  useEffect(() => {
    let active = true;
    api
      .get('/auth/google/config')
      .then((res) => {
        if (!active) return;
        const enabled = Boolean(res.data?.enabled && res.data?.client_id);
        setGoogleConfig({ enabled, client_id: res.data?.client_id || '' });
        if (!enabled) return;

        if (window.google?.accounts?.id) {
          setGoogleScriptReady(true);
          return;
        }
        const existing = document.getElementById('google-gsi-script') as HTMLScriptElement | null;
        if (existing) {
          existing.addEventListener('load', () => active && setGoogleScriptReady(true));
          return;
        }
        const script = document.createElement('script');
        script.id = 'google-gsi-script';
        script.src = 'https://accounts.google.com/gsi/client';
        script.async = true;
        script.defer = true;
        script.onload = () => {
          if (active) setGoogleScriptReady(true);
        };
        document.head.appendChild(script);
      })
      .catch(() => {
        // Silently degrade if Google config endpoint is unavailable
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!googleConfig.enabled || !googleConfig.client_id || !googleScriptReady || !googleBtnRef.current) {
      return;
    }
    const gId = window.google?.accounts?.id;
    if (!gId) return;

    gId.initialize({
      client_id: googleConfig.client_id,
      callback: async (response: { credential?: string }) => {
        if (!response?.credential) {
          setErrorMsg('Không nhận được mã xác thực từ Google.');
          return;
        }
        setErrorMsg('');
        setInfoMsg('');
        setGoogleLoading(true);
        try {
          const res = await api.post('/auth/google', {
            credential: response.credential,
            store_name: modeRef.current === 'register' ? storeNameRef.current.trim() || undefined : undefined,
            seed_sample_data: seedSampleRef.current,
          });
          saveSessionAndProceed(res.data);
        } catch (err: any) {
          setErrorMsg(err.response?.data?.detail || 'Không thể đăng nhập bằng Google.');
        } finally {
          setGoogleLoading(false);
        }
      },
    });

    googleBtnRef.current.innerHTML = '';
    const containerWidth = Math.min(400, Math.max(240, googleBtnRef.current.offsetWidth || 380));
    gId.renderButton(googleBtnRef.current, {
      theme: 'outline',
      size: 'large',
      shape: 'rectangular',
      text: mode === 'register' ? 'signup_with' : 'continue_with',
      width: containerWidth,
    });
  }, [googleConfig, googleScriptReady, mode]);

  const inputClass =
    'w-full h-10 px-3.5 rounded-lg border border-ink-200 bg-white text-sm text-ink-800 focus:outline-none focus:border-brand-500 transition-colors';

  const saveSessionAndProceed = (data: any) => {
    localStorage.setItem('token', data.token);
    localStorage.setItem('user', JSON.stringify(data.user));
    onSuccess();
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setLoading(true);
    try {
      const res = await api.post('/login', { email, password });
      saveSessionAndProceed(res.data);
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || err.response?.data?.message || 'Sai tài khoản hoặc mật khẩu.');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    if (!storeName.trim() || !fullName.trim() || !email.trim() || password.length < 6) {
      setErrorMsg('Vui lòng nhập đầy đủ thông tin (mật khẩu tối thiểu 6 ký tự).');
      return;
    }
    setLoading(true);
    try {
      const res = await api.post('/register', {
        store_name: storeName.trim(),
        name: fullName.trim(),
        email: email.trim(),
        password,
        seed_sample_data: seedSample,
      });
      saveSessionAndProceed(res.data);
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || err.response?.data?.message || 'Không thể tạo cửa hàng mới.');
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async (role: string) => {
    setErrorMsg('');
    setDemoLoading(role);
    try {
      const res = await api.post('/demo-login', { role });
      saveSessionAndProceed(res.data);
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || 'Không thể đăng nhập chế độ Demo.');
    } finally {
      setDemoLoading(null);
    }
  };

  return (
    <div className="min-h-screen flex">
      {/* Left brand panel */}
      <div className="hidden lg:flex lg:w-2/5 xl:w-1/2 bg-gradient-to-br from-brand-800 via-brand-700 to-brand-950 relative overflow-hidden">
        <div
          className="absolute inset-0 opacity-10"
          style={{
            backgroundImage:
              'radial-gradient(circle at 20% 80%, white 1px, transparent 1px), radial-gradient(circle at 80% 20%, white 1px, transparent 1px)',
            backgroundSize: '40px 40px',
          }}
        />
        <div className="relative z-10 flex flex-col justify-between p-12 text-white">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center">
              <TrendingUp className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="text-lg font-bold font-display tracking-tight">SRMS</div>
              <div className="text-xs text-brand-200">Omnichannel Revenue Intelligence</div>
            </div>
          </div>

          <div className="max-w-md">
            <h1 className="text-3xl xl:text-4xl font-bold font-display tracking-tight mb-4 leading-tight">
              Uncover real net profit across Shopee, TikTok Shop & POS.
            </h1>
            <p className="text-brand-100 text-base leading-relaxed mb-8">
              Import order spreadsheets in 1 click, strip away hidden platform fees, track RFM VIP retention, and chat with your AI Business Copilot.
            </p>
            <div className="space-y-4">
              {[
                { icon: BarChart3, title: 'True Net Profit Waterfall', desc: 'See exact profit after COGS, vouchers, platform & affiliate fees' },
                { icon: Sparkles, title: 'Closed-Loop AI & Copilot', desc: 'Auto-detect stockouts, dead-stock & bleeding orders in real time' },
                { icon: Shield, title: 'Multi-Tenant & 5-Role RBAC', desc: 'Isolated workspaces with strict role permissions & audit logs' },
              ].map((f) => (
                <div key={f.title} className="flex items-start gap-3">
                  <div className="w-9 h-9 rounded-lg bg-white/10 backdrop-blur flex items-center justify-center flex-shrink-0">
                    <f.icon className="w-4 h-4 text-white" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold">{f.title}</div>
                    <div className="text-sm text-brand-200">{f.desc}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="text-xs text-brand-200">© 2026 SRMS Platform · FastAPI + React</div>
        </div>
      </div>

      {/* Right auth panel */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12 bg-canvas">
        <div className="w-full max-w-md">
          <div className="lg:hidden flex items-center gap-2.5 mb-6">
            <div className="w-9 h-9 rounded-lg bg-brand-600 flex items-center justify-center">
              <TrendingUp className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="text-base font-bold text-ink-900 font-display">SRMS</div>
              <div className="text-[10px] text-ink-400">Smart Revenue Management</div>
            </div>
          </div>

          {/* Mode Tabs */}
          <div className="grid grid-cols-2 bg-ink-100 p-1 rounded-xl mb-6">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setErrorMsg('');
              }}
              className={`py-2 text-xs font-semibold rounded-lg transition-all ${
                mode === 'login' ? 'bg-white text-ink-900 shadow-sm' : 'text-ink-500 hover:text-ink-800'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setErrorMsg('');
                setEmail('');
                setPassword('');
              }}
              className={`py-2 text-xs font-semibold rounded-lg transition-all flex items-center justify-center gap-1.5 ${
                mode === 'register' ? 'bg-white text-brand-700 shadow-sm' : 'text-ink-500 hover:text-ink-800'
              }`}
            >
              <Store className="w-3.5 h-3.5" />
              Create Store (Free)
            </button>
          </div>

          {errorMsg && (
            <div className="mb-4 p-3 rounded-lg bg-danger-50 border border-danger-200 text-xs text-danger-700 font-medium">
              {errorMsg}
            </div>
          )}

          {infoMsg && (
            <div className="mb-4 p-3 rounded-lg bg-brand-50 border border-brand-200 text-xs text-brand-700 font-medium">
              {infoMsg}
            </div>
          )}

          {mode === 'login' ? (
            <>
              <h2 className="text-xl font-bold text-ink-900 mb-1">Welcome back</h2>
              <p className="text-sm text-ink-500 mb-5">Sign in to your SRMS workspace</p>

              <form onSubmit={handleLogin} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1.5">Email</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className={inputClass}
                    placeholder="you@company.com"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1.5">Password</label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className={inputClass}
                    placeholder="••••••••"
                    required
                  />
                </div>
                <Button
                  variant="primary"
                  size="lg"
                  className="w-full"
                  loading={loading}
                  icon={<ArrowRight className="w-4 h-4" />}
                  type="submit"
                >
                  Sign In
                </Button>
              </form>
            </>
          ) : (
            <>
              <h2 className="text-xl font-bold text-ink-900 mb-1">Create your store workspace</h2>
              <p className="text-sm text-ink-500 mb-5">Launch an isolated SRMS workspace for free in seconds</p>

              <form onSubmit={handleRegister} className="space-y-3.5">
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1">Store / Shop Name *</label>
                  <input
                    type="text"
                    value={storeName}
                    onChange={(e) => setStoreName(e.target.value)}
                    className={inputClass}
                    placeholder="VD: Minh Anh Fashion Official"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1">Your Full Name *</label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className={inputClass}
                    placeholder="Nguyễn Minh Anh"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1">Work Email *</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className={inputClass}
                    placeholder="owner@myshop.vn"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-500 mb-1">Password (min 6 chars) *</label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className={inputClass}
                    placeholder="••••••••"
                    required
                  />
                </div>
                <label className="flex items-center gap-2 text-xs text-ink-600 cursor-pointer pt-1">
                  <input
                    type="checkbox"
                    checked={seedSample}
                    onChange={(e) => setSeedSample(e.target.checked)}
                    className="rounded border-ink-300 text-brand-600 focus:ring-brand-500"
                  />
                  Khởi tạo sẵn sản phẩm & đơn Shopee mẫu để trải nghiệm ngay
                </label>
                <Button
                  variant="primary"
                  size="lg"
                  className="w-full"
                  loading={loading}
                  icon={<Store className="w-4 h-4" />}
                  type="submit"
                >
                  Launch Free Workspace
                </Button>
              </form>
            </>
          )}

          {/* Google Sign-In / Sign-Up */}
          <div className="mt-5">
            <div className="relative flex items-center justify-center my-4">
              <div className="border-t border-ink-200 w-full" />
              <span className="bg-canvas px-3 text-[11px] font-medium text-ink-400 whitespace-nowrap">
                or continue with Gmail
              </span>
              <div className="border-t border-ink-200 w-full" />
            </div>

            {googleConfig.enabled ? (
              <div className="w-full flex flex-col items-center">
                <div
                  ref={googleBtnRef}
                  className={`w-full flex justify-center min-h-[42px] ${googleLoading ? 'opacity-60 pointer-events-none' : ''}`}
                />
                {googleLoading && (
                  <span className="mt-1.5 text-xs text-ink-500">Đang xác thực tài khoản Gmail...</span>
                )}
              </div>
            ) : (
              <button
                type="button"
                onClick={() =>
                  setInfoMsg(
                    'Đăng nhập Gmail cần cấu hình biến môi trường GOOGLE_CLIENT_ID trên backend (.env hoặc Render). Không lưu key vào Git.'
                  )
                }
                className="w-full h-10 px-4 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-sm font-medium text-ink-700 flex items-center justify-center gap-2.5 transition-colors"
              >
                <svg className="w-4 h-4" viewBox="0 0 24 24" aria-hidden="true">
                  <path
                    fill="#4285F4"
                    d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.08 3.56-5.15 3.56-8.65z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3c-1.07.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.1A12 12 0 0 0 12 24z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.38-2.29V6.61H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.39l4-3.1z"
                  />
                  <path
                    fill="#EA4335"
                    d="M12 4.76c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61l4 3.1C6.23 6.87 8.88 4.76 12 4.76z"
                  />
                </svg>
                {mode === 'register' ? 'Sign up with Google (Gmail)' : 'Continue with Google (Gmail)'}
              </button>
            )}
          </div>

          {/* 1-Click Demo Sandbox */}
          <div className="mt-6 pt-5 border-t border-ink-200">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-600 mb-2.5">
              <Play className="w-3.5 h-3.5 text-brand-600" />
              1-Click Demo Sandbox (Try any RBAC role instantly)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {DEMO_ROLES.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  disabled={demoLoading !== null}
                  onClick={() => handleDemoLogin(r.id)}
                  className="px-3 py-1.5 rounded-lg border border-ink-200 bg-white hover:border-brand-400 hover:bg-brand-50/50 text-xs font-medium text-ink-700 transition-colors disabled:opacity-50"
                >
                  {demoLoading === r.id ? 'Loading...' : r.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
