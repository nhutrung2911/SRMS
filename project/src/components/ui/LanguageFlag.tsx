import type { AppLanguage } from '@/lib/locales';
import { cn } from '@/lib/utils';

interface LanguageFlagProps {
  code: AppLanguage;
  className?: string;
}

/**
 * Crisp inline SVG national flags (20x14 viewBox) so flags render sharply on Windows,
 * macOS, and Linux without relying on OS emoji fonts or external image CDNs.
 */
export function LanguageFlag({ code, className }: LanguageFlagProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center justify-center w-5 h-3.5 rounded-[2px] overflow-hidden ring-1 ring-ink-950/12 flex-shrink-0 shadow-[0_0.5px_1px_rgba(0,0,0,0.06)]',
        className,
      )}
      aria-hidden="true"
    >
      {code === 'vi' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#DA251D" />
          <polygon
            points="10,2.7 11.05,5.9 14.4,5.9 11.7,7.85 12.75,11.05 10,9.1 7.25,11.05 8.3,7.85 5.6,5.9 8.95,5.9"
            fill="#FFFF00"
          />
        </svg>
      )}

      {code === 'en' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#FFFFFF" />
          <path
            d="M0,0 H20 V1.08 H0 Z M0,2.15 H20 V3.23 H0 Z M0,4.31 H20 V5.38 H0 Z M0,6.46 H20 V7.54 H0 Z M0,8.62 H20 V9.69 H0 Z M0,10.77 H20 V11.85 H0 Z M0,12.92 H20 V14 H0 Z"
            fill="#B22234"
          />
          <rect width="8.6" height="7.54" fill="#3C3B6E" />
          <g fill="#FFFFFF">
            <circle cx="1.6" cy="1.5" r="0.45" />
            <circle cx="3.4" cy="1.5" r="0.45" />
            <circle cx="5.2" cy="1.5" r="0.45" />
            <circle cx="7.0" cy="1.5" r="0.45" />
            <circle cx="2.5" cy="2.9" r="0.45" />
            <circle cx="4.3" cy="2.9" r="0.45" />
            <circle cx="6.1" cy="2.9" r="0.45" />
            <circle cx="1.6" cy="4.3" r="0.45" />
            <circle cx="3.4" cy="4.3" r="0.45" />
            <circle cx="5.2" cy="4.3" r="0.45" />
            <circle cx="7.0" cy="4.3" r="0.45" />
            <circle cx="2.5" cy="5.8" r="0.45" />
            <circle cx="4.3" cy="5.8" r="0.45" />
            <circle cx="6.1" cy="5.8" r="0.45" />
          </g>
        </svg>
      )}

      {code === 'zh' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#EE1C25" />
          <polygon
            points="4.2,1.8 4.75,3.5 6.5,3.5 5.1,4.55 5.65,6.25 4.2,5.2 2.75,6.25 3.3,4.55 1.9,3.5 3.65,3.5"
            fill="#FFFF00"
          />
          <g fill="#FFFF00">
            <circle cx="7.8" cy="1.6" r="0.5" />
            <circle cx="9.1" cy="2.9" r="0.5" />
            <circle cx="9.1" cy="4.8" r="0.5" />
            <circle cx="7.8" cy="6.2" r="0.5" />
          </g>
        </svg>
      )}

      {code === 'ja' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#FFFFFF" />
          <circle cx="10" cy="7" r="4.1" fill="#BC002D" />
        </svg>
      )}

      {code === 'ko' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#FFFFFF" />
          <circle cx="10" cy="7" r="3.4" fill="#CD2E3A" />
          <path d="M6.6,7 A3.4,3.4 0 0,0 13.4,7 A1.7,1.7 0 0,0 10,7 A1.7,1.7 0 0,1 6.6,7 Z" fill="#0047A0" />
          <g stroke="#111111" strokeWidth="0.7" strokeLinecap="round">
            <line x1="4.1" y1="3.6" x2="5.5" y2="2.2" />
            <line x1="4.7" y1="4.2" x2="6.1" y2="2.8" />
            <line x1="14.5" y1="2.2" x2="15.9" y2="3.6" />
            <line x1="13.9" y1="2.8" x2="15.3" y2="4.2" />
            <line x1="4.1" y1="10.4" x2="5.5" y2="11.8" />
            <line x1="14.5" y1="11.8" x2="15.9" y2="10.4" />
          </g>
        </svg>
      )}

      {code === 'th' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#A51931" />
          <rect y="2.33" width="20" height="9.34" fill="#F4F5F8" />
          <rect y="4.66" width="20" height="4.68" fill="#2D2A4A" />
        </svg>
      )}

      {code === 'id' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="7" fill="#CE1126" />
          <rect y="7" width="20" height="7" fill="#FFFFFF" />
        </svg>
      )}

      {code === 'fr' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="6.67" height="14" fill="#002395" />
          <rect x="6.67" width="6.66" height="14" fill="#FFFFFF" />
          <rect x="13.33" width="6.67" height="14" fill="#ED2939" />
        </svg>
      )}

      {code === 'es' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="14" fill="#AA151B" />
          <rect y="3.5" width="20" height="7" fill="#F1BF00" />
          <rect x="4.5" y="5.2" width="1.8" height="3.6" rx="0.4" fill="#AA151B" />
        </svg>
      )}

      {code === 'de' && (
        <svg viewBox="0 0 20 14" className="w-full h-full">
          <rect width="20" height="4.67" fill="#111111" />
          <rect y="4.67" width="20" height="4.66" fill="#DD0000" />
          <rect y="9.33" width="20" height="4.67" fill="#FFCE00" />
        </svg>
      )}
    </span>
  );
}
