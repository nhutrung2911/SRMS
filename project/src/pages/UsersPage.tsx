import { useState, useEffect } from 'react';
import type { PageProps } from './types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { DataTable } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import api from '@/services/api';
import { getCurrentUser, getRoleDisplayName } from '@/lib/auth';
import { UserPlus, ChevronDown, Users, CheckCircle2, Shield, UserX, Loader2 } from 'lucide-react';

interface TeamMember {
  id: number;
  name: string;
  email: string;
  role_id: number;
  role: string;
  status: string;
  last_login_at: string | null;
  created_at: string | null;
}

const ROLE_OPTIONS = [
  { value: 'admin', label: 'Admin' },
  { value: 'director', label: 'Director' },
  { value: 'manager', label: 'Manager' },
  { value: 'staff', label: 'Staff' },
  { value: 'customer_service', label: 'Customer Service' },
];

export function UsersPage({ addToast }: PageProps) {
  const currentUser = getCurrentUser();
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [statsData, setStatsData] = useState({ total: 0, active: 0, admins: 0, inactive: 0 });
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<number | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newRole, setNewRole] = useState('staff');
  const [newPassword, setNewPassword] = useState('password');
  const [submitting, setSubmitting] = useState(false);

  const fetchUsers = async () => {
    try {
      setLoading(true);
      const res = await api.get('/users');
      setMembers(res.data.users || []);
      if (res.data.stats) setStatsData(res.data.stats);
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Error', message: err.response?.data?.detail || 'Failed to load team accounts.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  const handleCreateUser = async () => {
    if (!newName.trim() || !newEmail.trim()) {
      addToast?.({ type: 'warning', title: 'Validation', message: 'Full name and email are required.' });
      return;
    }
    setSubmitting(true);
    try {
      await api.post('/users', {
        name: newName.trim(),
        email: newEmail.trim(),
        role: newRole,
        password: newPassword || 'password',
      });
      addToast?.({ type: 'success', title: 'Account Created', message: `Created account for ${newEmail.trim()}.` });
      setCreateOpen(false);
      setNewName('');
      setNewEmail('');
      setNewRole('staff');
      setNewPassword('password');
      fetchUsers();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Creation Failed', message: err.response?.data?.detail || err.response?.data?.message || 'Could not create user.' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRoleChange = async (member: TeamMember, nextRole: string) => {
    if (nextRole === member.role) return;
    setUpdatingId(member.id);
    try {
      await api.put(`/users/${member.id}`, { role: nextRole });
      addToast?.({
        type: 'success',
        title: 'Role Updated',
        message: `${member.name} is now ${getRoleDisplayName(undefined, nextRole)}.`,
      });
      fetchUsers();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Update Failed', message: err.response?.data?.detail || 'Could not update role.' });
    } finally {
      setUpdatingId(null);
    }
  };

  const handleToggleStatus = async (member: TeamMember) => {
    const nextStatus = member.status === 'Active' ? 'Inactive' : 'Active';
    setUpdatingId(member.id);
    try {
      await api.put(`/users/${member.id}`, { status: nextStatus });
      addToast?.({
        type: nextStatus === 'Active' ? 'success' : 'warning',
        title: 'Status Updated',
        message: `${member.name} has been ${nextStatus === 'Active' ? 'activated' : 'deactivated'}.`,
      });
      fetchUsers();
    } catch (err: any) {
      addToast?.({ type: 'error', title: 'Action Blocked', message: err.response?.data?.detail || 'Could not update user status.' });
    } finally {
      setUpdatingId(null);
    }
  };

  const stats = [
    { icon: Users, label: 'Total Accounts', value: statsData.total, color: 'text-brand-600 bg-brand-50' },
    { icon: CheckCircle2, label: 'Active', value: statsData.active, color: 'text-success-600 bg-success-50' },
    { icon: Shield, label: 'Admins', value: statsData.admins, color: 'text-info-600 bg-info-50' },
    { icon: UserX, label: 'Inactive / Locked', value: statsData.inactive, color: 'text-danger-600 bg-danger-50' },
  ];

  const formatLastLogin = (iso: string | null) => {
    if (!iso) return 'Never signed in';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return '—';
    return d.toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' });
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        title="Users & Access Control"
        subtitle="Manage staff accounts, 5-tier RBAC roles, and account security."
        breadcrumbs={[{ label: 'System' }, { label: 'Users' }]}
        actions={
          <Button variant="primary" size="md" icon={<UserPlus className="w-4 h-4" />} onClick={() => setCreateOpen(true)}>
            Add Team Member
          </Button>
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {stats.map((s) => (
          <Card key={s.label} padding="md" hover>
            <div className={`w-8 h-8 rounded-lg flex items-center justify-center mb-3 ${s.color}`}>
              <s.icon className="w-4 h-4" />
            </div>
            <div className="text-2xl font-bold text-ink-900">{loading ? '—' : s.value}</div>
            <div className="text-xs text-ink-500 mt-0.5">{s.label}</div>
          </Card>
        ))}
      </div>

      <Card padding="md">
        {loading ? (
          <div className="py-12 flex items-center justify-center gap-2 text-ink-400">
            <Loader2 className="w-5 h-5 animate-spin text-brand-500" />
            <span className="text-sm">Loading team accounts...</span>
          </div>
        ) : (
          <DataTable<TeamMember>
            columns={[
              {
                key: 'name',
                label: 'User',
                render: (u) => (
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-full bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center text-white text-xs font-semibold flex-shrink-0">
                      {u.name.split(' ').map((n) => n[0]).slice(0, 2).join('').toUpperCase()}
                    </div>
                    <div>
                      <div className="font-medium text-ink-900 flex items-center gap-1.5">
                        {u.name}
                        {u.id === currentUser?.id && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-brand-50 text-brand-700 font-semibold">You</span>
                        )}
                      </div>
                      <div className="text-xs text-ink-400">{u.email}</div>
                    </div>
                  </div>
                ),
              },
              {
                key: 'role',
                label: 'Role (RBAC)',
                align: 'center',
                render: (u) => (
                  <div className="relative inline-block">
                    <select
                      disabled={u.id === currentUser?.id || updatingId === u.id}
                      value={u.role}
                      onChange={(e) => handleRoleChange(u, e.target.value)}
                      className="appearance-none h-8 pl-2.5 pr-7 rounded-md border border-ink-200 bg-white text-xs font-medium text-ink-700 cursor-pointer disabled:bg-ink-50 disabled:cursor-not-allowed"
                    >
                      {ROLE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.label}</option>
                      ))}
                    </select>
                    <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-400 pointer-events-none" />
                  </div>
                ),
              },
              {
                key: 'status',
                label: 'Status',
                align: 'center',
                render: (u) => (
                  <Badge variant={u.status === 'Active' ? 'success' : 'danger'} dot>
                    {u.status}
                  </Badge>
                ),
              },
              {
                key: 'last_login_at',
                label: 'Last Sign-In',
                align: 'right',
                render: (u) => <span className="text-xs text-ink-500">{formatLastLogin(u.last_login_at)}</span>,
              },
              {
                key: 'actions',
                label: 'Action',
                align: 'right',
                render: (u) =>
                  u.id === currentUser?.id ? (
                    <span className="text-xs text-ink-400">—</span>
                  ) : (
                    <Button
                      size="sm"
                      variant={u.status === 'Active' ? 'secondary' : 'primary'}
                      loading={updatingId === u.id}
                      onClick={() => handleToggleStatus(u)}
                    >
                      {u.status === 'Active' ? 'Deactivate' : 'Activate'}
                    </Button>
                  ),
              },
            ]}
            data={members}
            rowKey={(u) => String(u.id)}
          />
        )}
      </Card>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add Team Member"
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button variant="primary" loading={submitting} onClick={handleCreateUser}>Create Account</Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-ink-500 mb-1.5">Full Name *</label>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Nguyễn Văn A"
              className="w-full h-9 px-3 rounded-lg border border-ink-200 bg-white text-sm focus:outline-none focus:border-brand-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-500 mb-1.5">Email Address *</label>
            <input
              type="email"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="staff3@srms.com"
              className="w-full h-9 px-3 rounded-lg border border-ink-200 bg-white text-sm focus:outline-none focus:border-brand-500"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-ink-500 mb-1.5">Assigned Role</label>
              <select
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                className="w-full h-9 px-3 rounded-lg border border-ink-200 bg-white text-sm focus:outline-none focus:border-brand-500"
              >
                {ROLE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-ink-500 mb-1.5">Initial Password</label>
              <input
                type="text"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full h-9 px-3 rounded-lg border border-ink-200 bg-white text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
