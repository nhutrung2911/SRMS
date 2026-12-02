import { useState, useRef, useEffect } from 'react';
import { Sparkles, X, Send, Loader2, ArrowUpRight } from 'lucide-react';
import api from '@/services/api';
import type { PageId } from '@/types';

interface CopilotMessage {
  role: 'user' | 'assistant';
  text: string;
  mode?: string;
  actions?: { label: string; page: PageId }[];
}

const QUICK_PROMPTS = [
  'Phí sàn & đơn lỗ ngầm hiện tại thế nào?',
  'Sản phẩm nào đang sắp hết hoặc tồn kho chậm?',
  'Tệp khách hàng VIP & At-Risk RFM ra sao?',
  'Top sản phẩm bán chạy nhất cửa hàng?',
];

export function AiCopilotWidget({ onNavigate }: { onNavigate: (page: PageId) => void }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState<CopilotMessage[]>([
    {
      role: 'assistant',
      text: 'Xin chào! Tôi là **SRMS AI Business Copilot**.\nHãy hỏi tôi bất kỳ câu hỏi nào về **doanh thu, lợi nhuận ròng sau phí sàn, hàng tồn kho, hay khách hàng VIP** — tôi sẽ phân tích trực tiếp từ dữ liệu thật của cửa hàng!',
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
      const res = await api.post('/copilot/chat', { message: q });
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
          text: err.response?.data?.detail || 'Không thể kết nối AI Copilot lúc này. Vui lòng thử lại.',
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  // Lightweight markdown bold/newline renderer
  const renderFormatted = (text: string) => {
    return text.split('\n').map((line, i) => {
      const parts = line.split(/(\*\*.*?\*\*)/g);
      return (
        <div key={i} className={line.trim() === '' ? 'h-2' : 'leading-relaxed'}>
          {parts.map((part, j) =>
            part.startsWith('**') && part.endsWith('**') ? (
              <strong key={j} className="font-semibold text-ink-900">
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
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 px-4 py-2.5 rounded-full bg-gradient-to-r from-brand-600 to-indigo-600 text-white shadow-lg hover:shadow-xl hover:scale-[1.02] transition-all text-sm font-semibold"
        >
          <Sparkles className="w-4 h-4" />
          <span>AI Copilot</span>
        </button>
      )}

      {open && (
        <div className="fixed bottom-4 right-4 z-50 w-[min(92vw,410px)] h-[min(80vh,560px)] bg-white rounded-2xl shadow-2xl border border-ink-200 flex flex-col overflow-hidden animate-fade-in">
          {/* Header */}
          <div className="px-4 py-3 bg-gradient-to-r from-brand-700 to-indigo-700 text-white flex items-center justify-between flex-shrink-0">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg bg-white/15 flex items-center justify-center">
                <Sparkles className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-bold leading-tight">SRMS AI Copilot</div>
                <div className="text-[11px] text-brand-100 leading-tight">Real-time MySQL Business Advisor</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="p-1.5 rounded-lg hover:bg-white/15 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-ink-50/50 scrollbar-thin">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs sm:text-[13px] ${
                    m.role === 'user'
                      ? 'bg-brand-600 text-white rounded-br-sm'
                      : 'bg-white border border-ink-200/80 text-ink-700 rounded-bl-sm shadow-sm'
                  }`}
                >
                  {m.role === 'user' ? m.text : renderFormatted(m.text)}
                  {m.mode && m.role === 'assistant' && idx > 0 && (
                    <div className="mt-2 pt-1.5 border-t border-ink-100 flex items-center justify-between gap-2">
                      <span className="text-[10px] uppercase font-semibold tracking-wider text-ink-400">
                        {m.mode === 'gemini' ? '✦ Gemini AI' : '⚡ Live SQL Analytics'}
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
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-brand-50 hover:bg-brand-100 text-brand-700 text-[11px] font-medium transition-colors"
                      >
                        {act.label}
                        <ArrowUpRight className="w-3 h-3" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-ink-400 pl-1">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-brand-500" />
                <span>Đang phân tích dữ liệu cửa hàng...</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick prompts */}
          <div className="px-3 py-2 border-t border-ink-100 bg-white flex gap-1.5 overflow-x-auto scrollbar-thin flex-shrink-0">
            {QUICK_PROMPTS.map((qp) => (
              <button
                key={qp}
                type="button"
                disabled={sending}
                onClick={() => sendQuestion(qp)}
                className="text-[11px] px-2.5 py-1 rounded-full border border-ink-200 hover:border-brand-400 hover:bg-brand-50 text-ink-600 whitespace-nowrap flex-shrink-0 transition-colors"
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
              placeholder="Hỏi về lãi lỗ, phí sàn, tồn kho, VIP..."
              className="flex-1 h-9 px-3 rounded-lg border border-ink-200 text-xs sm:text-sm focus:outline-none focus:border-brand-500"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="h-9 w-9 rounded-lg bg-brand-600 hover:bg-brand-700 text-white flex items-center justify-center disabled:opacity-40 transition-colors flex-shrink-0"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
}
