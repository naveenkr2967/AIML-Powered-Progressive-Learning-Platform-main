import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  GraduationCap, BookOpen, ShieldAlert, RefreshCw, PlusCircle,
  Trash2, BarChart3, HelpCircle, Layers, CheckCircle2, Flag
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../utils/api';

export default function EducatorPortalPage() {
  const { user } = useAuth();
  const [courses, setCourses] = useState([]);
  const [selectedCourseId, setSelectedCourseId] = useState('');
  const [activeTab, setActiveTab] = useState('courses'); // 'courses' | 'resources' | 'quizzes' | 'summary'
  const [courseContent, setCourseContent] = useState(null);
  const [courseSummary, setCourseSummary] = useState(null);
  const [selectedQuiz, setSelectedQuiz] = useState(null);

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);

  const [newCourse, setNewCourse] = useState({
    title: '', description: '', category: 'AI & Machine Learning', topics: 'python, statistics', is_published: true,
  });
  const [newResource, setNewResource] = useState({
    title: '', topic: 'python', resource_type: 'text', difficulty: 'beginner',
    language: 'English', accessibility_notes: '', content_body: '', external_url: '',
  });
  const [newQuiz, setNewQuiz] = useState({ title: '', topic: 'python', description: '', is_published: true });
  const [newQuestion, setNewQuestion] = useState({
    question_text: '', topic: 'python', opt1: '', opt2: '', opt3: '', opt4: '',
    correct_index: 0, explanation: '', difficulty: 2,
  });
  const [reviewQueue, setReviewQueue] = useState({ reports: [], overrides: [], open_count: 0 });
  const [reviewDrafts, setReviewDrafts] = useState({});

  const loadOverview = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/api/educator/overview');
      const list = res.assigned_courses || [];
      setCourses(list);
      if (list.length > 0 && (!selectedCourseId || !list.some((c) => c.course_id === selectedCourseId))) {
        setSelectedCourseId(list[0].course_id);
      }
    } catch (err) {
      setError(err.message || 'Access restricted to Educators.');
    } finally {
      setLoading(false);
    }
  };

  const loadCourseDetails = async (cid) => {
    if (!cid) return;
    try {
      const [cRes, sRes, rqRes] = await Promise.all([
        apiFetch(`/api/courses/${cid}/content`),
        apiFetch(`/api/educator/courses/${cid}/summary`),
        apiFetch('/api/educator/review-queue'),
      ]);
      setCourseContent(cRes);
      setCourseSummary(sRes);
      setReviewQueue(rqRes);
      if (cRes.quizzes?.length > 0) {
        const qRes = await apiFetch(`/api/courses/${cid}/quizzes/${cRes.quizzes[0].quiz_id}`);
        setSelectedQuiz(qRes.quiz);
      } else {
        setSelectedQuiz(null);
      }
    } catch (err) {
      setNotice(err.message || 'Failed to load course details.');
    }
  };

  useEffect(() => {
    loadOverview();
  }, [user]);

  useEffect(() => {
    if (selectedCourseId) loadCourseDetails(selectedCourseId);
  }, [selectedCourseId]);

  const handleCreateCourse = async (e) => {
    e.preventDefault();
    setNotice('');
    try {
      const res = await apiFetch('/api/educator/courses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newCourse),
      });
      setNotice(`Course "${res.course.title}" created.`);
      setNewCourse({ title: '', description: '', category: 'AI & Machine Learning', topics: 'python, statistics', is_published: true });
      await loadOverview();
      setSelectedCourseId(res.course.course_id);
    } catch (err) {
      setNotice(err.message || 'Course creation failed.');
    }
  };

  const handleTogglePublish = async (course) => {
    try {
      await apiFetch(`/api/educator/courses/${course.course_id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_published: !course.is_published }),
      });
      await loadOverview();
      await loadCourseDetails(course.course_id);
    } catch (err) {
      setNotice(err.message || 'Could not update course status.');
    }
  };

  const handleCreateResource = async (e) => {
    e.preventDefault();
    setNotice('');
    try {
      await apiFetch(`/api/educator/courses/${selectedCourseId}/resources`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newResource),
      });
      setNotice('Resource added to course.');
      setNewResource({
        title: '', topic: 'python', resource_type: 'text', difficulty: 'beginner',
        language: 'English', accessibility_notes: '', content_body: '', external_url: '',
      });
      await loadCourseDetails(selectedCourseId);
    } catch (err) {
      setNotice(err.message || 'Failed to add resource.');
    }
  };

  const handleDeleteResource = async (resourceId) => {
    try {
      await apiFetch(`/api/educator/resources/${resourceId}`, { method: 'DELETE' });
      await loadCourseDetails(selectedCourseId);
    } catch (err) {
      setNotice(err.message || 'Failed to delete resource.');
    }
  };

  const handleCreateQuiz = async (e) => {
    e.preventDefault();
    setNotice('');
    try {
      const res = await apiFetch(`/api/educator/courses/${selectedCourseId}/quizzes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newQuiz),
      });
      setNotice(`Quiz "${res.quiz.title}" created.`);
      setNewQuiz({ title: '', topic: 'python', description: '', is_published: true });
      await loadCourseDetails(selectedCourseId);
    } catch (err) {
      setNotice(err.message || 'Failed to create quiz.');
    }
  };

  const handleAddQuestion = async (e) => {
    e.preventDefault();
    if (!selectedQuiz) return;
    const options = [newQuestion.opt1, newQuestion.opt2, newQuestion.opt3, newQuestion.opt4].map((o) => o.trim()).filter(Boolean);
    const correctAnswer = options[newQuestion.correct_index] || options[0] || '';
    try {
      await apiFetch(`/api/educator/quizzes/${selectedQuiz.quiz_id}/questions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question_text: newQuestion.question_text,
          topic: newQuestion.topic,
          options,
          correct_answer: correctAnswer,
          explanation: newQuestion.explanation,
          difficulty: Number(newQuestion.difficulty),
        }),
      });
      setNotice('Question added to quiz.');
      setNewQuestion({
        question_text: '', topic: 'python', opt1: '', opt2: '', opt3: '', opt4: '',
        correct_index: 0, explanation: '', difficulty: 2,
      });
      const qRes = await apiFetch(`/api/courses/${selectedCourseId}/quizzes/${selectedQuiz.quiz_id}`);
      setSelectedQuiz(qRes.quiz);
      await loadCourseDetails(selectedCourseId);
    } catch (err) {
      setNotice(err.message || 'Failed to add question.');
    }
  };

  const handleDeleteQuestion = async (questionId) => {
    try {
      await apiFetch(`/api/educator/questions/${questionId}`, { method: 'DELETE' });
      const qRes = await apiFetch(`/api/courses/${selectedCourseId}/quizzes/${selectedQuiz.quiz_id}`);
      setSelectedQuiz(qRes.quiz);
    } catch (err) {
      setNotice(err.message || 'Failed to delete question.');
    }
  };

  const handleResolveReport = async (reportId, status) => {
    const draft = reviewDrafts[reportId] || {};
    try {
      await apiFetch(`/api/educator/review-queue/${reportId}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status,
          educator_correction: draft.correction || '',
          educator_notes: draft.notes || '',
          apply_override: Boolean(draft.applyOverride),
        }),
      });
      setNotice(`Report ${reportId} marked as ${status}.`);
      await loadCourseDetails(selectedCourseId);
    } catch (err) {
      setNotice(err.message || 'Failed to update report.');
    }
  };

  if (loading) {
    return (
      <div className="max-w-5xl mx-auto px-6 py-12 text-center">
        <RefreshCw className="animate-spin text-purple-400 mx-auto mb-3" size={28} />
        <p className="text-slate-400 text-sm">Verifying Educator permissions...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-12">
        <div className="glass-card p-8 border-red-500/30 text-center space-y-4">
          <ShieldAlert className="text-red-400 mx-auto" size={32} />
          <h2 className="font-display font-bold text-xl text-white">Educator Access Required</h2>
          <p className="text-slate-400 text-sm">{error}</p>
          <Link to="/login" className="btn-cyber-solid inline-flex text-xs">Sign In as Educator</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      {/* Header & Course Selector */}
      <div className="border-b border-white/10 pb-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-purple-500/20 text-purple-300 border border-purple-500/30">
            EDUCATOR STUDIO
          </span>
          <h1 className="font-display font-bold text-3xl text-white mt-2 flex items-center gap-2.5">
            <GraduationCap className="text-purple-400" size={28} />
            Course, Resource & Quiz Management
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Scoped strictly to courses assigned to {user?.display_name}.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="educator-course-select" className="text-xs text-slate-400">Active Course:</label>
          <select
            id="educator-course-select"
            value={selectedCourseId}
            onChange={(e) => setSelectedCourseId(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950/90 border border-white/15 text-xs text-white"
          >
            {courses.map((c) => (
              <option key={c.course_id} value={c.course_id}>
                {c.title} {c.is_published ? '' : '(Draft)'}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'courses', label: '1. Courses', icon: BookOpen },
          { id: 'resources', label: '2. Resources', icon: Layers },
          { id: 'quizzes', label: '3. Quizzes & Questions', icon: HelpCircle },
          { id: 'summary', label: '4. Course Progress Summary', icon: BarChart3 },
          { id: 'review_queue', label: `5. AI Review Queue (${reviewQueue.open_count || 0})`, icon: Flag },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-2 border transition ${
                activeTab === t.id
                  ? 'bg-purple-500/20 border-purple-400 text-white'
                  : 'bg-white/5 border-white/10 text-slate-400 hover:text-white'
              }`}
            >
              <Icon size={14} /> {t.label}
            </button>
          );
        })}
      </div>

      {notice && (
        <div className="p-3.5 rounded-xl bg-cyan-400/10 border border-cyan-400/30 text-cyan-200 text-xs">
          {notice}
        </div>
      )}

      {/* TAB 1: COURSES */}
      {activeTab === 'courses' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleCreateCourse} className="glass-card p-6 space-y-4">
            <h2 className="font-display font-bold text-white text-base flex items-center gap-2">
              <PlusCircle size={16} className="text-purple-400" /> Create New Course
            </h2>
            <input
              type="text"
              required
              placeholder="Course Title"
              value={newCourse.title}
              onChange={(e) => setNewCourse((c) => ({ ...c, title: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <input
              type="text"
              placeholder="Category"
              value={newCourse.category}
              onChange={(e) => setNewCourse((c) => ({ ...c, category: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <textarea
              rows={3}
              required
              placeholder="Course description (min 10 chars)"
              value={newCourse.description}
              onChange={(e) => setNewCourse((c) => ({ ...c, description: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <input
              type="text"
              required
              placeholder="Topics (comma-separated, e.g., python, statistics, linear regression)"
              value={newCourse.topics}
              onChange={(e) => setNewCourse((c) => ({ ...c, topics: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={newCourse.is_published}
                onChange={(e) => setNewCourse((c) => ({ ...c, is_published: e.target.checked }))}
              />
              Publish immediately for student enrolment
            </label>
            <button type="submit" className="btn-cyber-solid text-xs">Create Course</button>
          </form>

          <div className="space-y-3">
            {courses.map((c) => (
              <div key={c.course_id} className="glass-card p-5 space-y-2 border-purple-400/20">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-display font-bold text-white text-sm">{c.title}</h3>
                  <button
                    type="button"
                    onClick={() => handleTogglePublish(c)}
                    className={`px-2.5 py-1 rounded-lg text-[10px] font-mono font-bold ${
                      c.is_published ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'
                    }`}
                  >
                    {c.is_published ? 'PUBLISHED' : 'DRAFT'}
                  </button>
                </div>
                <p className="text-xs text-slate-400">{c.description}</p>
                <div className="text-[11px] font-mono text-slate-500">
                  {c.resource_count} lessons · {c.quiz_count} quizzes · {c.enrolled_count} enrolled
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: RESOURCES */}
      {activeTab === 'resources' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleCreateResource} className="glass-card p-6 space-y-3">
            <h2 className="font-display font-bold text-white text-base">Add Learning Resource</h2>
            <input
              type="text"
              required
              placeholder="Resource Title"
              value={newResource.title}
              onChange={(e) => setNewResource((r) => ({ ...r, title: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                required
                placeholder="Topic (e.g., python)"
                value={newResource.topic}
                onChange={(e) => setNewResource((r) => ({ ...r, topic: e.target.value }))}
                className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              />
              <select
                value={newResource.resource_type}
                onChange={(e) => setNewResource((r) => ({ ...r, resource_type: e.target.value }))}
                className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              >
                <option value="text">Text Lesson</option>
                <option value="slides">Slides</option>
                <option value="video">Video</option>
                <option value="link">External Link</option>
                <option value="activity">Practice Activity</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={newResource.difficulty}
                onChange={(e) => setNewResource((r) => ({ ...r, difficulty: e.target.value }))}
                className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              >
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
              <input
                type="text"
                required
                placeholder="Language"
                value={newResource.language}
                onChange={(e) => setNewResource((r) => ({ ...r, language: e.target.value }))}
                className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              />
            </div>
            <textarea
              rows={4}
              placeholder="Lesson Content / Notes"
              value={newResource.content_body}
              onChange={(e) => setNewResource((r) => ({ ...r, content_body: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <input
              type="url"
              placeholder="External URL (optional, https://...)"
              value={newResource.external_url}
              onChange={(e) => setNewResource((r) => ({ ...r, external_url: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <input
              type="text"
              placeholder="Accessibility Notes (e.g., captions / plain-text summary)"
              value={newResource.accessibility_notes}
              onChange={(e) => setNewResource((r) => ({ ...r, accessibility_notes: e.target.value }))}
              className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
            />
            <button type="submit" className="btn-cyber-solid text-xs">Publish Resource</button>
          </form>

          <div className="space-y-3 max-h-[600px] overflow-y-auto">
            {(courseContent?.resources || []).map((r) => (
              <div key={r.resource_id} className="glass-card p-4 flex items-start justify-between gap-3 text-xs">
                <div>
                  <div className="font-mono text-[10px] text-cyan-300 uppercase">{r.resource_type} · {r.topic} · {r.difficulty}</div>
                  <div className="font-bold text-white mt-0.5">{r.title}</div>
                  <div className="text-slate-400 mt-1 line-clamp-2">{r.content_body || r.external_url}</div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteResource(r.resource_id)}
                  className="text-slate-400 hover:text-red-400 p-1"
                  title="Delete resource"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: QUIZZES */}
      {activeTab === 'quizzes' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="space-y-5">
            <form onSubmit={handleCreateQuiz} className="glass-card p-6 space-y-3">
              <h2 className="font-display font-bold text-white text-base">Create Course Quiz</h2>
              <input
                type="text"
                required
                placeholder="Quiz Title"
                value={newQuiz.title}
                onChange={(e) => setNewQuiz((q) => ({ ...q, title: e.target.value }))}
                className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              />
              <input
                type="text"
                required
                placeholder="Primary Topic"
                value={newQuiz.topic}
                onChange={(e) => setNewQuiz((q) => ({ ...q, topic: e.target.value }))}
                className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              />
              <input
                type="text"
                placeholder="Short instructions"
                value={newQuiz.description}
                onChange={(e) => setNewQuiz((q) => ({ ...q, description: e.target.value }))}
                className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
              />
              <button type="submit" className="btn-cyber-solid text-xs">Create Quiz</button>
            </form>

            {selectedQuiz && (
              <form onSubmit={handleAddQuestion} className="glass-card p-6 space-y-3">
                <h3 className="font-display font-bold text-white text-sm">
                  Add Question to: {selectedQuiz.title}
                </h3>
                <textarea
                  rows={2}
                  required
                  placeholder="Question prompt"
                  value={newQuestion.question_text}
                  onChange={(e) => setNewQuestion((q) => ({ ...q, question_text: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
                />
                <div className="grid grid-cols-2 gap-2">
                  {['opt1', 'opt2', 'opt3', 'opt4'].map((field, idx) => (
                    <input
                      key={field}
                      type="text"
                      required={idx < 2}
                      placeholder={`Option ${idx + 1}`}
                      value={newQuestion[field]}
                      onChange={(e) => setNewQuestion((q) => ({ ...q, [field]: e.target.value }))}
                      className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
                    />
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={newQuestion.correct_index}
                    onChange={(e) => setNewQuestion((q) => ({ ...q, correct_index: Number(e.target.value) }))}
                    className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
                  >
                    <option value={0}>Correct: Option 1</option>
                    <option value={1}>Correct: Option 2</option>
                    <option value={2}>Correct: Option 3</option>
                    <option value={3}>Correct: Option 4</option>
                  </select>
                  <input
                    type="text"
                    required
                    placeholder="Topic"
                    value={newQuestion.topic}
                    onChange={(e) => setNewQuestion((q) => ({ ...q, topic: e.target.value }))}
                    className="px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
                  />
                </div>
                <textarea
                  rows={2}
                  required
                  placeholder="Explanation shown to students after submission"
                  value={newQuestion.explanation}
                  onChange={(e) => setNewQuestion((q) => ({ ...q, explanation: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950/80 border border-white/10 text-xs text-white"
                />
                <button type="submit" className="btn-cyber text-xs">Add Question</button>
              </form>
            )}
          </div>

          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {(courseContent?.quizzes || []).map((q) => (
                <button
                  key={q.quiz_id}
                  type="button"
                  onClick={async () => {
                    const res = await apiFetch(`/api/courses/${selectedCourseId}/quizzes/${q.quiz_id}`);
                    setSelectedQuiz(res.quiz);
                  }}
                  className={`px-3 py-1.5 rounded-lg text-xs border ${
                    selectedQuiz?.quiz_id === q.quiz_id ? 'bg-purple-500/20 border-purple-400 text-white' : 'bg-white/5 border-white/10 text-slate-300'
                  }`}
                >
                  {q.title} ({q.question_count})
                </button>
              ))}
            </div>

            {selectedQuiz && (
              <div className="space-y-3">
                {(selectedQuiz.questions || []).map((qq, idx) => (
                  <div key={qq.question_id} className="glass-card p-4 text-xs space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-bold text-white">Q{idx + 1}. {qq.question_text}</span>
                      <button type="button" onClick={() => handleDeleteQuestion(qq.question_id)} className="text-slate-400 hover:text-red-400">
                        <Trash2 size={13} />
                      </button>
                    </div>
                    <div className="text-emerald-300 font-mono flex items-center gap-1">
                      <CheckCircle2 size={12} /> Answer: {qq.correct_answer}
                    </div>
                    <div className="text-slate-400">Explanation: {qq.explanation}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: COURSE-LEVEL PROGRESS SUMMARY */}
      {activeTab === 'summary' && courseSummary && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="glass-card p-5">
              <div className="text-[11px] font-mono text-slate-400">ENROLLED STUDENTS</div>
              <div className="text-3xl font-display font-bold text-white mt-1">{courseSummary.metrics.enrolled_students}</div>
            </div>
            <div className="glass-card p-5">
              <div className="text-[11px] font-mono text-slate-400">AVG LESSON COMPLETION</div>
              <div className="text-3xl font-display font-bold text-cyan-400 mt-1">{courseSummary.metrics.avg_resource_completion_pct}%</div>
            </div>
            <div className="glass-card p-5">
              <div className="text-[11px] font-mono text-slate-400">QUIZ ATTEMPTS</div>
              <div className="text-3xl font-display font-bold text-purple-400 mt-1">{courseSummary.metrics.total_quiz_attempts}</div>
            </div>
            <div className="glass-card p-5">
              <div className="text-[11px] font-mono text-slate-400">AVG QUIZ SCORE</div>
              <div className="text-3xl font-display font-bold text-emerald-400 mt-1">
                {courseSummary.metrics.avg_quiz_score_pct !== null ? `${courseSummary.metrics.avg_quiz_score_pct}%` : '—'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="glass-card p-6 space-y-3">
              <h3 className="font-display font-bold text-white text-base">Topics Needing Explanation</h3>
              {courseSummary.topics_needing_explanation?.length ? (
                <div className="space-y-2 text-xs">
                  {courseSummary.topics_needing_explanation.map((t) => (
                    <div key={t.topic} className="p-3 rounded-xl bg-white/5 flex items-center justify-between">
                      <span className="capitalize font-semibold text-white">{t.topic}</span>
                      <span className="font-mono text-amber-300">{t.misses}/{t.attempts} missed ({t.miss_rate_pct}%)</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-400">No quiz attempts recorded for this course yet.</p>
              )}
            </div>

            <div className="glass-card p-6 space-y-3">
              <h3 className="font-display font-bold text-white text-base">Enrolled Student Progress (Course-Scoped)</h3>
              {courseSummary.student_summaries?.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-white/10 text-slate-400 font-mono">
                        <th className="py-2">Student</th>
                        <th className="py-2">Lessons</th>
                        <th className="py-2">Quizzes</th>
                        <th className="py-2">Avg Score</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/5">
                      {courseSummary.student_summaries.map((s) => (
                        <tr key={s.student_id}>
                          <td className="py-2.5 text-white font-medium">{s.display_name}</td>
                          <td className="py-2.5 font-mono text-cyan-300">{s.resources_completed}/{s.total_resources} ({s.completion_pct}%)</td>
                          <td className="py-2.5 font-mono text-slate-300">{s.quiz_attempts}</td>
                          <td className="py-2.5 font-mono text-emerald-300">{s.avg_quiz_score_pct !== null ? `${s.avg_quiz_score_pct}%` : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-slate-400">No students enrolled in this course yet.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: EDUCATOR AI REVIEW QUEUE (Phase 3) */}
      {activeTab === 'review_queue' && (
        <div className="space-y-5">
          <div className="glass-card p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-display font-bold text-white text-base flex items-center gap-2">
                  <Flag size={16} className="text-amber-400" />
                  Student AI Feedback & Flagged Outputs ({reviewQueue.reports?.length || 0})
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Review flagged AI explanations or recommendations and publish authoritative corrections.
                </p>
              </div>
            </div>

            {(!reviewQueue.reports || reviewQueue.reports.length === 0) ? (
              <p className="text-xs text-slate-400">No flagged AI outputs in your review queue.</p>
            ) : (
              <div className="space-y-4">
                {reviewQueue.reports.map((rep) => {
                  const draft = reviewDrafts[rep.report_id] || {
                    correction: rep.educator_correction || '',
                    notes: rep.educator_notes || '',
                    applyOverride: true,
                  };
                  return (
                    <div key={rep.report_id} className="p-4 rounded-xl bg-slate-950/70 border border-white/10 space-y-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                          <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 uppercase">{rep.issue_category}</span>
                          <span className="px-2 py-0.5 rounded bg-white/10 text-slate-300">{rep.target_type}</span>
                          <span className="text-cyan-300">{rep.course_title}</span>
                        </div>
                        <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase ${
                          rep.status === 'open' ? 'bg-red-500/20 text-red-300' : 'bg-emerald-500/20 text-emerald-300'
                        }`}>
                          {rep.status}
                        </span>
                      </div>

                      {rep.question_or_prompt && (
                        <div className="text-slate-400">
                          <strong>Prompt / Context:</strong> {rep.question_or_prompt}
                        </div>
                      )}
                      <div className="p-3 rounded-lg bg-white/5 text-slate-200">
                        <strong>Flagged Output:</strong> {rep.ai_output_snapshot}
                      </div>
                      {rep.reporter_comment && (
                        <div className="text-amber-200">
                          <strong>Learner Comment:</strong> {rep.reporter_comment}
                        </div>
                      )}

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-1">
                        <textarea
                          rows={2}
                          placeholder="Authoritative educator correction (shown to learners / used to override)..."
                          value={draft.correction}
                          onChange={(e) =>
                            setReviewDrafts((prev) => ({
                              ...prev,
                              [rep.report_id]: { ...draft, correction: e.target.value },
                            }))
                          }
                          className="px-3 py-2 rounded-lg bg-black/50 border border-white/10 text-xs text-white"
                        />
                        <textarea
                          rows={2}
                          placeholder="Review notes..."
                          value={draft.notes}
                          onChange={(e) =>
                            setReviewDrafts((prev) => ({
                              ...prev,
                              [rep.report_id]: { ...draft, notes: e.target.value },
                            }))
                          }
                          className="px-3 py-2 rounded-lg bg-black/50 border border-white/10 text-xs text-white"
                        />
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <label className="flex items-center gap-2 text-slate-300">
                          <input
                            type="checkbox"
                            checked={draft.applyOverride}
                            onChange={(e) =>
                              setReviewDrafts((prev) => ({
                                ...prev,
                                [rep.report_id]: { ...draft, applyOverride: e.target.checked },
                              }))
                            }
                          />
                          <span>Apply correction to course materials / quiz explanation</span>
                        </label>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleResolveReport(rep.report_id, 'resolved')}
                            className="btn-cyber-solid text-xs py-1.5 px-3"
                          >
                            Resolve & Save
                          </button>
                          <button
                            type="button"
                            onClick={() => handleResolveReport(rep.report_id, 'dismissed')}
                            className="btn-cyber text-xs py-1.5 px-3 text-slate-400"
                          >
                            Dismiss
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
