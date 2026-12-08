import { useState, useRef, useEffect } from 'react';
import { MessageSquareText, X, Send, Loader2, ArrowUpRight } from 'lucide-react';
import api from '@/services/api';
import { useI18n } from '@/lib/i18n';
import type { PageId } from '@/types';

interface CopilotMessage {
  role: 'user' | 'assistant';
  text: string;
  mode?: string;
  actions?: { label: string; page: PageId }[];
}

const QUICK_PROMPTS = [
  'Show platform fee impact & loss-making orders',
  'Which SKUs are low on stock or slow-moving?',
  'Summarize VIP & At-Risk RFM customer segments',
  'Top net-profit SKUs this period',
];

export function AiCopilotWidget({ onNavigate }: { onNavigate: (page: PageId) => void }) {
  const { lang, t } = useI18n();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState<CopilotMessage[]>([
    {
      role: 'assistant',
      text: 'Ask any question about **net margin after marketplace fees, bleeding orders, stockout horizons, or RFM cohorts** — responses are computed directly against your live workspace ledger.',
      mode: 'smart-analytics',
    },
  ]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, open]);

  const sendQuestion = async (questionText: string) => {
    const q = questionText.trim();
    if (!q || sending) return;

    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setInput('');
    setSending(true);
    try {
      const res = await api.post('/copilot/chat', { message: q, language: lang });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.data.reply,
          mode: res.data.mode,
          actions: res.data.suggested_actions || [],
        },
      ]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: err.response?.data?.detail || 'Unable to reach the analytics assistant right now. Please try again.',
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const renderFormatted = (text: string) => {
    return text.split('\n').map((line, i) => {
      const parts = line.split(/(\*\*.*?\*\*)/g);
      return (
        <div key={i} className={line.trim() === '' ? 'h-2' : 'leading-relaxed'}>
          {parts.map((part, j) =>
            part.startsWith('**') && part.endsWith('**') ? (
              <strong key={j} className="font-semibold text-ink-950">
                {part.slice(2, -2)}
              </strong>
            ) : (
              <span key={j}>{part}</span>
            ),
          )}
        </div>
      );
    });
  };

  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 px-3.5 py-2 rounded-md bg-ink-900 hover:bg-ink-800 text-white border border-ink-950 shadow-pop transition-colors text-[13px] font-medium"
        >
          <MessageSquareText className="w-4 h-4 text-ink-300" />
          <span>{t('copilot.button')}</span>
        </button>
      )}

      {open && (
        <div className="fixed bottom-4 right-4 z-50 w-[min(92vw,400px)] h-[min(78vh,540px)] bg-white rounded-xl shadow-pop border border-ink-200 flex flex-col overflow-hidden animate-fade-in">
          {/* Crisp Dark Header */}
          <div className="px-4 py-3 bg-ink-950 text-white flex items-center justify-between flex-shrink-0 border-b border-ink-800">
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded bg-ink-800 border border-ink-700 flex items-center justify-center">
                <MessageSquareText className="w-3.5 h-3.5 text-ink-200" />
              </div>
              <div>
                <div className="text-[13px] font-semibold leading-tight">{t('copilot.title')}</div>
                <div className="text-[11px] text-ink-400 leading-tight">{t('copilot.subtitle')}</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="p-1 rounded hover:bg-ink-800 text-ink-400 hover:text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-canvas scrollbar-thin">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[88%] rounded-lg px-3 py-2 text-[13px] ${
                    m.role === 'user'
                      ? 'bg-ink-900 text-white'
                      : 'bg-white border border-ink-200 text-ink-700 shadow-card'
                  }`}
                >
                  {m.role === 'user' ? m.text : renderFormatted(m.text)}
                  {m.mode && m.role === 'assistant' && idx > 0 && (
                    <div className="mt-2 pt-1.5 border-t border-ink-100 flex items-center justify-between gap-2">
                      <span className="text-[10px] font-mono uppercase tracking-wider text-ink-400">
                        {m.mode === 'gemini' ? 'LLM + Ledger' : 'SQL Ledger Engine'}
                      </span>
                    </div>
                  )}
                </div>
                {m.actions && m.actions.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mt-1.5 max-w-[88%]">
                    {m.actions.map((act, aIdx) => (
                      <button
                        key={aIdx}
                        type="button"
                        onClick={() => {
                          onNavigate(act.page);
                          setOpen(false);
                        }}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-ink-200 bg-white hover:bg-ink-50 text-ink-800 text-[11px] font-medium transition-colors"
                      >
                        {act.label}
                        <ArrowUpRight className="w-3 h-3 text-ink-400" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-ink-500 pl-1">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-ink-700" />
                <span>{t('copilot.querying')}</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick prompts */}
          <div className="px-3 py-2 border-t border-ink-200 bg-white flex gap-1.5 overflow-x-auto scrollbar-thin flex-shrink-0">
            {QUICK_PROMPTS.map((qp) => (
              <button
                key={qp}
                type="button"
                disabled={sending}
                onClick={() => sendQuestion(qp)}
                className="text-[11px] px-2.5 py-1 rounded border border-ink-200 hover:border-ink-400 hover:bg-ink-50 text-ink-600 whitespace-nowrap flex-shrink-0 transition-colors"
              >
                {qp}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            className="p-2.5 border-t border-ink-200 bg-white flex items-center gap-2 flex-shrink-0"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t('copilot.placeholder')}
              className="flex-1 h-8.5 px-3 rounded-md border border-ink-200 text-[13px] focus:outline-none focus:border-ink-500"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="h-8.5 w-8.5 p-2 rounded-md bg-ink-900 hover:bg-ink-800 text-white flex items-center justify-center disabled:opacity-40 transition-colors flex-shrink-0"
            >
              <Send className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>
      )}
    </>
  );
}
