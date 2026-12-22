"""
Course Catalog, Enrolment, Learning Resource Management, Low-Stakes Quizzes,
and Course-Level Progress Summary Service (Phase 2).

Aligned with Project Report Sections 3.3 (FR-02 to FR-05, FR-09), 3.5.2, 3.5.3,
3.5.6, and 4.7:
- Seeded from existing domain assets (SUBJECT_COURSES, TOPIC_CONCEPT_DATA,
  TOPIC_CATALOG, QUIZ_QUESTIONS) without dummy placeholders.
- Strict server-side enrolment & educator course-assignment validation.
- Deterministic quiz scoring separated from optional AI feedback, with
  answer keys concealed prior to submission and explanations returned after.
- Descriptive, non-stigmatising progress summaries for students and assigned educators.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from resources import QUIZ_QUESTIONS, TOPIC_CATALOG, normalize_topic
    from services.concept_teaching import get_full_concept_teaching
    from services.learning_store import create_session, get_connection, init_db, log_event
    from services.personalized_journey import SUBJECT_COURSES
    from services.auth_service import log_audit_event
except ImportError:  # pragma: no cover
    from autolearn_fullstack.resources import QUIZ_QUESTIONS, TOPIC_CATALOG, normalize_topic
    from autolearn_fullstack.services.concept_teaching import get_full_concept_teaching
    from autolearn_fullstack.services.learning_store import create_session, get_connection, init_db, log_event
    from autolearn_fullstack.services.personalized_journey import SUBJECT_COURSES
    from autolearn_fullstack.services.auth_service import log_audit_event


VALID_RESOURCE_TYPES = ("text", "slides", "link", "video", "activity")
VALID_DIFFICULTIES = ("beginner", "intermediate", "advanced")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_list(raw: Any) -> List[Any]:
    if isinstance(raw, list):
        return raw
    try:
        val = json.loads(raw or "[]")
        return val if isinstance(val, list) else []
    except Exception:
        return []


def _normalize_topics(raw_topics: Any) -> List[str]:
    if isinstance(raw_topics, str):
        items = [t.strip().lower() for t in raw_topics.split(",") if t.strip()]
    elif isinstance(raw_topics, list):
        items = [str(t).strip().lower() for t in raw_topics if str(t).strip()]
    else:
        items = []
    seen = []
    for t in items:
        norm = normalize_topic(t)
        if norm and norm not in seen:
            seen.append(norm)
    return seen


def seed_default_courses(db_path: Optional[str] = None) -> int:
    """
    Idempotently seeds the 3 core courses from SUBJECT_COURSES, real lessons from
    TOPIC_CONCEPT_DATA / TOPIC_CATALOG, and low-stakes quizzes from QUIZ_QUESTIONS.
    """
    init_db(db_path)
    now_iso = _now_iso()
    conn = get_connection(db_path)
    inserted = 0
    try:
        with conn:
            for course_id, meta in SUBJECT_COURSES.items():
                existing = conn.execute(
                    "SELECT course_id FROM courses WHERE course_id = ?;", (course_id,)
                ).fetchone()
                topics = list(meta.get("default_topics", []))
                if not existing:
                    conn.execute(
                        """
                        INSERT INTO courses
                        (course_id, title, description, category, topics_json, educator_id, is_published, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'educator_demo_1', 1, ?, ?);
                        """,
                        (
                            course_id,
                            meta["title"],
                            meta["description"],
                            meta.get("category", "AI & Machine Learning"),
                            json.dumps(topics),
                            now_iso,
                            now_iso,
                        ),
                    )
                    inserted += 1

                    conn.execute(
                        """
                        INSERT OR IGNORE INTO course_assignments (assignment_id, educator_id, course_id, assigned_at)
                        VALUES (?, 'educator_demo_1', ?, ?);
                        """,
                        (f"asg_{course_id}", course_id, now_iso),
                    )

                # Seed authentic resources if none exist for this course yet
                res_count = conn.execute(
                    "SELECT COUNT(*) FROM course_resources WHERE course_id = ?;", (course_id,)
                ).fetchone()[0]
                if res_count == 0:
                    order = 1
                    for idx, topic in enumerate(topics[:6]):
                        norm_t = normalize_topic(topic)
                        concept = get_full_concept_teaching(norm_t)
                        diff = "beginner" if idx < 2 else ("intermediate" if idx < 4 else "advanced")
                        # 1. Concept reading lesson
                        lesson_body = "\n\n".join(
                            part for part in [
                                concept.get("simple_definition", ""),
                                concept.get("detailed_explanation", ""),
                                f"Key Formula: {concept['formula']}" if concept.get("formula") else "",
                                f"Worked Example ({concept.get('worked_example', {}).get('title', norm_t.title())}):\n{concept.get('worked_example', {}).get('code', '')}"
                                if concept.get("worked_example", {}).get("code") else "",
                            ] if part
                        )
                        conn.execute(
                            """
                            INSERT INTO course_resources
                            (resource_id, course_id, topic, title, resource_type, content_body, external_url,
                             difficulty, language, accessibility_notes, is_approved, sort_order, created_by, created_at, updated_at)
                            VALUES (?, ?, ?, ?, 'text', ?, '', ?, 'English', ?, 1, ?, 'educator_demo_1', ?, ?);
                            """,
                            (
                                f"res_{course_id}_{order:02d}",
                                course_id,
                                norm_t,
                                concept.get("concept_name") or f"{norm_t.title()} Fundamentals",
                                lesson_body,
                                diff,
                                "Plain-text structured notes with screen-reader friendly headings and code examples.",
                                order,
                                now_iso,
                                now_iso,
                            ),
                        )
                        order += 1

                        # 2. Curated video or practice activity from TOPIC_CATALOG
                        cat_meta = TOPIC_CATALOG.get(norm_t, {})
                        vids = cat_meta.get("videos", {}).get(diff, []) or cat_meta.get("videos", {}).get("beginner", [])
                        if vids:
                            vid = vids[0]
                            conn.execute(
                                """
                                INSERT INTO course_resources
                                (resource_id, course_id, topic, title, resource_type, content_body, external_url,
                                 difficulty, language, accessibility_notes, is_approved, sort_order, created_by, created_at, updated_at)
                                VALUES (?, ?, ?, ?, 'video', ?, ?, ?, 'English', ?, 1, ?, 'educator_demo_1', ?, ?);
                                """,
                                (
                                    f"res_{course_id}_{order:02d}",
                                    course_id,
                                    norm_t,
                                    f"{vid.get('title')} ({vid.get('channel', 'Video')})",
                                    f"Curated video lecture on {norm_t.title()} by {vid.get('channel', 'Instructor')}.",
                                    vid.get("url", ""),
                                    diff,
                                    "External video link; pair with the text lesson above for low-bandwidth or caption reading.",
                                    order,
                                    now_iso,
                                    now_iso,
                                ),
                            )
                            order += 1

                # Seed 1 low-stakes quiz per course if none exist yet
                quiz_count = conn.execute(
                    "SELECT COUNT(*) FROM course_quizzes WHERE course_id = ?;", (course_id,)
                ).fetchone()[0]
                if quiz_count == 0:
                    quiz_id = f"quiz_{course_id}_core"
                    first_topic = normalize_topic(topics[0]) if topics else "python"
                    conn.execute(
                        """
                        INSERT INTO course_quizzes
                        (quiz_id, course_id, title, topic, description, is_published, created_by, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 1, 'educator_demo_1', ?, ?);
                        """,
                        (
                            quiz_id,
                            course_id,
                            f"{meta['title']} — Practice Check",
                            first_topic,
                            "Low-stakes formative practice quiz with deterministic scoring and step-by-step explanations.",
                            now_iso,
                            now_iso,
                        ),
                    )
                    q_order = 1
                    for t in topics:
                        norm_t = normalize_topic(t)
                        for q in QUIZ_QUESTIONS.get(norm_t, [])[:1]:
                            if q_order > 5:
                                break
                            conn.execute(
                                """
                                INSERT INTO course_quiz_questions
                                (question_id, quiz_id, topic, question_text, options_json, correct_answer, explanation, difficulty, sort_order)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                                """,
                                (
                                    f"qq_{course_id}_{q_order:02d}",
                                    quiz_id,
                                    norm_t,
                                    q.get("question") or q.get("q") or "",
                                    json.dumps(q.get("options", [])),
                                    q.get("answer") or q.get("correct_answer") or "",
                                    q.get("explanation") or f"Review {norm_t.title()} core concepts in the course lesson.",
                                    int(q.get("difficulty", 2)),
                                    q_order,
                                ),
                            )
                            q_order += 1
        return inserted
    finally:
        conn.close()


def is_educator_assigned_to_course(educator_id: str, course_id: str, db_path: Optional[str] = None) -> bool:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT 1 FROM courses WHERE course_id = ? AND educator_id = ?
            UNION
            SELECT 1 FROM course_assignments WHERE course_id = ? AND educator_id = ?;
            """,
            (course_id, educator_id, course_id, educator_id),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def is_student_enrolled(student_id: str, course_id: str, db_path: Optional[str] = None) -> bool:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM enrollments WHERE course_id = ? AND student_id = ? AND status IN ('active', 'completed');",
            (course_id, student_id),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def list_courses(user: Optional[Dict[str, Any]] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    seed_default_courses(db_path=db_path)
    conn = get_connection(db_path)
    try:
        role = user.get("role") if user else None
        user_id = user.get("user_id") if user else None

        if role == "admin":
            rows = conn.execute("SELECT * FROM courses ORDER BY created_at DESC;").fetchall()
        elif role == "educator":
            rows = conn.execute(
                """
                SELECT DISTINCT c.* FROM courses c
                LEFT JOIN course_assignments ca ON ca.course_id = c.course_id
                WHERE c.is_published = 1 OR c.educator_id = ? OR ca.educator_id = ?
                ORDER BY c.created_at DESC;
                """,
                (user_id, user_id),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM courses WHERE is_published = 1 ORDER BY created_at DESC;").fetchall()

        enrolled_ids = set()
        if user_id and role == "student":
            enr_rows = conn.execute(
                "SELECT course_id FROM enrollments WHERE student_id = ? AND status IN ('active', 'completed');",
                (user_id,),
            ).fetchall()
            enrolled_ids = {r["course_id"] for r in enr_rows}

        assigned_ids = set()
        if user_id and role == "educator":
            asg_rows = conn.execute(
                "SELECT course_id FROM course_assignments WHERE educator_id = ?;", (user_id,)
            ).fetchall()
            assigned_ids = {r["course_id"] for r in asg_rows}

        courses = []
        for r in rows:
            d = dict(r)
            cid = d["course_id"]
            res_cnt = conn.execute("SELECT COUNT(*) FROM course_resources WHERE course_id = ?;", (cid,)).fetchone()[0]
            quiz_cnt = conn.execute("SELECT COUNT(*) FROM course_quizzes WHERE course_id = ? AND is_published = 1;", (cid,)).fetchone()[0]
            enr_cnt = conn.execute("SELECT COUNT(*) FROM enrollments WHERE course_id = ? AND status IN ('active', 'completed');", (cid,)).fetchone()[0]
            courses.append({
                "course_id": cid,
                "title": d["title"],
                "description": d["description"],
                "category": d["category"],
                "topics": _parse_json_list(d.get("topics_json")),
                "educator_id": d["educator_id"],
                "is_published": bool(d["is_published"]),
                "resource_count": res_cnt,
                "quiz_count": quiz_cnt,
                "enrolled_count": enr_cnt,
                "is_enrolled": cid in enrolled_ids,
                "is_assigned_educator": (d["educator_id"] == user_id or cid in assigned_ids),
                "created_at": d["created_at"],
                "updated_at": d["updated_at"],
            })
        return courses
    finally:
        conn.close()


def create_course(
    actor_user: Dict[str, Any],
    title: str,
    description: str,
    category: str = "AI & Machine Learning",
    topics: Any = None,
    is_published: bool = True,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if actor_user.get("role") not in ("educator", "admin"):
        return None, "Educator or Administrator permission required."
    clean_title = (title or "").strip()
    clean_desc = (description or "").strip()
    clean_cat = (category or "AI & Machine Learning").strip()
    norm_topics = _normalize_topics(topics)

    if len(clean_title) < 3 or len(clean_title) > 140:
        return None, "Course title must be between 3 and 140 characters."
    if len(clean_desc) < 10:
        return None, "Course description must be at least 10 characters."
    if not norm_topics:
        return None, "Please specify at least one course topic."

    init_db(db_path)
    course_id = f"crs_{uuid.uuid4().hex[:10]}"
    now_iso = _now_iso()
    educator_id = actor_user["user_id"]
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO courses
                (course_id, title, description, category, topics_json, educator_id, is_published, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    course_id,
                    clean_title,
                    clean_desc,
                    clean_cat,
                    json.dumps(norm_topics),
                    educator_id,
                    1 if is_published else 0,
                    now_iso,
                    now_iso,
                ),
            )
            if actor_user["role"] == "educator":
                conn.execute(
                    """
                    INSERT OR IGNORE INTO course_assignments (assignment_id, educator_id, course_id, assigned_at)
                    VALUES (?, ?, ?, ?);
                    """,
                    (f"asg_{uuid.uuid4().hex[:10]}", educator_id, course_id, now_iso),
                )
        log_audit_event("course_create", "success", actor_user_id=educator_id, actor_role=actor_user["role"], target_type="course", target_id=course_id, db_path=db_path)
        return get_course_overview(course_id, user=actor_user, db_path=db_path)[0], None
    finally:
        conn.close()


def update_course(
    actor_user: Dict[str, Any],
    course_id: str,
    updates: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required."
    if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], course_id, db_path=db_path):
        return None, "You are not assigned to manage this course."

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM courses WHERE course_id = ?;", (course_id,)).fetchone()
        if not row:
            return None, "Course not found."

        title = (updates.get("title") if "title" in updates else row["title"] or "").strip()
        desc = (updates.get("description") if "description" in updates else row["description"] or "").strip()
        cat = (updates.get("category") if "category" in updates else row["category"] or "AI & Machine Learning").strip()
        topics = _normalize_topics(updates["topics"]) if "topics" in updates else _parse_json_list(row["topics_json"])
        is_pub = int(bool(updates["is_published"])) if "is_published" in updates else int(row["is_published"])

        if len(title) < 3 or len(title) > 140:
            return None, "Course title must be between 3 and 140 characters."
        if len(desc) < 10:
            return None, "Course description must be at least 10 characters."
        if not topics:
            return None, "Course must include at least one topic."

        now_iso = _now_iso()
        with conn:
            conn.execute(
                """
                UPDATE courses
                SET title = ?, description = ?, category = ?, topics_json = ?, is_published = ?, updated_at = ?
                WHERE course_id = ?;
                """,
                (title, desc, cat, json.dumps(topics), is_pub, now_iso, course_id),
            )
        log_audit_event("course_update", "success", actor_user_id=actor_user["user_id"], actor_role=role, target_type="course", target_id=course_id, db_path=db_path)
        return get_course_overview(course_id, user=actor_user, db_path=db_path)[0], None
    finally:
        conn.close()


def enroll_student(student_user: Dict[str, Any], course_id: str, db_path: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if student_user.get("role") != "student":
        return None, "Only students can enrol in courses."
    init_db(db_path)
    seed_default_courses(db_path=db_path)
    conn = get_connection(db_path)
    try:
        course = conn.execute("SELECT * FROM courses WHERE course_id = ?;", (course_id,)).fetchone()
        if not course or not int(course["is_published"]):
            return None, "Course not found or not currently published."

        now_iso = _now_iso()
        student_id = student_user["user_id"]
        with conn:
            existing = conn.execute(
                "SELECT enrollment_id FROM enrollments WHERE course_id = ? AND student_id = ?;",
                (course_id, student_id),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE enrollments SET status = 'active', enrolled_at = ? WHERE enrollment_id = ?;",
                    (now_iso, existing["enrollment_id"]),
                )
                enr_id = existing["enrollment_id"]
            else:
                enr_id = f"enr_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """
                    INSERT INTO enrollments (enrollment_id, course_id, student_id, status, enrolled_at)
                    VALUES (?, ?, ?, 'active', ?);
                    """,
                    (enr_id, course_id, student_id, now_iso),
                )
        log_audit_event("course_enroll", "success", actor_user_id=student_id, actor_role="student", target_type="course", target_id=course_id, db_path=db_path)
        return {"enrollment_id": enr_id, "course_id": course_id, "student_id": student_id, "status": "active", "enrolled_at": now_iso}, None
    finally:
        conn.close()


def unenroll_student(student_user: Dict[str, Any], course_id: str, db_path: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    if student_user.get("role") != "student":
        return False, "Only students can update their course enrolment."
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE enrollments SET status = 'dropped' WHERE course_id = ? AND student_id = ?;",
                (course_id, student_user["user_id"]),
            )
            if cur.rowcount == 0:
                return False, "Enrolment record not found."
        return True, None
    finally:
        conn.close()


def get_course_overview(
    course_id: str,
    user: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    init_db(db_path)
    seed_default_courses(db_path=db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM courses WHERE course_id = ?;", (course_id,)).fetchone()
        if not row:
            return None, "Course not found."

        role = user.get("role") if user else None
        user_id = user.get("user_id") if user else None
        is_assigned = bool(role == "educator" and is_educator_assigned_to_course(user_id, course_id, db_path=db_path))
        is_enrolled = bool(role == "student" and is_student_enrolled(user_id, course_id, db_path=db_path))

        if not int(row["is_published"]) and role != "admin" and not is_assigned:
            return None, "Course is not published."

        res_cnt = conn.execute("SELECT COUNT(*) FROM course_resources WHERE course_id = ?;", (course_id,)).fetchone()[0]
        quiz_cnt = conn.execute("SELECT COUNT(*) FROM course_quizzes WHERE course_id = ?;", (course_id,)).fetchone()[0]
        overview = {
            "course_id": row["course_id"],
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "topics": _parse_json_list(row["topics_json"]),
            "educator_id": row["educator_id"],
            "is_published": bool(row["is_published"]),
            "is_enrolled": is_enrolled,
            "is_assigned_educator": is_assigned,
            "resource_count": res_cnt,
            "quiz_count": quiz_cnt,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        return overview, None
    finally:
        conn.close()


def get_course_content(
    course_id: str,
    user: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    """
    Returns full course resources and quiz list for enrolled students or assigned educators.
    Admins receive structural metadata without student learning progress.
    """
    overview, err = get_course_overview(course_id, user=user, db_path=db_path)
    if err or not overview:
        return None, err or "Course not found.", 404

    role = user.get("role")
    user_id = user.get("user_id")
    if role == "student" and not overview["is_enrolled"]:
        return None, "Please enrol in this course to access lessons and quizzes.", 403
    if role == "educator" and not overview["is_assigned_educator"]:
        return None, "You are not assigned to this course.", 403

    conn = get_connection(db_path)
    try:
        if role == "student":
            res_rows = conn.execute(
                "SELECT * FROM course_resources WHERE course_id = ? AND is_approved = 1 ORDER BY sort_order ASC, created_at ASC;",
                (course_id,),
            ).fetchall()
            quiz_rows = conn.execute(
                "SELECT * FROM course_quizzes WHERE course_id = ? AND is_published = 1 ORDER BY created_at ASC;",
                (course_id,),
            ).fetchall()
            prog_rows = conn.execute(
                "SELECT resource_id FROM resource_progress WHERE course_id = ? AND student_id = ? AND completed = 1;",
                (course_id, user_id),
            ).fetchall()
            completed_ids = {r["resource_id"] for r in prog_rows}
        else:
            res_rows = conn.execute(
                "SELECT * FROM course_resources WHERE course_id = ? ORDER BY sort_order ASC, created_at ASC;",
                (course_id,),
            ).fetchall()
            quiz_rows = conn.execute(
                "SELECT * FROM course_quizzes WHERE course_id = ? ORDER BY created_at ASC;",
                (course_id,),
            ).fetchall()
            completed_ids = set()

        resources = []
        for r in res_rows:
            d = dict(r)
            d["is_approved"] = bool(d["is_approved"])
            d["completed"] = d["resource_id"] in completed_ids
            resources.append(d)

        quizzes = []
        for q in quiz_rows:
            qd = dict(q)
            q_cnt = conn.execute(
                "SELECT COUNT(*) FROM course_quiz_questions WHERE quiz_id = ?;", (qd["quiz_id"],)
            ).fetchone()[0]
            qd["is_published"] = bool(qd["is_published"])
            qd["question_count"] = q_cnt
            quizzes.append(qd)

        return {
            "course": overview,
            "resources": resources,
            "quizzes": quizzes,
        }, None, 200
    finally:
        conn.close()


def create_course_resource(
    actor_user: Dict[str, Any],
    course_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required.", 403
    if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], course_id, db_path=db_path):
        return None, "You are not assigned to manage resources for this course.", 403

    title = (payload.get("title") or "").strip()
    topic = normalize_topic(payload.get("topic") or "")
    res_type = (payload.get("resource_type") or "text").strip().lower()
    content_body = (payload.get("content_body") or "").strip()
    external_url = (payload.get("external_url") or "").strip()
    difficulty = (payload.get("difficulty") or "beginner").strip().lower()
    language = (payload.get("language") or "English").strip()
    accessibility_notes = (payload.get("accessibility_notes") or "").strip()

    if len(title) < 2 or len(title) > 160:
        return None, "Resource title must be between 2 and 160 characters.", 400
    if not topic:
        return None, "Resource topic is required.", 400
    if res_type not in VALID_RESOURCE_TYPES:
        return None, f"resource_type must be one of: {', '.join(VALID_RESOURCE_TYPES)}.", 400
    if difficulty not in VALID_DIFFICULTIES:
        return None, f"difficulty must be one of: {', '.join(VALID_DIFFICULTIES)}.", 400
    if not language:
        return None, "Resource language is required.", 400
    if not content_body and not external_url:
        return None, "Provide either lesson content_body or an external_url.", 400
    if external_url and not (external_url.startswith("http://") or external_url.startswith("https://")):
        return None, "external_url must start with http:// or https://.", 400

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM courses WHERE course_id = ?;", (course_id,)).fetchone():
            return None, "Course not found.", 404

        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM course_resources WHERE course_id = ?;", (course_id,)
        ).fetchone()[0]
        resource_id = f"res_{uuid.uuid4().hex[:10]}"
        now_iso = _now_iso()
        with conn:
            conn.execute(
                """
                INSERT INTO course_resources
                (resource_id, course_id, topic, title, resource_type, content_body, external_url,
                 difficulty, language, accessibility_notes, is_approved, sort_order, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    resource_id,
                    course_id,
                    topic,
                    title,
                    res_type,
                    content_body,
                    external_url,
                    difficulty,
                    language,
                    accessibility_notes,
                    1 if bool(payload.get("is_approved", True)) else 0,
                    int(payload.get("sort_order") or (max_order + 1)),
                    actor_user["user_id"],
                    now_iso,
                    now_iso,
                ),
            )
        row = conn.execute("SELECT * FROM course_resources WHERE resource_id = ?;", (resource_id,)).fetchone()
        d = dict(row)
        d["is_approved"] = bool(d["is_approved"])
        return d, None, 201
    finally:
        conn.close()


def update_course_resource(
    actor_user: Dict[str, Any],
    resource_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM course_resources WHERE resource_id = ?;", (resource_id,)).fetchone()
        if not row:
            return None, "Resource not found.", 404
        if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], row["course_id"], db_path=db_path):
            return None, "You are not assigned to this course.", 403

        title = (payload.get("title") if "title" in payload else row["title"] or "").strip()
        topic = normalize_topic(payload["topic"]) if "topic" in payload else row["topic"]
        res_type = (payload.get("resource_type") if "resource_type" in payload else row["resource_type"]).strip().lower()
        content_body = (payload.get("content_body") if "content_body" in payload else row["content_body"] or "").strip()
        external_url = (payload.get("external_url") if "external_url" in payload else row["external_url"] or "").strip()
        difficulty = (payload.get("difficulty") if "difficulty" in payload else row["difficulty"]).strip().lower()
        language = (payload.get("language") if "language" in payload else row["language"] or "English").strip()
        accessibility_notes = (payload.get("accessibility_notes") if "accessibility_notes" in payload else row["accessibility_notes"] or "").strip()
        is_approved = int(bool(payload["is_approved"])) if "is_approved" in payload else int(row["is_approved"])

        if len(title) < 2 or len(title) > 160:
            return None, "Resource title must be between 2 and 160 characters.", 400
        if res_type not in VALID_RESOURCE_TYPES:
            return None, "Invalid resource_type.", 400
        if difficulty not in VALID_DIFFICULTIES:
            return None, "Invalid difficulty.", 400
        if not content_body and not external_url:
            return None, "Provide either content_body or external_url.", 400

        with conn:
            conn.execute(
                """
                UPDATE course_resources
                SET title = ?, topic = ?, resource_type = ?, content_body = ?, external_url = ?,
                    difficulty = ?, language = ?, accessibility_notes = ?, is_approved = ?, updated_at = ?
                WHERE resource_id = ?;
                """,
                (title, topic, res_type, content_body, external_url, difficulty, language, accessibility_notes, is_approved, _now_iso(), resource_id),
            )
        updated = conn.execute("SELECT * FROM course_resources WHERE resource_id = ?;", (resource_id,)).fetchone()
        d = dict(updated)
        d["is_approved"] = bool(d["is_approved"])
        return d, None, 200
    finally:
        conn.close()


def delete_course_resource(actor_user: Dict[str, Any], resource_id: str, db_path: Optional[str] = None) -> Tuple[bool, Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return False, "Educator or Administrator permission required.", 403
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT course_id FROM course_resources WHERE resource_id = ?;", (resource_id,)).fetchone()
        if not row:
            return False, "Resource not found.", 404
        if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], row["course_id"], db_path=db_path):
            return False, "You are not assigned to this course.", 403
        with conn:
            conn.execute("DELETE FROM course_resources WHERE resource_id = ?;", (resource_id,))
        return True, None, 200
    finally:
        conn.close()


def mark_resource_completed(
    student_user: Dict[str, Any],
    course_id: str,
    resource_id: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, Optional[str], int]:
    if student_user.get("role") != "student":
        return False, "Only students can mark resources completed.", 403
    if not is_student_enrolled(student_user["user_id"], course_id, db_path=db_path):
        return False, "Enrolment required to track lesson progress.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        res = conn.execute(
            "SELECT resource_id FROM course_resources WHERE resource_id = ? AND course_id = ?;",
            (resource_id, course_id),
        ).fetchone()
        if not res:
            return False, "Resource not found in this course.", 404

        with conn:
            conn.execute(
                """
                INSERT INTO resource_progress (progress_id, student_id, course_id, resource_id, completed, completed_at)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(student_id, resource_id) DO UPDATE SET completed = 1, completed_at = excluded.completed_at;
                """,
                (f"prog_{uuid.uuid4().hex[:10]}", student_user["user_id"], course_id, resource_id, _now_iso()),
            )
        return True, None, 200
    finally:
        conn.close()


def create_course_quiz(
    actor_user: Dict[str, Any],
    course_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required.", 403
    if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], course_id, db_path=db_path):
        return None, "You are not assigned to this course.", 403

    title = (payload.get("title") or "").strip()
    topic = normalize_topic(payload.get("topic") or "")
    description = (payload.get("description") or "").strip()
    is_published = bool(payload.get("is_published", True))

    if len(title) < 2 or len(title) > 160:
        return None, "Quiz title must be between 2 and 160 characters.", 400
    if not topic:
        return None, "Quiz topic is required.", 400

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM courses WHERE course_id = ?;", (course_id,)).fetchone():
            return None, "Course not found.", 404
        quiz_id = f"quiz_{uuid.uuid4().hex[:10]}"
        now_iso = _now_iso()
        with conn:
            conn.execute(
                """
                INSERT INTO course_quizzes
                (quiz_id, course_id, title, topic, description, is_published, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (quiz_id, course_id, title, topic, description, 1 if is_published else 0, actor_user["user_id"], now_iso, now_iso),
            )
        row = conn.execute("SELECT * FROM course_quizzes WHERE quiz_id = ?;", (quiz_id,)).fetchone()
        d = dict(row)
        d["is_published"] = bool(d["is_published"])
        d["questions"] = []
        return d, None, 201
    finally:
        conn.close()


def add_quiz_question(
    actor_user: Dict[str, Any],
    quiz_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        quiz = conn.execute("SELECT * FROM course_quizzes WHERE quiz_id = ?;", (quiz_id,)).fetchone()
        if not quiz:
            return None, "Quiz not found.", 404
        if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], quiz["course_id"], db_path=db_path):
            return None, "You are not assigned to this course.", 403

        q_text = (payload.get("question_text") or payload.get("question") or "").strip()
        topic = normalize_topic(payload.get("topic") or quiz["topic"])
        options = [str(o).strip() for o in (payload.get("options") or []) if str(o).strip()]
        correct = str(payload.get("correct_answer") or "").strip()
        explanation = (payload.get("explanation") or "").strip()
        difficulty = int(payload.get("difficulty") or 2)

        if len(q_text) < 5:
            return None, "Question text must be at least 5 characters.", 400
        if len(options) < 2 or len(set(options)) < 2:
            return None, "Provide at least 2 distinct answer options.", 400
        if correct not in options:
            return None, "correct_answer must match one of the provided options.", 400
        if len(explanation) < 5:
            return None, "Explanation is required so students can understand the answer.", 400
        if difficulty < 1 or difficulty > 5:
            return None, "Difficulty must be between 1 and 5.", 400

        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM course_quiz_questions WHERE quiz_id = ?;", (quiz_id,)
        ).fetchone()[0]
        question_id = f"qq_{uuid.uuid4().hex[:10]}"
        with conn:
            conn.execute(
                """
                INSERT INTO course_quiz_questions
                (question_id, quiz_id, topic, question_text, options_json, correct_answer, explanation, difficulty, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (question_id, quiz_id, topic, q_text, json.dumps(options), correct, explanation, difficulty, max_order + 1),
            )
        row = conn.execute("SELECT * FROM course_quiz_questions WHERE question_id = ?;", (question_id,)).fetchone()
        d = dict(row)
        d["options"] = _parse_json_list(d.pop("options_json"))
        return d, None, 201
    finally:
        conn.close()


def delete_quiz_question(actor_user: Dict[str, Any], question_id: str, db_path: Optional[str] = None) -> Tuple[bool, Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return False, "Educator or Administrator permission required.", 403
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT qq.question_id, cq.course_id
            FROM course_quiz_questions qq
            JOIN course_quizzes cq ON cq.quiz_id = qq.quiz_id
            WHERE qq.question_id = ?;
            """,
            (question_id,),
        ).fetchone()
        if not row:
            return False, "Question not found.", 404
        if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], row["course_id"], db_path=db_path):
            return False, "You are not assigned to this course.", 403
        with conn:
            conn.execute("DELETE FROM course_quiz_questions WHERE question_id = ?;", (question_id,))
        return True, None, 200
    finally:
        conn.close()


def update_course_quiz(
    actor_user: Dict[str, Any],
    quiz_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    role = actor_user.get("role")
    if role not in ("educator", "admin"):
        return None, "Educator or Administrator permission required.", 403
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM course_quizzes WHERE quiz_id = ?;", (quiz_id,)).fetchone()
        if not row:
            return None, "Quiz not found.", 404
        if role == "educator" and not is_educator_assigned_to_course(actor_user["user_id"], row["course_id"], db_path=db_path):
            return None, "You are not assigned to this course.", 403

        title = (payload.get("title") if "title" in payload else row["title"] or "").strip()
        topic = normalize_topic(payload["topic"]) if "topic" in payload else row["topic"]
        desc = (payload.get("description") if "description" in payload else row["description"] or "").strip()
        is_pub = int(bool(payload["is_published"])) if "is_published" in payload else int(row["is_published"])

        if len(title) < 2 or len(title) > 160:
            return None, "Quiz title must be between 2 and 160 characters.", 400
        with conn:
            conn.execute(
                """
                UPDATE course_quizzes
                SET title = ?, topic = ?, description = ?, is_published = ?, updated_at = ?
                WHERE quiz_id = ?;
                """,
                (title, topic, desc, is_pub, _now_iso(), quiz_id),
            )
        updated = conn.execute("SELECT * FROM course_quizzes WHERE quiz_id = ?;", (quiz_id,)).fetchone()
        d = dict(updated)
        d["is_published"] = bool(d["is_published"])
        return d, None, 200
    finally:
        conn.close()


def get_quiz_details(
    course_id: str,
    quiz_id: str,
    user: Dict[str, Any],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    """
    Retrieves a quiz with questions.
    For students, answer keys and explanations are concealed until submission.
    For assigned educators, full questions, answer keys, and explanations are visible for inspection.
    """
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        quiz = conn.execute(
            "SELECT * FROM course_quizzes WHERE quiz_id = ? AND course_id = ?;",
            (quiz_id, course_id),
        ).fetchone()
        if not quiz:
            return None, "Quiz not found.", 404

        role = user.get("role")
        user_id = user.get("user_id")
        is_assigned = bool(role == "educator" and is_educator_assigned_to_course(user_id, course_id, db_path=db_path))

        if role == "student":
            if not int(quiz["is_published"]):
                return None, "Quiz is not published.", 403
            if not is_student_enrolled(user_id, course_id, db_path=db_path):
                return None, "Enrolment required to access this quiz.", 403
        elif role == "educator" and not is_assigned:
            return None, "You are not assigned to this course.", 403
        elif role not in ("student", "educator", "admin"):
            return None, "Access denied.", 403

        q_rows = conn.execute(
            "SELECT * FROM course_quiz_questions WHERE quiz_id = ? ORDER BY sort_order ASC;",
            (quiz_id,),
        ).fetchall()

        questions = []
        include_keys = role in ("educator", "admin")
        for qr in q_rows:
            item = {
                "question_id": qr["question_id"],
                "topic": qr["topic"],
                "question_text": qr["question_text"],
                "options": _parse_json_list(qr["options_json"]),
                "difficulty": qr["difficulty"],
            }
            if include_keys:
                item["correct_answer"] = qr["correct_answer"]
                item["explanation"] = qr["explanation"]
            questions.append(item)

        qd = dict(quiz)
        qd["is_published"] = bool(qd["is_published"])
        qd["questions"] = questions
        return qd, None, 200
    finally:
        conn.close()


def submit_course_quiz(
    student_user: Dict[str, Any],
    course_id: str,
    quiz_id: str,
    answers: Dict[str, str],
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    """
    Deterministically grades a student's low-stakes course quiz submission,
    persists the attempt, logs BKT events, and returns per-question explanations.
    """
    if student_user.get("role") != "student":
        return None, "Only students can submit quiz attempts.", 403
    student_id = student_user["user_id"]
    if not is_student_enrolled(student_id, course_id, db_path=db_path):
        return None, "Enrolment required to submit this quiz.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        quiz = conn.execute(
            "SELECT * FROM course_quizzes WHERE quiz_id = ? AND course_id = ? AND is_published = 1;",
            (quiz_id, course_id),
        ).fetchone()
        if not quiz:
            return None, "Published quiz not found for this course.", 404

        q_rows = conn.execute(
            "SELECT * FROM course_quiz_questions WHERE quiz_id = ? ORDER BY sort_order ASC;",
            (quiz_id,),
        ).fetchall()
        if not q_rows:
            return None, "This quiz has no questions yet.", 400

        answers_map = answers if isinstance(answers, dict) else {}
        item_results = []
        correct_count = 0
        attempted_count = 0
        topics_needing_practice = []

        # Create a learning session for BKT integration
        sess = create_session(
            learner_id=student_id,
            session_type="course_quiz",
            target_topics=[quiz["topic"]],
            questions_presented=len(q_rows),
            metadata={"course_id": course_id, "quiz_id": quiz_id},
            db_path=db_path,
        )

        for qr in q_rows:
            qid = qr["question_id"]
            submitted = str(answers_map.get(qid) or "").strip()
            correct_ans = str(qr["correct_answer"]).strip()
            unanswered = not submitted
            is_correct = (not unanswered) and (submitted.lower() == correct_ans.lower())

            if not unanswered:
                attempted_count += 1
                log_event(
                    session_id=sess["session_id"],
                    learner_id=student_id,
                    item_id=qid,
                    knowledge_components=[qr["topic"]],
                    submitted_answer=submitted,
                    correctness=1 if is_correct else 0,
                    interaction_type="course_quiz_answer",
                    metadata={"course_id": course_id, "quiz_id": quiz_id, "topic": qr["topic"], "difficulty": qr["difficulty"]},
                    db_path=db_path,
                )

            if is_correct:
                correct_count += 1
            elif qr["topic"] not in topics_needing_practice:
                topics_needing_practice.append(qr["topic"])

            item_results.append({
                "question_id": qid,
                "topic": qr["topic"],
                "question_text": qr["question_text"],
                "submitted_answer": submitted or None,
                "unanswered": unanswered,
                "is_correct": is_correct,
                "correct_answer": correct_ans,
                "explanation": qr["explanation"],
            })

        total_q = len(q_rows)
        score_pct = round((correct_count / total_q) * 100.0, 1)
        attempt_id = f"att_{uuid.uuid4().hex[:10]}"
        now_iso = _now_iso()

        with conn:
            conn.execute(
                """
                INSERT INTO course_quiz_attempts
                (attempt_id, quiz_id, course_id, student_id, answers_json, results_json,
                 correct_count, total_questions, score_pct, submitted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    attempt_id,
                    quiz_id,
                    course_id,
                    student_id,
                    json.dumps(answers_map),
                    json.dumps(item_results),
                    correct_count,
                    total_q,
                    score_pct,
                    now_iso,
                ),
            )

        return {
            "ok": True,
            "attempt_id": attempt_id,
            "quiz_id": quiz_id,
            "course_id": course_id,
            "scoring_method": "deterministic_key_check",
            "correct_count": correct_count,
            "attempted_count": attempted_count,
            "total_questions": total_q,
            "score_pct": score_pct,
            "topics_needing_practice": topics_needing_practice,
            "item_results": item_results,
            "submitted_at": now_iso,
        }, None, 200
    finally:
        conn.close()


def get_student_course_progress(
    student_user: Dict[str, Any],
    course_id: str,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    if student_user.get("role") != "student":
        return None, "Student account required.", 403
    student_id = student_user["user_id"]
    if not is_student_enrolled(student_id, course_id, db_path=db_path):
        return None, "Enrolment required to view course progress.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        total_res = conn.execute(
            "SELECT COUNT(*) FROM course_resources WHERE course_id = ? AND is_approved = 1;", (course_id,)
        ).fetchone()[0]
        completed_res = conn.execute(
            "SELECT COUNT(*) FROM resource_progress WHERE course_id = ? AND student_id = ? AND completed = 1;",
            (course_id, student_id),
        ).fetchone()[0]
        attempts = conn.execute(
            """
            SELECT a.attempt_id, a.quiz_id, q.title AS quiz_title, a.correct_count, a.total_questions,
                   a.score_pct, a.results_json, a.submitted_at
            FROM course_quiz_attempts a
            JOIN course_quizzes q ON q.quiz_id = a.quiz_id
            WHERE a.course_id = ? AND a.student_id = ?
            ORDER BY a.submitted_at DESC;
            """,
            (course_id, student_id),
        ).fetchall()

        topic_stats: Dict[str, Dict[str, int]] = {}
        attempt_history = []
        for att in attempts:
            res_items = _parse_json_list(att["results_json"])
            for item in res_items:
                t = item.get("topic") or "general"
                st = topic_stats.setdefault(t, {"correct": 0, "total": 0})
                st["total"] += 1
                if item.get("is_correct"):
                    st["correct"] += 1
            attempt_history.append({
                "attempt_id": att["attempt_id"],
                "quiz_id": att["quiz_id"],
                "quiz_title": att["quiz_title"],
                "correct_count": att["correct_count"],
                "total_questions": att["total_questions"],
                "score_pct": att["score_pct"],
                "submitted_at": att["submitted_at"],
            })

        topics_needing_practice = [
            {
                "topic": t,
                "accuracy_pct": round((st["correct"] / max(1, st["total"])) * 100.0, 1),
                "message": f"Review the lesson and practice questions on {t.replace('_', ' ').title()}.",
            }
            for t, st in topic_stats.items()
            if (st["correct"] / max(1, st["total"])) < 0.70
        ]

        res_pct = round((completed_res / max(1, total_res)) * 100.0, 1) if total_res else 0.0
        avg_quiz = round(sum(a["score_pct"] for a in attempt_history) / len(attempt_history), 1) if attempt_history else None

        return {
            "ok": True,
            "course_id": course_id,
            "resources_completed": completed_res,
            "total_resources": total_res,
            "resource_completion_pct": res_pct,
            "quiz_attempts_count": len(attempt_history),
            "avg_quiz_score_pct": avg_quiz,
            "quiz_history": attempt_history,
            "topics_needing_practice": topics_needing_practice,
            "descriptive_summary": (
                f"Completed {completed_res} of {total_res} lessons ({res_pct}%)"
                + (f" and {len(attempt_history)} practice quiz attempt(s) averaging {avg_quiz}%." if attempt_history else "; no course quizzes attempted yet.")
            ),
        }, None, 200
    finally:
        conn.close()


def get_educator_course_summary(
    educator_user: Dict[str, Any],
    course_id: str,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], int]:
    """
    Aggregates course-level progress and common quiz misses strictly for an assigned educator (FR-09).
    """
    if educator_user.get("role") != "educator":
        return None, "Educator account required.", 403
    if not is_educator_assigned_to_course(educator_user["user_id"], course_id, db_path=db_path):
        return None, "Access denied. You are only permitted to view summaries for your assigned courses.", 403

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        course = conn.execute("SELECT * FROM courses WHERE course_id = ?;", (course_id,)).fetchone()
        if not course:
            return None, "Course not found.", 404

        enrolled_rows = conn.execute(
            """
            SELECT e.student_id, u.display_name, e.enrolled_at, e.status
            FROM enrollments e
            JOIN users u ON u.user_id = e.student_id
            WHERE e.course_id = ? AND e.status IN ('active', 'completed')
            ORDER BY e.enrolled_at DESC;
            """,
            (course_id,),
        ).fetchall()

        total_resources = conn.execute(
            "SELECT COUNT(*) FROM course_resources WHERE course_id = ? AND is_approved = 1;", (course_id,)
        ).fetchone()[0]

        student_summaries = []
        for er in enrolled_rows:
            sid = er["student_id"]
            comp_res = conn.execute(
                "SELECT COUNT(*) FROM resource_progress WHERE course_id = ? AND student_id = ? AND completed = 1;",
                (course_id, sid),
            ).fetchone()[0]
            att_rows = conn.execute(
                "SELECT score_pct FROM course_quiz_attempts WHERE course_id = ? AND student_id = ?;",
                (course_id, sid),
            ).fetchall()
            avg_q = round(sum(a["score_pct"] for a in att_rows) / len(att_rows), 1) if att_rows else None
            student_summaries.append({
                "student_id": sid,
                "display_name": er["display_name"],
                "resources_completed": comp_res,
                "total_resources": total_resources,
                "completion_pct": round((comp_res / max(1, total_resources)) * 100.0, 1) if total_resources else 0.0,
                "quiz_attempts": len(att_rows),
                "avg_quiz_score_pct": avg_q,
            })

        all_attempts = conn.execute(
            "SELECT score_pct, results_json FROM course_quiz_attempts WHERE course_id = ?;", (course_id,)
        ).fetchall()

        topic_misses: Dict[str, Dict[str, int]] = {}
        question_misses: Dict[str, Dict[str, Any]] = {}
        for att in all_attempts:
            for item in _parse_json_list(att["results_json"]):
                t = item.get("topic") or "general"
                ts = topic_misses.setdefault(t, {"attempts": 0, "misses": 0})
                ts["attempts"] += 1
                if not item.get("is_correct"):
                    ts["misses"] += 1

                qid = item.get("question_id")
                if qid:
                    qs = question_misses.setdefault(qid, {
                        "question_id": qid,
                        "topic": t,
                        "question_text": item.get("question_text", ""),
                        "attempts": 0,
                        "misses": 0,
                    })
                    qs["attempts"] += 1
                    if not item.get("is_correct"):
                        qs["misses"] += 1

        topics_needing_explanation = sorted(
            [
                {
                    "topic": t,
                    "attempts": s["attempts"],
                    "misses": s["misses"],
                    "miss_rate_pct": round((s["misses"] / max(1, s["attempts"])) * 100.0, 1),
                }
                for t, s in topic_misses.items()
            ],
            key=lambda x: x["misses"],
            reverse=True,
        )

        frequently_missed_questions = sorted(
            [q for q in question_misses.values() if q["misses"] > 0],
            key=lambda x: x["misses"],
            reverse=True,
        )[:10]

        avg_completion = (
            round(sum(s["completion_pct"] for s in student_summaries) / len(student_summaries), 1)
            if student_summaries else 0.0
        )
        avg_course_quiz = (
            round(sum(a["score_pct"] for a in all_attempts) / len(all_attempts), 1)
            if all_attempts else None
        )

        return {
            "ok": True,
            "course": {
                "course_id": course["course_id"],
                "title": course["title"],
                "is_published": bool(course["is_published"]),
            },
            "metrics": {
                "enrolled_students": len(student_summaries),
                "total_resources": total_resources,
                "avg_resource_completion_pct": avg_completion,
                "total_quiz_attempts": len(all_attempts),
                "avg_quiz_score_pct": avg_course_quiz,
            },
            "topics_needing_explanation": topics_needing_explanation,
            "frequently_missed_questions": frequently_missed_questions,
            "student_summaries": student_summaries,
        }, None, 200
    finally:
        conn.close()
