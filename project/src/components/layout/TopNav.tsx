import { useState, useEffect, useRef } from 'react';
import { Search, Bell, Menu, ChevronDown, LogOut, User, Settings, Loader2, X, Check } from 'lucide-react';
import { getCurrentUser, getRoleDisplayName } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { LanguageFlag } from '@/components/ui/LanguageFlag';
import api from '@/services/api';
import type { PageId } from '@/types';

interface TopNavProps {
  onOpenMobileSidebar: () => void;
  breadcrumb?: React.ReactNode;
  onNavigate?: (page: PageId, params?: Record<string, string>) => void;
}

interface SearchHit {
  category: string;
  id: string;
  title: string;
  subtitle: string;
  page: PageId;
  paramKey?: string | null;
}

interface NotificationItem {
  id: number;
  type: string;
  severity: string;
  title: string;
  message?: string;
  target_page?: PageId;
  target_id?: string;
  is_read: boolean;
  created_at?: string;
}

export function TopNav({ onOpenMobileSidebar, breadcrumb, onNavigate }: TopNavProps) {
  const { lang, languages, currentLanguageMeta, setLang, t } = useI18n();
  const [langOpen, setLangOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);
  const [user, setUser] = useState(() => getCurrentUser());

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const [searchTerm, setSearchTerm] = useState('');
  const [searchResults, setSearchResults] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);

  const fetchNotifications = async () => {
    try {
      const res = await api.get('/notifications');
      setNotifications(res.data.items || []);
      setUnreadCount(res.data.unread_count || 0);
    } catch {
      // ignore background polling error
    }
  };

  useEffect(() => {
    fetchNotifications();
    const handleUserUpdate = (e: any) => setUser(e.detail || getCurrentUser());
    window.addEventListener('user-updated', handleUserUpdate);

    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
        setSearchOpen(true);
      } else if (e.key === 'Escape') {
        setSearchOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('user-updated', handleUserUpdate);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  useEffect(() => {
    const q = searchTerm.trim();
    if (!q) {
      setSearchResults([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    const timer = setTimeout(async () => {
      try {
        const res = await api.get('/search', { params: { q } });
        setSearchResults(res.data.results || []);
      } catch {
        setSearchResults([]);
      } finally {
        setSearching(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  const handleMarkAllRead = async () => {
    try {
      await api.post('/notifications/read-all');
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch {
      // ignore
    }
  };

  const handleNotificationClick = async (n: NotificationItem) => {
    if (!n.is_read) {
      try {
        await api.put(`/notifications/${n.id}/read`);
        setNotifications((prev) => prev.map((item) => (item.id === n.id ? { ...item, is_read: true } : item)));
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // ignore
      }
    }
    setNotifOpen(false);
    if (n.target_page) {
      onNavigate?.(n.target_page);
    }
  };

  const handleSelectSearchHit = (hit: SearchHit) => {
    setSearchOpen(false);
    setSearchTerm('');
    if (hit.paramKey) {
      onNavigate?.(hit.page, { [hit.paramKey]: hit.id });
    } else {
      onNavigate?.(hit.page);
    }
  };

  const severityDot: Record<string, string> = {
    danger: 'bg-danger-600',
    warning: 'bg-warning-500',
    success: 'bg-success-600',
    info: 'bg-ink-600',
  };

  const userName = user?.name || 'Workspace User';
  const userEmail = user?.email || 'admin@srms.com';
  const avatarUrl = (user as any)?.avatar_url || '';
  const roleName = getRoleDisplayName(user?.role_id, user?.role);

  const initials = (() => {
    const parts = userName.trim().split(/\s+/);
    return parts.length > 1
      ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
      : userName.substring(0, 2).toUpperCase();
  })();

  return (
    <header className="sticky top-0 z-30 bg-white border-b border-ink-200 h-12 flex items-center px-3 sm:px-4 lg:px-6 gap-2 sm:gap-3 min-w-0">
      <button
        onClick={onOpenMobileSidebar}
        className="lg:hidden p-1.5 -ml-1 rounded-md text-ink-600 hover:bg-ink-100"
      >
        <Menu className="w-4 h-4" />
      </button>

      <div className="flex-1 min-w-0 hidden md:block">{breadcrumb}</div>

      {/* Global Command Search */}
      <div className="relative flex-1 md:flex-initial md:w-72">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-400 pointer-events-none" />
        <input
          ref={searchInputRef}
          type="text"
          value={searchTerm}
          onFocus={() => setSearchOpen(true)}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            setSearchOpen(true);
          }}
          placeholder={t('top.searchPlaceholder')}
          className="w-full h-8 pl-8 pr-14 rounded-md bg-ink-50 border border-ink-200 text-[13px] text-ink-800 placeholder:text-ink-400 focus:outline-none focus:bg-white focus:border-ink-400 transition-colors"
        />
        {searchTerm ? (
          <button
            type="button"
            onClick={() => {
              setSearchTerm('');
              setSearchResults([]);
            }}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        ) : (
          <kbd className="hidden sm:inline-flex items-center px-1.5 py-0.5 text-[10px] font-mono font-medium text-ink-400 bg-white border border-ink-200 rounded absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none">
            Ctrl K
          </kbd>
        )}

        {searchOpen && searchTerm.trim().length > 0 && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setSearchOpen(false)} />
            <div className="absolute right-0 left-0 md:left-auto md:w-96 top-full mt-1.5 bg-white rounded-lg shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              {searching ? (
                <div className="p-4 flex items-center justify-center gap-2 text-xs text-ink-500">
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-ink-700" />
                  <span>{t('top.searching')}</span>
                </div>
              ) : searchResults.length === 0 ? (
                <div className="p-4 text-center text-xs text-ink-400">
                  {t('top.noResults')} "{searchTerm}"
                </div>
              ) : (
                <div className="max-h-80 overflow-y-auto divide-y divide-ink-100">
                  {searchResults.map((hit, idx) => (
                    <button
                      key={`${hit.category}-${hit.id}-${idx}`}
                      type="button"
                      onClick={() => handleSelectSearchHit(hit)}
                      className="w-full text-left px-3.5 py-2.5 hover:bg-ink-50 flex items-center justify-between gap-3 transition-colors"
                    >
                      <div className="min-w-0">
                        <div className="text-[13px] font-medium text-ink-900 truncate">{hit.title}</div>
                        <div className="text-xs text-ink-500 truncate font-mono">{hit.subtitle}</div>
                      </div>
                      <span className="text-[10px] font-medium uppercase px-1.5 py-0.5 rounded bg-ink-100 text-ink-600 border border-ink-200 flex-shrink-0">
                        {hit.category}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>

      {/* 10-Language Selector Popover */}
      <div className="relative">
        <button
          type="button"
          onClick={() => setLangOpen(!langOpen)}
          title="Select interface language"
          className="inline-flex items-center gap-1.5 h-7 px-2 rounded-md border border-ink-200 bg-ink-50 hover:bg-ink-100 text-[11px] font-medium text-ink-800 transition-colors"
        >
          <LanguageFlag code={currentLanguageMeta.code} />
          <span className="font-mono font-semibold">{currentLanguageMeta.tag}</span>
          <span className="hidden xl:inline text-ink-600">{currentLanguageMeta.nativeName}</span>
          <ChevronDown className="w-3 h-3 text-ink-400" />
        </button>

        {langOpen && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setLangOpen(false)} />
            <div className="absolute right-0 top-full mt-1.5 w-64 bg-white rounded-lg shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              <div className="px-3 py-2 border-b border-ink-200 bg-ink-50/60 flex items-center justify-between">
                <span className="text-[11px] font-semibold text-ink-600 uppercase tracking-wider">Language</span>
                <span className="text-[10px] font-mono text-ink-400">{languages.length} locales</span>
              </div>
              <div className="max-h-80 overflow-y-auto scrollbar-thin py-1">
                {languages.map((l) => {
                  const active = l.code === lang;
                  return (
                    <button
                      key={l.code}
                      type="button"
                      onClick={() => {
                        setLang(l.code);
                        setLangOpen(false);
                      }}
                      className={`w-full flex items-center justify-between gap-2 px-3 py-2 text-left text-[13px] transition-colors ${
                        active ? 'bg-ink-100/80 text-ink-950 font-semibold' : 'text-ink-700 hover:bg-ink-50'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <LanguageFlag code={l.code} />
                        <span className="font-mono text-[10px] font-semibold w-6 text-center py-0.5 rounded bg-ink-100 border border-ink-200 text-ink-600 flex-shrink-0">
                          {l.tag}
                        </span>
                        <div className="truncate">
                          <span className="truncate">{l.nativeName}</span>
                          {l.code !== 'en' && (
                            <span className="text-[11px] text-ink-400 ml-1.5 font-normal">
                              {l.englishName.split(' ')[0]}
                            </span>
                          )}
                        </div>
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

      {/* Live Notifications */}
      <div className="relative">
        <button
          onClick={() => {
            const next = !notifOpen;
            setNotifOpen(next);
            if (next) fetchNotifications();
          }}
          className="relative p-1.5 rounded-md text-ink-600 hover:bg-ink-100 hover:text-ink-900 transition-colors"
          title="Notifications"
        >
          <Bell className="w-4 h-4" />
          {unreadCount > 0 && (
            <span className="absolute top-0.5 right-0.5 min-w-[14px] h-3.5 px-1 bg-danger-600 text-white text-[9px] font-semibold rounded-full flex items-center justify-center ring-2 ring-white tabular-nums">
              {unreadCount > 9 ? '9+' : unreadCount}
            </span>
          )}
        </button>
        {notifOpen && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setNotifOpen(false)} />
            <div className="absolute right-0 top-full mt-1.5 w-80 bg-white rounded-lg shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              <div className="px-3.5 py-2.5 border-b border-ink-200 flex items-center justify-between bg-ink-50/50">
                <span className="text-xs font-semibold text-ink-900 uppercase tracking-wider">{t('top.alerts')}</span>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={handleMarkAllRead}
                    className="text-xs font-medium text-ink-600 hover:text-ink-950"
                  >
                    {t('top.markAllRead')}
                  </button>
                )}
              </div>
              <div className="max-h-80 overflow-y-auto scrollbar-thin divide-y divide-ink-100">
                {notifications.length === 0 ? (
                  <div className="px-4 py-8 text-center text-xs text-ink-400">
                    {t('top.noAlerts')}
                  </div>
                ) : (
                  notifications.map((n) => (
                    <div
                      key={n.id}
                      onClick={() => handleNotificationClick(n)}
                      className={`flex items-start gap-2.5 px-3.5 py-2.5 hover:bg-ink-50 cursor-pointer ${
                        !n.is_read ? 'bg-ink-50/60' : ''
                      }`}
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          severityDot[n.severity] || 'bg-ink-600'
                        } mt-1.5 flex-shrink-0`}
                      />
                      <div className="flex-1 min-w-0">
                        <div className={`text-[13px] leading-snug ${!n.is_read ? 'font-semibold text-ink-900' : 'text-ink-700'}`}>
                          {n.title}
                        </div>
                        {n.message && <div className="text-xs text-ink-500 mt-0.5 line-clamp-2">{n.message}</div>}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </>
        )}
      </div>

      <div className="h-4 w-px bg-ink-200 hidden sm:block" />

      {/* User Menu */}
      <div className="relative">
        <button
          onClick={() => setUserOpen(!userOpen)}
          className="flex items-center gap-2 py-1 px-1.5 rounded-md hover:bg-ink-100 transition-colors"
        >
          {avatarUrl ? (
            <img
              src={avatarUrl}
              alt={userName}
              className="w-6 h-6 rounded-full object-cover border border-ink-200 flex-shrink-0"
              referrerPolicy="no-referrer"
            />
          ) : (
            <div className="w-6 h-6 rounded-full bg-ink-900 flex items-center justify-center text-white text-[10px] font-semibold flex-shrink-0">
              {initials}
            </div>
          )}
          <div className="hidden md:flex items-center gap-1.5 text-left">
            <span className="text-[13px] font-medium text-ink-900 leading-none truncate max-w-[130px]">
              {userName}
            </span>
            <span className="text-[11px] text-ink-500 px-1.5 py-0.5 rounded bg-ink-100 border border-ink-200/80 leading-none">
              {roleName}
            </span>
          </div>
          <ChevronDown className="w-3.5 h-3.5 text-ink-400 hidden md:block" />
        </button>
        {userOpen && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setUserOpen(false)} />
            <div className="absolute right-0 top-full mt-1.5 w-56 bg-white rounded-lg shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              <div className="px-3.5 py-2.5 border-b border-ink-200 bg-ink-50/50">
                <div className="text-[13px] font-semibold text-ink-900 truncate">{userName}</div>
                <div className="text-xs text-ink-500 truncate">{userEmail}</div>
              </div>
              <div className="py-1">
                <button
                  onClick={() => {
                    onNavigate?.('settings');
                    setUserOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-1.5 text-[13px] text-ink-700 hover:bg-ink-50 transition-colors"
                >
                  <User className="w-3.5 h-3.5 text-ink-400" />
                  {t('top.accountProfile')}
                </button>
                <button
                  onClick={() => {
                    onNavigate?.('settings');
                    setUserOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-1.5 text-[13px] text-ink-700 hover:bg-ink-50 transition-colors"
                >
                  <Settings className="w-3.5 h-3.5 text-ink-400" />
                  {t('top.preferences')}
                </button>
              </div>
              <div className="border-t border-ink-200 py-1">
                <button
                  onClick={async () => {
                    try {
                      await api.post('/logout');
                    } catch {
                      // ignore
                    } finally {
                      localStorage.removeItem('token');
                      localStorage.removeItem('user');
                      setUserOpen(false);
                      onNavigate?.('login');
                    }
                  }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-1.5 text-[13px] text-danger-600 hover:bg-danger-50 transition-colors"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  {t('top.signOut')}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </header>
  );
}
