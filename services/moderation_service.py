"""
AI Output Reporting, Contestability, and Educator Review Queue Service (Phase 3).

Aligned with Project Report Sections 3.3 (FR-06, FR-07, FR-09, FR-11), 3.5.3, and 5.9:
- Lets students/users flag inaccurate AI explanations, unhelpful recommendations,
  unclear feedback, bias/harmful labels, privacy concerns, or accessibility barriers.
- Routes flagged outputs to an Educator Review Queue scoped strictly to courses
  assigned to that educator.
- Enables educators to review, resolve, and publish authoritative corrections/overrides
  (e.g., updating quiz explanations or course-grounded assistant notes).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from services.learning_store import get_connection, init_db
    from services.course_service import is_educator_assigned_to_course
    from services.auth_service import log_audit_event
except ImportError:  # pragma: no cover
    from autolearn_fullstack.services.learning_store import get_connection, init_db
    from autolearn_fullstack.services.course_service import is_educator_assigned_to_course
    from autolearn_fullstack.services.auth_service import log_audit_event


VALID_TARGET_TYPES = (
    "tutor_answer",
    "recommendation",
    "quiz_explanation",
    "formative_feedback",
    "privacy_or_accessibility",
)
VALID_ISSUE_CATEGORIES = (
    "inaccurate",
    "unhelpful_recommendation",
    "unclear_explanation",
    "bias_or_harmful_label",
    "privacy_concern",
    "accessibility_barrier",
)
VALID_REVIEW_STATUSES = ("open", "reviewed", "resolved", "dismissed")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def submit_ai_report(
    reporter_user: Dict[str, Any],
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    target_type = (payload.get("target_type") or "").strip().lower()
    issue_category = (payload.get("issue_category") or "").strip().lower()
    ai_snapshot = (payload.get("ai_output_snapshot") or "").strip()
    course_id = (payload.get("course_id") or "").strip()
    target_id = (payload.get("target_id") or "").strip()
    prompt_text = (payload.get("question_or_prompt") or "").strip()[:400]
    comment = (payload.get("reporter_comment") or "").strip()[:500]

    if target_type not in VALID_TARGET_TYPES:
        return None, f"target_type must be one of: {', '.join(VALID_TARGET_TYPES)}.", 400
    if issue_category not in VALID_ISSUE_CATEGORIES:
        return None, f"issue_category must be one of: {', '.join(VALID_ISSUE_CATEGORIES)}.", 400
    if len(ai_snapshot) < 3:
        return None, "ai_output_snapshot is required so educators can inspect what was shown.", 400

    init_db(db_path)
    report_id = f"rep_{uuid.uuid4().hex[:10]}"
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO ai_feedback_reports
                (report_id, reporter_user_id, reporter_role, course_id, target_type, target_id,
                 question_or_prompt, ai_output_snapshot, issue_category, reporter_comment,
                 status, educator_correction, educator_notes, reviewed_by, reviewed_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', '', '', '', NULL, ?);
                """,
                (
                    report_id,
                    reporter_user["user_id"],
                    reporter_user["role"],
                    course_id,
                    target_type,
                    target_id,
                    prompt_text,
                    ai_snapshot[:1200],
                    issue_category,
                    comment,
                    now_iso,
                ),
            )
        row = conn.execute("SELECT * FROM ai_feedback_reports WHERE report_id = ?;", (report_id,)).fetchone()
        log_audit_event(
            "ai_report_submitted",
            "success",
            actor_user_id=reporter_user["user_id"],
            actor_role=reporter_user["role"],
            target_type=target_type,
            target_id=report_id,
            details={"issue_category": issue_category, "course_id": course_id},
            db_path=db_path,
        )
        return dict(row), None, 201
    finally:
        conn.close()


def list_my_reports(user: Dict[str, Any], db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT report_id, course_id, target_type, target_id, question_or_prompt,
                   ai_output_snapshot, issue_category, reporter_comment, status,
                   educator_correction, educator_notes, reviewed_at, created_at
            FROM ai_feedback_reports
            WHERE reporter_user_id = ?
            ORDER BY created_at DESC LIMIT 50;
            """,
            (user["user_id"],),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_educator_review_queue(
    educator_user: Dict[str, Any],
    status_filter: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    if educator_user.get("role") != "educator":
        return None, "Educator account required.", 403

    init_db(db_path)
    educator_id = educator_user["user_id"]
    conn = get_connection(db_path)
    try:
        c_rows = conn.execute(
            """
            SELECT course_id FROM courses WHERE educator_id = ?
            UNION
            SELECT course_id FROM course_assignments WHERE educator_id = ?;
            """,
            (educator_id, educator_id),
        ).fetchall()
        assigned_ids = [r["course_id"] for r in c_rows]

        if not assigned_ids:
            return {"ok": True, "reports": [], "overrides": [], "open_count": 0}, None, 200

        placeholders = ",".join("?" for _ in assigned_ids)
        params: List[Any] = list(assigned_ids)
        status_clause = ""
        if status_filter and status_filter in VALID_REVIEW_STATUSES:
            status_clause = "AND r.status = ?"
            params.append(status_filter)

        # Include reports tied to assigned courses OR general un-scoped tutor/privacy reports (course_id = '')
        rep_rows = conn.execute(
            f"""
            SELECT r.*, COALESCE(c.title, 'Platform / General') AS course_title
            FROM ai_feedback_reports r
            LEFT JOIN courses c ON c.course_id = r.course_id
            WHERE (r.course_id IN ({placeholders}) OR r.course_id = '') {status_clause}
            ORDER BY CASE r.status WHEN 'open' THEN 0 WHEN 'reviewed' THEN 1 ELSE 2 END, r.created_at DESC;
            """,
            tuple(params),
        ).fetchall()

        ov_rows = conn.execute(
            f"""
            SELECT o.*, c.title AS course_title
            FROM educator_ai_overrides o
            JOIN courses c ON c.course_id = o.course_id
            WHERE o.course_id IN ({placeholders})
            ORDER BY o.updated_at DESC;
            """,
            tuple(assigned_ids),
        ).fetchall()

        reports = [dict(r) for r in rep_rows]
        open_count = sum(1 for r in reports if r["status"] == "open")
        return {
            "ok": True,
            "reports": reports,
            "overrides": [dict(o) for o in ov_rows],
            "open_count": open_count,
        }, None, 200
    finally:
        conn.close()


def resolve_ai_report(
    educator_user: Dict[str, Any],
    report_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    if educator_user.get("role") != "educator":
        return None, "Educator account required.", 403

    init_db(db_path)
    educator_id = educator_user["user_id"]
    status = (payload.get("status") or "resolved").strip().lower()
    correction = (payload.get("educator_correction") or "").strip()[:1200]
    notes = (payload.get("educator_notes") or "").strip()[:600]
    apply_override = bool(payload.get("apply_override", False))

    if status not in ("reviewed", "resolved", "dismissed"):
        return None, "status must be reviewed, resolved, or dismissed.", 400

    conn = get_connection(db_path)
    try:
        report = conn.execute("SELECT * FROM ai_feedback_reports WHERE report_id = ?;", (report_id,)).fetchone()
        if not report:
            return None, "Report not found.", 404

        course_id = (report["course_id"] or "").strip()
        if course_id and not is_educator_assigned_to_course(educator_id, course_id, db_path=db_path):
            return None, "Access denied. You are not assigned to the course associated with this report.", 403

        if not course_id:
            # Verify the educator owns at least one course before moderating platform-level items
            any_c = conn.execute(
                """
                SELECT course_id FROM courses WHERE educator_id = ?
                UNION
                SELECT course_id FROM course_assignments WHERE educator_id = ? LIMIT 1;
                """,
                (educator_id, educator_id),
            ).fetchone()
            if not any_c:
                return None, "No assigned courses for this educator.", 403

        now_iso = _now_iso()
        with conn:
            conn.execute(
                """
                UPDATE ai_feedback_reports
                SET status = ?, educator_correction = ?, educator_notes = ?, reviewed_by = ?, reviewed_at = ?
                WHERE report_id = ?;
                """,
                (status, correction, notes, educator_id, now_iso, report_id),
            )

            # Optionally publish authoritative educator correction into course content/assistant
            if apply_override and correction and course_id:
                target_type = report["target_type"]
                target_id = report["target_id"] or report_id
                if target_type == "quiz_explanation" and report["target_id"]:
                    conn.execute(
                        """
                        UPDATE course_quiz_questions
                        SET explanation = ?
                        WHERE question_id = ? AND quiz_id IN (
                            SELECT quiz_id FROM course_quizzes WHERE course_id = ?
                        );
                        """,
                        (correction, report["target_id"], course_id),
                    )
                conn.execute(
                    """
                    INSERT INTO educator_ai_overrides (override_id, course_id, target_type, target_id, corrected_text, educator_id, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(course_id, target_type, target_id) DO UPDATE SET
                        corrected_text = excluded.corrected_text,
                        educator_id = excluded.educator_id,
                        updated_at = excluded.updated_at;
                    """,
                    (f"ov_{uuid.uuid4().hex[:10]}", course_id, target_type, target_id, correction, educator_id, now_iso),
                )

        updated = conn.execute("SELECT * FROM ai_feedback_reports WHERE report_id = ?;", (report_id,)).fetchone()
        log_audit_event(
            "ai_report_reviewed",
            "success",
            actor_user_id=educator_id,
            actor_role="educator",
            target_type="ai_feedback_report",
            target_id=report_id,
            details={"status": status, "apply_override": apply_override},
            db_path=db_path,
        )
        return dict(updated), None, 200
    finally:
        conn.close()


def upsert_course_override(
    educator_user: Dict[str, Any],
    course_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    if educator_user.get("role") != "educator":
        return None, "Educator account required.", 403
    if not is_educator_assigned_to_course(educator_user["user_id"], course_id, db_path=db_path):
        return None, "Access denied. You are not assigned to this course.", 403

    target_type = (payload.get("target_type") or "tutor_note").strip().lower()
    target_id = (payload.get("target_id") or "").strip()
    corrected_text = (payload.get("corrected_text") or "").strip()
    if target_type not in ("quiz_explanation", "course_summary_note", "tutor_note"):
        return None, "target_type must be quiz_explanation, course_summary_note, or tutor_note.", 400
    if not target_id or len(corrected_text) < 5:
        return None, "target_id and corrected_text (min 5 chars) are required.", 400

    init_db(db_path)
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO educator_ai_overrides (override_id, course_id, target_type, target_id, corrected_text, educator_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(course_id, target_type, target_id) DO UPDATE SET
                    corrected_text = excluded.corrected_text,
                    educator_id = excluded.educator_id,
                    updated_at = excluded.updated_at;
                """,
                (f"ov_{uuid.uuid4().hex[:10]}", course_id, target_type, target_id, corrected_text, educator_user["user_id"], now_iso),
            )
            if target_type == "quiz_explanation":
                conn.execute(
                    """
                    UPDATE course_quiz_questions
                    SET explanation = ?
                    WHERE question_id = ? AND quiz_id IN (
                        SELECT quiz_id FROM course_quizzes WHERE course_id = ?
                    );
                    """,
                    (corrected_text, target_id, course_id),
                )
        row = conn.execute(
            "SELECT * FROM educator_ai_overrides WHERE course_id = ? AND target_type = ? AND target_id = ?;",
            (course_id, target_type, target_id),
        ).fetchone()
        return dict(row), None, 200
    finally:
        conn.close()
