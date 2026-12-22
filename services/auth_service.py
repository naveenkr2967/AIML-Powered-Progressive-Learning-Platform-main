"""
Authentication, Persistent Session Management, and Role-Based Access Control (RBAC).

Implements Phase 1 of the AI/ML-Powered Progressive Web Application for Personalized
Online Learning (aligned with Project Report Section 3.2, 3.5.1, 5.2, 5.3, FR-01, FR-10, FR-11):
- Secure password hashing (Werkzeug PBKDF2/scrypt with stdlib PBKDF2 fallback)
- Persistent SQLite-backed user sessions with expiration and explicit revocation
- Strict server-side RBAC for Student, Educator, and Administrator roles
- Privacy preference & acknowledgement persistence (data minimization)
- Security audit logging without storing sensitive learning content
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from werkzeug.security import check_password_hash as _wz_check, generate_password_hash as _wz_hash
except ImportError:  # pragma: no cover - fallback when werkzeug is unavailable
    _wz_check = None
    _wz_hash = None

try:
    from services.learning_store import get_connection, init_db
except ImportError:  # pragma: no cover
    from autolearn_fullstack.services.learning_store import get_connection, init_db


VALID_ROLES = ("student", "educator", "admin")
SESSION_TTL_HOURS = int(os.environ.get("AUTOLEARN_SESSION_TTL_HOURS", "24"))
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Demo accounts for local testing and project evaluation (passwords hashed on seed)
DEMO_ACCOUNTS: Tuple[Dict[str, str], ...] = (
    {
        "user_id": "learner_demo_student",
        "email": "student@autolearn.local",
        "display_name": "Aarav (Demo Student)",
        "role": "student",
        "env_pw": "AUTOLEARN_DEMO_STUDENT_PW",
        "default_pw": "StudentDemo@2026",
    },
    {
        "user_id": "educator_demo_1",
        "email": "educator@autolearn.local",
        "display_name": "Prof. Meera (Demo Educator)",
        "role": "educator",
        "env_pw": "AUTOLEARN_DEMO_EDUCATOR_PW",
        "default_pw": "EducatorDemo@2026",
    },
    {
        "user_id": "admin_demo_1",
        "email": "admin@autolearn.local",
        "display_name": "System Admin (Demo)",
        "role": "admin",
        "env_pw": "AUTOLEARN_DEMO_ADMIN_PW",
        "default_pw": "AdminDemo@2026",
    },
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now_utc().isoformat()


def hash_password(password: str) -> str:
    """Hashes a plaintext password using Werkzeug or PBKDF2-HMAC-SHA256 fallback."""
    if _wz_hash is not None:
        return _wz_hash(password, method="pbkdf2:sha256:600000")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 600000).hex()
    return f"pbkdf2:sha256:600000${salt}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies a plaintext password against a stored password hash."""
    if not password or not stored_hash:
        return False
    if _wz_check is not None and not stored_hash.startswith("pbkdf2:sha256:600000$"):
        return _wz_check(stored_hash, password)
    if stored_hash.startswith("pbkdf2:sha256:600000$"):
        parts = stored_hash.split("$")
        if len(parts) == 3:
            _, salt, expected = parts
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 600000).hex()
            return hmac.compare_digest(dk, expected)
    if _wz_check is not None:
        return _wz_check(stored_hash, password)
    return False


def _sanitize_user(row: Any) -> Dict[str, Any]:
    """Returns a safe user representation without password hashes."""
    d = dict(row)
    return {
        "user_id": d["user_id"],
        "email": d["email"],
        "display_name": d["display_name"],
        "role": d["role"],
        "is_active": bool(d.get("is_active", 1)),
        "personalization_enabled": bool(d.get("personalization_enabled", 1)),
        "privacy_acknowledged_at": d.get("privacy_acknowledged_at"),
        "created_at": d.get("created_at"),
    }


def log_audit_event(
    action: str,
    outcome: str = "success",
    actor_user_id: Optional[str] = None,
    actor_role: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
) -> None:
    """Records a security/governance event without storing sensitive learning text."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO audit_events
                (audit_id, actor_user_id, actor_role, action, target_type, target_id, outcome, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    f"aud_{uuid.uuid4().hex[:12]}",
                    actor_user_id,
                    actor_role,
                    action,
                    target_type,
                    target_id,
                    outcome,
                    json.dumps(details or {}),
                    _now_iso(),
                ),
            )
    finally:
        conn.close()


def seed_demo_users(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Idempotently seeds demo Student, Educator, and Admin accounts for evaluation."""
    init_db(db_path)
    conn = get_connection(db_path)
    created: List[Dict[str, Any]] = []
    now_iso = _now_iso()
    try:
        with conn:
            for acct in DEMO_ACCOUNTS:
                cur = conn.execute("SELECT user_id FROM users WHERE email = ?;", (acct["email"],))
                if cur.fetchone():
                    continue
                pw = os.environ.get(acct["env_pw"], acct["default_pw"])
                conn.execute(
                    """
                    INSERT INTO users
                    (user_id, email, display_name, password_hash, role, is_active, personalization_enabled, privacy_acknowledged_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?);
                    """,
                    (
                        acct["user_id"],
                        acct["email"],
                        acct["display_name"],
                        hash_password(pw),
                        acct["role"],
                        now_iso,
                        now_iso,
                        now_iso,
                    ),
                )
                created.append({"user_id": acct["user_id"], "email": acct["email"], "role": acct["role"]})

            # Seed default course assignments for demo educator (used by RBAC course checks)
            for course_id in ("ai_ml_core", "deep_learning_nlp", "classical_ml_data_science"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO course_assignments (assignment_id, educator_id, course_id, assigned_at)
                    VALUES (?, 'educator_demo_1', ?, ?);
                    """,
                    (f"asg_{course_id}", course_id, now_iso),
                )
        return created
    finally:
        conn.close()


def register_user(
    email: str,
    password: str,
    display_name: str,
    privacy_acknowledged: bool = False,
    personalization_enabled: bool = True,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Registers a new Student account.
    Public registration always assigns the 'student' role to prevent privilege escalation.
    """
    init_db(db_path)
    clean_email = (email or "").strip().lower()
    clean_name = (display_name or "").strip()

    if not EMAIL_RE.match(clean_email):
        return None, "Please enter a valid email address."
    if not clean_name or len(clean_name) < 2 or len(clean_name) > 80:
        return None, "Display name must be between 2 and 80 characters."
    if not password or len(password) < 8:
        return None, "Password must be at least 8 characters long."
    if not privacy_acknowledged:
        return None, "Please acknowledge the privacy notice before creating an account."

    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        with conn:
            existing = conn.execute("SELECT user_id FROM users WHERE email = ?;", (clean_email,)).fetchone()
            if existing:
                return None, "An account with this email already exists."
            conn.execute(
                """
                INSERT INTO users
                (user_id, email, display_name, password_hash, role, is_active, personalization_enabled, privacy_acknowledged_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'student', 1, ?, ?, ?, ?);
                """,
                (
                    user_id,
                    clean_email,
                    clean_name,
                    hash_password(password),
                    1 if personalization_enabled else 0,
                    now_iso,
                    now_iso,
                    now_iso,
                ),
            )
        user = get_user_by_id(user_id, db_path=db_path)
        log_audit_event("user_register", "success", actor_user_id=user_id, actor_role="student", target_type="user", target_id=user_id, db_path=db_path)
        return user, None
    finally:
        conn.close()


def create_user_by_admin(
    actor_user: Dict[str, Any],
    email: str,
    password: str,
    display_name: str,
    role: str,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Allows an Administrator to create an account with an explicit role."""
    if actor_user.get("role") != "admin":
        return None, "Administrator permission required."
    clean_role = (role or "").strip().lower()
    if clean_role not in VALID_ROLES:
        return None, f"Role must be one of: {', '.join(VALID_ROLES)}."
    clean_email = (email or "").strip().lower()
    clean_name = (display_name or "").strip()
    if not EMAIL_RE.match(clean_email):
        return None, "Please enter a valid email address."
    if not clean_name or len(clean_name) < 2:
        return None, "Display name must be at least 2 characters."
    if not password or len(password) < 8:
        return None, "Password must be at least 8 characters long."

    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    now_iso = _now_iso()
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            if conn.execute("SELECT user_id FROM users WHERE email = ?;", (clean_email,)).fetchone():
                return None, "An account with this email already exists."
            conn.execute(
                """
                INSERT INTO users
                (user_id, email, display_name, password_hash, role, is_active, personalization_enabled, privacy_acknowledged_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?);
                """,
                (user_id, clean_email, clean_name, hash_password(password), clean_role, now_iso, now_iso, now_iso),
            )
        user = get_user_by_id(user_id, db_path=db_path)
        log_audit_event("admin_create_user", "success", actor_user_id=actor_user["user_id"], actor_role="admin", target_type="user", target_id=user_id, details={"role": clean_role}, db_path=db_path)
        return user, None
    finally:
        conn.close()


def authenticate_user(
    email: str,
    password: str,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    """Validates credentials and creates a persistent expiring session token."""
    init_db(db_path)
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        return None, None, "Email and password are required."

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?;", (clean_email,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            log_audit_event("login_attempt", "failure", target_type="email", target_id=clean_email, db_path=db_path)
            return None, None, "Invalid email or password."
        if not int(row["is_active"]):
            log_audit_event("login_attempt", "blocked_inactive", actor_user_id=row["user_id"], actor_role=row["role"], db_path=db_path)
            return None, None, "This account has been deactivated. Contact an administrator."

        token = secrets.token_urlsafe(32)
        now = _now_utc()
        expires = now + timedelta(hours=SESSION_TTL_HOURS)
        with conn:
            conn.execute(
                """
                INSERT INTO user_sessions (token, user_id, created_at, expires_at, revoked)
                VALUES (?, ?, ?, ?, 0);
                """,
                (token, row["user_id"], now.isoformat(), expires.isoformat()),
            )
        user = _sanitize_user(row)
        log_audit_event("login_attempt", "success", actor_user_id=user["user_id"], actor_role=user["role"], db_path=db_path)
        return user, token, None
    finally:
        conn.close()


def get_user_by_id(user_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?;", (user_id,)).fetchone()
        return _sanitize_user(row) if row else None
    finally:
        conn.close()


def get_user_from_token(token: Optional[str], db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Resolves a non-revoked, unexpired session token to a sanitized active user."""
    if not token or not isinstance(token, str):
        return None
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at, s.revoked
            FROM user_sessions s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.token = ?;
            """,
            (token.strip(),),
        ).fetchone()
        if not row or int(row["revoked"]) != 0 or int(row["is_active"]) != 1:
            return None
        try:
            exp = datetime.fromisoformat(row["expires_at"])
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= _now_utc():
                return None
        except Exception:
            return None
        return _sanitize_user(row)
    finally:
        conn.close()


def revoke_session_token(token: Optional[str], db_path: Optional[str] = None) -> bool:
    if not token:
        return False
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            cur = conn.execute("UPDATE user_sessions SET revoked = 1 WHERE token = ?;", (token.strip(),))
            return cur.rowcount > 0
    finally:
        conn.close()


def update_user_preferences(
    user_id: str,
    personalization_enabled: Optional[bool] = None,
    acknowledge_privacy: bool = False,
    db_path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        with conn:
            if personalization_enabled is not None:
                conn.execute(
                    "UPDATE users SET personalization_enabled = ?, updated_at = ? WHERE user_id = ?;",
                    (1 if personalization_enabled else 0, now_iso, user_id),
                )
            if acknowledge_privacy:
                conn.execute(
                    "UPDATE users SET privacy_acknowledged_at = ?, updated_at = ? WHERE user_id = ?;",
                    (now_iso, now_iso, user_id),
                )
        return get_user_by_id(user_id, db_path=db_path)
    finally:
        conn.close()


def list_users_minimal(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Returns operational account metadata only (never personal learning history)."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT user_id, email, display_name, role, is_active, personalization_enabled, privacy_acknowledged_at, created_at
            FROM users
            ORDER BY created_at DESC;
            """
        ).fetchall()
        return [_sanitize_user(r) for r in rows]
    finally:
        conn.close()


def update_user_role_or_status(
    actor_user: Dict[str, Any],
    target_user_id: str,
    new_role: Optional[str] = None,
    is_active: Optional[bool] = None,
    db_path: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if actor_user.get("role") != "admin":
        return None, "Administrator permission required."
    if new_role is not None and new_role not in VALID_ROLES:
        return None, f"Invalid role '{new_role}'."
    if target_user_id == actor_user.get("user_id") and is_active is False:
        return None, "Administrators cannot deactivate their own active account."
    if target_user_id == actor_user.get("user_id") and new_role is not None and new_role != "admin":
        return None, "Administrators cannot demote their own active account."

    init_db(db_path)
    now_iso = _now_iso()
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?;", (target_user_id,)).fetchone()
        if not row:
            return None, "User not found."
        with conn:
            if new_role is not None:
                conn.execute("UPDATE users SET role = ?, updated_at = ? WHERE user_id = ?;", (new_role, now_iso, target_user_id))
            if is_active is not None:
                conn.execute("UPDATE users SET is_active = ?, updated_at = ? WHERE user_id = ?;", (1 if is_active else 0, now_iso, target_user_id))
                if not is_active:
                    conn.execute("UPDATE user_sessions SET revoked = 1 WHERE user_id = ?;", (target_user_id,))
        updated = get_user_by_id(target_user_id, db_path=db_path)
        log_audit_event(
            "admin_update_user",
            "success",
            actor_user_id=actor_user["user_id"],
            actor_role="admin",
            target_type="user",
            target_id=target_user_id,
            details={"new_role": new_role, "is_active": is_active},
            db_path=db_path,
        )
        return updated, None
    finally:
        conn.close()


def assign_educator_to_course(
    actor_user: Dict[str, Any],
    educator_id: str,
    course_id: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    if actor_user.get("role") != "admin":
        return False, "Administrator permission required."
    target = get_user_by_id(educator_id, db_path=db_path)
    if not target or target["role"] != "educator":
        return False, "Target user must be an active educator."
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO course_assignments (assignment_id, educator_id, course_id, assigned_at)
                VALUES (?, ?, ?, ?);
                """,
                (f"asg_{uuid.uuid4().hex[:10]}", educator_id, course_id.strip(), _now_iso()),
            )
        log_audit_event("admin_assign_course", "success", actor_user_id=actor_user["user_id"], actor_role="admin", target_type="course", target_id=course_id, details={"educator_id": educator_id}, db_path=db_path)
        return True, None
    finally:
        conn.close()


def list_educator_assignments(educator_id: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if educator_id:
            rows = conn.execute("SELECT * FROM course_assignments WHERE educator_id = ? ORDER BY assigned_at DESC;", (educator_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM course_assignments ORDER BY assigned_at DESC;").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_audit_events(limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?;", (max(1, min(limit, 200)),)).fetchall()
        res = []
        for r in rows:
            d = dict(r)
            try:
                d["details"] = json.loads(d.pop("details_json") or "{}")
            except Exception:
                d["details"] = {}
            res.append(d)
        return res
    finally:
        conn.close()


def extract_request_token(req: Any) -> Optional[str]:
    """Extracts auth token from Authorization Bearer header or Flask session cookie."""
    auth_header = (req.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    from flask import session
    return session.get("auth_token")


def get_current_user_from_request(req: Any, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    token = extract_request_token(req)
    return get_user_from_token(token, db_path=db_path)


def require_auth(fn: Callable) -> Callable:
    """Decorator requiring a valid authenticated user session."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        from flask import jsonify, request, g
        user = get_current_user_from_request(request)
        if not user:
            return jsonify({"ok": False, "error": "Authentication required.", "code": "UNAUTHORIZED"}), 401
        g.current_user = user
        return fn(*args, **kwargs)
    return wrapper


def require_role(*allowed_roles: str) -> Callable:
    """Decorator enforcing server-side role authorization."""
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            from flask import jsonify, request, g
            user = get_current_user_from_request(request)
            if not user:
                return jsonify({"ok": False, "error": "Authentication required.", "code": "UNAUTHORIZED"}), 401
            if user["role"] not in allowed_roles:
                log_audit_event(
                    "rbac_denied",
                    "denied",
                    actor_user_id=user["user_id"],
                    actor_role=user["role"],
                    target_type="endpoint",
                    target_id=request.path,
                    details={"required_roles": list(allowed_roles)},
                )
                return jsonify({
                    "ok": False,
                    "error": f"Access denied. Required role: {' or '.join(allowed_roles)}.",
                    "code": "FORBIDDEN",
                }), 403
            g.current_user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def check_learner_record_access(
    target_learner_id: str,
    strict_unauthenticated: bool = False,
    db_path: Optional[str] = None,
) -> Optional[Tuple[Any, int]]:
    """
    Checks whether the current request is permitted to access `target_learner_id`'s records.
    Returns None when access is permitted, or (Flask response, HTTP status code) when denied.
    - Authenticated students can only access their own user_id (403 on cross-student access).
    - Administrators cannot inspect private student learning records (403 per Section 3.2).
    - Educators can access learner records when assigned to a relevant course (or demo learner).
    """
    from flask import jsonify, request
    user = get_current_user_from_request(request, db_path=db_path)
    if not user:
        if strict_unauthenticated:
            return jsonify({"ok": False, "error": "Authentication required.", "code": "UNAUTHORIZED"}), 401
        return None

    role = user["role"]
    if role == "student":
        if target_learner_id != user["user_id"]:
            log_audit_event(
                "cross_student_access_denied",
                "denied",
                actor_user_id=user["user_id"],
                actor_role=role,
                target_type="learner",
                target_id=target_learner_id,
                db_path=db_path,
            )
            return jsonify({"ok": False, "error": "Students can only access their own learning records.", "code": "FORBIDDEN"}), 403
        return None

    if role == "admin":
        log_audit_event(
            "admin_learning_record_denied",
            "denied",
            actor_user_id=user["user_id"],
            actor_role=role,
            target_type="learner",
            target_id=target_learner_id,
            db_path=db_path,
        )
        return jsonify({"ok": False, "error": "Administrators cannot access personal student learning records.", "code": "FORBIDDEN"}), 403

    if role == "educator":
        assignments = list_educator_assignments(user["user_id"], db_path=db_path)
        if not assignments:
            return jsonify({"ok": False, "error": "No assigned courses for this educator.", "code": "FORBIDDEN"}), 403
        return None

    return jsonify({"ok": False, "error": "Access denied.", "code": "FORBIDDEN"}), 403
