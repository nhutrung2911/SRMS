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
  {
    id: 'shopee',
    name: 'Shopee',
    desc: 'Shopee Seller Center export (commission, service & payment fees)',
  },
  {
    id: 'tiktok',
    name: 'TikTok Shop',
    desc: 'TikTok Shop order export (platform commission, shipping & affiliate)',
  },
  {
    id: 'kiotviet',
    name: 'KiotViet POS',
    desc: 'KiotViet retail invoice spreadsheet export (.xlsx / .csv)',
  },
  {
    id: 'standard',
    name: 'Standard SRMS',
    desc: 'Universal omnichannel template (D2C webstore or custom POS)',
  },
];

const fmtVnd = (v: number) => `₫${Math.round(v || 0).toLocaleString('en-US')}`;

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
      addToast?.({ type: 'success', title: 'Template Downloaded', message: `Saved srms_template_${ch}.xlsx` });
    } catch {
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
        message: res.data.message || 'Orders reconciled and margin metrics updated.',
      });
      resetAll();
      onSuccess();
      onClose();
    } catch (err: any) {
      addToast?.({
        type: 'error',
        title: 'Import Failed',
        message: err.response?.data?.detail || 'Failed to commit imported orders.',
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
      title={previewData ? 'Reconciliation Preview — Fees & Net Profit' : 'Import Marketplace / POS Orders'}
      size="lg"
      footer={
        previewData ? (
          <>
            <Button variant="secondary" icon={<ArrowLeft className="w-3.5 h-3.5" />} onClick={() => setPreviewData(null)}>
              Back
            </Button>
            <Button
              variant="primary"
              loading={committing}
              disabled={!summary || summary.new_orders === 0}
              icon={<CheckCircle2 className="w-3.5 h-3.5" />}
              onClick={handleCommit}
            >
              Commit {summary?.new_orders || 0} Orders
            </Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={handleClose}>
              Cancel
            </Button>
            <Button variant="primary" loading={parsing} disabled={!file} onClick={handlePreview}>
              Preview Margin Waterfall
            </Button>
          </>
        )
      }
    >
      {!previewData ? (
        <div className="space-y-5">
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold text-ink-700">1. Channel export format</label>
              <Button
                variant="secondary"
                size="sm"
                loading={downloadingTpl}
                icon={<Download className="w-3.5 h-3.5" />}
                onClick={() => handleDownloadTemplate(channel)}
              >
                Sample {CHANNELS.find((c) => c.id === channel)?.name} (.xlsx)
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {CHANNELS.map((c) => {
                const active = channel === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setChannel(c.id)}
                    className={`text-left p-3 rounded-lg border transition-all ${
                      active
                        ? 'border-ink-900 bg-ink-50/70 ring-1 ring-ink-900'
                        : 'border-ink-200 hover:border-ink-300 bg-white'
                    }`}
                  >
                    <div className="text-[13px] font-semibold text-ink-950">{c.name}</div>
                    <div className="text-xs text-ink-500 mt-0.5 leading-snug">{c.desc}</div>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-ink-700 mb-2">
              2. Spreadsheet file (.xlsx, .xls, .csv)
            </label>
            <div
              onClick={() => fileInputRef.current?.click()}
              className="border border-dashed border-ink-300 hover:border-ink-500 rounded-lg p-6 text-center cursor-pointer transition-colors bg-ink-50/50"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".xlsx,.xls,.csv"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              {file ? (
                <div className="flex flex-col items-center gap-1">
                  <FileSpreadsheet className="w-6 h-6 text-success-600 mb-0.5" />
                  <div className="text-[13px] font-semibold text-ink-900">{file.name}</div>
                  <div className="text-xs text-ink-500">{(file.size / 1024).toFixed(1)} KB · Click to replace</div>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-1">
                  <Upload className="w-6 h-6 text-ink-400 mb-0.5" />
                  <div className="text-[13px] font-medium text-ink-800">Select spreadsheet to upload</div>
                  <div className="text-xs text-ink-500">
                    Deduplicates order IDs, matches SKU unit costs, and strips platform & shipping fees.
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4 tabular-nums">
          {summary.loss_making_orders > 0 && (
            <div className="flex items-start gap-2.5 p-3 rounded-lg bg-danger-50 border border-danger-200 text-danger-800 text-xs">
              <AlertTriangle className="w-4 h-4 text-danger-600 flex-shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold">Margin Erosion Detected:</span>{' '}
                <strong>{summary.loss_making_orders}</strong> order(s) yield negative net profit after platform fees,
                shipping subsidies & vouchers.
              </div>
            </div>
          )}

          {summary.warnings?.map((w: string, i: number) => (
            <div key={i} className="p-2.5 rounded-md bg-warning-50 border border-warning-200 text-warning-800 text-xs">
              {w}
            </div>
          ))}

          <div className="grid grid-cols-2 sm:grid-cols-4 border border-ink-200 rounded-lg divide-y sm:divide-y-0 sm:divide-x divide-ink-200 bg-white">
            <div className="p-3">
              <div className="text-[11px] text-ink-500">New Orders</div>
              <div className="text-base font-semibold text-ink-950 mt-0.5">{summary.new_orders}</div>
              <div className="text-[11px] text-ink-400">{summary.skipped_duplicates} duplicates skipped</div>
            </div>
            <div className="p-3">
              <div className="text-[11px] text-ink-500">Net Revenue</div>
              <div className="text-base font-semibold text-ink-950 truncate mt-0.5">{fmtVnd(summary.net_revenue)}</div>
              <div className="text-[11px] text-ink-400">COGS: {fmtVnd(summary.total_cogs)}</div>
            </div>
            <div className="p-3">
              <div className="text-[11px] text-ink-500">Platform & Ship Fees</div>
              <div className="text-base font-semibold text-danger-600 truncate mt-0.5">-{fmtVnd(summary.total_fees)}</div>
              <div className="text-[11px] text-ink-400">
                {summary.net_revenue > 0 ? ((summary.total_fees / summary.net_revenue) * 100).toFixed(1) : 0}% of revenue
              </div>
            </div>
            <div className="p-3">
              <div className="text-[11px] text-ink-500">True Net Profit</div>
              <div
                className={`text-base font-semibold truncate mt-0.5 ${
                  summary.true_net_profit >= 0 ? 'text-success-600' : 'text-danger-600'
                }`}
              >
                {fmtVnd(summary.true_net_profit)}
              </div>
              <div className="text-[11px] text-ink-400">After all fees & COGS</div>
            </div>
          </div>

          <div className="max-h-64 overflow-y-auto border border-ink-200 rounded-lg">
            <table className="w-full text-xs">
              <thead className="bg-ink-50 sticky top-0 border-b border-ink-200">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Order ID
                  </th>
                  <th className="px-3 py-2 text-left font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Customer
                  </th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Revenue
                  </th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Fees
                  </th>
                  <th className="px-3 py-2 text-right font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Net Profit
                  </th>
                  <th className="px-3 py-2 text-center font-semibold text-ink-500 uppercase tracking-wider text-[10px]">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {previewRows.map((r, i) => (
                  <tr key={i} className={r.is_loss ? 'bg-danger-50/40' : ''}>
                    <td className="px-3 py-2 font-mono font-medium text-ink-900 whitespace-nowrap">{r.order_code}</td>
                    <td className="px-3 py-2 text-ink-600 truncate max-w-[140px]">{r.customer_name}</td>
                    <td className="px-3 py-2 text-right whitespace-nowrap">{fmtVnd(r.final_amount)}</td>
                    <td className="px-3 py-2 text-right text-danger-600 whitespace-nowrap">-{fmtVnd(r.total_fees)}</td>
                    <td
                      className={`px-3 py-2 text-right font-semibold whitespace-nowrap ${
                        r.net_profit < 0 ? 'text-danger-600' : 'text-success-600'
                      }`}
                    >
                      {fmtVnd(r.net_profit)}
                    </td>
                    <td className="px-3 py-2 text-center whitespace-nowrap">
                      {r.is_duplicate ? (
                        <Badge variant="neutral">Duplicate</Badge>
                      ) : r.is_loss ? (
                        <Badge variant="danger">Bleeding</Badge>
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
