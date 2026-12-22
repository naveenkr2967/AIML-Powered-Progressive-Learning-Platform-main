import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Sparkles, Flag, X, CheckCircle2, RotateCcw, ThumbsDown, Target, ArrowRight, Shield } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useAuth } from '../context/AuthContext';

export function AIAssistedBadge({ label = 'AI-Assisted', className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-purple-500/15 text-purple-300 border border-purple-400/30 ${className}`}
      title="Generated or ranked by an automated AI/ML assistant; verify with course materials or an educator."
    >
      <Sparkles size={10} />
      {label}
    </span>
  );
}

export function ReportOutputModal({ target, onClose, onSubmitted }) {
  const [issueCategory, setIssueCategory] = useState(
    target?.defaultCategory || 'inaccurate'
  );
  const [comment, setComment] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!target) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await apiFetch('/api/reports', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          course_id: target.course_id || '',
          target_type: target.target_type || 'tutor_answer',
          target_id: target.target_id || '',
          question_or_prompt: target.question_or_prompt || '',
          ai_output_snapshot: target.ai_output_snapshot || '',
          issue_category: issueCategory,
          reporter_comment: comment,
        }),
      });
      if (onSubmitted) onSubmitted(res.report);
      onClose();
    } catch (err) {
      setError(err.message || 'Could not submit report.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="glass-card max-w-lg w-full p-6 space-y-4 border-amber-400/40 relative">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close report dialog"
          className="absolute top-4 right-4 text-slate-400 hover:text-white"
        >
          <X size={18} />
        </button>

        <div className="flex items-center gap-2 text-amber-300 font-display font-bold text-base">
          <Flag size={17} /> Report or Challenge AI Output
        </div>

        <p className="text-xs text-slate-400">
          Flag inaccurate answers, unhelpful recommendations, unclear explanations, or accessibility/privacy concerns for educator review.
        </p>

        <div className="p-3 rounded-xl bg-slate-950/70 border border-white/10 text-xs text-slate-300 max-h-28 overflow-y-auto">
          {target.ai_output_snapshot}
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label htmlFor="report-category" className="block text-xs text-slate-300 mb-1">
              Issue Category
            </label>
            <select
              id="report-category"
              value={issueCategory}
              onChange={(e) => setIssueCategory(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-white/10 text-xs text-white"
            >
              <option value="inaccurate">Inaccurate or misleading content</option>
              <option value="unhelpful_recommendation">Unhelpful recommendation</option>
              <option value="unclear_explanation">Unclear explanation</option>
              <option value="bias_or_harmful_label">Bias or inappropriate phrasing</option>
              <option value="privacy_concern">Privacy concern</option>
              <option value="accessibility_barrier">Accessibility barrier</option>
            </select>
          </div>

          <div>
            <label htmlFor="report-comment" className="block text-xs text-slate-300 mb-1">
              Details for Educator (optional)
            </label>
            <textarea
              id="report-comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Explain what looked incorrect or what help you expected..."
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-white/10 text-xs text-white"
            />
          </div>

          {error && <div className="text-xs text-red-400">{error}</div>}

          <div className="flex justify-end gap-2 pt-1">
            <button type="button" onClick={onClose} className="btn-cyber text-xs py-1.5 px-3">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="btn-cyber-solid text-xs py-1.5 px-4">
              {submitting ? 'Submitting...' : 'Submit Report'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function RecommendationsPanel({ courseId = '' }) {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [goalInput, setGoalInput] = useState('');
  const [activeGoal, setActiveGoal] = useState('');
  const [loading, setLoading] = useState(false);
  const [reportTarget, setReportTarget] = useState(null);
  const [banner, setBanner] = useState('');

  const loadRecommendations = async (goalOverride) => {
    if (!user || user.role !== 'student') return;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (courseId) params.set('course_id', courseId);
      const goalVal = goalOverride !== undefined ? goalOverride : activeGoal;
      if (goalVal) params.set('goal_topic', goalVal);
      const res = await apiFetch(`/api/recommendations?${params.toString()}`);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRecommendations();
  }, [user, courseId, activeGoal]);

  if (!user || user.role !== 'student') return null;

  const handleDismiss = async (rec) => {
    try {
      await apiFetch('/api/recommendations/dismiss', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          resource_id: rec.resource_id,
          course_id: rec.course_id,
          reason: 'Dismissed by learner',
        }),
      });
      setBanner(`Dismissed "${rec.title}".`);
      await loadRecommendations();
    } catch (err) {
      setBanner(err.message || 'Could not dismiss recommendation.');
    }
  };

  const handleRestore = async () => {
    try {
      const res = await apiFetch('/api/recommendations/reset-dismissals', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ course_id: courseId || null }),
      });
      setBanner(`Restored ${res.restored_count || 0} dismissed recommendation(s).`);
      await loadRecommendations();
    } catch (err) {
      setBanner(err.message || 'Could not restore recommendations.');
    }
  };

  const handleApplyGoal = (e) => {
    e.preventDefault();
    setActiveGoal(goalInput.trim());
  };

  return (
    <div className="glass-card p-6 space-y-4 border-cyan-400/20">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-white/10 pb-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <AIAssistedBadge label={data?.ai_label || 'AI-Assisted Recommendation'} />
            <span className="text-[11px] font-mono text-slate-400">Explainable Study Suggestions</span>
          </div>
          <h2 className="font-display font-bold text-lg text-white">Recommended Next Lessons</h2>
        </div>

        <form onSubmit={handleApplyGoal} className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Target size={13} className="text-cyan-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              placeholder="Set goal topic (e.g. probability)"
              aria-label="Study goal topic"
              className="pl-8 pr-3 py-1.5 rounded-lg bg-slate-950/80 border border-white/10 text-xs text-white"
            />
          </div>
          <button type="submit" className="btn-cyber text-xs py-1.5 px-3">
            Apply Goal
          </button>
          {activeGoal && (
            <button
              type="button"
              onClick={() => { setGoalInput(''); setActiveGoal(''); }}
              className="text-xs text-slate-400 hover:text-white"
            >
              Clear
            </button>
          )}
        </form>
      </div>

      {banner && (
        <div className="p-2.5 rounded-lg bg-cyan-400/10 border border-cyan-400/20 text-xs text-cyan-200 flex items-center justify-between">
          <span>{banner}</span>
          <button type="button" onClick={() => setBanner('')} className="text-slate-400 hover:text-white">
            <X size={13} />
          </button>
        </div>
      )}

      {data && !data.personalization_active ? (
        <div className="p-4 rounded-xl bg-slate-950/70 border border-white/10 text-xs text-slate-300 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2">
            <Shield size={16} className="text-cyan-400 shrink-0 mt-0.5" />
            <span>{data.message}</span>
          </div>
          <Link to="/privacy" className="btn-cyber text-xs py-1.5 px-3 shrink-0">
            Privacy Settings
          </Link>
        </div>
      ) : loading ? (
        <div className="text-xs text-slate-400">Finding explainable recommendations...</div>
      ) : (data?.recommendations || []).length === 0 ? (
        <div className="p-4 rounded-xl bg-white/5 text-xs text-slate-400 flex flex-wrap items-center justify-between gap-2">
          <span>{data?.message || 'No new recommendations right now.'}</span>
          {data?.dismissed_count > 0 && (
            <button type="button" onClick={handleRestore} className="btn-cyber text-xs py-1 px-3 flex items-center gap-1">
              <RotateCcw size={12} /> Restore {data.dismissed_count} Dismissed
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {data.recommendations.map((rec) => (
            <div key={rec.resource_id} className="p-4 rounded-xl bg-slate-950/60 border border-white/10 space-y-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
                    <span className="text-cyan-300 uppercase">{rec.course_title}</span>
                    <span className="text-slate-500">·</span>
                    <span className="text-purple-300 capitalize">{rec.topic}</span>
                    <span className="text-slate-500">·</span>
                    <span className="text-slate-400 capitalize">{rec.difficulty}</span>
                  </div>
                  <h3 className="font-display font-bold text-sm text-white mt-0.5">{rec.title}</h3>
                </div>
                <AIAssistedBadge label="AI-Assisted" />
              </div>

              <div className="p-2.5 rounded-lg bg-cyan-400/5 border border-cyan-400/20 text-xs text-cyan-100">
                <strong>Why suggested:</strong> {rec.reason}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <Link
                  to={`/courses/${rec.course_id}`}
                  className="btn-cyber text-xs py-1 px-3 inline-flex items-center gap-1"
                >
                  Open in Course <ArrowRight size={12} />
                </Link>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleDismiss(rec)}
                    className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 text-slate-300 text-xs flex items-center gap-1"
                  >
                    <ThumbsDown size={12} /> Dismiss
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setReportTarget({
                        course_id: rec.course_id,
                        target_type: 'recommendation',
                        target_id: rec.resource_id,
                        question_or_prompt: `Goal: ${activeGoal || 'default'}`,
                        ai_output_snapshot: `${rec.title} — ${rec.reason}`,
                        defaultCategory: 'unhelpful_recommendation',
                      })
                    }
                    className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-amber-500/20 text-amber-300 text-xs flex items-center gap-1"
                  >
                    <Flag size={12} /> Report
                  </button>
                </div>
              </div>
            </div>
          ))}

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 pt-1">
            <span>{data?.uncertainty_notice}</span>
            {data?.dismissed_count > 0 && (
              <button type="button" onClick={handleRestore} className="text-cyan-400 hover:underline flex items-center gap-1">
                <RotateCcw size={11} /> Restore dismissed ({data.dismissed_count})
              </button>
            )}
          </div>
        </div>
      )}

      {reportTarget && (
        <ReportOutputModal
          target={reportTarget}
          onClose={() => setReportTarget(null)}
          onSubmitted={() => setBanner('Thank you — your report has been sent to the course educator review queue.')}
        />
      )}
    </div>
  );
}
