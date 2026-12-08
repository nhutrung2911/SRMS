import { cn } from '@/lib/utils';
import { X } from 'lucide-react';
import { useEffect } from 'react';
import { useI18n } from '@/lib/i18n';

type ModalSize = 'sm' | 'md' | 'lg' | 'xl';

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  width?: string;
  size?: ModalSize;
}

const sizeMap: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
};

export function Modal({ open, onClose, title, children, footer, width, size = 'md' }: ModalProps) {
  const { tx } = useI18n();

  useEffect(() => {
    if (open) {
      document.body.style.overflow = 'hidden';
      return () => {
        document.body.style.overflow = '';
      };
    }
  }, [open]);

  if (!open) return null;

  const resolvedWidth = width || sizeMap[size];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-ink-950/35 backdrop-blur-[1px] animate-fade-in" onClick={onClose} />
      <div
        className={cn(
          'relative w-full bg-white rounded-xl border border-ink-200 shadow-pop flex flex-col max-h-[90vh] animate-fade-in',
          resolvedWidth,
        )}
      >
        {title && (
          <div className="flex items-center justify-between px-5 py-3.5 border-b border-ink-200">
            <h3 className="text-[15px] font-semibold text-ink-900 tracking-tight">{tx(title)}</h3>
            <button
              onClick={onClose}
              className="p-1 rounded-md text-ink-400 hover:bg-ink-100 hover:text-ink-700 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}
        <div className="overflow-y-auto scrollbar-thin px-5 py-4">{children}</div>
        {footer && (
          <div className="flex items-center justify-end gap-2.5 px-5 py-3.5 border-t border-ink-200 bg-ink-50/50 rounded-b-xl">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
