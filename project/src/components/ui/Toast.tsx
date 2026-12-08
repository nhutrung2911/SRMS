import { CheckCircle2, AlertCircle, Info, XCircle, X } from 'lucide-react';
import { cn } from '@/lib/utils';

export type ToastType = 'success' | 'error' | 'danger' | 'info' | 'warning';

export interface Toast {
  id: string;
  type: ToastType;
  title: string;
  message?: string;
}

interface ToastContainerProps {
  toasts: Toast[];
  onDismiss: (id: string) => void;
}

const config: Record<ToastType, { icon: typeof Info; color: string }> = {
  success: { icon: CheckCircle2, color: 'text-success-600' },
  error: { icon: XCircle, color: 'text-danger-600' },
  danger: { icon: XCircle, color: 'text-danger-600' },
  warning: { icon: AlertCircle, color: 'text-warning-600' },
  info: { icon: Info, color: 'text-ink-600' },
};

export function ToastContainer({ toasts, onDismiss }: ToastContainerProps) {
  return (
    <div className="fixed bottom-4 right-4 z-[60] space-y-2 w-80 max-w-[calc(100vw-2rem)]">
      {toasts.map((toast) => {
        const c = config[toast.type] || config.info;
        const Icon = c.icon;
        return (
          <div
            key={toast.id}
            className={cn(
              'flex items-start gap-2.5 px-3.5 py-3 rounded-lg border border-ink-200 bg-white shadow-pop animate-slide-in-right',
            )}
          >
            <Icon className={cn('w-4 h-4 mt-0.5 flex-shrink-0', c.color)} />
            <div className="flex-1 min-w-0">
              <div className="text-[13px] font-medium text-ink-900 leading-snug">{toast.title}</div>
              {toast.message && <div className="text-xs text-ink-500 mt-0.5 leading-relaxed">{toast.message}</div>}
            </div>
            <button onClick={() => onDismiss(toast.id)} className="flex-shrink-0 text-ink-400 hover:text-ink-700">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
