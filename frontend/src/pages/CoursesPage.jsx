import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, CheckCircle2, Search, ArrowRight, Layers, HelpCircle, LogIn, PlusCircle, XCircle, WifiOff, HardDriveDownload } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';
import { RecommendationsPanel } from '../components/ResponsibleAI';
import { getOfflineCoursePack, listOfflineCourseIds } from '../utils/offlineStore';

export default function CoursesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [courses, setCourses] = useState([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [notice, setNotice] = useState(null);
  const [offlineCourseIds, setOfflineCourseIds] = useState([]);
  const [offlineMode, setOfflineMode] = useState(false);

  const effectiveUserId = user?.user_id || (typeof window !== 'undefined' ? localStorage.getItem('autolearn_learner_id') : null);

  const refreshOfflineList = async () => {
    if (!effectiveUserId) {
      setOfflineCourseIds([]);
      return [];
    }
    const ids = await listOfflineCourseIds(effectiveUserId);
    setOfflineCourseIds(ids);
    return ids;
  };

  const loadCourses = async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/api/courses');
      setCourses(res.courses || []);
      setOfflineMode(false);
      await refreshOfflineList();
    } catch (err) {
      const ids = await refreshOfflineList();
      const isOfflineErr = err?.offline || err?.status === 0 || err?.status === 503 || !navigator.onLine;
      if (isOfflineErr && ids.length > 0 && effectiveUserId) {
        const packs = await Promise.all(ids.map((cid) => getOfflineCoursePack(effectiveUserId, cid)));
        const offlineCourses = packs
          .filter(Boolean)
          .map((p) => ({
            ...p.course,
            is_enrolled: true,
            is_published: true,
            resource_count: (p.resources || []).length,
            quiz_count: p.course?.quiz_count || 0,
            enrolled_count: p.course?.enrolled_count || 1,
          }));
        setCourses(offlineCourses);
        setOfflineMode(true);
        setNotice({
          type: 'info',
          text: `You are offline. Showing ${offlineCourses.length} saved offline course pack(s) stored on this device.`,
        });
      } else {
        setNotice({ type: 'error', text: err.message || 'Could not load courses.' });
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCourses();
  }, [user]);

  useEffect(() => {
    const onOnline = () => loadCourses();
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [user]);

  const handleEnroll = async (courseId) => {
    setBusyId(courseId);
    setNotice(null);
    try {
      await apiFetch(`/api/courses/${courseId}/enroll`, { method: 'POST' });
      setNotice({ type: 'success', text: 'Enrolled successfully! Opening course workspace...' });
      await loadCourses();
      navigate(`/courses/${courseId}`);
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Enrolment failed.' });
    } finally {
      setBusyId('');
    }
  };

  const handleDrop = async (courseId) => {
    setBusyId(courseId);
    setNotice(null);
    try {
      await apiFetch(`/api/courses/${courseId}/enroll`, { method: 'DELETE' });
      setNotice({ type: 'info', text: 'You have unenrolled from the course.' });
      await loadCourses();
    } catch (err) {
      setNotice({ type: 'error', text: err.message || 'Could not update enrolment.' });
    } finally {
      setBusyId('');
    }
  };

  const filtered = courses.filter((c) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      c.title.toLowerCase().includes(q) ||
      c.description.toLowerCase().includes(q) ||
      c.category.toLowerCase().includes(q) ||
      (c.topics || []).some((t) => t.toLowerCase().includes(q))
    );
  });

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-white/10 pb-5">
        <div>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-cyan-400/10 text-cyan-400 border border-cyan-400/20">
            COURSE CATALOG & ENROLMENT
          </span>
          <h1 className="font-display font-bold text-3xl text-white mt-2">Courses</h1>
          <p className="text-slate-400 text-sm mt-1">
            Browse published courses, enrol to unlock structured lessons and low-stakes quizzes, and track your progress.
          </p>
        </div>

        <div className="flex items-center gap-2 w-full md:w-80">
          <div className="relative flex-1">
            <Search size={14} className="text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search courses or topics..."
              aria-label="Search courses"
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white focus:outline-none focus:border-cyan-400"
            />
          </div>
        </div>
      </div>

      {notice && (
        <div className={`p-3.5 rounded-xl border text-xs ${
          notice.type === 'error'
            ? 'bg-red-500/10 border-red-500/30 text-red-300'
            : 'bg-cyan-400/10 border-cyan-400/30 text-cyan-200'
        }`}>
          {notice.text}
        </div>
      )}

      <RecommendationsPanel />

      {loading ? (
        <div className="glass-card p-10 text-center text-slate-400 text-sm">Loading course catalog...</div>
      ) : filtered.length === 0 ? (
        <div className="glass-card p-10 text-center text-slate-400 text-sm">No courses match your search.</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filtered.map((course) => (
            <div key={course.course_id} className="glass-card p-6 flex flex-col justify-between space-y-5 border-white/10 hover:border-cyan-400/40 transition">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-400/10 text-cyan-300 border border-cyan-400/20">
                    {course.category}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {offlineCourseIds.includes(course.course_id) && (
                      <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-400/30 flex items-center gap-1">
                        <HardDriveDownload size={10} /> OFFLINE
                      </span>
                    )}
                    {course.is_enrolled && (
                      <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 flex items-center gap-1">
                        <CheckCircle2 size={11} /> ENROLLED
                      </span>
                    )}
                    {!course.is_published && (
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/20 text-amber-300">
                        DRAFT
                      </span>
                    )}
                  </div>
                </div>

                <h2 className="font-display font-bold text-lg text-white leading-snug">{course.title}</h2>
                <p className="text-xs text-slate-400 leading-relaxed">{course.description}</p>

                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(course.topics || []).slice(0, 6).map((t) => (
                    <span key={t} className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-slate-300">
                      {t}
                    </span>
                  ))}
                  {(course.topics || []).length > 6 && (
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-slate-500">
                      +{course.topics.length - 6} more
                    </span>
                  )}
                </div>
              </div>

              <div className="space-y-3 pt-3 border-t border-white/10">
                <div className="flex items-center justify-between text-[11px] text-slate-400 font-mono">
                  <span className="flex items-center gap-1"><Layers size={12} className="text-cyan-400" /> {course.resource_count} lessons</span>
                  <span className="flex items-center gap-1"><HelpCircle size={12} className="text-purple-400" /> {course.quiz_count} quizzes</span>
                  <span>{course.enrolled_count} enrolled</span>
                </div>

                {!user && !offlineMode ? (
                  <Link to="/login" className="btn-cyber w-full justify-center text-xs">
                    <LogIn size={13} /> Sign In to Enrol
                  </Link>
                ) : offlineMode && offlineCourseIds.includes(course.course_id) ? (
                  <Link to={`/courses/${course.course_id}`} className="btn-cyber-solid w-full justify-center text-xs py-2">
                    <WifiOff size={13} /> Open Offline Course <ArrowRight size={13} />
                  </Link>
                ) : user?.role === 'student' ? (
                  course.is_enrolled ? (
                    <div className="flex items-center gap-2">
                      <Link to={`/courses/${course.course_id}`} className="btn-cyber-solid flex-1 justify-center text-xs py-2">
                        Open Course <ArrowRight size={13} />
                      </Link>
                      <button
                        type="button"
                        disabled={busyId === course.course_id}
                        onClick={() => handleDrop(course.course_id)}
                        className="btn-cyber text-xs py-2 px-3 text-slate-400 hover:text-red-300"
                        title="Unenrol from course"
                      >
                        <XCircle size={14} />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      disabled={busyId === course.course_id}
                      onClick={() => handleEnroll(course.course_id)}
                      className="btn-cyber-solid w-full justify-center text-xs py-2"
                    >
                      <PlusCircle size={14} /> {busyId === course.course_id ? 'Enrolling...' : 'Enrol in Course'}
                    </button>
                  )
                ) : (
                  <div className="flex items-center gap-2">
                    <Link to={`/courses/${course.course_id}`} className="btn-cyber flex-1 justify-center text-xs py-2">
                      <BookOpen size={13} /> View Structure
                    </Link>
                    {user.role === 'educator' && course.is_assigned_educator && (
                      <Link to="/educator" className="btn-cyber text-xs py-2 px-3 text-purple-300 border-purple-400/30">
                        Manage
                      </Link>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
