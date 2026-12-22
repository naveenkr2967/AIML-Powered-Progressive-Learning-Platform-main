import React, { useEffect, useState } from 'react';
import { Outlet, Link, NavLink, useNavigate, useLocation } from 'react-router-dom';
import {
  Brain, Search, Bell, RotateCcw, Sparkles, Play,
  Map, Target, BookOpen, Menu, X, BarChart2,
  Shield, LogIn, LogOut, GraduationCap, Settings,
  Download, RefreshCw, WifiOff, Cpu
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useAuth } from '../context/AuthContext';
import { applyPWAUpdate, isIOSDevice, isStandaloneMode, promptInstallApp, subscribePWAState } from '../utils/pwa';

const NAV_LINKS = [
  { to: '/', label: 'Home', icon: Brain },
  { to: '/courses', label: 'Courses', icon: BookOpen },
  { to: '/learn', label: 'My Learning', icon: Play },
  { to: '/learning-plan', label: 'Learning Plan', icon: Map },
  { to: '/assessments', label: 'Assessments', icon: Target },
  { to: '/ai-tutor', label: 'AI Tutor', icon: Sparkles },
  { to: '/my-progress', label: 'My Progress', icon: BarChart2 },
  { to: '/resources', label: 'Resources', icon: BookOpen },
];

export default function Layout() {
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [showSearch, setShowSearch] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isOnline, setIsOnline] = useState(typeof navigator !== 'undefined' ? navigator.onLine : true);
  const [pwaState, setPwaState] = useState({ canInstall: false, isInstalled: false, updateAvailable: false });
  const [showIOSHint, setShowIOSHint] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    const unsubscribe = subscribePWAState(setPwaState);
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      unsubscribe();
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  useEffect(() => {
    apiFetch('/api/notifications')
      .then(data => setNotifications(data.notifications || []))
      .catch(() => setNotifications([]));
  }, []);

  useEffect(() => {
    setMobileMenuOpen(false);
    setShowSearch(false);
  }, [location.pathname]);

  const runSearch = async (e) => {
    e?.preventDefault?.();
    if (!search.trim()) {
      setResults([]);
      setShowSearch(true);
      return;
    }

    try {
      const data = await apiFetch(`/api/search?q=${encodeURIComponent(search)}`);
      setResults(data.results || []);
    } catch {
      setResults([]);
    }
    setShowSearch(true);
  };

  const resetAll = async () => {
    await apiFetch('/api/reset', { method: 'POST' });
    sessionStorage.clear();
    navigate('/');
    window.location.reload();
  };

  return (
    <div className="min-h-screen text-white flex flex-col">
      {/* Primary Sticky Header */}
      <header className="sticky top-0 z-50 backdrop-blur-xl border-b border-white/10 bg-slate-950/85">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          {/* Brand */}
          <Link to="/" className="flex items-center gap-2.5 font-display font-bold text-lg tracking-tight shrink-0">
            <div className="w-8 h-8 rounded-lg bg-cyan-400/10 border border-cyan-400/30 flex items-center justify-center text-cyan-400">
              <Brain size={18} />
            </div>
            <span>Auto<span className="text-cyan-400">Learn</span></span>
            <span className="hidden sm:inline-block text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-400/10 text-cyan-300 border border-cyan-400/20">
              KT-RL
            </span>
          </Link>

          {/* Desktop Search & Quick Actions */}
          <div className="flex items-center gap-2 ml-auto">
            <form onSubmit={runSearch} className="hidden lg:flex items-center gap-1.5">
              <input
                className="cyber-input text-xs py-1.5 px-3"
                style={{ width: 190 }}
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search concepts..."
                aria-label="Search concepts"
              />
              <button className="btn-cyber py-1.5 px-2.5" type="submit" aria-label="Submit search">
                <Search size={13} />
              </button>
            </form>
            <button
              className="btn-cyber py-1.5 px-2.5 relative"
              onClick={() => setShowNotifications(s => !s)}
              title="Notifications"
              aria-label="Toggle notifications"
              aria-expanded={showNotifications}
            >
              <Bell size={13} />
              {notifications.length > 0 && (
                <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
              )}
            </button>
            <button
              className="btn-cyber py-1.5 px-2.5 text-slate-400 hover:text-white"
              onClick={resetAll}
              title="Reset Profile & Session"
              aria-label="Reset learning profile"
            >
              <RotateCcw size={13} />
            </button>
            {pwaState.canInstall && !pwaState.isInstalled && (
              <button
                type="button"
                onClick={() => promptInstallApp()}
                className="btn-cyber py-1.5 px-2.5 text-xs text-cyan-300 border-cyan-400/40"
                title="Install AutoLearn App"
              >
                <Download size={13} />
                <span className="hidden md:inline">Install</span>
              </button>
            )}
            {!pwaState.canInstall && !pwaState.isInstalled && isIOSDevice() && !isStandaloneMode() && (
              <button
                type="button"
                onClick={() => setShowIOSHint(s => !s)}
                className="btn-cyber py-1.5 px-2.5 text-xs text-cyan-300 border-cyan-400/40"
                title="Install on iPhone or iPad"
              >
                <Download size={13} />
                <span className="hidden md:inline">Install</span>
              </button>
            )}
            <Link
              to="/privacy"
              className="btn-cyber py-1.5 px-2.5 text-slate-300 hover:text-white"
              title="Privacy Notice & Settings"
            >
              <Shield size={13} />
              <span className="hidden md:inline text-xs">Privacy</span>
            </Link>
            {user ? (
              <div className="flex items-center gap-1.5">
                {user.role === 'educator' && (
                  <Link to="/educator" className="btn-cyber py-1.5 px-2.5 text-xs text-purple-300 border-purple-400/30">
                    <GraduationCap size={13} />
                    <span className="hidden sm:inline">Educator</span>
                  </Link>
                )}
                {user.role === 'admin' && (
                  <Link to="/admin" className="btn-cyber py-1.5 px-2.5 text-xs text-emerald-300 border-emerald-400/30">
                    <Settings size={13} />
                    <span className="hidden sm:inline">Admin</span>
                  </Link>
                )}
                <button
                  onClick={async () => { await logout(); navigate('/login'); }}
                  className="btn-cyber py-1.5 px-2.5 text-xs text-slate-300 hover:text-white"
                  title={`Signed in as ${user.display_name} (${user.role})`}
                >
                  <LogOut size={13} />
                  <span className="hidden sm:inline">{user.role}</span>
                </button>
              </div>
            ) : (
              <Link to="/login" className="btn-cyber-solid py-1.5 px-3 text-xs">
                <LogIn size={13} />
                <span>Sign In</span>
              </Link>
            )}
            {/* Mobile Hamburger */}
            <button
              className="btn-cyber py-1.5 px-2.5 lg:hidden"
              onClick={() => setMobileMenuOpen(o => !o)}
              aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileMenuOpen}
            >
              {mobileMenuOpen ? <X size={15} /> : <Menu size={15} />}
            </button>
          </div>
        </div>

        {/* Student-Centric 7-Hub Navigation Bar */}
        <nav className="border-t border-white/5 bg-slate-900/60 overflow-x-auto no-scrollbar">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 flex items-center justify-between gap-2 py-1.5 text-xs whitespace-nowrap">
            <div className="flex items-center gap-1">
              {NAV_LINKS.map(({ to, label, icon: Icon, badge }) => (
                <NavLink
                  key={to}
                  to={to}
                  className={({ isActive }) =>
                    `px-3 py-1.5 rounded-lg font-medium transition-all flex items-center gap-1.5 ${
                      isActive
                        ? 'bg-cyan-400/15 text-cyan-300 border border-cyan-400/30 shadow-sm shadow-cyan-400/10'
                        : 'text-slate-400 hover:text-white hover:bg-white/5'
                    }`
                  }
                >
                  <Icon size={13} />
                  <span>{label}</span>
                  {badge && (
                    <span className="text-[9px] font-mono px-1 py-0.2 rounded bg-purple-500/20 text-purple-300 border border-purple-500/30 font-bold ml-0.5">
                      {badge}
                    </span>
                  )}
                </NavLink>
              ))}
            </div>

            {/* Discreet Research Mode Tab */}
            <NavLink
              to="/research/rl-intelligence"
              className={({ isActive }) =>
                `px-2.5 py-1 rounded-lg text-xs font-mono font-bold transition-all flex items-center gap-1.5 ${
                  isActive
                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                    : 'text-slate-500 hover:text-purple-300 hover:bg-purple-500/10 border border-transparent'
                }`
              }
              title="Reinforcement Learning Lab & Algorithm Telemetry"
            >
              <Cpu size={12} className="text-purple-400" />
              <span>Research Mode</span>
            </NavLink>
          </div>
        </nav>
      </header>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="lg:hidden fixed inset-0 z-40 bg-slate-950/95 backdrop-blur-2xl pt-24 px-6 space-y-4 overflow-y-auto">
          <div className="text-xs font-mono text-slate-500 uppercase tracking-wider mb-2">Navigation</div>
          <div className="grid grid-cols-2 gap-2">
            {NAV_LINKS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `p-3 rounded-xl border flex items-center gap-2.5 text-xs font-semibold ${
                    isActive
                      ? 'bg-cyan-400/10 border-cyan-400/30 text-cyan-300'
                      : 'bg-white/5 border-white/5 text-slate-300'
                  }`
                }
              >
                <Icon size={14} className="text-cyan-400" />
                <span>{label}</span>
              </NavLink>
            ))}
            <NavLink to="/privacy" className="p-3 rounded-xl border bg-white/5 border-white/5 text-slate-300 flex items-center gap-2.5 text-xs font-semibold">
              <Shield size={14} className="text-cyan-400" />
              <span>Privacy & Settings</span>
            </NavLink>
            {user?.role === 'educator' && (
              <NavLink to="/educator" className="p-3 rounded-xl border bg-purple-500/10 border-purple-500/30 text-purple-200 flex items-center gap-2.5 text-xs font-semibold">
                <GraduationCap size={14} className="text-purple-400" />
                <span>Educator Portal</span>
              </NavLink>
            )}
            {user?.role === 'admin' && (
              <NavLink to="/admin" className="p-3 rounded-xl border bg-emerald-500/10 border-emerald-500/30 text-emerald-200 flex items-center gap-2.5 text-xs font-semibold">
                <Settings size={14} className="text-emerald-400" />
                <span>Admin Console</span>
              </NavLink>
            )}
            {!user && (
              <NavLink to="/login" className="p-3 rounded-xl border bg-cyan-500/15 border-cyan-400/40 text-cyan-200 flex items-center gap-2.5 text-xs font-semibold">
                <LogIn size={14} className="text-cyan-400" />
                <span>Sign In / Register</span>
              </NavLink>
            )}
          </div>
        </div>
      )}

      {/* PWA Offline / Update / iOS Install Banners */}
      {!isOnline && (
        <div className="bg-amber-500/15 border-b border-amber-400/30 text-amber-200 px-4 py-2 text-xs">
          <div className="max-w-7xl mx-auto flex items-center justify-center gap-2 text-center">
            <WifiOff size={14} className="text-amber-400 shrink-0" />
            <span>Offline Mode — saved courses stay available under Courses; lesson completions sync automatically when online.</span>
          </div>
        </div>
      )}

      {pwaState.updateAvailable && (
        <div className="bg-cyan-500/15 border-b border-cyan-400/30 text-cyan-100 px-4 py-2 text-xs">
          <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">
            <span className="flex items-center gap-2">
              <RefreshCw size={14} className="text-cyan-300 shrink-0" />
              A new version of AutoLearn PWA is ready.
            </span>
            <button
              type="button"
              onClick={() => applyPWAUpdate()}
              className="px-3 py-1 rounded-lg bg-cyan-400 text-slate-950 font-semibold text-xs hover:bg-cyan-300 transition shrink-0"
            >
              Update Now
            </button>
          </div>
        </div>
      )}

      {showIOSHint && (
        <div className="bg-indigo-500/15 border-b border-indigo-400/30 text-indigo-100 px-4 py-2 text-xs">
          <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">
            <span>To install on iOS Safari: tap Share, then select &quot;Add to Home Screen&quot;.</span>
            <button type="button" onClick={() => setShowIOSHint(false)} className="text-indigo-200 hover:text-white font-semibold">
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Notifications Drawer */}
      {showNotifications && (
        <div className="max-w-7xl mx-auto px-6 pt-4 w-full">
          <div className="glass-card p-4 space-y-2 border-cyan-400/20">
            <div className="font-display font-semibold text-white text-sm flex items-center justify-between">
              <span>System & Learning Notifications</span>
              <button onClick={() => setShowNotifications(false)} className="text-slate-400 hover:text-white text-xs">✕</button>
            </div>
            {notifications.length ? notifications.map((n, i) => (
              <div key={i} className="text-slate-300 text-xs p-2 rounded bg-white/5">
                <span className="text-cyan-400 font-semibold">{n.title}:</span> {n.message}
              </div>
            )) : <div className="text-slate-500 text-xs">No new notifications.</div>}
          </div>
        </div>
      )}

      {/* Search Overlay */}
      {showSearch && (
        <div className="max-w-7xl mx-auto px-6 pt-4 w-full">
          <div className="glass-card p-4 space-y-3 border-cyan-400/20">
            <div className="font-display font-semibold text-white text-sm flex items-center justify-between">
              <span>Search Results for "{search}"</span>
              <button onClick={() => setShowSearch(false)} className="text-slate-400 hover:text-white text-xs">✕</button>
            </div>
            {results.length ? results.map((r, i) => (
              <a key={i} href={r.url} target="_blank" rel="noreferrer" className="block p-2.5 rounded-lg bg-white/5 hover:bg-white/10 transition">
                <div className="text-cyan-400 text-[10px] uppercase font-mono font-bold">{r.kind} · {r.topic}</div>
                <div className="text-white text-xs font-medium">{r.title}</div>
                <div className="text-slate-500 text-[11px]">{r.provider}</div>
              </a>
            )) : <div className="text-slate-500 text-xs">No matching educational resources found.</div>}
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 pb-20 sm:pb-0">
        <Outlet />
      </main>

      {/* Platform Footer */}
      <footer className="border-t border-white/5 bg-slate-950/80 mt-16 py-8 pb-24 sm:pb-8 text-xs text-slate-500">
        <div className="max-w-7xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <Brain size={14} className="text-cyan-400" />
            <span className="text-slate-400 font-medium">AutoLearn KT-RL Platform</span>
            <span>—</span>
            <span>Knowledge-Tracing-Guided Reinforcement Learning for Personalized Exercise Selection</span>
          </div>
          <div className="flex items-center gap-4 text-slate-400">
            <Link to="/rl-intelligence" className="hover:text-cyan-400 transition-colors">RL Intelligence</Link>
            <Link to="/learn" className="hover:text-cyan-400 transition-colors">Course Journey</Link>
            <Link to="/mastery" className="hover:text-cyan-400 transition-colors">Mastery Analytics</Link>
          </div>
        </div>
      </footer>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile quick navigation"
        className="sm:hidden fixed bottom-0 inset-x-0 z-50 bg-slate-950/95 backdrop-blur-xl border-t border-white/10 pb-safe"
      >
        <div className="grid grid-cols-5">
          {[
            { to: '/', label: 'Home', icon: Brain, exact: true },
            { to: '/courses', label: 'Courses', icon: BookOpen },
            { to: '/learn', label: 'Learn', icon: Play },
            { to: '/ai-tutor', label: 'Tutor', icon: Sparkles },
            { to: '/my-progress', label: 'Progress', icon: BarChart2 },
          ].map(({ to, label, icon: Icon, exact }) => (
            <NavLink
              key={to}
              to={to}
              end={exact}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center py-2.5 gap-1 text-[10px] font-semibold transition-colors ${
                  isActive ? 'text-cyan-400' : 'text-slate-400 hover:text-white'
                }`
              }
            >
              <Icon size={17} />
              <span>{label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
