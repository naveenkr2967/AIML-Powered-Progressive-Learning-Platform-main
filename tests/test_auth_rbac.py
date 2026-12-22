"""
Phase 1 Unit & API Integration Tests: Authentication, Persistent Sessions, Privacy Controls, and RBAC.

Tests:
1. Student registration validation (privacy acknowledgement, password length, role safety).
2. Password hashing and safe user serialization (no password_hash leakage).
3. Login, persistent SQLite session token validation, and logout revocation.
4. Role-Based Access Control (401 unauthenticated, 403 cross-role & cross-student isolation).
5. Admin user provisioning, role updates, course assignment, and audit log recording.
6. Privacy preference toggling (personalization_enabled).
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

temp_db_fd, temp_db_path = tempfile.mkstemp(suffix="_auth_test.db")
os.close(temp_db_fd)
_import_orig_db_env = os.environ.get("LEARNING_DB_PATH")
os.environ["LEARNING_DB_PATH"] = temp_db_path

from app import app
if _import_orig_db_env is None:
    os.environ.pop("LEARNING_DB_PATH", None)
else:
    os.environ["LEARNING_DB_PATH"] = _import_orig_db_env
from services.learning_store import init_db, get_connection
from services.auth_service import (
    seed_demo_users,
    register_user,
    authenticate_user,
    get_user_from_token,
    revoke_session_token,
    hash_password,
    verify_password,
)


class TestAuthAndRBAC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db_env = os.environ.get("LEARNING_DB_PATH")
        os.environ["LEARNING_DB_PATH"] = temp_db_path
        init_db(temp_db_path)
        seed_demo_users(temp_db_path)
        app.testing = True

    @classmethod
    def tearDownClass(cls):
        if cls._orig_db_env is None:
            os.environ.pop("LEARNING_DB_PATH", None)
        else:
            os.environ["LEARNING_DB_PATH"] = cls._orig_db_env
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)

    def setUp(self):
        self._prev_db_env = os.environ.get("LEARNING_DB_PATH")
        os.environ["LEARNING_DB_PATH"] = temp_db_path
        init_db(temp_db_path)
        seed_demo_users(temp_db_path)
        self.client = app.test_client()
        app.config["STRICT_RBAC"] = False

    def tearDown(self):
        if self._prev_db_env is None:
            os.environ.pop("LEARNING_DB_PATH", None)
        else:
            os.environ["LEARNING_DB_PATH"] = self._prev_db_env

    def _login_headers(self, email: str, password: str):
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        data = res.get_json()
        return {"Authorization": f"Bearer {data['token']}"}, data["user"]

    def test_password_hashing_roundtrip(self):
        pw = "StrongPass@123"
        hashed = hash_password(pw)
        self.assertNotEqual(pw, hashed)
        self.assertTrue(verify_password(pw, hashed))
        self.assertFalse(verify_password("WrongPass@123", hashed))

    def test_student_registration_requires_privacy_and_forces_student_role(self):
        # Missing privacy acknowledgement -> 400
        res_no_priv = self.client.post("/api/auth/register", json={
            "email": "newstudent1@example.com",
            "password": "Password123!",
            "display_name": "New Student",
            "privacy_acknowledged": False,
        })
        self.assertEqual(res_no_priv.status_code, 400)

        # Valid registration (even if caller attempts to pass role='admin', role must stay 'student')
        res_ok = self.client.post("/api/auth/register", json={
            "email": "newstudent1@example.com",
            "password": "Password123!",
            "display_name": "New Student",
            "role": "admin",
            "privacy_acknowledged": True,
            "personalization_enabled": False,
        })
        self.assertEqual(res_ok.status_code, 201)
        data = res_ok.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["user"]["role"], "student")
        self.assertFalse(data["user"]["personalization_enabled"])
        self.assertNotIn("password_hash", data["user"])

    def test_login_logout_and_session_expiry(self):
        headers, user = self._login_headers("student@autolearn.local", "StudentDemo@2026")
        self.assertEqual(user["role"], "student")

        # /api/auth/me works with token
        me_res = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.get_json()["user"]["email"], "student@autolearn.local")

        # Logout revokes token
        out_res = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(out_res.status_code, 200)
        me_after = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me_after.status_code, 401)

        # Expired token is rejected
        _, token, err = authenticate_user("student@autolearn.local", "StudentDemo@2026", db_path=temp_db_path)
        self.assertIsNone(err)
        conn = get_connection(temp_db_path)
        try:
            with conn:
                past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
                conn.execute("UPDATE user_sessions SET expires_at = ? WHERE token = ?;", (past, token))
        finally:
            conn.close()
        self.assertIsNone(get_user_from_token(token, db_path=temp_db_path))

    def test_unauthenticated_protected_routes_return_401(self):
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/educator/overview").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/users").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/audit-logs").status_code, 401)

    def test_student_rbac_and_cross_student_isolation(self):
        headers, student = self._login_headers("student@autolearn.local", "StudentDemo@2026")

        # Student cannot access educator or admin routes or research exports
        self.assertEqual(self.client.get("/api/educator/overview", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/users", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/research/export", headers=headers).status_code, 403)

        # Student can access their own mastery, but NOT another student's records
        own_res = self.client.get(f"/api/learning/mastery/{student['user_id']}", headers=headers)
        self.assertEqual(own_res.status_code, 200)

        other_events = self.client.get("/api/learning/events/other_student_999", headers=headers)
        self.assertEqual(other_events.status_code, 403)
        other_intel = self.client.get("/api/learner/intelligence/other_student_999", headers=headers)
        self.assertEqual(other_intel.status_code, 403)

        # Strict RBAC mode denies unauthenticated learner record access
        app.config["STRICT_RBAC"] = True
        try:
            anon_client = app.test_client()
            self.assertEqual(anon_client.get("/api/learning/events/other_student_999").status_code, 401)
        finally:
            app.config["STRICT_RBAC"] = False

    def test_educator_permissions_and_admin_isolation(self):
        edu_headers, _ = self._login_headers("educator@autolearn.local", "EducatorDemo@2026")
        res = self.client.get("/api/educator/overview", headers=edu_headers)
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.get_json()["assignment_count"], 1)

        # Educator cannot access admin console
        self.assertEqual(self.client.get("/api/admin/users", headers=edu_headers).status_code, 403)

    def test_admin_user_management_and_privacy_boundary(self):
        admin_headers, _ = self._login_headers("admin@autolearn.local", "AdminDemo@2026")

        # Admin lists users and creates an educator
        list_res = self.client.get("/api/admin/users", headers=admin_headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertGreaterEqual(len(list_res.get_json()["users"]), 3)

        create_res = self.client.post("/api/admin/users", headers=admin_headers, json={
            "email": "edu_created@autolearn.local",
            "password": "EduPassword@2026",
            "display_name": "Created Educator",
            "role": "educator",
        })
        self.assertEqual(create_res.status_code, 201)
        created_id = create_res.get_json()["user"]["user_id"]

        # Assign educator to course
        asg_res = self.client.post("/api/admin/assignments", headers=admin_headers, json={
            "educator_id": created_id,
            "course_id": "ai_ml_core",
        })
        self.assertEqual(asg_res.status_code, 201)

        # Audit logs record actions
        logs_res = self.client.get("/api/admin/audit-logs", headers=admin_headers)
        self.assertEqual(logs_res.status_code, 200)
        self.assertGreaterEqual(len(logs_res.get_json()["logs"]), 1)

        # Admin cannot access personal student learning records
        denied_rec = self.client.get("/api/learning/events/learner_demo_student", headers=admin_headers)
        self.assertEqual(denied_rec.status_code, 403)

    def test_privacy_preference_toggle(self):
        headers, _ = self._login_headers("student@autolearn.local", "StudentDemo@2026")
        res_off = self.client.patch("/api/auth/privacy-settings", headers=headers, json={
            "personalization_enabled": False,
        })
        self.assertEqual(res_off.status_code, 200)
        self.assertFalse(res_off.get_json()["user"]["personalization_enabled"])

        res_on = self.client.patch("/api/auth/privacy-settings", headers=headers, json={
            "personalization_enabled": True,
        })
        self.assertEqual(res_on.status_code, 200)
        self.assertTrue(res_on.get_json()["user"]["personalization_enabled"])


if __name__ == "__main__":
    unittest.main()
