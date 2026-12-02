import { useState } from 'react';
import type { PageId } from '@/types';
import { cn } from '@/lib/utils';
import {
  LayoutDashboard,
  TrendingUp,
  LineChart,
  Package,
  ShoppingCart,
  Users,
  Boxes,
  Tags,
  Megaphone,
  Sparkles,
  Lightbulb,
  UserCog,
  Settings,
  ChevronLeft,
  ChevronRight,
  BarChart3,
  History,
} from 'lucide-react';
import { getCurrentUser, isPageAccessible } from '@/lib/auth';

interface NavItem {
  id: PageId;
  label: string;
  icon: React.ComponentType<{ className?: string; style?: React.CSSProperties }>;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const navGroups: NavGroup[] = [
  {
    title: 'Overview',
    items: [{ id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard }],
  },
  {
    title: 'Revenue',
    items: [
      { id: 'revenue-analytics', label: 'Revenue Analytics', icon: BarChart3 },
      { id: 'forecast', label: 'Forecast', icon: LineChart },
    ],
  },
  {
    title: 'Commerce',
    items: [
      { id: 'products-analytics', label: 'Product Analytics', icon: Package },
      { id: 'products', label: 'Products', icon: Tags },
      { id: 'orders', label: 'Orders', icon: ShoppingCart },
      { id: 'customers-analytics', label: 'Customers', icon: Users },
    ],
  },
  {
    title: 'Operations',
    items: [
      { id: 'inventory', label: 'Inventory', icon: Boxes },
      { id: 'promotions', label: 'Promotions', icon: Megaphone },
    ],
  },
  {
    title: 'Intelligence',
    items: [
      { id: 'ai-recommendations', label: 'AI Recommendations', icon: Lightbulb },
      { id: 'ai-insight-detail', label: 'AI Insights', icon: Sparkles },
    ],
  },
  {
    title: 'System',
    items: [
      { id: 'activity-logs', label: 'Activity Log', icon: History },
      { id: 'users', label: 'Users', icon: UserCog },
      { id: 'settings', label: 'Settings', icon: Settings },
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

export function Sidebar({ currentPage, onNavigate, collapsed, onToggleCollapse, mobileOpen, onCloseMobile }: SidebarProps) {
  const user = getCurrentUser();
  const roleId = user?.role_id ?? 1;

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => isPageAccessible(roleId, item.id)),
    }))
    .filter((group) => group.items.length > 0);
  return (
    <>
      {/* Mobile overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 bg-ink-900/40 z-40 lg:hidden" onClick={onCloseMobile} />
      )}

      <aside
        className={cn(
          'fixed lg:sticky top-0 left-0 z-50 lg:z-auto h-screen bg-white border-r border-ink-200/60 flex flex-col flex-shrink-0 transition-all duration-300',
          collapsed ? 'w-16' : 'w-52 xl:w-56',
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0',
        )}
      >
        {/* Logo */}
        <div className="h-14 flex items-center gap-2.5 px-3.5 border-b border-ink-200/60 flex-shrink-0">
          <div className="w-8 h-8 rounded-lg bg-brand-600 flex items-center justify-center flex-shrink-0">
            <TrendingUp className="w-4 h-4 text-white" />
          </div>
          {!collapsed && (
            <div className="min-w-0 animate-fade-in">
              <div className="text-sm font-bold text-ink-900 font-display tracking-tight leading-tight">SRMS</div>
              <div className="text-[10px] text-ink-400 truncate leading-tight">Revenue Management</div>
            </div>
          )}
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto scrollbar-thin py-2 px-2 space-y-2.5">
          {visibleGroups.map((group) => (
            <div key={group.title}>
              {!collapsed && (
                <div className="px-2.5 mb-1 text-[10px] font-semibold text-ink-400 uppercase tracking-wider">
                  {group.title}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const isActive = currentPage === item.id;
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        onNavigate(item.id);
                        onCloseMobile();
                      }}
                      className={cn(
                        'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[13px] font-medium transition-colors relative group',
                        isActive
                          ? 'bg-brand-50 text-brand-700'
                          : 'text-ink-600 hover:bg-ink-50 hover:text-ink-900',
                        collapsed && 'justify-center px-0',
                      )}
                      title={collapsed ? item.label : undefined}
                    >
                      {isActive && <span className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-4 bg-brand-600 rounded-r-full" />}
                      <Icon className="w-4 h-4 flex-shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                      {collapsed && (
                        <span className="absolute left-full ml-2 px-2 py-1 bg-ink-900 text-white text-xs rounded-md opacity-0 group-hover:opacity-100 pointer-events-none whitespace-nowrap z-50 shadow-pop">
                          {item.label}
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
        <div className="border-t border-ink-200/60 p-1.5 flex-shrink-0 hidden lg:block">
          <button
            onClick={onToggleCollapse}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-1.5 rounded-lg text-xs font-medium text-ink-500 hover:bg-ink-50 hover:text-ink-900 transition-colors"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <><ChevronLeft className="w-4 h-4" /> <span>Collapse</span></>}
          </button>
        </div>
      </aside>
    </>
  );
}
