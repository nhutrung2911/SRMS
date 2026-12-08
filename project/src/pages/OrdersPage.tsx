import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { DataTable } from '@/components/ui/DataTable';
import { Drawer } from '@/components/ui/Drawer';
import { Modal } from '@/components/ui/Modal';
import { ImportOrdersModal } from '@/components/ImportOrdersModal';
import { Search, ChevronDown, ChevronLeft, ChevronRight, Plus, Trash2, Upload, QrCode, XCircle } from 'lucide-react';
import api from '@/services/api';
import { getCurrentUser, hasPermission } from '@/lib/auth';

const statusVariant: Record<string, 'success' | 'info' | 'warning' | 'danger' | 'neutral'> = {
  Completed: 'success', Processing: 'info', Confirmed: 'info', Pending: 'warning', Cancelled: 'danger', Refunded: 'neutral',
};

const channelBadgeVariant: Record<string, 'brand' | 'info' | 'warning' | 'success' | 'neutral'> = {
  Shopee: 'warning',
  'TikTok Shop': 'brand',
  KiotViet: 'info',
  'Website / D2C': 'success',
  POS: 'neutral',
};

const formatCurrency = (val: number) => {
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(val);
};

export function OrdersPage({ initialOrderId, addToast }: PageProps & { initialOrderId?: string }) {
  const user = getCurrentUser();
  const canCancelOrRefund = hasPermission(user, 'orders.cancel_refund');
  const canCreateOrder = hasPermission(user, 'orders.create');
  const canImportOrders = hasPermission(user, 'orders.import');
  const canUpdateProgress = hasPermission(user, 'orders.update_progress');

  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [status, setStatus] = useState('all');
  const [channelFilter, setChannelFilter] = useState('all');
  const [importOpen, setImportOpen] = useState(false);
  const [vietqr, setVietqr] = useState<{ bankBin: string; bankName: string; accountNo: string; accountName: string; template: string } | null>(null);
  const [showQr, setShowQr] = useState(false);
  const [orders, setOrders] = useState<any[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalRecords, setTotalRecords] = useState(0);
  const [loading, setLoading] = useState(true);

  // Detail Drawer state
  const [drawerOrder, setDrawerOrder] = useState<string | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  // Create Order Modal state
  const [isCreating, setIsCreating] = useState(false);
  const [customers, setCustomers] = useState<any[]>([]);
  const [products, setProducts] = useState<any[]>([]);
  const [promotions, setPromotions] = useState<any[]>([]);
  const [newOrder, setNewOrder] = useState<{ customer_id: string; items: { product_id: string; quantity: string; unit_price: string; promotion_id: string }[] }>({
    customer_id: '',
    items: []
  });
  const [savingOrder, setSavingOrder] = useState(false);

  // Inline New Customer form state
  const [showNewCustomerForm, setShowNewCustomerForm] = useState(false);
  const [newCustName, setNewCustName] = useState('');
  const [newCustPhone, setNewCustPhone] = useState('');
  const [newCustEmail, setNewCustEmail] = useState('');
  const [newCustAddress, setNewCustAddress] = useState('');
  const [savingNewCustomer, setSavingNewCustomer] = useState(false);

  const handleCreateInlineCustomer = async () => {
    if (!newCustName.trim()) {
      addToast?.({ type: 'warning', title: 'Validation', message: 'Customer name is required.' });
      return;
    }
    setSavingNewCustomer(true);
    try {
      const res = await api.post('/customers', {
        name: newCustName.trim(),
        phone: newCustPhone.trim() ? newCustPhone.trim() : null,
        email: newCustEmail.trim() ? newCustEmail.trim() : null,
        address: newCustAddress.trim() ? newCustAddress.trim() : null,
      });
      const createdId = res.data.customer_id || res.data.id;
      const createdCustomer = {
        id: createdId,
        name: newCustName.trim(),
        phone: newCustPhone.trim() || 'No phone',
      };
      setCustomers(prev => [createdCustomer, ...prev]);
      setNewOrder(prev => ({ ...prev, customer_id: createdId.toString() }));
      addToast?.({ type: 'success', title: 'Customer Created', message: `Customer "${newCustName.trim()}" created and selected.` });
      setNewCustName('');
      setNewCustPhone('');
      setNewCustEmail('');
      setNewCustAddress('');
      setShowNewCustomerForm(false);
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Creation Failed', message: err.response?.data?.message || 'Error creating customer.' });
    } finally {
      setSavingNewCustomer(false);
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setCurrentPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [search]);

  const fetchOrders = async (page = currentPage) => {
    setLoading(true);
    try {
      const res = await api.get('/orders', {
        params: {
          page,
          per_page: 20,
          search: debouncedSearch || undefined,
          status: status !== 'all' ? status : undefined,
          channel: channelFilter !== 'all' ? channelFilter : undefined,
        },
      });
      setOrders(res.data.data || res.data || []);
      setCurrentPage(res.data.current_page || 1);
      setTotalPages(res.data.last_page || 1);
      setTotalRecords(res.data.total ?? (res.data.data?.length || 0));
    } catch (err) {
      addToast?.({ type: 'error', title: 'Error', message: 'Failed to fetch orders' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrders(currentPage);
  }, [currentPage, debouncedSearch, status, channelFilter]);

  useEffect(() => {
    api.get('/settings/vietqr-config').then((res) => setVietqr(res.data)).catch(() => {});
  }, []);

  useEffect(() => {
    if (initialOrderId) setDrawerOrder(initialOrderId);
  }, [initialOrderId]);

  useEffect(() => {
    if (drawerOrder) {
      setLoadingDetail(true);
      api.get(`/orders/${drawerOrder}`).then(res => {
        setDetail(res.data);
      }).catch(err => {
        addToast?.({ type: 'error', title: 'Error', message: 'Failed to fetch order details' });
      }).finally(() => {
        setLoadingDetail(false);
      });
    } else {
      setDetail(null);
    }
  }, [drawerOrder]);

  const loadReferenceData = async () => {
    try {
      const [cRes, pRes, prRes] = await Promise.all([
        api.get('/reference/customers'),
        api.get('/products'),
        api.get('/reference/promotions')
      ]);
      setCustomers(cRes.data);
      setProducts(pRes.data);
      setPromotions(prRes.data);
    } catch (err) {
      addToast?.({ type: 'error', title: 'Error', message: 'Failed to load reference data' });
    }
  };

  const handleUpdateStatus = async (newStatus: string) => {
    if (!detail) return;
    setUpdatingStatus(true);
    try {
      await api.put(`/orders/${detail.id}`, { status: newStatus });
      addToast?.({ type: 'success', title: 'Success', message: `Order marked as ${newStatus}` });
      setDrawerOrder(null);
      fetchOrders();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Update Failed', message: err.response?.data?.message || 'Error' });
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleAddItem = () => {
    setNewOrder({
      ...newOrder,
      items: [...newOrder.items, { product_id: '', quantity: '1', unit_price: '', promotion_id: '' }]
    });
  };

  const handleItemChange = (index: number, field: string, value: string) => {
    const updated = [...newOrder.items];
    (updated[index] as any)[field] = value;
    
    // Auto-fill price if product is selected
    if (field === 'product_id') {
      if (value) {
        const p = products.find(prod => prod.id.toString() === value);
        if (p) updated[index].unit_price = (p.current_price ?? 0).toString();
      } else {
        updated[index].unit_price = '';
      }
    }

    setNewOrder({ ...newOrder, items: updated });
  };

  const handleRemoveItem = (index: number) => {
    const updated = [...newOrder.items];
    updated.splice(index, 1);
    setNewOrder({ ...newOrder, items: updated });
  };

  const handleSubmitOrder = async () => {
    if (!newOrder.customer_id || newOrder.items.length === 0) {
      addToast?.({ type: 'error', title: 'Validation', message: 'Please select a customer and add at least one item' });
      return;
    }
    
    const hasEmptyItem = newOrder.items.some(i => !i.product_id || !i.quantity || !i.unit_price);
    if (hasEmptyItem) {
      addToast?.({ type: 'error', title: 'Validation', message: 'Please fill all item fields' });
      return;
    }

    setSavingOrder(true);
    try {
      const payload = {
        customer_id: parseInt(newOrder.customer_id),
        items: newOrder.items.map(i => ({
          product_id: parseInt(i.product_id),
          quantity: parseInt(i.quantity),
          unit_price: parseFloat(i.unit_price),
          promotion_id: i.promotion_id ? parseInt(i.promotion_id) : null
        }))
      };
      await api.post('/orders', payload);
      addToast?.({ type: 'success', title: 'Success', message: 'Order created successfully' });
      setIsCreating(false);
      setNewOrder({ customer_id: '', items: [] });
      fetchOrders();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Error', message: err.response?.data?.message || 'Error creating order' });
    } finally {
      setSavingOrder(false);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title="Orders"
        subtitle="Track and manage customer orders across all channels."
        breadcrumbs={[{ label: 'Commerce' }, { label: 'Orders' }]}
        actions={
          <div className="flex items-center gap-2 flex-wrap">
            {canImportOrders && (
              <Button variant="secondary" onClick={() => setImportOpen(true)} icon={<Upload className="w-4 h-4" />}>
                Import Excel (Shopee / TikTok / KiotViet)
              </Button>
            )}
            {canCreateOrder && (
              <Button variant="primary" onClick={() => { loadReferenceData(); setIsCreating(true); }} icon={<Plus className="w-4 h-4" />}>
                Create Order
              </Button>
            )}
          </div>
        }
      />

      <Card padding="md">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex flex-wrap items-center gap-3 flex-1">
            <div className="relative flex-1 min-w-[200px] max-w-sm">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search order ID, marketplace code, or customer..."
                className="w-full h-9 pl-9 pr-4 rounded-lg border border-ink-200 bg-white text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
            <div className="relative">
              <select
                value={channelFilter}
                onChange={(e) => {
                  setChannelFilter(e.target.value);
                  setCurrentPage(1);
                }}
                className="appearance-none h-9 pl-3 pr-8 rounded-lg border border-ink-200 bg-white text-sm text-ink-700 focus:outline-none focus:border-brand-500 cursor-pointer"
              >
                <option value="all">All Channels</option>
                <option value="Shopee">Shopee</option>
                <option value="TikTok Shop">TikTok Shop</option>
                <option value="KiotViet">KiotViet</option>
                <option value="Website / D2C">Website / D2C</option>
                <option value="POS">POS</option>
              </select>
              <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400 pointer-events-none" />
            </div>
            <div className="relative">
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setCurrentPage(1);
                }}
                className="appearance-none h-9 pl-3 pr-8 rounded-lg border border-ink-200 bg-white text-sm text-ink-700 focus:outline-none focus:border-brand-500 cursor-pointer capitalize"
              >
                <option value="all">All Statuses</option>
                <option value="Completed">Completed</option>
                <option value="Processing">Processing</option>
                <option value="Pending">Pending</option>
                <option value="Cancelled">Cancelled</option>
                <option value="Refunded">Refunded</option>
              </select>
              <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400 pointer-events-none" />
            </div>
          </div>

          <div className="flex items-center gap-2 text-sm">
            <span className="text-ink-500 mr-1">Total: {totalRecords}</span>
            <button
              disabled={currentPage <= 1}
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              className="p-1.5 rounded bg-ink-100 text-ink-600 disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="text-xs font-medium text-ink-700 px-1">
              {currentPage} / {totalPages}
            </span>
            <button
              disabled={currentPage >= totalPages}
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              className="p-1.5 rounded bg-ink-100 text-ink-600 disabled:opacity-40"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <DataTable<any>
          columns={[
            {
              key: 'id',
              label: 'Order',
              render: (o) => (
                <div>
                  <div className="font-medium text-ink-900">#{o.id}</div>
                  {o.external_order_code && (
                    <div className="text-[11px] text-ink-400">{o.external_order_code}</div>
                  )}
                </div>
              ),
            },
            {
              key: 'channel',
              label: 'Channel',
              render: (o) => (
                <Badge variant={channelBadgeVariant[o.channel || 'POS'] || 'neutral'}>
                  {o.channel || 'POS'}
                </Badge>
              ),
            },
            { key: 'customer_name', label: 'Customer' },
            { key: 'order_date', label: 'Date', render: (o) => new Date(o.order_date).toLocaleDateString('vi-VN') },
            { key: 'final_amount', label: 'Revenue', align: 'right', render: (o) => formatCurrency(o.final_amount) },
            {
              key: 'net_profit',
              label: 'Net Profit',
              align: 'right',
              render: (o) => {
                if (o.net_profit === null || o.net_profit === undefined) return <span className="text-ink-400 text-xs">—</span>;
                return (
                  <span className={`font-semibold ${o.net_profit < 0 ? 'text-danger-600' : 'text-success-600'}`}>
                    {formatCurrency(o.net_profit)}
                  </span>
                );
              },
            },
            {
              key: 'status',
              label: 'Status',
              align: 'center',
              render: (o) => <Badge variant={statusVariant[o.status] || 'neutral'} dot>{o.status}</Badge>,
            },
          ]}
          data={orders}
          rowKey={(o) => o.id.toString()}
          onRowClick={(o) => setDrawerOrder(o.id.toString())}
          isLoading={loading}
        />
      </Card>

      <Drawer
        open={!!drawerOrder}
        onClose={() => setDrawerOrder(null)}
        title={detail ? `Order #${detail.id}` : 'Loading...'}
        subtitle={detail ? `${detail.customer_name} · ${new Date(detail.order_date).toLocaleString()}` : ''}
        width="max-w-xl"
        footer={
          detail && (
            <>
              <Button variant="secondary" onClick={() => setDrawerOrder(null)}>Close</Button>
              {canUpdateProgress && detail.status === 'Pending' && (
                <Button variant="primary" onClick={() => handleUpdateStatus('Processing')} disabled={updatingStatus}>Process Order</Button>
              )}
              {canUpdateProgress && detail.status === 'Processing' && (
                <Button variant="success" onClick={() => handleUpdateStatus('Completed')} disabled={updatingStatus}>Mark Completed</Button>
              )}
              {canCancelOrRefund && (detail.status === 'Pending' || detail.status === 'Processing') && (
                <Button variant="danger" onClick={() => handleUpdateStatus('Cancelled')} disabled={updatingStatus}>Cancel Order</Button>
              )}
              {canCancelOrRefund && detail.status === 'Completed' && (
                <Button variant="danger" onClick={() => handleUpdateStatus('Refunded')} disabled={updatingStatus}>Refund Order</Button>
              )}
            </>
          )
        }
      >
        {loadingDetail ? (
          <div className="p-8 text-center text-ink-500">Loading order details...</div>
        ) : detail && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs text-ink-400 mb-1">Customer Details</div>
                <div className="text-sm font-medium text-ink-900">{detail.customer_name}</div>
                <div className="text-xs text-ink-500">{detail.email || 'No email'} · {detail.phone || 'No phone'}</div>
              </div>
              <Badge variant={statusVariant[detail.status] || 'neutral'} dot size="lg">{detail.status}</Badge>
            </div>

            <div>
              <div className="text-xs font-medium text-ink-400 uppercase tracking-wide mb-2">Order Items</div>
              <div className="bg-ink-50 rounded-lg p-1 border border-ink-100">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs font-medium text-ink-500">
                      <th className="p-2">Item</th>
                      <th className="p-2 text-right">Price</th>
                      <th className="p-2 text-right">Qty</th>
                      <th className="p-2 text-right">Discount</th>
                      <th className="p-2 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.items?.map((item: any) => (
                      <tr key={item.id} className="border-t border-ink-100 bg-white">
                        <td className="p-2">
                          <div className="font-medium text-ink-900">{item.product_name}</div>
                          <div className="text-xs text-ink-400">{item.sku}</div>
                          {item.promotion_name && <Badge variant="success" className="mt-1 text-[10px]">{item.promotion_name}</Badge>}
                        </td>
                        <td className="p-2 text-right">{formatCurrency(item.unit_price)}</td>
                        <td className="p-2 text-right font-medium">{item.quantity}</td>
                        <td className="p-2 text-right text-danger-600">-{formatCurrency(item.discount_amount)}</td>
                        <td className="p-2 text-right font-semibold">{formatCurrency(item.total)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-white rounded-lg p-4 border border-ink-200 space-y-2">
              <div className="flex justify-between text-sm"><span className="text-ink-500">Channel</span><Badge variant={channelBadgeVariant[detail.channel || 'POS'] || 'neutral'}>{detail.channel || 'POS'}</Badge></div>
              <div className="flex justify-between text-sm"><span className="text-ink-500">Total Before Discount</span><span className="text-ink-900 font-medium">{formatCurrency(detail.total_amount)}</span></div>
              <div className="flex justify-between text-sm"><span className="text-ink-500">Total Discount</span><span className="text-danger-600 font-medium">-{formatCurrency(detail.discount_amount)}</span></div>
              <div className="flex justify-between text-base font-bold pt-3 mt-2 border-t border-ink-100"><span className="text-ink-900">Final Amount</span><span className="text-brand-600">{formatCurrency(detail.final_amount)}</span></div>
              {(detail.platform_fee > 0 || detail.shipping_fee_seller > 0 || detail.affiliate_fee > 0) && (
                <div className="pt-2 mt-2 border-t border-dashed border-ink-200 space-y-1 text-xs">
                  <div className="flex justify-between text-ink-500"><span>Platform Fee</span><span className="text-danger-600">-{formatCurrency(detail.platform_fee)}</span></div>
                  <div className="flex justify-between text-ink-500"><span>Seller Shipping Fee</span><span className="text-danger-600">-{formatCurrency(detail.shipping_fee_seller)}</span></div>
                  <div className="flex justify-between text-ink-500"><span>Affiliate / Ads Fee</span><span className="text-danger-600">-{formatCurrency(detail.affiliate_fee)}</span></div>
                  {detail.net_profit !== null && detail.net_profit !== undefined && (
                    <div className="flex justify-between font-bold pt-1 text-sm">
                      <span className="text-ink-800">True Net Profit</span>
                      <span className={detail.net_profit < 0 ? 'text-danger-600' : 'text-success-600'}>{formatCurrency(detail.net_profit)}</span>
                    </div>
                  )}
                </div>
              )}
            </div>

            {vietqr && vietqr.accountNo && detail.status !== 'Cancelled' && detail.status !== 'Refunded' && (
              <div className="bg-brand-50/40 border border-brand-200 rounded-xl p-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <QrCode className="w-4 h-4 text-brand-600" />
                    <span className="text-sm font-semibold text-ink-900">VietQR Quick Payment</span>
                  </div>
                  <Button variant="secondary" size="sm" onClick={() => setShowQr((s) => !s)}>
                    {showQr ? 'Hide QR' : 'Show VietQR'}
                  </Button>
                </div>
                {showQr && (
                  <div className="mt-3 flex flex-col items-center gap-2 text-center">
                    <img
                      src={`https://img.vietqr.io/image/${vietqr.bankBin}-${vietqr.accountNo}-${vietqr.template || 'compact2'}.png?amount=${Math.round(detail.final_amount)}&addInfo=${encodeURIComponent(`SRMS DH${detail.id}`)}&accountName=${encodeURIComponent(vietqr.accountName || '')}`}
                      alt="VietQR Payment Code"
                      className="w-56 h-auto rounded-lg border border-ink-200 bg-white p-1.5 shadow-sm"
                    />
                    <div className="text-xs text-ink-600">
                      <strong>{vietqr.bankName}</strong> · Account: <strong className="font-mono">{vietqr.accountNo}</strong> ({vietqr.accountName})
                    </div>
                    <div className="text-[11px] text-ink-500">
                      Transfer memo: <span className="font-mono font-semibold text-ink-900">SRMS DH{detail.id}</span>
                    </div>
                  </div>
                )}
              </div>
            )}
            
            {(detail.status === 'Refunded' || detail.status === 'Cancelled') && (
              <div className="bg-danger-50 text-danger-700 p-3 rounded-lg text-sm flex gap-2 items-start">
                <XCircle className="w-5 h-5 shrink-0" />
                <span>This order was {detail.status.toLowerCase()}. Inventory has been restored and revenue reverted.</span>
              </div>
            )}
          </div>
        )}
      </Drawer>

      <Modal
        open={isCreating}
        onClose={() => setIsCreating(false)}
        title="Create New Order"
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setIsCreating(false)}>Cancel</Button>
            <Button variant="primary" onClick={handleSubmitOrder} disabled={savingOrder}>{savingOrder ? 'Saving...' : 'Submit Order'}</Button>
          </>
        }
      >
        <div className="space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="block text-sm font-medium text-ink-700">Customer *</label>
              <button
                type="button"
                onClick={() => setShowNewCustomerForm(prev => !prev)}
                className="text-xs text-brand-600 hover:text-brand-700 font-medium flex items-center gap-1 hover:underline"
              >
                <Plus className="w-3.5 h-3.5" />
                {showNewCustomerForm ? 'Select Existing Customer' : 'New customer'}
              </button>
            </div>

            {!showNewCustomerForm ? (
              <select
                value={newOrder.customer_id}
                onChange={(e) => setNewOrder({...newOrder, customer_id: e.target.value})}
                className="w-full h-9 px-3 rounded-lg border border-ink-200 focus:outline-none focus:border-brand-500"
              >
                <option value="">Select Customer...</option>
                {customers.map(c => <option key={c.id} value={c.id}>{c.name} ({c.phone || 'No phone'})</option>)}
              </select>
            ) : (
              <div className="p-3 bg-brand-50/50 rounded-lg border border-brand-200 space-y-3">
                <div className="text-xs font-semibold text-brand-800">Register New Customer</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div>
                    <label className="block text-xs font-medium text-ink-600 mb-1">Full Name *</label>
                    <input
                      type="text"
                      placeholder="e.g. Tran Van An"
                      value={newCustName}
                      onChange={(e) => setNewCustName(e.target.value)}
                      className="w-full h-8 px-2.5 rounded border border-ink-200 text-sm focus:outline-none focus:border-brand-500 bg-white"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-ink-600 mb-1">Phone <span className="text-ink-400 font-normal">(Optional)</span></label>
                    <input
                      type="text"
                      placeholder="e.g. 0912345678"
                      value={newCustPhone}
                      onChange={(e) => setNewCustPhone(e.target.value)}
                      className="w-full h-8 px-2.5 rounded border border-ink-200 text-sm focus:outline-none focus:border-brand-500 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-ink-600 mb-1">Email <span className="text-ink-400 font-normal">(Optional)</span></label>
                    <input
                      type="email"
                      placeholder="e.g. an.tran@example.com"
                      value={newCustEmail}
                      onChange={(e) => setNewCustEmail(e.target.value)}
                      className="w-full h-8 px-2.5 rounded border border-ink-200 text-sm focus:outline-none focus:border-brand-500 bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-ink-600 mb-1">Address <span className="text-ink-400 font-normal">(Optional)</span></label>
                    <input
                      type="text"
                      placeholder="e.g. 123 Nguyen Hue, Da Nang"
                      value={newCustAddress}
                      onChange={(e) => setNewCustAddress(e.target.value)}
                      className="w-full h-8 px-2.5 rounded border border-ink-200 text-sm focus:outline-none focus:border-brand-500 bg-white"
                    />
                  </div>
                </div>
                <div className="flex justify-end gap-2 pt-1">
                  <Button variant="secondary" size="sm" onClick={() => setShowNewCustomerForm(false)}>
                    Cancel
                  </Button>
                  <Button variant="primary" size="sm" onClick={handleCreateInlineCustomer} disabled={savingNewCustomer}>
                    {savingNewCustomer ? 'Saving...' : 'Save & Select Customer'}
                  </Button>
                </div>
              </div>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="block text-sm font-medium text-ink-700">Order Items *</label>
              <Button variant="secondary" size="sm" onClick={handleAddItem} icon={<Plus className="w-4 h-4" />}>Add Item</Button>
            </div>
            
            {newOrder.items.length === 0 ? (
              <div className="text-center p-6 bg-ink-50 rounded-lg border border-dashed border-ink-200 text-ink-500 text-sm">
                No items added yet.
              </div>
            ) : (
              <div className="space-y-2">
                {newOrder.items.map((item, index) => (
                  <div key={index} className="flex flex-wrap sm:flex-nowrap gap-2 items-start bg-ink-50 p-2 rounded-lg border border-ink-100">
                    <div className="flex-1 min-w-[200px]">
                      <select
                        value={item.product_id}
                        onChange={(e) => handleItemChange(index, 'product_id', e.target.value)}
                        className="w-full h-9 px-2 rounded-md border border-ink-200 text-sm focus:outline-none focus:border-brand-500"
                      >
                        <option value="">Product...</option>
                        {products.map(p => <option key={p.id} value={p.id} disabled={p.stock_quantity <= 0}>{p.name} (Stock: {p.stock_quantity})</option>)}
                      </select>
                    </div>
                    <div className="w-20">
                      <input
                        type="number" min="1" placeholder="Qty"
                        value={item.quantity}
                        onChange={(e) => handleItemChange(index, 'quantity', e.target.value)}
                        className="w-full h-9 px-2 rounded-md border border-ink-200 text-sm focus:outline-none focus:border-brand-500"
                      />
                    </div>
                    <div className="w-28">
                      <input
                        type="text"
                        placeholder="Price"
                        value={item.unit_price ? Number(item.unit_price).toLocaleString('vi-VN') : ''}
                        readOnly
                        title="Unit price is automatically loaded from product catalog (Readonly)"
                        className="w-full h-9 px-2 rounded-md border border-ink-200 bg-ink-100 text-ink-700 font-medium text-sm cursor-not-allowed select-none focus:outline-none"
                      />
                    </div>
                    <div className="w-36">
                      <select
                        value={item.promotion_id}
                        onChange={(e) => handleItemChange(index, 'promotion_id', e.target.value)}
                        className="w-full h-9 px-2 rounded-md border border-ink-200 text-sm focus:outline-none focus:border-brand-500"
                      >
                        <option value="">No Promo</option>
                        {promotions.map(p => (
                          <option key={p.id} value={p.id}>
                            {p.name} {p.discount_type === 'PERCENT' ? `(-${parseFloat(p.discount_value)}%)` : `(-₫${Number(p.discount_value).toLocaleString('en-US')})`}
                          </option>
                        ))}
                      </select>
                    </div>
                    <button onClick={() => handleRemoveItem(index)} className="w-9 h-9 flex items-center justify-center text-danger-500 hover:bg-danger-50 rounded-md">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
          
          <div className="text-xs text-ink-500 mt-2 bg-brand-50 text-brand-700 p-2 rounded">
            Note: Creating an order sets its status to Pending. Inventory will only be deducted when the order is marked as Completed. Discounts will be calculated automatically by the backend.
          </div>
        </div>
      </Modal>

      <ImportOrdersModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onSuccess={() => fetchOrders(1)}
        addToast={addToast}
      />
    </div>
  );
}
