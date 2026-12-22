import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Shield, LogIn, UserPlus, GraduationCap, BookOpen, Settings, CheckCircle2, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';

const DEMO_USERS = [
  {
    role: 'student',
    label: 'Demo Student',
    email: 'student@autolearn.local',
    pw: 'StudentDemo@2026',
    desc: 'Browse courses, attempt low-stakes quizzes, view progress & AI tutor.',
    icon: BookOpen,
    color: 'cyan',
  },
  {
    role: 'educator',
    label: 'Demo Educator',
    email: 'educator@autolearn.local',
    pw: 'EducatorDemo@2026',
    desc: 'Manage assigned courses, review learner summaries & AI outputs.',
    icon: GraduationCap,
    color: 'purple',
  },
  {
    role: 'admin',
    label: 'Demo Administrator',
    email: 'admin@autolearn.local',
    pw: 'AdminDemo@2026',
    desc: 'Manage user accounts, role permissions, course assignments & audit logs.',
    icon: Settings,
    color: 'emerald',
  },
];

export default function LoginPage() {
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [privacyAck, setPrivacyAck] = useState(false);
  const [personalizationOptIn, setPersonalizationOptIn] = useState(true);
  const [privacyNotice, setPrivacyNotice] = useState(null);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const { login, register } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    apiFetch('/api/auth/privacy-notice')
      .then((res) => { if (res && res.ok) setPrivacyNotice(res); })
      .catch(() => {});
  }, []);

  const redirectByRole = (role) => {
    if (role === 'educator') navigate('/educator');
    else if (role === 'admin') navigate('/admin');
    else navigate('/');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        const res = await login(email, password);
        redirectByRole(res?.user?.role);
      } else {
        const res = await register({
          email,
          password,
          display_name: displayName,
          privacy_acknowledged: privacyAck,
          personalization_enabled: personalizationOptIn,
        });
        redirectByRole(res?.user?.role);
      }
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoLogin = async (demo) => {
    setError('');
    setSubmitting(true);
    try {
      const res = await login(demo.email, demo.pw);
      redirectByRole(res?.user?.role);
    } catch (err) {
      setError(err.message || 'Demo login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-10 space-y-8">
      <div className="text-center space-y-2">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-400/10 border border-cyan-400/20 text-cyan-400 text-xs font-mono font-bold">
          <Shield size={13} /> SECURE ROLE-BASED ACCESS
        </div>
        <h1 className="font-display font-bold text-3xl text-white">
          Sign In to AutoLearn PWA
        </h1>
        <p className="text-slate-400 text-sm max-w-xl mx-auto">
          Access personalized learning, educator course tools, or administrator account controls with server-verified permissions.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        {/* Left: Login / Register Form */}
        <div className="glass-card p-6 sm:p-8 space-y-5">
          <div className="flex rounded-xl bg-slate-950/70 p-1 border border-white/10">
            <button
              type="button"
              onClick={() => { setMode('login'); setError(''); }}
              className={`flex-1 py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition ${
                mode === 'login' ? 'bg-cyan-400/20 text-cyan-300 border border-cyan-400/30' : 'text-slate-400 hover:text-white'
              }`}
            >
              <LogIn size={14} /> Sign In
            </button>
            <button
              type="button"
              onClick={() => { setMode('register'); setError(''); }}
              className={`flex-1 py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition ${
                mode === 'register' ? 'bg-purple-400/20 text-purple-300 border border-purple-400/30' : 'text-slate-400 hover:text-white'
              }`}
            >
              <UserPlus size={14} /> Student Sign Up
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label htmlFor="auth-name" className="block text-xs font-medium text-slate-300 mb-1">
                  Display Name
                </label>
                <input
                  id="auth-name"
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="e.g., Anurag Singh"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950/80 border border-white/10 text-sm text-white focus:outline-none focus:border-cyan-400"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-xs font-medium text-slate-300 mb-1">
                Email Address
              </label>
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com"
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950/80 border border-white/10 text-sm text-white focus:outline-none focus:border-cyan-400"
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="block text-xs font-medium text-slate-300 mb-1">
                Password {mode === 'register' && <span className="text-slate-500">(minimum 8 characters)</span>}
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={mode === 'register' ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950/80 border border-white/10 text-sm text-white focus:outline-none focus:border-cyan-400"
              />
            </div>

            {mode === 'register' && (
              <div className="space-y-3 p-3.5 rounded-xl bg-slate-950/60 border border-white/10 text-xs">
                <div className="font-semibold text-cyan-300">Privacy & Data Use Summary</div>
                <p className="text-slate-400 leading-relaxed">
                  We collect only your account essentials, course enrolments, and quiz progress needed for learning. No camera, microphone, or location data is collected.
                </p>
                <label className="flex items-start gap-2 text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={personalizationOptIn}
                    onChange={(e) => setPersonalizationOptIn(e.target.checked)}
                    className="mt-0.5 accent-cyan-400"
                  />
                  <span>Enable optional AI recommendations and adaptive study suggestions (you can turn this off anytime).</span>
                </label>
                <label className="flex items-start gap-2 text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    required
                    checked={privacyAck}
                    onChange={(e) => setPrivacyAck(e.target.checked)}
                    className="mt-0.5 accent-cyan-400"
                  />
                  <span>I have read and acknowledge the plain-language privacy notice.</span>
                </label>
              </div>
            )}

            {error && (
              <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
                <AlertCircle size={15} className="shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="btn-cyber-solid w-full justify-center py-2.5 text-sm"
            >
              {submitting ? 'Authenticating...' : mode === 'login' ? 'Sign In' : 'Create Student Account'}
            </button>
          </form>
        </div>

        {/* Right: Quick Demo Accounts & Privacy Notice */}
        <div className="space-y-4">
          <div className="glass-card p-6 space-y-3">
            <h2 className="font-display font-bold text-white text-base">
              Quick Role Evaluation Accounts
            </h2>
            <p className="text-xs text-slate-400">
              Use these synthetic test accounts to verify Student, Educator, and Administrator permissions.
            </p>
            <div className="space-y-2.5">
              {DEMO_USERS.map((demo) => {
                const Icon = demo.icon;
                return (
                  <button
                    key={demo.role}
                    type="button"
                    disabled={submitting}
                    onClick={() => handleDemoLogin(demo)}
                    className="w-full p-3.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 hover:border-cyan-400/40 text-left transition flex items-start gap-3"
                  >
                    <div className="w-9 h-9 rounded-lg bg-cyan-400/10 border border-cyan-400/20 flex items-center justify-center text-cyan-400 shrink-0">
                      <Icon size={17} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-display font-bold text-sm text-white">{demo.label}</span>
                        <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-white/10 text-cyan-300">
                          {demo.role}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">{demo.desc}</p>
                      <div className="text-[10px] font-mono text-slate-500 mt-1">{demo.email}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {privacyNotice && (
            <div className="glass-card p-5 space-y-2 text-xs">
              <div className="font-display font-semibold text-white flex items-center gap-2">
                <CheckCircle2 size={14} className="text-emerald-400" />
                {privacyNotice.title}
              </div>
              <p className="text-slate-400 leading-relaxed">{privacyNotice.purpose_and_access}</p>
              <div className="text-[11px] text-slate-500">
                Privacy Contact: <span className="font-mono text-cyan-400">{privacyNotice.contact}</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
