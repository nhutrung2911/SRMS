import { useState, useCallback, useEffect } from 'react';
import type { PageId, BreadcrumbItem } from '@/types';
import { Sidebar } from '@/components/layout/Sidebar';
import { TopNav } from '@/components/layout/TopNav';
import { Breadcrumb } from '@/components/layout/Breadcrumb';
import { ToastContainer, type Toast } from '@/components/ui/Toast';
import { ErrorBoundary } from '@/components/ui/ErrorBoundary';
import { parseRoute, updateBrowserUrl, getPageTitle, type RouteState } from '@/lib/router';

import { DashboardPage } from '@/pages/DashboardPage';
import { RevenueAnalyticsPage } from '@/pages/RevenueAnalyticsPage';
import { ForecastPage } from '@/pages/ForecastPage';
import { ProductAnalyticsPage } from '@/pages/ProductAnalyticsPage';
import { OrdersPage } from '@/pages/OrdersPage';
import { CustomersPage } from '@/pages/CustomersPage';
import { CustomerDetailPage } from '@/pages/CustomerDetailPage';
import { InventoryPage } from '@/pages/InventoryPage';

import { PromotionsPage } from '@/pages/PromotionsPage';
import { PromotionDetailPage } from '@/pages/PromotionDetailPage';
import { AIRecommendationsPage } from '@/pages/AIRecommendationsPage';
import { AIInsightDetailPage } from '@/pages/AIInsightDetailPage';
import { ProductsPage } from '@/pages/ProductsPage';
import { ProductDetailPage } from '@/pages/ProductDetailPage';
import { ProductEditPage } from '@/pages/ProductEditPage';
import { UsersPage } from '@/pages/UsersPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { ProfilePage } from '@/pages/ProfilePage';
import { ActivityLogsPage } from '@/pages/ActivityLogsPage';
import { LoginPage } from '@/pages/LoginPage';
import { getCurrentUser, getDefaultPageForRole, isPageAccessible, hasPermission } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { AiCopilotWidget } from '@/components/AiCopilotWidget';

function resolveInitialRoute(): RouteState {
  const token = localStorage.getItem('token');
  const u = getCurrentUser();
  const parsed = parseRoute();

  if (!token) {
    return { page: 'login', params: {} };
  }

  if (parsed) {
    if (parsed.page === 'login') {
      return { page: getDefaultPageForRole(u?.role_id), params: {} };
    }
    if (isPageAccessible(u?.role_id, parsed.page)) {
      return parsed;
    }
  }

  return { page: getDefaultPageForRole(u?.role_id), params: {} };
}

function App() {
  const { prefs, t } = useI18n();
  const [route, setRoute] = useState<RouteState>(resolveInitialRoute);
  const page = route.page;
  const params = route.params;

  const [collapsed, setCollapsed] = useState(() => prefs.compactSidebar);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);

  useEffect(() => {
    setCollapsed(prefs.compactSidebar);
  }, [prefs.compactSidebar]);

  const navigate = useCallback((newPage: PageId, newParams: Record<string, string> = {}, replace: boolean = false) => {
    if (newPage === 'login') {
      setRoute({ page: 'login', params: {} });
      updateBrowserUrl('login', {}, replace);
      return;
    }

    const u = getCurrentUser();
    let targetPage = newPage;
    let targetParams = newParams;

    if (u && !isPageAccessible(u.role_id, newPage)) {
      targetPage = getDefaultPageForRole(u.role_id);
      targetParams = {};
    }

    setRoute({ page: targetPage, params: targetParams });
    updateBrowserUrl(targetPage, targetParams, replace);
    window.scrollTo({ top: 0 });
  }, []);

  // Listen to browser Back/Forward (popstate) and Hash change events
  useEffect(() => {
    updateBrowserUrl(route.page, route.params, true);

    const onLocationChange = () => {
      const token = localStorage.getItem('token');
      const u = getCurrentUser();
      const parsed = parseRoute();

      if (!token) {
        setRoute((prev) => {
          if (prev.page !== 'login') {
            updateBrowserUrl('login', {}, true);
            return { page: 'login', params: {} };
          }
          return prev;
        });
        return;
      }

      if (!parsed || parsed.page === 'login') {
        const defaultPage = getDefaultPageForRole(u?.role_id);
        setRoute({ page: defaultPage, params: {} });
        updateBrowserUrl(defaultPage, {}, true);
        return;
      }

      if (isPageAccessible(u?.role_id, parsed.page)) {
        setRoute(parsed);
        document.title = getPageTitle(parsed.page);
      } else {
        const defaultPage = getDefaultPageForRole(u?.role_id);
        setRoute({ page: defaultPage, params: {} });
        updateBrowserUrl(defaultPage, {}, true);
      }
    };

    window.addEventListener('popstate', onLocationChange);
    window.addEventListener('hashchange', onLocationChange);

    return () => {
      window.removeEventListener('popstate', onLocationChange);
      window.removeEventListener('hashchange', onLocationChange);
    };
  }, []);

  const addToast = useCallback((toast: Omit<Toast, 'id'>) => {
    const id = Math.random().toString(36).slice(2);
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Login page is standalone
  if (page === 'login') {
    return (
      <>
        <LoginPage onSuccess={() => {
          const u = getCurrentUser();
          navigate(getDefaultPageForRole(u?.role_id), {}, true);
        }} />
        <ToastContainer toasts={toasts} onDismiss={dismissToast} />
      </>
    );
  }

  // Build breadcrumb based on current page
  const getBreadcrumbs = (): BreadcrumbItem[] => {
    switch (page) {
      case 'dashboard':
        return [{ label: t('nav.dashboard') }];
      case 'revenue-analytics':
        return [{ label: t('nav.group.analytics') }, { label: t('nav.revenue') }];
      case 'forecast':
        return [{ label: t('nav.group.analytics') }, { label: t('nav.forecast') }];
      case 'products-analytics':
        return [{ label: t('nav.group.commerce') }, { label: t('nav.productsAnalytics') }];
      case 'product-detail':
        return [{ label: t('nav.group.commerce'), page: 'products-analytics' }, { label: t('nav.productsAnalytics'), page: 'products-analytics' }, { label: params.productId ?? 'SKU' }];
      case 'orders':
        return [{ label: t('nav.group.commerce') }, { label: t('nav.orders') }];
      case 'order-detail':
        return [{ label: t('nav.group.commerce'), page: 'orders' }, { label: t('nav.orders'), page: 'orders' }, { label: params.orderId ?? 'Order' }];
      case 'customers-analytics':
        return [{ label: t('nav.group.commerce') }, { label: t('nav.customers') }];
      case 'customer-detail':
        return [{ label: t('nav.group.commerce'), page: 'customers-analytics' }, { label: t('nav.customers'), page: 'customers-analytics' }, { label: params.customerId ?? 'Customer' }];
      case 'inventory':
        return [{ label: t('nav.group.operations') }, { label: t('nav.inventory') }];

      case 'promotions':
        return [{ label: t('nav.group.operations') }, { label: t('nav.promotions') }];
      case 'promotion-detail':
        return [{ label: t('nav.group.operations'), page: 'promotions' }, { label: t('nav.promotions'), page: 'promotions' }, { label: params.promotionId ?? 'Campaign' }];
      case 'ai-recommendations':
        return [{ label: t('nav.group.optimization') }, { label: t('nav.recommendations') }];
      case 'ai-insight-detail':
        return [{ label: t('nav.group.optimization') }, { label: t('nav.insights') }];
      case 'products':
        return [{ label: t('nav.group.commerce') }, { label: t('nav.products') }];
      case 'product-edit':
        return [{ label: t('nav.group.commerce'), page: 'products' }, { label: t('nav.products'), page: 'products' }, { label: params.productId ? 'Edit SKU' : 'New SKU' }];
      case 'users':
        return [{ label: t('nav.group.workspace') }, { label: t('nav.users') }];
      case 'settings':
        return [{ label: t('nav.group.workspace') }, { label: t('nav.settings') }];
      case 'profile':
        return [{ label: t('nav.group.workspace') }, { label: t('nav.settings') }];
      case 'activity-logs':
        return [{ label: t('nav.group.workspace') }, { label: t('nav.activityLogs') }];
      default:
        return [{ label: 'SRMS' }];
    }
  };

  const renderPage = () => {
    switch (page) {
      case 'dashboard': return <DashboardPage navigate={navigate} addToast={addToast} />;
      case 'revenue-analytics': return <RevenueAnalyticsPage navigate={navigate} addToast={addToast} />;
      case 'forecast': return <ForecastPage navigate={navigate} addToast={addToast} />;
      case 'products-analytics': return <ProductAnalyticsPage navigate={navigate} addToast={addToast} />;
      case 'product-detail': return <ProductDetailPage navigate={navigate} productId={params.productId ?? '1'} addToast={addToast} />;
      case 'orders': return <OrdersPage navigate={navigate} initialOrderId={params.orderId} addToast={addToast} />;
      case 'order-detail': return <OrdersPage navigate={navigate} initialOrderId={params.orderId} addToast={addToast} />;
      case 'customers-analytics': return <CustomersPage navigate={navigate} addToast={addToast} />;
      case 'customer-detail': return <CustomerDetailPage navigate={navigate} customerId={params.customerId ?? '1'} addToast={addToast} />;
      case 'inventory': return <InventoryPage navigate={navigate} addToast={addToast} />;

      case 'promotions': return <PromotionsPage navigate={navigate} addToast={addToast} />;
      case 'promotion-detail': return <PromotionDetailPage navigate={navigate} promotionId={params.promotionId ?? '21'} addToast={addToast} />;
      case 'ai-recommendations': return <AIRecommendationsPage navigate={navigate} addToast={addToast} />;
      case 'ai-insight-detail': return <AIInsightDetailPage navigate={navigate} addToast={addToast} />;
      case 'products': return <ProductsPage navigate={navigate} addToast={addToast} />;
      case 'product-edit': return <ProductEditPage navigate={navigate} productId={params.productId} />;
      case 'activity-logs': return <ActivityLogsPage navigate={navigate} />;
      case 'users': return <UsersPage navigate={navigate} addToast={addToast} />;
      case 'settings': return <SettingsPage navigate={navigate} addToast={addToast} />;
      case 'profile': return <ProfilePage navigate={navigate} addToast={addToast} />;
      default: return <DashboardPage navigate={navigate} addToast={addToast} />;
    }
  };

  return (
    <div className="flex min-h-screen w-full max-w-[100vw] overflow-x-clip bg-canvas">
      <Sidebar
        currentPage={page}
        onNavigate={navigate}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed(!collapsed)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex-1 flex flex-col min-w-0">
        <TopNav
          onOpenMobileSidebar={() => setMobileOpen(true)}
          breadcrumb={<Breadcrumb items={getBreadcrumbs()} onNavigate={navigate} />}
          onNavigate={navigate}
        />
        <main className="flex-1 p-3 sm:p-4 lg:p-6 max-w-[1600px] w-full mx-auto min-w-0">
          <ErrorBoundary key={page}>
            {renderPage()}
          </ErrorBoundary>
        </main>
      </div>
      {hasPermission(getCurrentUser(), 'insights.view') && (
        <AiCopilotWidget onNavigate={navigate} />
      )}
      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export default App;
