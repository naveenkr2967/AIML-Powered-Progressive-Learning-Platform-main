"""
Phase 5 Automated Verification & Responsible-AI / Security Audit Suite:
1. Cross-student & strict RBAC isolation across Phase 1-4 and legacy <learner_id> endpoints
2. FR-12 AI outage fallback & disabled-personalisation graceful degradation
3. Bounded AI edge-case safety (stopword ValueError guard, out-of-scope refusal, OpenAI PII stripping)
4. Fairness (no low-activity penalty), data minimization, and absence of fake frontend fallback stats
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

temp_db_fd, temp_db_path = tempfile.mkstemp(suffix="_phase5_test.db")
os.close(temp_db_fd)
_import_orig_db_env = os.environ.get("LEARNING_DB_PATH")
os.environ["LEARNING_DB_PATH"] = temp_db_path

from app import app

if _import_orig_db_env is None:
    os.environ.pop("LEARNING_DB_PATH", None)
else:
    os.environ["LEARNING_DB_PATH"] = _import_orig_db_env

from services.learning_store import init_db
from services.auth_service import seed_demo_users
from services.course_service import seed_default_courses


class TestPhase5Verification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db_env = os.environ.get("LEARNING_DB_PATH")
        os.environ["LEARNING_DB_PATH"] = temp_db_path
        init_db(temp_db_path)
        seed_demo_users(temp_db_path)
        seed_default_courses(temp_db_path)
        app.testing = True

    @classmethod
    def tearDownClass(cls):
        app.config["STRICT_RBAC"] = False
        if cls._orig_db_env is None:
            os.environ.pop("LEARNING_DB_PATH", None)
        else:
            os.environ["LEARNING_DB_PATH"] = cls._orig_db_env
        if os.path.exists(temp_db_path):
            try:
                os.remove(temp_db_path)
            except OSError:
                pass

    def setUp(self):
        self._prev_db_env = os.environ.get("LEARNING_DB_PATH")
        os.environ["LEARNING_DB_PATH"] = temp_db_path
        init_db(temp_db_path)
        seed_demo_users(temp_db_path)
        seed_default_courses(temp_db_path)

    def tearDown(self):
        if self._prev_db_env is None:
            os.environ.pop("LEARNING_DB_PATH", None)
        else:
            os.environ["LEARNING_DB_PATH"] = self._prev_db_env

    def _login(self, client, email, password):
        res = client.post("/api/auth/login", json={"email": email, "password": password})
        data = res.get_json()
        self.assertEqual(res.status_code, 200, data)
        return data["token"], data["user"]

    def _register_student(self, client, email, name="Student Two"):
        res = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": "Password123!",
                "display_name": name,
                "privacy_acknowledged": True,
                "personalization_enabled": True,
            },
        )
        data = res.get_json()
        self.assertEqual(res.status_code, 201, data)
        return data["token"], data["user"]

    def test_cross_student_and_strict_rbac_isolation(self):
        client = app.test_client()
        token_a, student_a = self._login(client, "student@autolearn.local", "StudentDemo@2026")
        token_b, student_b = self._register_student(client, "phase5_student_b@example.com")
        token_edu, _ = self._login(client, "educator@autolearn.local", "EducatorDemo@2026")
        token_adm, _ = self._login(client, "admin@autolearn.local", "AdminDemo@2026")

        hdr_a = {"Authorization": f"Bearer {token_a}"}
        hdr_b = {"Authorization": f"Bearer {token_b}"}
        hdr_edu = {"Authorization": f"Bearer {token_edu}"}
        hdr_adm = {"Authorization": f"Bearer {token_adm}"}

        aid = student_a["user_id"]

        # Student B must NOT access any of Student A's learner-scoped records
        protected_get_paths = [
            f"/api/learning/events/{aid}",
            f"/api/learning/state/{aid}",
            f"/api/learning/mastery/{aid}",
            f"/api/assessment/history/{aid}",
            f"/api/exam/plan/{aid}",
            f"/api/workflow/continue/{aid}",
            f"/api/workflow/weak-topics/{aid}",
            f"/api/workflow/exam-prep/{aid}",
            f"/api/workflow/revision/{aid}",
            f"/api/learner/intelligence/{aid}",
            f"/api/research/learner_progress/{aid}",
        ]
        for path in protected_get_paths:
            resp = client.get(path, headers=hdr_b)
            self.assertEqual(resp.status_code, 403, f"Expected 403 for Student B on {path}, got {resp.status_code}")

        resp_replay = client.post(f"/api/learning/mastery/{aid}/replay", json={}, headers=hdr_b)
        self.assertEqual(resp_replay.status_code, 403)

        # Strict RBAC unauthenticated check returns 401 (use fresh client without cookies)
        unauth_client = app.test_client()
        prev_strict = app.config.get("STRICT_RBAC", False)
        app.config["STRICT_RBAC"] = True
        try:
            self.assertEqual(unauth_client.get(f"/api/learning/events/{aid}").status_code, 401)
            self.assertEqual(unauth_client.get("/api/research/export").status_code, 401)
        finally:
            app.config["STRICT_RBAC"] = prev_strict

        # Role boundary checks
        self.assertEqual(client.get("/api/research/export", headers=hdr_a).status_code, 403)
        self.assertEqual(client.get("/api/admin/users", headers=hdr_edu).status_code, 403)
        self.assertEqual(client.get("/api/admin/audit-logs", headers=hdr_edu).status_code, 403)

        # Student A can access their own record, and Admin gets minimized user records (no password_hash)
        self.assertEqual(client.get(f"/api/learning/mastery/{aid}", headers=hdr_a).status_code, 200)
        adm_users = client.get("/api/admin/users", headers=hdr_adm)
        self.assertEqual(adm_users.status_code, 200)
        for u in adm_users.get_json()["users"]:
            self.assertNotIn("password_hash", u)

    def test_fr12_ai_outage_and_disabled_personalization_fallback(self):
        client = app.test_client()
        token, _ = self._register_student(client, "phase5_fr12@example.com", name="FR12 Learner")
        hdr = {"Authorization": f"Bearer {token}"}

        # Enrol in seeded AI/ML Core course
        enr = client.post("/api/courses/ai_ml_core/enroll", headers=hdr)
        self.assertIn(enr.status_code, (200, 201))

        # 1. Simulate external OpenAI outage while OPENAI_API_KEY is configured
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-simulated-outage-key"}):
            with patch("services.llm_tutor_service.requests.post", side_effect=ConnectionError("Upstream LLM down")):
                ask_resp = client.post(
                    "/api/assistant/ask",
                    json={"question": "Why is NumPy ndarray faster than standard Python lists?", "course_id": "ai_ml_core"},
                    headers=hdr,
                )
                self.assertEqual(ask_resp.status_code, 200)
                ask_data = ask_resp.get_json()
                self.assertTrue(ask_data["ok"])
                self.assertTrue(ask_data["grounded"])
                self.assertEqual(ask_data["mode"], "course_grounded_rag")
                self.assertGreaterEqual(len(ask_data["citations"]), 1)

                tutor_resp = client.post(
                    "/api/tutor",
                    json={"question": "Explain Python functions briefly"},
                    headers=hdr,
                )
                self.assertEqual(tutor_resp.status_code, 200)
                tutor_data = tutor_resp.get_json()
                self.assertTrue(tutor_data["ok"])
                self.assertEqual(tutor_data["mode"], "local_rag_fallback")

        # 2. Pause optional AI personalisation and confirm core learning remains 100% functional
        pause_resp = client.patch(
            "/api/auth/privacy-settings",
            json={"personalization_enabled": False},
            headers=hdr,
        )
        self.assertEqual(pause_resp.status_code, 200)
        self.assertFalse(pause_resp.get_json()["user"]["personalization_enabled"])

        rec_resp = client.get("/api/recommendations", headers=hdr)
        self.assertEqual(rec_resp.status_code, 200)
        rec_data = rec_resp.get_json()
        self.assertFalse(rec_data["personalization_active"])
        self.assertEqual(rec_data["recommendations"], [])

        # Core content, completion, quizzes, deterministic grading, and progress stay available
        content_resp = client.get("/api/courses/ai_ml_core/content", headers=hdr)
        self.assertEqual(content_resp.status_code, 200)
        content_data = content_resp.get_json()
        res_id = content_data["resources"][0]["resource_id"]
        quiz_id = content_data["quizzes"][0]["quiz_id"]

        complete_resp = client.post(f"/api/courses/ai_ml_core/resources/{res_id}/complete", headers=hdr)
        self.assertEqual(complete_resp.status_code, 200)

        quiz_get = client.get(f"/api/courses/ai_ml_core/quizzes/{quiz_id}", headers=hdr)
        self.assertEqual(quiz_get.status_code, 200)
        questions = quiz_get.get_json()["quiz"]["questions"]
        answers = {q["question_id"]: q["options"][0] for q in questions}

        quiz_submit = client.post(
            f"/api/courses/ai_ml_core/quizzes/{quiz_id}/submit",
            json={"answers": answers},
            headers=hdr,
        )
        self.assertEqual(quiz_submit.status_code, 200)
        self.assertEqual(quiz_submit.get_json()["scoring_method"], "deterministic_key_check")

        prog_resp = client.get("/api/courses/ai_ml_core/progress", headers=hdr)
        self.assertEqual(prog_resp.status_code, 200)
        self.assertGreater(prog_resp.get_json()["resource_completion_pct"], 0)

    def test_bounded_ai_pii_stripping_and_edge_cases(self):
        client = app.test_client()
        token, user = self._register_student(client, "phase5_pii_check@example.com", name="Private Learner Name")
        hdr = {"Authorization": f"Bearer {token}"}
        self.assertEqual(client.post("/api/courses/ai_ml_core/enroll", headers=hdr).status_code, 201)

        # Out-of-syllabus & stopword-only queries must refuse safely without 500 ValueError
        for q in ["quantum warp propulsion entanglement", "the is and of to"]:
            r = client.post(
                "/api/assistant/ask",
                json={"question": q, "course_id": "ai_ml_core"},
                headers=hdr,
            )
            self.assertEqual(r.status_code, 200)
            payload = r.get_json()
            self.assertFalse(payload["grounded"])
            self.assertEqual(payload["mode"], "bounded_refusal")

        # Verify OpenAI payload strips all student PII (email, user_id, display_name)
        captured = {}

        def _fake_openai_post(url, headers=None, json=None, timeout=None):
            captured["json"] = json
            mock_resp = MagicMock()
            mock_resp.raise_for_status = MagicMock()
            mock_resp.json.return_value = {
                "choices": [{"message": {"content": "NumPy arrays use contiguous memory blocks based on course notes."}}]
            }
            return mock_resp

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-pii-check"}):
            with patch("services.llm_tutor_service.requests.post", side_effect=_fake_openai_post):
                r = client.post(
                    "/api/assistant/ask",
                    json={"question": "Why is NumPy ndarray faster than standard Python lists?", "course_id": "ai_ml_core"},
                    headers=hdr,
                )
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.get_json()["mode"], "openai_course_grounded")

        sent_text = json.dumps(captured.get("json", {}))
        self.assertNotIn("phase5_pii_check@example.com", sent_text)
        self.assertNotIn("Private Learner Name", sent_text)
        self.assertNotIn(user["user_id"], sent_text)

    def test_fairness_zero_activity_and_no_hardcoded_frontend_fallbacks(self):
        client = app.test_client()
        token_new, _ = self._register_student(client, "phase5_new_fair@example.com", name="Fresh Learner")
        hdr_new = {"Authorization": f"Bearer {token_new}"}
        self.assertEqual(client.post("/api/courses/ai_ml_core/enroll", headers=hdr_new).status_code, 201)

        # Low/zero-activity student still gets constructive course recommendations fairly
        rec = client.get("/api/recommendations?course_id=ai_ml_core", headers=hdr_new)
        self.assertEqual(rec.status_code, 200)
        rec_data = rec.get_json()
        self.assertTrue(rec_data["personalization_active"])
        self.assertGreaterEqual(len(rec_data["recommendations"]), 1)

        # Verify hardcoded fake metrics (68.0 / 74.2 / 81.0 / 72.5) were purged from UI files
        for rel_path in [
            "frontend/src/pages/MyProgressPage.jsx",
            "frontend/src/pages/KnowledgeIntelligencePage.jsx",
            "frontend/src/components/PersonalizedLearningJourney.jsx",
        ]:
            content = (ROOT_DIR / rel_path).read_text(encoding="utf-8")
            self.assertNotIn("bkt_mastery: 68.0", content)
            self.assertNotIn("empirical_accuracy: 74.2", content)
            self.assertNotIn(">68.0%</div>", content)


if __name__ == "__main__":
    unittest.main()
