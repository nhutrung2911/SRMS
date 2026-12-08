import { cn } from '@/lib/utils';
import { useI18n } from '@/lib/i18n';

interface Tab {
  id: string;
  label: string;
  count?: number;
}

interface TabsProps {
  tabs: Tab[];
  activeTab: string;
  onTabChange: (id: string) => void;
  className?: string;
}

export function Tabs({ tabs, activeTab, onTabChange, className }: TabsProps) {
  const { tx } = useI18n();
  return (
    <div className={cn('flex items-center gap-1 border-b border-ink-200 overflow-x-auto scrollbar-thin', className)}>
      {tabs.map((tab) => {
        const isActive = tab.id === activeTab;
        return (
          <button
            key={tab.id}
            onClick={() => onTabChange(tab.id)}
            className={cn(
              'relative px-3 py-2 text-[13px] font-medium transition-colors whitespace-nowrap flex items-center gap-1.5',
              isActive ? 'text-ink-950 font-semibold' : 'text-ink-500 hover:text-ink-800',
            )}
          >
            {tx(tab.label)}
            {tab.count !== undefined && (
              <span
                className={cn(
                  'text-[11px] px-1.5 py-0.5 rounded font-medium tabular-nums',
                  isActive ? 'bg-ink-900 text-white' : 'bg-ink-100 text-ink-600',
                )}
              >
                {tab.count}
              </span>
            )}
            {isActive && <span className="absolute bottom-0 left-0 right-0 h-[2px] bg-ink-900" />}
          </button>
        );
      })}
    </div>
  );
}
