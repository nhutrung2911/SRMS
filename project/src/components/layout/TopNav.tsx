import { useState, useEffect, useRef } from 'react';
import { Search, Bell, Menu, ChevronDown, LogOut, User, Settings, Loader2, X } from 'lucide-react';
import { getCurrentUser, getRoleDisplayName } from '@/lib/auth';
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
  const [notifOpen, setNotifOpen] = useState(false);
  const [userOpen, setUserOpen] = useState(false);
  const [user, setUser] = useState(() => getCurrentUser());

  // Live Notifications State
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  // Global Search State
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

    // Ctrl+K / Cmd+K shortcut for Global Search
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
    danger: 'bg-danger-500',
    warning: 'bg-warning-500',
    success: 'bg-success-500',
    info: 'bg-brand-500',
  };

  const userName = user?.name || 'Admin User';
  const userEmail = user?.email || 'admin@srms.com';
  const roleName = getRoleDisplayName(user?.role_id, user?.role);

  return (
    <header className="sticky top-0 z-30 bg-white/80 backdrop-blur-lg border-b border-ink-200/60 h-14 flex items-center px-3 sm:px-4 lg:px-6 gap-2 sm:gap-3 min-w-0">
      <button
        onClick={onOpenMobileSidebar}
        className="lg:hidden p-2 -ml-1 rounded-lg text-ink-600 hover:bg-ink-100"
      >
        <Menu className="w-5 h-5" />
      </button>

      <div className="flex-1 min-w-0 hidden md:block">
        {breadcrumb}
      </div>

      {/* Live Global Search */}
      <div className="relative flex-1 md:flex-initial md:w-72">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400 pointer-events-none" />
        <input
          ref={searchInputRef}
          type="text"
          value={searchTerm}
          onFocus={() => setSearchOpen(true)}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            setSearchOpen(true);
          }}
          placeholder="Search SKU, order #, customer... (Ctrl+K)"
          className="w-full h-9 pl-9 pr-8 rounded-lg bg-ink-100 border border-transparent text-sm text-ink-800 placeholder:text-ink-400 focus:outline-none focus:bg-white focus:border-brand-500 transition-colors"
        />
        {searchTerm && (
          <button
            type="button"
            onClick={() => {
              setSearchTerm('');
              setSearchResults([]);
            }}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-600"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}

        {searchOpen && searchTerm.trim().length > 0 && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setSearchOpen(false)} />
            <div className="absolute right-0 left-0 md:left-auto md:w-96 top-full mt-2 bg-white rounded-xl shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              {searching ? (
                <div className="p-4 flex items-center justify-center gap-2 text-xs text-ink-400">
                  <Loader2 className="w-4 h-4 animate-spin text-brand-500" />
                  <span>Searching database...</span>
                </div>
              ) : searchResults.length === 0 ? (
                <div className="p-4 text-center text-xs text-ink-400">
                  No matching records found for "{searchTerm}"
                </div>
              ) : (
                <div className="max-h-80 overflow-y-auto divide-y divide-ink-50">
                  {searchResults.map((hit, idx) => (
                    <button
                      key={`${hit.category}-${hit.id}-${idx}`}
                      type="button"
                      onClick={() => handleSelectSearchHit(hit)}
                      className="w-full text-left px-4 py-2.5 hover:bg-ink-50 flex items-center justify-between gap-3 transition-colors"
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-ink-900 truncate">{hit.title}</div>
                        <div className="text-xs text-ink-400 truncate">{hit.subtitle}</div>
                      </div>
                      <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded bg-ink-100 text-ink-600 flex-shrink-0">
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

      {/* Live Notifications */}
      <div className="relative">
        <button
          onClick={() => {
            const next = !notifOpen;
            setNotifOpen(next);
            if (next) fetchNotifications();
          }}
          className="relative p-2 rounded-lg text-ink-600 hover:bg-ink-100 transition-colors"
        >
          <Bell className="w-5 h-5" />
          {unreadCount > 0 && (
            <span className="absolute top-1 right-1 min-w-[16px] h-4 px-1 bg-danger-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center ring-2 ring-white">
              {unreadCount > 9 ? '9+' : unreadCount}
            </span>
          )}
        </button>
        {notifOpen && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setNotifOpen(false)} />
            <div className="absolute right-0 top-full mt-2 w-80 bg-white rounded-xl shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              <div className="px-4 py-3 border-b border-ink-100 flex items-center justify-between">
                <span className="text-sm font-semibold text-ink-900">Notifications</span>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={handleMarkAllRead}
                    className="text-xs text-brand-600 cursor-pointer hover:underline"
                  >
                    Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-80 overflow-y-auto scrollbar-thin">
                {notifications.length === 0 ? (
                  <div className="px-4 py-8 text-center text-xs text-ink-400">
                    All clear! No active alerts right now.
                  </div>
                ) : (
                  notifications.map((n) => (
                    <div
                      key={n.id}
                      onClick={() => handleNotificationClick(n)}
                      className={`flex items-start gap-3 px-4 py-3 hover:bg-ink-50 cursor-pointer border-b border-ink-50 ${!n.is_read ? 'bg-brand-50/30' : ''}`}
                    >
                      <span className={`w-2 h-2 rounded-full ${severityDot[n.severity] || 'bg-brand-500'} mt-1.5 flex-shrink-0`} />
                      <div className="flex-1 min-w-0">
                        <div className={`text-sm ${!n.is_read ? 'font-semibold text-ink-900' : 'text-ink-700'}`}>{n.title}</div>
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

      {/* User Menu */}
      <div className="relative">
        <button
          onClick={() => setUserOpen(!userOpen)}
          className="flex items-center gap-2 p-1 pr-2 rounded-lg hover:bg-ink-100 transition-colors"
        >
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center text-white text-xs font-semibold flex-shrink-0">
            {(() => {
              const parts = userName.split(' ');
              return parts.length > 1 ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase() : userName.substring(0, 2).toUpperCase();
            })()}
          </div>
          <div className="hidden md:block text-left">
            <div className="text-sm font-medium text-ink-900 leading-tight">{userName}</div>
            <div className="text-xs text-ink-400 leading-tight">{roleName}</div>
          </div>
          <ChevronDown className="w-4 h-4 text-ink-400 hidden md:block" />
        </button>
        {userOpen && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setUserOpen(false)} />
            <div className="absolute right-0 top-full mt-2 w-56 bg-white rounded-xl shadow-pop border border-ink-200 z-50 overflow-hidden animate-fade-in">
              <div className="px-4 py-3 border-b border-ink-100">
                <div className="text-sm font-medium text-ink-900">{userName}</div>
                <div className="text-xs text-ink-400">{userEmail} ({roleName})</div>
              </div>
              <div className="py-1">
                <button
                  onClick={() => {
                    onNavigate?.('profile');
                    setUserOpen(false);
                  }}
                  className="w-full flex items-center gap-3 px-4 py-2 text-sm text-ink-700 hover:bg-ink-50 transition-colors"
                >
                  <User className="w-4 h-4 text-ink-400" />
                  My Profile
                </button>
                {user?.role_id === 1 && (
                  <button
                    onClick={() => {
                      onNavigate?.('settings');
                      setUserOpen(false);
                    }}
                    className="w-full flex items-center gap-3 px-4 py-2 text-sm text-ink-700 hover:bg-ink-50 transition-colors"
                  >
                    <Settings className="w-4 h-4 text-ink-400" />
                    Workspace Settings
                  </button>
                )}
              </div>
              <div className="border-t border-ink-100 py-1">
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
                  className="w-full flex items-center gap-3 px-4 py-2 text-sm text-danger-600 hover:bg-danger-50 transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                  Sign Out
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </header>
  );
}
