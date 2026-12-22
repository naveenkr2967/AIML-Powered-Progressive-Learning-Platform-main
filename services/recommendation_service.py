"""
Explainable Course-Scoped Recommendation Service & Dismissal Controls (Phase 3).

Aligned with Project Report Sections 3.3 (FR-05, FR-06, FR-08, FR-12), 3.5.4, 3.6, and 4.5:
- Respects user's optional `personalization_enabled` toggle (FR-08, FR-12).
- Draws candidates strictly from approved `course_resources` in courses the student is enrolled in.
- Starts from transparent signals: learner-selected goal/topic, recent course quiz misses,
  and observable BKT mastery / prerequisite readiness.
- Attaches a clear plain-language `reason` and `AI-Assisted Recommendation` label to every item.
- Supports persistent per-student recommendation dismissal and reset.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from resources import TOPIC_CATALOG, normalize_topic
    from services.bkt_service import get_mastery_by_learner
    from services.learning_store import get_connection, init_db
    from services.auth_service import get_user_by_id, log_audit_event
except ImportError:  # pragma: no cover
    from autolearn_fullstack.resources import TOPIC_CATALOG, normalize_topic
    from autolearn_fullstack.services.bkt_service import get_mastery_by_learner
    from autolearn_fullstack.services.learning_store import get_connection, init_db
    from autolearn_fullstack.services.auth_service import get_user_by_id, log_audit_event


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _expected_difficulty(mastery_prob: float) -> str:
    if mastery_prob < 0.45:
        return "beginner"
    if mastery_prob < 0.75:
        return "intermediate"
    return "advanced"


def get_explainable_course_recommendations(
    student_user: Dict[str, Any],
    course_id: Optional[str] = None,
    goal_topic: Optional[str] = None,
    limit: int = 5,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Produces explainable, dismissible resource recommendations for an enrolled student.
    """
    init_db(db_path)
    student_id = student_user["user_id"]

    # Always read latest personalization setting from SQLite
    fresh_user = get_user_by_id(student_id, db_path=db_path) or student_user
    if not fresh_user.get("personalization_enabled", True):
        return {
            "ok": True,
            "personalization_active": False,
            "ai_label": "AI-Assisted (Paused)",
            "recommendations": [],
            "dismissed_count": 0,
            "message": (
                "Optional AI personalisation is turned off in your Privacy Settings. "
                "Core courses, lessons, and quizzes remain fully available."
            ),
        }

    clean_goal = normalize_topic(goal_topic) if (goal_topic and goal_topic.strip()) else ""
    conn = get_connection(db_path)
    try:
        enr_rows = conn.execute(
            "SELECT course_id FROM enrollments WHERE student_id = ? AND status IN ('active', 'completed');",
            (student_id,),
        ).fetchall()
        enrolled_ids = [r["course_id"] for r in enr_rows]

        if course_id:
            if course_id not in enrolled_ids:
                return {
                    "ok": True,
                    "personalization_active": True,
                    "ai_label": "AI-Assisted Recommendation",
                    "recommendations": [],
                    "dismissed_count": 0,
                    "message": "Enrol in this course to receive personalized lesson recommendations.",
                }
            target_courses = [course_id]
        else:
            target_courses = enrolled_ids

        if not target_courses:
            return {
                "ok": True,
                "personalization_active": True,
                "ai_label": "AI-Assisted Recommendation",
                "recommendations": [],
                "dismissed_count": 0,
                "message": "Enrol in a course from the Courses catalog to see personalized lesson recommendations.",
            }

        placeholders = ",".join("?" for _ in target_courses)
        res_rows = conn.execute(
            f"""
            SELECT r.*, c.title AS course_title
            FROM course_resources r
            JOIN courses c ON c.course_id = r.course_id
            WHERE r.course_id IN ({placeholders}) AND r.is_approved = 1
            ORDER BY r.sort_order ASC;
            """,
            tuple(target_courses),
        ).fetchall()

        comp_rows = conn.execute(
            "SELECT resource_id FROM resource_progress WHERE student_id = ? AND completed = 1;",
            (student_id,),
        ).fetchall()
        completed_ids = {r["resource_id"] for r in comp_rows}

        dism_rows = conn.execute(
            "SELECT resource_id FROM recommendation_dismissals WHERE student_id = ?;",
            (student_id,),
        ).fetchall()
        dismissed_ids = {r["resource_id"] for r in dism_rows}

        # Aggregate recent course quiz misses per topic
        quiz_misses_by_topic: Dict[str, int] = {}
        att_rows = conn.execute(
            f"""
            SELECT results_json FROM course_quiz_attempts
            WHERE student_id = ? AND course_id IN ({placeholders})
            ORDER BY submitted_at DESC LIMIT 10;
            """,
            (student_id, *target_courses),
        ).fetchall()
        for att in att_rows:
            try:
                items = json.loads(att["results_json"] or "[]")
            except Exception:
                items = []
            for item in items:
                if not item.get("is_correct"):
                    t = normalize_topic(item.get("topic") or "")
                    if t:
                        quiz_misses_by_topic[t] = quiz_misses_by_topic.get(t, 0) + 1
    finally:
        conn.close()

    # Load observable BKT mastery
    bkt_map = get_mastery_by_learner(student_id, db_path=db_path).get("topics_map", {})

    scored_candidates: List[Tuple[float, Dict[str, Any]]] = []
    for r in res_rows:
        rid = r["resource_id"]
        if rid in dismissed_ids or rid in completed_ids:
            continue

        topic = normalize_topic(r["topic"] or "")
        bkt_entry = bkt_map.get(topic, {})
        mastery_prob = float(bkt_entry.get("mastery_probability", 0.20))
        mastery_pct = round(mastery_prob * 100.0, 1)
        obs_count = int(bkt_entry.get("observation_count", 0))

        prereqs = TOPIC_CATALOG.get(topic, {}).get("prerequisites", [])
        unmet_prereqs = [
            p for p in prereqs
            if float(bkt_map.get(p, {}).get("mastery_probability", 0.20)) < 0.50
        ]

        misses = quiz_misses_by_topic.get(topic, 0)
        goal_match = bool(clean_goal and (clean_goal == topic or clean_goal in (r["title"] or "").lower()))
        expected_diff = _expected_difficulty(mastery_prob)
        diff_match = (r["difficulty"] == expected_diff)

        score = 0.0
        signals_used: List[str] = []
        reason_parts: List[str] = []

        if misses > 0:
            score += 3.0 * min(3, misses)
            signals_used.append("recent_quiz_misses")
            reason_parts.append(
                f"Suggested because you missed {misses} question(s) on {topic.title()} in your recent course quiz"
            )

        if goal_match:
            score += 2.5
            signals_used.append("learner_goal")
            reason_parts.append(f"matches your selected study goal ({clean_goal.title()})")

        if mastery_prob < 0.70:
            score += (1.0 - mastery_prob) * 2.0
            signals_used.append("bkt_mastery")
            if not reason_parts:
                if obs_count > 0:
                    reason_parts.append(
                        f"Suggested because your current {topic.title()} mastery estimate is {mastery_pct}% and this lesson is uncompleted"
                    )
                else:
                    reason_parts.append(
                        f"Suggested as an uncompleted {r['difficulty']} lesson in {topic.title()} to build your baseline"
                    )

        if not unmet_prereqs:
            score += 0.8
            signals_used.append("prerequisites_ready")
        else:
            score -= 0.4
            reason_parts.append(f"(prerequisite note: review {', '.join(unmet_prereqs)} alongside)")

        if diff_match:
            score += 0.5
            signals_used.append("difficulty_fit")

        if not reason_parts:
            reason_parts.append(f"Suggested to continue your {r['course_title']} study sequence")

        reason_text = "; ".join(reason_parts)
        if not reason_text.endswith("."):
            reason_text += "."

        scored_candidates.append((
            score,
            {
                "resource_id": rid,
                "course_id": r["course_id"],
                "course_title": r["course_title"],
                "topic": topic,
                "title": r["title"],
                "resource_type": r["resource_type"],
                "difficulty": r["difficulty"],
                "language": r["language"],
                "accessibility_notes": r["accessibility_notes"] or "",
                "external_url": r["external_url"] or "",
                "ai_label": "AI-Assisted Recommendation",
                "reason": reason_text,
                "signals_used": signals_used,
                "topic_mastery_pct": mastery_pct,
                "rank_score": round(score, 3),
                "can_dismiss": True,
            },
        ))

    scored_candidates.sort(key=lambda pair: pair[0], reverse=True)
    recommendations = [item for _, item in scored_candidates[: max(1, min(limit, 15))]]

    return {
        "ok": True,
        "personalization_active": True,
        "ai_label": "AI-Assisted Recommendation",
        "goal_topic": clean_goal or None,
        "recommendations": recommendations,
        "dismissed_count": len(dismissed_ids),
        "uncertainty_notice": (
            "Recommendations are AI-assisted suggestions based on your enrolled course lessons, "
            "quiz results, and selected goals. You can dismiss or change goals anytime."
        ),
    }


def dismiss_recommendation(
    student_user: Dict[str, Any],
    resource_id: str,
    course_id: str = "",
    reason: str = "",
    db_path: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    if student_user.get("role") != "student":
        return False, "Only students can dismiss personal recommendations."
    clean_rid = (resource_id or "").strip()
    if not clean_rid:
        return False, "resource_id is required."

    init_db(db_path)
    student_id = student_user["user_id"]
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO recommendation_dismissals (dismissal_id, student_id, resource_id, course_id, reason, dismissed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(student_id, resource_id) DO UPDATE SET
                    reason = excluded.reason,
                    dismissed_at = excluded.dismissed_at;
                """,
                (f"dsm_{uuid.uuid4().hex[:10]}", student_id, clean_rid, (course_id or "").strip(), (reason or "").strip()[:200], now_iso),
            )
        log_audit_event("recommendation_dismiss", "success", actor_user_id=student_id, actor_role="student", target_type="resource", target_id=clean_rid, db_path=db_path)
        return True, None
    finally:
        conn.close()


def reset_dismissed_recommendations(
    student_user: Dict[str, Any],
    course_id: Optional[str] = None,
    db_path: Optional[str] = None,
) -> int:
    init_db(db_path)
    student_id = student_user["user_id"]
    conn = get_connection(db_path)
    try:
        with conn:
            if course_id:
                cur = conn.execute(
                    "DELETE FROM recommendation_dismissals WHERE student_id = ? AND course_id = ?;",
                    (student_id, course_id),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM recommendation_dismissals WHERE student_id = ?;",
                    (student_id,),
                )
            return cur.rowcount
    finally:
        conn.close()
