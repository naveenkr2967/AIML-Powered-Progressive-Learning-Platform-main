import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Shield, Lock, EyeOff, CheckCircle2, Mail, Sliders, Flag } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';
import { ReportOutputModal } from '../components/ResponsibleAI';

export default function AccountPrivacyPage() {
  const { user, updatePrivacySettings } = useAuth();
  const [notice, setNotice] = useState(null);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [myReports, setMyReports] = useState([]);
  const [showConcernModal, setShowConcernModal] = useState(false);

  const loadMyReports = () => {
    if (!user) return;
    apiFetch('/api/reports/my')
      .then((res) => { if (res && res.ok) setMyReports(res.reports || []); })
      .catch(() => {});
  };

  useEffect(() => {
    apiFetch('/api/auth/privacy-notice')
      .then((res) => { if (res && res.ok) setNotice(res); })
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadMyReports();
  }, [user]);

  const handleTogglePersonalization = async () => {
    if (!user) return;
    setSaving(true);
    setStatusMsg('');
    try {
      const nextVal = !user.personalization_enabled;
      await updatePrivacySettings({ personalization_enabled: nextVal });
      setStatusMsg(
        nextVal
          ? 'Optional AI personalisation enabled.'
          : 'Optional AI personalisation paused. Core courses and quizzes remain fully accessible.'
      );
    } catch (err) {
      setStatusMsg(err.message || 'Could not update preference.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="border-b border-white/10 pb-5">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-400/10 border border-cyan-400/20 text-cyan-400 text-xs font-mono font-bold mb-2">
          <Shield size={13} /> RESPONSIBLE AI & PRIVACY CONTROLS
        </div>
        <h1 className="font-display font-bold text-3xl text-white">Privacy Notice & Account Settings</h1>
        <p className="text-slate-400 text-sm mt-1">
          Transparent data minimization and user control over optional AI personalisation.
        </p>
      </div>

      {/* User Account & Optional Personalization Toggle */}
      <div className="glass-card p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="font-display font-bold text-lg text-white flex items-center gap-2">
              <Sliders size={18} className="text-cyan-400" />
              Optional AI Personalisation Control
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Core course access, quizzes, and deterministic scoring never depend on optional AI services (FR-08, FR-12).
            </p>
          </div>
          {user ? (
            <button
              type="button"
              disabled={saving}
              onClick={handleTogglePersonalization}
              className={`px-4 py-2 rounded-xl text-xs font-bold border transition ${
                user.personalization_enabled
                  ? 'bg-emerald-500/20 border-emerald-400/40 text-emerald-300'
                  : 'bg-slate-800 border-white/15 text-slate-300'
              }`}
            >
              {saving ? 'Updating...' : user.personalization_enabled ? 'Personalisation: ON (Click to Disable)' : 'Personalisation: OFF (Click to Enable)'}
            </button>
          ) : (
            <Link to="/login" className="btn-cyber text-xs">
              Sign In to Manage Settings
            </Link>
          )}
        </div>

        {user && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs">
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <span className="text-slate-400 block">Signed In As</span>
              <span className="text-white font-semibold">{user.display_name}</span>
            </div>
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <span className="text-slate-400 block">Role</span>
              <span className="font-mono uppercase text-cyan-300 font-bold">{user.role}</span>
            </div>
            <div className="p-3 rounded-xl bg-white/5 border border-white/10">
              <span className="text-slate-400 block">Account Email</span>
              <span className="text-slate-200 font-mono">{user.email}</span>
            </div>
          </div>
        )}

        {statusMsg && (
          <div className="p-3 rounded-xl bg-cyan-400/10 border border-cyan-400/30 text-cyan-200 text-xs flex items-center gap-2">
            <CheckCircle2 size={14} /> {statusMsg}
          </div>
        )}
      </div>

      {/* Plain-Language Privacy Notice */}
      {notice && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="glass-card p-6 space-y-3">
            <h3 className="font-display font-bold text-white text-base flex items-center gap-2">
              <Lock size={16} className="text-cyan-400" /> What We Collect
            </h3>
            <ul className="space-y-2 text-xs text-slate-300 list-disc list-inside">
              {notice.data_collected?.map((item, idx) => <li key={idx}>{item}</li>)}
            </ul>
          </div>

          <div className="glass-card p-6 space-y-3">
            <h3 className="font-display font-bold text-white text-base flex items-center gap-2">
              <EyeOff size={16} className="text-emerald-400" /> What We Never Collect
            </h3>
            <ul className="space-y-2 text-xs text-slate-300 list-disc list-inside">
              {notice.not_collected?.map((item, idx) => <li key={idx}>{item}</li>)}
            </ul>
          </div>

          <div className="glass-card p-6 md:col-span-2 space-y-3 text-xs text-slate-300 leading-relaxed">
            <div className="font-display font-bold text-white text-base">Purpose, Access Boundaries & Rights</div>
            <p>{notice.purpose_and_access}</p>
            <p>{notice.retention_and_rights}</p>
            <div className="pt-2 border-t border-white/10 flex flex-wrap items-center justify-between gap-2 text-slate-400">
              <div className="flex items-center gap-2">
                <Mail size={14} className="text-cyan-400" />
                <span>Correction, deletion, or privacy reports:</span>
                <span className="font-mono text-cyan-300">{notice.contact}</span>
              </div>
              {user && (
                <button
                  type="button"
                  onClick={() => setShowConcernModal(true)}
                  className="btn-cyber text-xs py-1 px-3 text-amber-300 border-amber-400/30"
                >
                  <Flag size={12} /> Report Privacy / Accessibility Concern
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {user && (
        <div className="glass-card p-6 space-y-3">
          <h3 className="font-display font-bold text-white text-base flex items-center gap-2">
            <Flag size={16} className="text-amber-400" /> My Submitted AI & Accessibility Reports ({myReports.length})
          </h3>
          {myReports.length === 0 ? (
            <p className="text-xs text-slate-400">You have not submitted any reports yet.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {myReports.map((r) => (
                <div key={r.report_id} className="p-3 rounded-xl bg-white/5 border border-white/10 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[10px] text-amber-300 uppercase">{r.issue_category} · {r.target_type}</span>
                    <span className="font-mono text-[10px] uppercase text-cyan-300">{r.status}</span>
                  </div>
                  <div className="text-slate-300">{r.ai_output_snapshot}</div>
                  {r.educator_correction && (
                    <div className="p-2 rounded bg-emerald-500/10 border border-emerald-500/20 text-emerald-200">
                      <strong>Educator Correction:</strong> {r.educator_correction}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {showConcernModal && (
        <ReportOutputModal
          target={{
            target_type: 'privacy_or_accessibility',
            ai_output_snapshot: 'Privacy, data minimization, or accessibility barrier report',
            defaultCategory: 'privacy_concern',
          }}
          onClose={() => setShowConcernModal(false)}
          onSubmitted={() => {
            setStatusMsg('Your report has been logged for review.');
            loadMyReports();
          }}
        />
      )}
    </div>
  );
}
