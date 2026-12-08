import { useEffect, useState } from 'react';
import type { PageId } from '@/types';
import { cn } from '@/lib/utils';
import {
  LayoutDashboard,
  LineChart,
  Package,
  ShoppingCart,
  Users,
  Boxes,
  Tags,
  Megaphone,
  Activity,
  SlidersHorizontal,
  UserCog,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  BarChart3,
  History,
  Layers,
} from 'lucide-react';
import { getCurrentUser, isPageAccessible } from '@/lib/auth';
import { useI18n, type TranslationKey } from '@/lib/i18n';

interface NavItem {
  id: PageId;
  labelKey: TranslationKey;
  icon: React.ComponentType<{ className?: string; style?: React.CSSProperties }>;
}

interface NavGroup {
  titleKey: TranslationKey;
  items: NavItem[];
}

const navGroups: NavGroup[] = [
  {
    titleKey: 'nav.group.overview',
    items: [{ id: 'dashboard', labelKey: 'nav.dashboard', icon: LayoutDashboard }],
  },
  {
    titleKey: 'nav.group.analytics',
    items: [
      { id: 'revenue-analytics', labelKey: 'nav.revenue', icon: BarChart3 },
      { id: 'forecast', labelKey: 'nav.forecast', icon: LineChart },
    ],
  },
  {
    titleKey: 'nav.group.commerce',
    items: [
      { id: 'orders', labelKey: 'nav.orders', icon: ShoppingCart },
      { id: 'products', labelKey: 'nav.products', icon: Tags },
      { id: 'products-analytics', labelKey: 'nav.productsAnalytics', icon: Package },
      { id: 'customers-analytics', labelKey: 'nav.customers', icon: Users },
    ],
  },
  {
    titleKey: 'nav.group.operations',
    items: [
      { id: 'inventory', labelKey: 'nav.inventory', icon: Boxes },
      { id: 'promotions', labelKey: 'nav.promotions', icon: Megaphone },
    ],
  },
  {
    titleKey: 'nav.group.optimization',
    items: [
      { id: 'ai-recommendations', labelKey: 'nav.recommendations', icon: SlidersHorizontal },
      { id: 'ai-insight-detail', labelKey: 'nav.insights', icon: Activity },
    ],
  },
  {
    titleKey: 'nav.group.workspace',
    items: [
      { id: 'activity-logs', labelKey: 'nav.activityLogs', icon: History },
      { id: 'users', labelKey: 'nav.users', icon: UserCog },
      { id: 'settings', labelKey: 'nav.settings', icon: Settings },
    ],
  },
];

interface SidebarProps {
  currentPage: PageId;
  onNavigate: (page: PageId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  currentPage,
  onNavigate,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const { t } = useI18n();
  const [user, setUser] = useState(() => getCurrentUser());

  useEffect(() => {
    const syncUser = () => setUser(getCurrentUser());
    window.addEventListener('user-updated', syncUser);
    return () => window.removeEventListener('user-updated', syncUser);
  }, []);

  const roleId = user?.role_id ?? 1;
  const workspaceTitle = user?.workspace_name || 'SRMS Workspace';

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => isPageAccessible(roleId, item.id)),
    }))
    .filter((group) => group.items.length > 0);

  return (
    <>
      {mobileOpen && (
        <div className="fixed inset-0 bg-ink-950/35 z-40 lg:hidden" onClick={onCloseMobile} />
      )}

      <aside
        className={cn(
          'fixed lg:sticky top-0 left-0 z-50 lg:z-auto h-screen bg-[#F3F4F5] border-r border-ink-200 flex flex-col flex-shrink-0 transition-[width,transform] duration-200',
          collapsed ? 'w-14' : 'w-56',
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0',
        )}
      >
        {/* Workspace Header */}
        <div className="h-12 flex items-center gap-2.5 px-3 border-b border-ink-200 flex-shrink-0">
          <div className="w-7 h-7 rounded-md bg-ink-900 flex items-center justify-center flex-shrink-0 shadow-btn">
            <Layers className="w-3.5 h-3.5 text-white" />
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-semibold text-ink-950 tracking-tight truncate leading-tight">
                {workspaceTitle}
              </div>
              <div className="text-[11px] text-ink-500 truncate leading-tight">{t('nav.subtitle')}</div>
            </div>
          )}
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto scrollbar-thin py-3 px-2 space-y-4">
          {visibleGroups.map((group) => (
            <div key={group.titleKey}>
              {!collapsed && (
                <div className="px-2.5 mb-1 text-[11px] font-medium text-ink-400 tracking-wide">
                  {t(group.titleKey)}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const isActive = currentPage === item.id;
                  const Icon = item.icon;
                  const label = t(item.labelKey);
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        onNavigate(item.id);
                        onCloseMobile();
                      }}
                      className={cn(
                        'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] transition-all duration-100 relative group',
                        isActive
                          ? 'bg-white text-ink-950 font-semibold shadow-[0_1px_2px_rgba(9,9,11,0.06)] ring-1 ring-ink-200/90'
                          : 'text-ink-600 font-medium hover:bg-ink-200/50 hover:text-ink-900',
                        collapsed && 'justify-center px-0',
                      )}
                      title={collapsed ? label : undefined}
                    >
                      <Icon
                        className={cn(
                          'w-4 h-4 flex-shrink-0 transition-colors',
                          isActive ? 'text-ink-900' : 'text-ink-500 group-hover:text-ink-800',
                        )}
                      />
                      {!collapsed && <span className="truncate">{label}</span>}
                      {collapsed && (
                        <span className="absolute left-full ml-2 px-2 py-1 bg-ink-900 text-white text-xs rounded-md opacity-0 group-hover:opacity-100 pointer-events-none whitespace-nowrap z-50 shadow-pop">
                          {label}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Collapse toggle */}
        <div className="border-t border-ink-200 p-1.5 flex-shrink-0 hidden lg:block">
          <button
            onClick={onToggleCollapse}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-1.5 rounded-md text-xs font-medium text-ink-500 hover:bg-ink-200/60 hover:text-ink-900 transition-colors"
          >
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4" />
            ) : (
              <>
                <PanelLeftClose className="w-3.5 h-3.5" />
                <span>{t('nav.collapse')}</span>
              </>
            )}
          </button>
        </div>
      </aside>
    </>
  );
}
