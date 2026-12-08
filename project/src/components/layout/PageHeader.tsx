import type { BreadcrumbItem, PageId } from '@/types';
import { Breadcrumb } from './Breadcrumb';
import { useI18n } from '@/lib/i18n';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  breadcrumbs?: BreadcrumbItem[];
  onNavigate?: (page: PageId, params?: Record<string, string>) => void;
  actions?: React.ReactNode;
}

export function PageHeader({ title, subtitle, breadcrumbs, onNavigate, actions }: PageHeaderProps) {
  const { tx } = useI18n();
  return (
    <div className="mb-5">
      {breadcrumbs && onNavigate && (
        <div className="mb-2">
          <Breadcrumb items={breadcrumbs} onNavigate={onNavigate} />
        </div>
      )}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="min-w-0">
          <h1 className="text-lg sm:text-xl font-semibold text-ink-950 tracking-tight">{tx(title)}</h1>
          {subtitle && <p className="text-[13px] text-ink-500 mt-0.5 max-w-2xl">{tx(subtitle)}</p>}
        </div>
        {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
      </div>
    </div>
  );
}
