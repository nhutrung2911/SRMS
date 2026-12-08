import { getPreferences } from '@/lib/i18n';

export const formatCurrency = (v: number, compact = true): string => {
  const num = Number(v || 0);
  const prefs = getPreferences();
  const useCompact = compact && prefs.numberFormat === 'compact';

  if (useCompact) {
    if (Math.abs(num) >= 1_000_000_000) return `₫${(num / 1_000_000_000).toFixed(1)}B`;
    if (Math.abs(num) >= 1_000_000) return `₫${(num / 1_000_000).toFixed(1)}M`;
    if (Math.abs(num) >= 1_000) return `₫${(num / 1_000).toFixed(0)}K`;
  }
  return `₫${Math.round(num).toLocaleString('en-US')}`;
};

export const formatNumber = (v: number): string => Number(v || 0).toLocaleString('en-US');
