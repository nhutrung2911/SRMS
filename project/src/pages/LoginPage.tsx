import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Layers, ArrowRight, Store, ChevronDown, Check } from 'lucide-react';
import api from '@/services/api';
import { useI18n } from '@/lib/i18n';
import { LanguageFlag } from '@/components/ui/LanguageFlag';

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
            },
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
  { id: 'customer_service', label: 'Support' },
];

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const { lang, languages, currentLanguageMeta, setLang, tx } = useI18n();
  const [langMenuOpen, setLangMenuOpen] = useState(false);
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
          setErrorMsg('Did not receive an authentication credential from Google.');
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
          setErrorMsg(err.response?.data?.detail || 'Google authentication failed. Please try again.');
        } finally {
          setGoogleLoading(false);
        }
      },
    });

    googleBtnRef.current.innerHTML = '';
    const containerWidth = Math.min(380, Math.max(240, googleBtnRef.current.offsetWidth || 360));
    gId.renderButton(googleBtnRef.current, {
      theme: 'outline',
      size: 'large',
      shape: 'rectangular',
      text: mode === 'register' ? 'signup_with' : 'continue_with',
      width: containerWidth,
    });
  }, [googleConfig, googleScriptReady, mode]);

  const inputClass =
    'w-full h-9 px-3 rounded-md border border-ink-200 bg-white text-[13px] text-ink-900 placeholder:text-ink-400 shadow-[0_1px_1px_rgba(9,9,11,0.02)] focus:outline-none focus:border-ink-500 focus:ring-2 focus:ring-ink-900/5 transition-all';

  const saveSessionAndProceed = (data: any) => {
    localStorage.setItem('token', data.token);
    localStorage.setItem('user', JSON.stringify(data.user));
    onSuccess();
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');
    setLoading(true);
    try {
      const res = await api.post('/login', { email, password });
      saveSessionAndProceed(res.data);
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || err.response?.data?.message || 'Invalid email or password.');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setInfoMsg('');
    if (!storeName.trim() || !fullName.trim() || !email.trim() || password.length < 6) {
      setErrorMsg('Please complete all required fields (password must be at least 6 characters).');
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
      setErrorMsg(err.response?.data?.detail || err.response?.data?.message || 'Unable to create workspace.');
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async (role: string) => {
    setErrorMsg('');
    setInfoMsg('');
    setDemoLoading(role);
    try {
      const res = await api.post('/demo-login', { role });
      saveSessionAndProceed(res.data);
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || 'Unable to launch sandbox session.');
    } finally {
      setDemoLoading(null);
    }
  };

  return (
    <div className="min-h-screen bg-canvas relative flex flex-col justify-between px-4 py-8 sm:py-12">
      {/* Subtle architectural ledger grid background */}
      <div
        className="pointer-events-none fixed inset-0"
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(24, 24, 27, 0.03) 1px, transparent 1px), linear-gradient(to bottom, rgba(24, 24, 27, 0.03) 1px, transparent 1px)',
          backgroundSize: '36px 36px',
          maskImage: 'radial-gradient(ellipse 70% 60% at 50% 40%, black 35%, transparent 100%)',
          WebkitMaskImage: 'radial-gradient(ellipse 70% 60% at 50% 40%, black 35%, transparent 100%)',
        }}
      />

      <div className="relative z-10 w-full max-w-[400px] mx-auto my-auto">
        {/* Minimal Brand Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-ink-900 flex items-center justify-center shadow-btn">
              <Layers className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="text-sm font-semibold text-ink-950 tracking-tight leading-none">SRMS</div>
              <div className="text-[11px] text-ink-500 mt-0.5 leading-none">Omnichannel Revenue Ledger</div>
            </div>
          </div>
          <div className="relative">
            <button
              type="button"
              onClick={() => setLangMenuOpen(!langMenuOpen)}
              className="inline-flex items-center gap-1.5 h-7 px-2 rounded-md border border-ink-200 bg-white hover:bg-ink-50 text-[11px] font-medium text-ink-800 transition-colors"
            >
              <LanguageFlag code={currentLanguageMeta.code} />
              <span className="font-mono font-semibold">{currentLanguageMeta.tag}</span>
              <span className="text-ink-600">{currentLanguageMeta.nativeName}</span>
              <ChevronDown className="w-3 h-3 text-ink-400" />
            </button>

            {langMenuOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setLangMenuOpen(false)} />
                <div className="absolute right-0 top-full mt-1.5 w-60 bg-white rounded-lg shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
                  <div className="max-h-72 overflow-y-auto scrollbar-thin py-1">
                    {languages.map((l) => {
                      const active = l.code === lang;
                      return (
                        <button
                          key={l.code}
                          type="button"
                          onClick={() => {
                            setLang(l.code);
                            setLangMenuOpen(false);
                          }}
                          className={`w-full flex items-center justify-between gap-2 px-3 py-1.5 text-left text-xs transition-colors ${
                            active ? 'bg-ink-100/80 text-ink-950 font-semibold' : 'text-ink-700 hover:bg-ink-50'
                          }`}
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <LanguageFlag code={l.code} />
                            <span className="font-mono text-[10px] font-semibold w-6 text-center py-0.5 rounded bg-ink-100 border border-ink-200 text-ink-600 flex-shrink-0">
                              {l.tag}
                            </span>
                            <span className="truncate">{l.nativeName}</span>
                          </div>
                          {active && <Check className="w-3.5 h-3.5 text-ink-900 flex-shrink-0" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Main Auth Surface */}
        <div className="bg-white rounded-xl border border-ink-200 shadow-[0_2px_12px_rgba(9,9,11,0.04)] p-6 sm:p-7">
          {/* Segmented Mode Control */}
          <div className="grid grid-cols-2 bg-ink-100 p-0.5 rounded-md mb-5 border border-ink-200/60">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setErrorMsg('');
                setInfoMsg('');
              }}
              className={`py-1.5 text-xs font-medium rounded-[5px] transition-all ${
                mode === 'login' ? 'bg-white text-ink-950 shadow-btn-secondary font-semibold' : 'text-ink-500 hover:text-ink-800'
              }`}
            >
              {tx('Sign in')}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setErrorMsg('');
                setInfoMsg('');
                setEmail('');
                setPassword('');
              }}
              className={`py-1.5 text-xs font-medium rounded-[5px] transition-all flex items-center justify-center gap-1.5 ${
                mode === 'register' ? 'bg-white text-ink-950 shadow-btn-secondary font-semibold' : 'text-ink-500 hover:text-ink-800'
              }`}
            >
              <Store className="w-3.5 h-3.5" />
              {tx('New workspace')}
            </button>
          </div>

          <div className="mb-5">
            <h1 className="text-base font-semibold text-ink-950 tracking-tight">
              {mode === 'login' ? 'Sign in to your workspace' : 'Create a store workspace'}
            </h1>
            <p className="text-xs text-ink-500 mt-0.5">
              {mode === 'login'
                ? 'Reconcile Shopee, TikTok Shop & POS margins in one place.'
                : 'Provision an isolated multi-tenant ledger in seconds.'}
            </p>
          </div>

          {errorMsg && (
            <div className="mb-4 px-3 py-2.5 rounded-md bg-danger-50 border border-danger-200 text-xs text-danger-700 font-medium">
              {errorMsg}
            </div>
          )}

          {infoMsg && (
            <div className="mb-4 px-3 py-2.5 rounded-md bg-ink-50 border border-ink-200 text-xs text-ink-700">
              {infoMsg}
            </div>
          )}

          {/* Google Identity Services Button */}
          <div className="mb-4">
            {googleConfig.enabled ? (
              <div className="w-full flex flex-col items-center">
                <div
                  ref={googleBtnRef}
                  className={`w-full flex justify-center min-h-[40px] ${
                    googleLoading ? 'opacity-60 pointer-events-none' : ''
                  }`}
                />
                {googleLoading && (
                  <span className="mt-1.5 text-xs text-ink-500">Verifying Google account...</span>
                )}
              </div>
            ) : (
              <button
                type="button"
                onClick={() =>
                  setInfoMsg(
                    'Google Sign-In requires GOOGLE_CLIENT_ID to be set in backend environment variables (.env or Render).',
                  )
                }
                className="w-full h-9 px-3.5 rounded-md border border-ink-200 bg-white hover:bg-ink-50 text-[13px] font-medium text-ink-800 shadow-btn-secondary flex items-center justify-center gap-2.5 transition-colors"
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
                {mode === 'register' ? 'Sign up with Google' : 'Continue with Google'}
              </button>
            )}
          </div>

          <div className="relative flex items-center justify-center my-4">
            <div className="border-t border-ink-200 w-full" />
            <span className="bg-white px-2.5 text-[11px] text-ink-400 whitespace-nowrap">or with email</span>
            <div className="border-t border-ink-200 w-full" />
          </div>

          {mode === 'login' ? (
            <form onSubmit={handleLogin} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Work email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={inputClass}
                  placeholder="name@company.com"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Password</label>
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
                className="w-full mt-1"
                loading={loading}
                icon={<ArrowRight className="w-3.5 h-3.5" />}
                type="submit"
              >
                Continue
              </Button>
            </form>
          ) : (
            <form onSubmit={handleRegister} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Store / Merchant name *</label>
                <input
                  type="text"
                  value={storeName}
                  onChange={(e) => setStoreName(e.target.value)}
                  className={inputClass}
                  placeholder="e.g. Studio North Apparel"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Owner full name *</label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className={inputClass}
                  placeholder="Alex Nguyen"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Work email *</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={inputClass}
                  placeholder="owner@merchant.com"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Password (min 6 characters) *</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={inputClass}
                  placeholder="••••••••"
                  required
                />
              </div>
              <label className="flex items-start gap-2 text-xs text-ink-600 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={seedSample}
                  onChange={(e) => setSeedSample(e.target.checked)}
                  className="mt-0.5 rounded border-ink-300 text-ink-900 focus:ring-ink-900"
                />
                <span>Populate starter SKUs and sample marketplace orders</span>
              </label>
              <Button variant="primary" size="lg" className="w-full mt-1" loading={loading} type="submit">
                Create workspace
              </Button>
            </form>
          )}
        </div>

        {/* Unobtrusive Sandbox Role Preview Bar */}
        <div className="mt-4 rounded-xl border border-ink-200/80 bg-white/75 backdrop-blur-sm px-4 py-3">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-medium text-ink-500">Quick role preview (demo workspace)</span>
            <span className="text-[10px] font-mono text-ink-400">RBAC</span>
          </div>
          <div className="grid grid-cols-5 gap-1.5">
            {DEMO_ROLES.map((r) => (
              <button
                key={r.id}
                type="button"
                disabled={demoLoading !== null}
                onClick={() => handleDemoLogin(r.id)}
                className="py-1 px-1.5 rounded border border-ink-200 bg-white hover:bg-ink-50 hover:border-ink-300 text-[11px] font-medium text-ink-700 transition-colors disabled:opacity-50 truncate text-center"
              >
                {demoLoading === r.id ? '···' : r.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Footer */}
      <div className="relative z-10 text-center text-[11px] text-ink-400 mt-8">
        SRMS · Multi-Tenant Revenue & Margin Reconciliation
      </div>
    </div>
  );
}
