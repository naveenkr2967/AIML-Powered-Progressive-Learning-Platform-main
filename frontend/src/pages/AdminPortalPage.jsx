import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Settings, Users, ShieldAlert, UserPlus, RefreshCw, Activity } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';

export default function AdminPortalPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [newUser, setNewUser] = useState({ email: '', display_name: '', password: '', role: 'student' });
  const [feedback, setFeedback] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [uRes, aRes] = await Promise.all([
        apiFetch('/api/admin/users'),
        apiFetch('/api/admin/audit-logs?limit=25'),
      ]);
      setUsers(uRes.users || []);
      setAuditLogs(aRes.logs || []);
    } catch (err) {
      setError(err.message || 'Administrator access required.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [user]);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setFeedback('');
    try {
      const res = await apiFetch('/api/admin/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newUser),
      });
      if (res && res.ok) {
        setFeedback(`Created ${res.user.role} account for ${res.user.email}.`);
        setNewUser({ email: '', display_name: '', password: '', role: 'student' });
        await loadData();
      }
    } catch (err) {
      setFeedback(err.message || 'Failed to create user.');
    }
  };

  const handleUpdateUser = async (targetId, payload) => {
    setFeedback('');
    try {
      await apiFetch(`/api/admin/users/${targetId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      setFeedback('User permissions updated.');
      await loadData();
    } catch (err) {
      setFeedback(err.message || 'Update failed.');
    }
  };

  if (loading) {
    return (
      <div className="max-w-6xl mx-auto px-6 py-12 text-center">
        <RefreshCw className="animate-spin text-emerald-400 mx-auto mb-3" size={28} />
        <p className="text-slate-400 text-sm">Verifying Administrator permissions...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-12">
        <div className="glass-card p-8 border-red-500/30 text-center space-y-4">
          <ShieldAlert className="text-red-400 mx-auto" size={32} />
          <h2 className="font-display font-bold text-xl text-white">Administrator Access Required</h2>
          <p className="text-slate-400 text-sm">{error}</p>
          <Link to="/login" className="btn-cyber-solid inline-flex text-xs">Sign In as Administrator</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <div className="border-b border-white/10 pb-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
            ADMINISTRATOR CONSOLE
          </span>
          <h1 className="font-display font-bold text-3xl text-white mt-2 flex items-center gap-2.5">
            <Settings className="text-emerald-400" size={26} />
            Accounts, Roles & Audit Logs
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Operational account management only — personal student quiz responses remain isolated.
          </p>
        </div>
        <button onClick={loadData} className="btn-cyber text-xs self-start">
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {feedback && (
        <div className="p-3.5 rounded-xl bg-cyan-400/10 border border-cyan-400/30 text-cyan-200 text-xs">
          {feedback}
        </div>
      )}

      {/* Create User Form */}
      <form onSubmit={handleCreateUser} className="glass-card p-6 space-y-4">
        <h2 className="font-display font-bold text-white text-base flex items-center gap-2">
          <UserPlus size={17} className="text-cyan-400" /> Provision User Account
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <input
            type="text"
            required
            placeholder="Display Name"
            value={newUser.display_name}
            onChange={(e) => setNewUser((u) => ({ ...u, display_name: e.target.value }))}
            className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
          />
          <input
            type="email"
            required
            placeholder="Email"
            value={newUser.email}
            onChange={(e) => setNewUser((u) => ({ ...u, email: e.target.value }))}
            className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Password (min 8 chars)"
            value={newUser.password}
            onChange={(e) => setNewUser((u) => ({ ...u, password: e.target.value }))}
            className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
          />
          <select
            value={newUser.role}
            onChange={(e) => setNewUser((u) => ({ ...u, role: e.target.value }))}
            className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
          >
            <option value="student">Student</option>
            <option value="educator">Educator</option>
            <option value="admin">Administrator</option>
          </select>
          <button type="submit" className="btn-cyber-solid text-xs justify-center">
            Create Account
          </button>
        </div>
      </form>

      {/* Users Table */}
      <div className="glass-card p-6 space-y-4">
        <h2 className="font-display font-bold text-white text-base flex items-center gap-2">
          <Users size={17} className="text-emerald-400" /> Registered Accounts ({users.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/10 text-slate-400 font-mono">
                <th className="py-2.5 px-3">User</th>
                <th className="py-2.5 px-3">Email</th>
                <th className="py-2.5 px-3">Role</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {users.map((u) => (
                <tr key={u.user_id} className="hover:bg-white/5">
                  <td className="py-3 px-3 font-semibold text-white">{u.display_name}</td>
                  <td className="py-3 px-3 font-mono text-slate-300">{u.email}</td>
                  <td className="py-3 px-3">
                    <select
                      aria-label={`Role for ${u.email}`}
                      value={u.role}
                      disabled={u.user_id === user?.user_id}
                      onChange={(e) => handleUpdateUser(u.user_id, { role: e.target.value })}
                      className="px-2 py-1 rounded bg-slate-950 border border-white/10 text-xs text-cyan-300"
                    >
                      <option value="student">student</option>
                      <option value="educator">educator</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td className="py-3 px-3">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                      u.is_active ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'
                    }`}>
                      {u.is_active ? 'ACTIVE' : 'DISABLED'}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    {u.user_id !== user?.user_id && (
                      <button
                        type="button"
                        onClick={() => handleUpdateUser(u.user_id, { is_active: !u.is_active })}
                        className="btn-cyber text-[11px] py-1 px-2.5"
                      >
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Log */}
      <div className="glass-card p-6 space-y-3">
        <h2 className="font-display font-bold text-white text-base flex items-center gap-2">
          <Activity size={17} className="text-purple-400" /> Recent Security & RBAC Audit Events
        </h2>
        <div className="space-y-2 max-h-72 overflow-y-auto text-xs">
          {auditLogs.map((log) => (
            <div key={log.audit_id} className="p-2.5 rounded-lg bg-white/5 border border-white/5 flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-mono text-cyan-300 font-bold">{log.action}</span>
                <span className="text-slate-400 mx-2">·</span>
                <span className="text-slate-300">{log.actor_role || 'anonymous'} ({log.actor_user_id || 'n/a'})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                  log.outcome === 'success' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'
                }`}>
                  {log.outcome}
                </span>
                <span className="text-[10px] font-mono text-slate-500">{log.created_at?.slice(0, 19)}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
