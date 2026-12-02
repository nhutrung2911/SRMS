import { useState, useRef } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import api from '@/services/api';
import { Upload, FileSpreadsheet, Download, AlertTriangle, CheckCircle2, ArrowLeft } from 'lucide-react';

interface ImportOrdersModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
  addToast?: (t: any) => void;
}

const CHANNELS = [
  { id: 'shopee', name: 'Shopee', desc: 'Báo cáo đơn hàng Shopee Seller Center (Phí cố định, Dịch vụ, Thanh toán)' },
  { id: 'tiktok', name: 'TikTok Shop', desc: 'Order export TikTok Shop (Commission, Shipping, Affiliate)' },
  { id: 'kiotviet', name: 'KiotViet', desc: 'Danh sách hóa đơn xuất Excel từ KiotViet' },
  { id: 'standard', name: 'Mẫu chuẩn SRMS', desc: 'File Excel chuẩn đa kênh (Website / D2C / Tùy chỉnh)' },
];

const fmtVnd = (v: number) => new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(v || 0);

export function ImportOrdersModal({ open, onClose, onSuccess, addToast }: ImportOrdersModalProps) {
  const [channel, setChannel] = useState('shopee');
  const [file, setFile] = useState<File | null>(null);
  const [previewData, setPreviewData] = useState<any>(null);
  const [parsing, setParsing] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [downloadingTpl, setDownloadingTpl] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const resetAll = () => {
    setFile(null);
    setPreviewData(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleClose = () => {
    resetAll();
    onClose();
  };

  const handleDownloadTemplate = async (ch: string) => {
    setDownloadingTpl(true);
    try {
      const res = await api.get(`/imports/template/${ch}`, { responseType: 'blob' });
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `srms_template_${ch}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
      addToast?.({ type: 'success', title: 'Template Downloaded', message: `Downloaded srms_template_${ch}.xlsx` });
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Download Failed', message: 'Could not download sample template.' });
    } finally {
      setDownloadingTpl(false);
    }
  };

  const handlePreview = async () => {
    if (!file) {
      addToast?.({ type: 'warning', title: 'Missing File', message: 'Please select an .xlsx or .csv file first.' });
      return;
    }
    setParsing(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('channel', channel);
      const res = await api.post('/imports/preview', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setPreviewData(res.data);
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: 'Parse Failed',
        message: err.response?.data?.detail || err.response?.data?.message || 'Could not parse uploaded file.',
      });
    } finally {
      setParsing(false);
    }
  };

  const handleCommit = async () => {
    if (!file) return;
    setCommitting(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('channel', channel);
      const res = await api.post('/imports/commit', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      addToast?.({
        type: 'success',
        title: 'Import Completed',
        message: res.data.message || 'Orders imported and RFM / Profit Analytics updated.',
      });
      resetAll();
      onSuccess();
      onClose();
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: 'Import Failed',
        message: err.response?.data?.detail || 'Failed to save imported orders.',
      });
    } finally {
      setCommitting(false);
    }
  };

  const summary = previewData?.summary;
  const previewRows: any[] = previewData?.preview || [];

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={previewData ? 'Preview Omnichannel Profit & Fees' : 'Import Orders from Excel / CSV'}
      size="lg"
      footer={
        previewData ? (
          <>
            <Button variant="secondary" icon={<ArrowLeft className="w-4 h-4" />} onClick={() => setPreviewData(null)}>
              Back
            </Button>
            <Button
              variant="primary"
              loading={committing}
              disabled={!summary || summary.new_orders === 0}
              icon={<CheckCircle2 className="w-4 h-4" />}
              onClick={handleCommit}
            >
              Confirm Import ({summary?.new_orders || 0} New Orders)
            </Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={handleClose}>Cancel</Button>
            <Button variant="primary" loading={parsing} disabled={!file} onClick={handlePreview}>
              Analyze & Preview Profit
            </Button>
          </>
        )
      }
    >
      {!previewData ? (
        <div className="space-y-5">
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold text-ink-600 uppercase tracking-wider">
                1. Select Sales Channel Format
              </label>
              <Button
                variant="secondary"
                size="sm"
                loading={downloadingTpl}
                icon={<Download className="w-3.5 h-3.5" />}
                onClick={() => handleDownloadTemplate(channel)}
              >
                Download {CHANNELS.find((c) => c.id === channel)?.name} Sample (.xlsx)
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {CHANNELS.map((c) => {
                const active = channel === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setChannel(c.id)}
                    className={`text-left p-3 rounded-xl border transition-all ${
                      active
                        ? 'border-brand-500 bg-brand-50/50 ring-1 ring-brand-500'
                        : 'border-ink-200 hover:border-ink-300 bg-white'
                    }`}
                  >
                    <div className="text-sm font-semibold text-ink-900">{c.name}</div>
                    <div className="text-xs text-ink-500 mt-0.5 leading-snug">{c.desc}</div>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-ink-600 uppercase tracking-wider mb-2">
              2. Upload Order Export File (.xlsx, .xls, .csv)
            </label>
            <div
              onClick={() => fileInputRef.current?.click()}
              className="border-2 border-dashed border-ink-200 hover:border-brand-400 rounded-xl p-6 text-center cursor-pointer transition-colors bg-ink-50/40"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".xlsx,.xls,.csv"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              {file ? (
                <div className="flex flex-col items-center gap-1.5">
                  <FileSpreadsheet className="w-8 h-8 text-success-600" />
                  <div className="text-sm font-semibold text-ink-900">{file.name}</div>
                  <div className="text-xs text-ink-500">{(file.size / 1024).toFixed(1)} KB · Click to change file</div>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-1.5">
                  <Upload className="w-8 h-8 text-ink-400" />
                  <div className="text-sm font-medium text-ink-700">Click to choose Excel or CSV file</div>
                  <div className="text-xs text-ink-400">
                    Automatically maps SKU COGS, deduplicates existing order codes, and calculates true net profit.
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {summary.loss_making_orders > 0 && (
            <div className="flex items-start gap-2.5 p-3 rounded-xl bg-danger-50 border border-danger-200 text-danger-800 text-xs">
              <AlertTriangle className="w-4 h-4 text-danger-600 flex-shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold">Hidden Loss Alert:</span> Detected{' '}
                <strong>{summary.loss_making_orders}</strong> order(s) with negative net profit after platform fees,
                shipping & discounts!
              </div>
            </div>
          )}

          {summary.warnings?.map((w: string, i: number) => (
            <div key={i} className="p-2.5 rounded-lg bg-warning-50 border border-warning-200 text-warning-800 text-xs">
              {w}
            </div>
          ))}

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-lg bg-ink-50 border border-ink-100">
              <div className="text-[11px] text-ink-500">New Orders</div>
              <div className="text-lg font-bold text-ink-900">{summary.new_orders}</div>
              <div className="text-[11px] text-ink-400">{summary.skipped_duplicates} duplicates skipped</div>
            </div>
            <div className="p-3 rounded-lg bg-ink-50 border border-ink-100">
              <div className="text-[11px] text-ink-500">Net Revenue</div>
              <div className="text-base font-bold text-brand-700 truncate">{fmtVnd(summary.net_revenue)}</div>
              <div className="text-[11px] text-ink-400">COGS: {fmtVnd(summary.total_cogs)}</div>
            </div>
            <div className="p-3 rounded-lg bg-ink-50 border border-ink-100">
              <div className="text-[11px] text-ink-500">Total Platform & Ship Fees</div>
              <div className="text-base font-bold text-danger-600 truncate">-{fmtVnd(summary.total_fees)}</div>
              <div className="text-[11px] text-ink-400">
                {summary.net_revenue > 0 ? ((summary.total_fees / summary.net_revenue) * 100).toFixed(1) : 0}% of revenue
              </div>
            </div>
            <div className="p-3 rounded-lg bg-ink-50 border border-ink-100">
              <div className="text-[11px] text-ink-500">True Net Profit</div>
              <div className={`text-base font-bold truncate ${summary.true_net_profit >= 0 ? 'text-success-600' : 'text-danger-600'}`}>
                {fmtVnd(summary.true_net_profit)}
              </div>
              <div className="text-[11px] text-ink-400">After all fees & COGS</div>
            </div>
          </div>

          <div className="max-h-64 overflow-y-auto border border-ink-200 rounded-lg">
            <table className="w-full text-xs">
              <thead className="bg-ink-50 sticky top-0 border-b border-ink-200">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold text-ink-600">Order Code</th>
                  <th className="px-3 py-2 text-left font-semibold text-ink-600">Customer</th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-600">Revenue</th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-600">Fees</th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-600">Net Profit</th>
                  <th className="px-3 py-2 text-center font-semibold text-ink-600">State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {previewRows.map((r, i) => (
                  <tr key={i} className={r.is_loss ? 'bg-danger-50/40' : ''}>
                    <td className="px-3 py-2 font-medium text-ink-900 whitespace-nowrap">{r.order_code}</td>
                    <td className="px-3 py-2 text-ink-600 truncate max-w-[140px]">{r.customer_name}</td>
                    <td className="px-3 py-2 text-right tabular-nums whitespace-nowrap">{fmtVnd(r.final_amount)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-danger-600 whitespace-nowrap">-{fmtVnd(r.total_fees)}</td>
                    <td className={`px-3 py-2 text-right font-semibold tabular-nums whitespace-nowrap ${r.net_profit < 0 ? 'text-danger-600' : 'text-success-600'}`}>
                      {fmtVnd(r.net_profit)}
                    </td>
                    <td className="px-3 py-2 text-center whitespace-nowrap">
                      {r.is_duplicate ? (
                        <Badge variant="neutral">Duplicate</Badge>
                      ) : r.is_loss ? (
                        <Badge variant="danger">Loss</Badge>
                      ) : (
                        <Badge variant="success">Ready</Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Modal>
  );
}
