import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  BookOpen, CheckCircle2, ExternalLink, HelpCircle, ArrowLeft,
  PlayCircle, FileText, Link2, Layers, Award, AlertCircle, Flag,
  Download, WifiOff, Trash2
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';
import { AIAssistedBadge, RecommendationsPanel, ReportOutputModal } from '../components/ResponsibleAI';
import {
  getOfflineCoursePack,
  markOfflineResourceCompletedLocally,
  removeOfflineCoursePack,
  saveCoursePackOffline,
} from '../utils/offlineStore';

const TYPE_ICON = {
  text: FileText,
  slides: Layers,
  video: PlayCircle,
  link: Link2,
  activity: Award,
};

export default function CourseDetailPage() {
  const { courseId } = useParams();
  const { user } = useAuth();
  const [content, setContent] = useState(null);
  const [progress, setProgress] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Active quiz state
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [quizResult, setQuizResult] = useState(null);
  const [submittingQuiz, setSubmittingQuiz] = useState(false);
  const [reportTarget, setReportTarget] = useState(null);
  const [reportNotice, setReportNotice] = useState('');
  const [offlineMode, setOfflineMode] = useState(false);
  const [savedOffline, setSavedOffline] = useState(false);
  const [offlineNotice, setOfflineNotice] = useState('');
  const [isOnline, setIsOnline] = useState(typeof navigator !== 'undefined' ? navigator.onLine : true);

  const effectiveUserId = user?.user_id || (typeof window !== 'undefined' ? localStorage.getItem('autolearn_learner_id') : null);
  const isStudentOfflineOrOnline =
    user?.role === 'student' || (!user && offlineMode && Boolean(localStorage.getItem('autolearn_auth_token')));

  const loadCourseData = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await apiFetch(`/api/courses/${courseId}/content`);
      setContent(data);
      setOfflineMode(false);
      if (effectiveUserId) {
        const existingPack = await getOfflineCoursePack(effectiveUserId, courseId);
        if (existingPack) {
          await saveCoursePackOffline(effectiveUserId, data.course, data.resources || []);
          setSavedOffline(true);
        } else {
          setSavedOffline(false);
        }
      }
      if (user?.role === 'student') {
        const prog = await apiFetch(`/api/courses/${courseId}/progress`);
        setProgress(prog);
      }
    } catch (err) {
      const isOfflineErr = err?.offline || err?.status === 0 || err?.status === 503 || !navigator.onLine;
      if (isOfflineErr && effectiveUserId) {
        const pack = await getOfflineCoursePack(effectiveUserId, courseId);
        if (pack) {
          setContent({
            course: pack.course,
            resources: pack.resources || [],
            quizzes: [],
          });
          setOfflineMode(true);
          setSavedOffline(true);
          setOfflineNotice('Viewing saved offline course pack. Lesson text stays available without internet; progress queues locally until you reconnect.');
          setError('');
          setLoading(false);
          return;
        }
      }
      setError(err.message || 'Unable to load course content.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const savedToken = typeof window !== 'undefined' ? localStorage.getItem('autolearn_auth_token') : null;
    if (user || (savedToken && !navigator.onLine)) {
      loadCourseData();
    } else {
      setLoading(false);
      setError('Please sign in and enrol to access course lessons and quizzes.');
    }
  }, [courseId, user]);

  useEffect(() => {
    const handleOnline = () => {
      setIsOnline(true);
      loadCourseData();
    };
    const handleOffline = () => setIsOnline(false);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, [courseId, user]);

  const handleToggleOfflinePack = async () => {
    if (!effectiveUserId || !content?.course) return;
    if (savedOffline) {
      await removeOfflineCoursePack(effectiveUserId, courseId);
      setSavedOffline(false);
      setOfflineNotice('Offline copy removed from this device.');
    } else {
      await saveCoursePackOffline(effectiveUserId, content.course, content.resources || []);
      setSavedOffline(true);
      setOfflineNotice('Core lesson content saved to IndexedDB for offline access (no sensitive credentials stored).');
    }
  };

  const handleCompleteResource = async (resourceId) => {
    try {
      if (!navigator.onLine && effectiveUserId) {
        await markOfflineResourceCompletedLocally(effectiveUserId, courseId, resourceId);
        setContent((prev) =>
          prev
            ? {
                ...prev,
                resources: (prev.resources || []).map((r) =>
                  r.resource_id === resourceId ? { ...r, completed: true } : r
                ),
              }
            : prev
        );
        setOfflineNotice('Lesson marked completed offline. It will sync automatically when you reconnect.');
        return;
      }
      await apiFetch(`/api/courses/${courseId}/resources/${resourceId}/complete`, { method: 'POST' });
      await loadCourseData();
    } catch (err) {
      const isOfflineErr = err?.offline || err?.status === 0 || err?.status === 503 || !navigator.onLine;
      if (isOfflineErr && effectiveUserId) {
        await markOfflineResourceCompletedLocally(effectiveUserId, courseId, resourceId);
        setContent((prev) =>
          prev
            ? {
                ...prev,
                resources: (prev.resources || []).map((r) =>
                  r.resource_id === resourceId ? { ...r, completed: true } : r
                ),
              }
            : prev
        );
        setOfflineNotice('Lesson marked completed offline. It will sync automatically when you reconnect.');
        return;
      }
      setError(err.message || 'Could not update lesson completion.');
    }
  };

  const handleStartQuiz = async (quizId) => {
    setQuizResult(null);
    setQuizAnswers({});
    try {
      const res = await apiFetch(`/api/courses/${courseId}/quizzes/${quizId}`);
      setActiveQuiz(res.quiz);
    } catch (err) {
      setError(err.message || 'Failed to load quiz.');
    }
  };

  const handleSubmitQuiz = async (e) => {
    e.preventDefault();
    if (!activeQuiz) return;
    setSubmittingQuiz(true);
    try {
      const res = await apiFetch(`/api/courses/${courseId}/quizzes/${activeQuiz.quiz_id}/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answers: quizAnswers }),
      });
      setQuizResult(res);
      await loadCourseData();
    } catch (err) {
      setError(err.message || 'Failed to submit quiz.');
    } finally {
      setSubmittingQuiz(false);
    }
  };

  if (loading) {
    return <div className="max-w-5xl mx-auto px-6 py-12 text-center text-slate-400 text-sm">Loading course workspace...</div>;
  }

  if (error && !content) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-12">
        <div className="glass-card p-8 border-amber-400/30 text-center space-y-4">
          <AlertCircle className="text-amber-400 mx-auto" size={32} />
          <h2 className="font-display font-bold text-xl text-white">Course Access Restricted</h2>
          <p className="text-slate-300 text-sm">{error}</p>
          <div className="flex justify-center gap-3">
            <Link to="/courses" className="btn-cyber text-xs">Back to Courses</Link>
            {!user && <Link to="/login" className="btn-cyber-solid text-xs">Sign In</Link>}
          </div>
        </div>
      </div>
    );
  }

  const course = content?.course;
  const resources = content?.resources || [];
  const quizzes = content?.quizzes || [];

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/10 pb-5">
        <div>
          <Link to="/courses" className="inline-flex items-center gap-1.5 text-xs text-cyan-400 hover:underline mb-2">
            <ArrowLeft size={13} /> All Courses
          </Link>
          <h1 className="font-display font-bold text-2xl sm:text-3xl text-white">{course?.title}</h1>
          <p className="text-slate-400 text-sm mt-1">{course?.description}</p>
        </div>

        {isStudentOfflineOrOnline && !offlineMode && (
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleToggleOfflinePack}
              className={`btn-cyber text-xs py-2 px-3 ${
                savedOffline ? 'border-emerald-400/40 text-emerald-300 bg-emerald-500/10' : ''
              }`}
            >
              {savedOffline ? (
                <>
                  <Trash2 size={14} /> Saved Offline (Remove)
                </>
              ) : (
                <>
                  <Download size={14} /> Save Course Offline
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {(offlineMode || offlineNotice || !isOnline) && (
        <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-400/30 text-amber-200 text-xs flex items-start gap-2.5">
          <WifiOff size={16} className="shrink-0 mt-0.5 text-amber-400" />
          <div>
            <strong className="uppercase font-mono text-[11px] block mb-0.5">
              {offlineMode ? 'Offline Course Reader Active' : 'Offline Sync Status'}
            </strong>
            <span>
              {offlineNotice ||
                'You are currently offline. Saved lessons remain readable, while interactive quizzes and AI Q&A require an internet connection.'}
            </span>
          </div>
        </div>
      )}

      {/* Student Course Progress Summary */}
      {progress && (
        <div className="glass-card p-6 space-y-4 border-cyan-400/20">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-mono uppercase text-cyan-400 font-bold">COURSE PROGRESS SUMMARY</span>
              <p className="text-sm text-white font-medium mt-0.5">{progress.descriptive_summary}</p>
            </div>
            <div className="text-right font-mono">
              <span className="text-2xl font-bold text-cyan-400">{progress.resource_completion_pct}%</span>
              <span className="text-xs text-slate-400 block">Lessons Completed</span>
            </div>
          </div>

          <div className="w-full h-2 rounded-full bg-white/5 overflow-hidden">
            <div className="h-full bg-cyan-400 rounded-full transition-all" style={{ width: `${progress.resource_completion_pct}%` }} />
          </div>

          {progress.topics_needing_practice?.length > 0 && (
            <div className="p-3 rounded-xl bg-amber-400/10 border border-amber-400/20 text-xs text-amber-200 space-y-1">
              <div className="font-semibold">Topics Needing Practice:</div>
              {progress.topics_needing_practice.map((tp) => (
                <div key={tp.topic}>
                  • <strong className="capitalize">{tp.topic}</strong> ({tp.accuracy_pct}% accuracy) — {tp.message}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {reportNotice && (
        <div className="p-3 rounded-xl bg-cyan-400/10 border border-cyan-400/30 text-cyan-200 text-xs">
          {reportNotice}
        </div>
      )}

      {user?.role === 'student' && !offlineMode && <RecommendationsPanel courseId={courseId} />}

      {/* Low-Stakes Course Quizzes */}
      <div className="space-y-4">
        <h2 className="font-display font-bold text-xl text-white flex items-center gap-2">
          <HelpCircle className="text-purple-400" size={20} /> Low-Stakes Practice Quizzes
        </h2>

        {offlineMode ? (
          <div className="glass-card p-6 text-xs text-slate-300 border-amber-400/20">
            Practice quizzes and deterministic grading run on the backend when online so answer keys are never stored offline.
          </div>
        ) : quizzes.length === 0 ? (
          <div className="glass-card p-6 text-xs text-slate-400">No published quizzes in this course yet.</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {quizzes.map((q) => (
              <div key={q.quiz_id} className="glass-card p-5 flex items-center justify-between gap-4">
                <div>
                  <span className="text-[10px] font-mono uppercase text-purple-300">{q.topic}</span>
                  <h3 className="font-display font-bold text-white text-sm">{q.title}</h3>
                  <p className="text-xs text-slate-400 mt-0.5">{q.question_count} question(s) · Deterministic scoring & explanations</p>
                </div>
                {user?.role === 'student' && (
                  <button type="button" onClick={() => handleStartQuiz(q.quiz_id)} className="btn-cyber-solid text-xs py-2 px-4 shrink-0">
                    Attempt Quiz
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Active Quiz Runner & Explanations */}
        {activeQuiz && (
          <div className="glass-card p-6 border-purple-400/40 space-y-5">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="font-display font-bold text-lg text-white">{activeQuiz.title}</h3>
                <p className="text-xs text-slate-400">{activeQuiz.description}</p>
              </div>
              <button type="button" onClick={() => { setActiveQuiz(null); setQuizResult(null); }} className="text-xs text-slate-400 hover:text-white">
                Close
              </button>
            </div>

            {!quizResult ? (
              <form onSubmit={handleSubmitQuiz} className="space-y-5">
                {(activeQuiz.questions || []).map((q, idx) => (
                  <div key={q.question_id} className="p-4 rounded-xl bg-slate-950/60 border border-white/10 space-y-3">
                    <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                      <span>Q{idx + 1} · {q.topic}</span>
                      <span>Difficulty {q.difficulty}/5</span>
                    </div>
                    <p className="text-sm text-white font-medium">{q.question_text}</p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {(q.options || []).map((opt) => (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => setQuizAnswers((prev) => ({ ...prev, [q.question_id]: opt }))}
                          className={`p-3 rounded-xl border text-left text-xs transition ${
                            quizAnswers[q.question_id] === opt
                              ? 'bg-cyan-500/20 border-cyan-400 text-white font-semibold'
                              : 'bg-white/5 border-white/10 text-slate-300 hover:bg-white/10'
                          }`}
                        >
                          {opt}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}

                <div className="flex justify-end">
                  <button type="submit" disabled={submittingQuiz} className="btn-cyber-solid text-xs">
                    {submittingQuiz ? 'Marking Answers...' : 'Submit Practice Quiz'}
                  </button>
                </div>
              </form>
            ) : (
              <div className="space-y-4">
                <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-400/30 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-xs font-mono text-emerald-300 font-bold uppercase">
                      Deterministic Score ({quizResult.scoring_method})
                    </div>
                    <div className="text-white text-sm mt-0.5">
                      You answered {quizResult.correct_count} of {quizResult.total_questions} correctly.
                    </div>
                  </div>
                  <div className="text-2xl font-display font-bold text-emerald-400">{quizResult.score_pct}%</div>
                </div>

                <div className="space-y-3">
                  {(quizResult.item_results || []).map((item, idx) => (
                    <div key={item.question_id} className={`p-4 rounded-xl border text-xs space-y-1.5 ${
                      item.is_correct ? 'bg-emerald-500/5 border-emerald-500/30' : 'bg-red-500/5 border-red-500/30'
                    }`}>
                      <div className="font-semibold text-white">
                        Q{idx + 1}. {item.question_text}
                      </div>
                      <div className="text-slate-300">
                        Your answer: <span className="font-mono">{item.submitted_answer || 'Unanswered'}</span> · Correct answer: <span className="font-mono text-emerald-300">{item.correct_answer}</span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-black/30 text-slate-200 flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2 mb-1">
                            <strong>Explanation:</strong>
                            <AIAssistedBadge label="Course Explanation" />
                          </div>
                          <div>{item.explanation}</div>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setReportTarget({
                              course_id: courseId,
                              target_type: 'quiz_explanation',
                              target_id: item.question_id,
                              question_or_prompt: item.question_text,
                              ai_output_snapshot: item.explanation,
                              defaultCategory: 'unclear_explanation',
                            })
                          }
                          className="px-2 py-1 rounded bg-white/5 hover:bg-amber-500/20 text-amber-300 text-[11px] flex items-center gap-1 shrink-0"
                        >
                          <Flag size={11} /> Report
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {reportTarget && (
        <ReportOutputModal
          target={reportTarget}
          onClose={() => setReportTarget(null)}
          onSubmitted={() => setReportNotice('Report submitted to the course educator review queue.')}
        />
      )}

      {/* Course Learning Resources */}
      <div className="space-y-4">
        <h2 className="font-display font-bold text-xl text-white flex items-center gap-2">
          <BookOpen className="text-cyan-400" size={20} /> Course Learning Resources ({resources.length})
        </h2>

        <div className="space-y-4">
          {resources.map((res) => {
            const Icon = TYPE_ICON[res.resource_type] || FileText;
            return (
              <div key={res.resource_id} className="glass-card p-5 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
                      <span className="px-2 py-0.5 rounded bg-cyan-400/10 text-cyan-300 uppercase flex items-center gap-1">
                        <Icon size={11} /> {res.resource_type}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white/10 text-slate-300 capitalize">{res.topic}</span>
                      <span className="px-2 py-0.5 rounded bg-purple-400/10 text-purple-300 capitalize">{res.difficulty}</span>
                      <span className="px-2 py-0.5 rounded bg-white/5 text-slate-400">{res.language}</span>
                    </div>
                    <h3 className="font-display font-bold text-base text-white">{res.title}</h3>
                  </div>

                  {isStudentOfflineOrOnline && (
                    res.completed ? (
                      <span className="px-3 py-1 rounded-lg bg-emerald-500/20 text-emerald-300 text-xs font-semibold flex items-center gap-1.5">
                        <CheckCircle2 size={14} /> Completed
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleCompleteResource(res.resource_id)}
                        className="btn-cyber text-xs py-1.5 px-3"
                      >
                        Mark Completed
                      </button>
                    )
                  )}
                </div>

                {res.content_body && (
                  <div className="p-3.5 rounded-xl bg-slate-950/60 border border-white/5 text-xs text-slate-300 whitespace-pre-line leading-relaxed">
                    {res.content_body}
                  </div>
                )}

                {res.external_url && (
                  <a
                    href={res.external_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-xs text-cyan-400 hover:underline"
                  >
                    Open External Resource <ExternalLink size={12} />
                  </a>
                )}

                {res.accessibility_notes && (
                  <div className="text-[11px] text-slate-400">
                    <strong>Accessibility note:</strong> {res.accessibility_notes}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
