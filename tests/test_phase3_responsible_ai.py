"""
Phase 3 Automated Tests:
1. Course-Grounded Bounded AI Learning Assistant (citations, bounded refusal, enrolment guard, /api/tutor fix)
2. Explainable Personalized Recommendations (quiz-miss reasons, goal match, dismissal & reset, personalization toggle)
3. AI Output Reporting, Educator Review Queue, Cross-Educator Isolation, and Authoritative Overrides
"""

import os
import sys
import tempfile
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

temp_db_fd, temp_db_path = tempfile.mkstemp(suffix="_phase3_test.db")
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


class TestPhase3ResponsibleAI(unittest.TestCase):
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
        seed_default_courses(temp_db_path)
        self.client = app.test_client()

    def tearDown(self):
        if self._prev_db_env is None:
            os.environ.pop("LEARNING_DB_PATH", None)
        else:
            os.environ["LEARNING_DB_PATH"] = self._prev_db_env

    def _login(self, email: str, password: str):
        c = app.test_client()
        res = c.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        data = res.get_json()
        return c, {"Authorization": f"Bearer {data['token']}"}, data["user"]

    def _register_fresh_student(self, email: str, name: str = "Fresh Student"):
        c = app.test_client()
        res = c.post("/api/auth/register", json={
            "email": email,
            "password": "StudentPass@2026",
            "display_name": name,
            "privacy_acknowledged": True,
            "personalization_enabled": True,
        })
        self.assertEqual(res.status_code, 201, res.get_data(as_text=True))
        data = res.get_json()
        return c, {"Authorization": f"Bearer {data['token']}"}, data["user"]

    def test_course_grounded_assistant_and_legacy_tutor_fix(self):
        # Legacy /api/tutor works without AttributeError
        leg_res = self.client.post("/api/tutor", json={"question": "Explain linear regression"})
        self.assertEqual(leg_res.status_code, 200)
        self.assertEqual(leg_res.get_json()["ai_label"], "AI-Assisted")

        sc, s_hdr, _ = self._register_fresh_student("p3_qa_student@example.com")

        # Unenrolled student blocked from specific course assistant
        un_res = sc.post("/api/assistant/ask", headers=s_hdr, json={
            "question": "How does NumPy vectorization work?",
            "course_id": "ai_ml_core",
        })
        self.assertEqual(un_res.status_code, 403)

        # Student with no enrolments gets polite no_enrolled_content guidance
        no_enr = sc.post("/api/assistant/ask", headers=s_hdr, json={"question": "What is Python?"})
        self.assertEqual(no_enr.status_code, 200)
        self.assertFalse(no_enr.get_json()["grounded"])
        self.assertEqual(no_enr.get_json()["mode"], "no_enrolled_content")

        # Enrol in ai_ml_core and ask a covered course question
        self.assertEqual(sc.post("/api/courses/ai_ml_core/enroll", headers=s_hdr).status_code, 201)
        ok_res = sc.post("/api/assistant/ask", headers=s_hdr, json={
            "question": "Why is NumPy ndarray faster than standard Python lists?",
            "course_id": "ai_ml_core",
        })
        self.assertEqual(ok_res.status_code, 200)
        ok_data = ok_res.get_json()
        self.assertTrue(ok_data["grounded"])
        self.assertTrue(ok_data["can_answer"])
        self.assertIn("AI-Assisted", ok_data["ai_label"])
        self.assertGreater(len(ok_data["citations"]), 0)
        self.assertEqual(ok_data["citations"][0]["course_id"], "ai_ml_core")

        # Out-of-syllabus question triggers bounded refusal instead of hallucinating
        ref_res = sc.post("/api/assistant/ask", headers=s_hdr, json={
            "question": "What is the recipe for medieval sourdough bread?",
            "course_id": "ai_ml_core",
        })
        self.assertEqual(ref_res.status_code, 200)
        ref_data = ref_res.get_json()
        self.assertFalse(ref_data["grounded"])
        self.assertFalse(ref_data["can_answer"])
        self.assertEqual(ref_data["mode"], "bounded_refusal")

    def test_explainable_recommendations_dismissal_and_personalization_toggle(self):
        sc, s_hdr, _ = self._register_fresh_student("p3_rec_student@example.com")
        self.assertEqual(sc.post("/api/courses/ai_ml_core/enroll", headers=s_hdr).status_code, 201)

        # Fetch recommendations with explicit goal
        rec_res = sc.get("/api/recommendations?course_id=ai_ml_core&goal_topic=probability", headers=s_hdr)
        self.assertEqual(rec_res.status_code, 200)
        rec_data = rec_res.get_json()
        self.assertTrue(rec_data["personalization_active"])
        self.assertGreater(len(rec_data["recommendations"]), 0)
        top_rec = rec_data["recommendations"][0]
        self.assertIn("AI-Assisted", top_rec["ai_label"])
        self.assertIn("probability", top_rec["reason"].lower())

        # Dismiss top recommendation and verify it is excluded
        d_res = sc.post("/api/recommendations/dismiss", headers=s_hdr, json={
            "resource_id": top_rec["resource_id"],
            "course_id": "ai_ml_core",
            "reason": "Already familiar",
        })
        self.assertEqual(d_res.status_code, 200)

        after_d = sc.get("/api/recommendations?course_id=ai_ml_core&goal_topic=probability", headers=s_hdr).get_json()
        ids_after = [r["resource_id"] for r in after_d["recommendations"]]
        self.assertNotIn(top_rec["resource_id"], ids_after)
        self.assertGreaterEqual(after_d["dismissed_count"], 1)

        # Restore dismissals
        rst_res = sc.post("/api/recommendations/reset-dismissals", headers=s_hdr, json={"course_id": "ai_ml_core"})
        self.assertEqual(rst_res.status_code, 200)
        self.assertGreaterEqual(rst_res.get_json()["restored_count"], 1)

        # Disable optional personalisation -> recommendations pause, core course content stays 200
        sc.patch("/api/auth/privacy-settings", headers=s_hdr, json={"personalization_enabled": False})
        paused = sc.get("/api/recommendations?course_id=ai_ml_core", headers=s_hdr).get_json()
        self.assertFalse(paused["personalization_active"])
        self.assertEqual(paused["recommendations"], [])
        self.assertEqual(sc.get("/api/courses/ai_ml_core/content", headers=s_hdr).status_code, 200)

    def test_reporting_and_educator_review_queue_with_overrides(self):
        sc, s_hdr, _ = self._register_fresh_student("p3_rep_student@example.com")
        ec, e_hdr, _ = self._login("educator@autolearn.local", "EducatorDemo@2026")
        ac, a_hdr, _ = self._login("admin@autolearn.local", "AdminDemo@2026")

        self.assertEqual(sc.post("/api/courses/ai_ml_core/enroll", headers=s_hdr).status_code, 201)
        content = sc.get("/api/courses/ai_ml_core/content", headers=s_hdr).get_json()
        quiz_id = content["quizzes"][0]["quiz_id"]
        quiz = sc.get(f"/api/courses/ai_ml_core/quizzes/{quiz_id}", headers=s_hdr).get_json()["quiz"]
        question_id = quiz["questions"][0]["question_id"]

        # Student submits a report on a quiz explanation
        rep_res = sc.post("/api/reports", headers=s_hdr, json={
            "course_id": "ai_ml_core",
            "target_type": "quiz_explanation",
            "target_id": question_id,
            "question_or_prompt": quiz["questions"][0]["question_text"],
            "ai_output_snapshot": "Original brief explanation",
            "issue_category": "unclear_explanation",
            "reporter_comment": "Needs a clearer formula example.",
        })
        self.assertEqual(rep_res.status_code, 201)
        report_id = rep_res.get_json()["report"]["report_id"]

        # Student sees own report, but cannot open Educator review queue
        my_reps = sc.get("/api/reports/my", headers=s_hdr).get_json()["reports"]
        self.assertEqual(len(my_reps), 1)
        self.assertEqual(sc.get("/api/educator/review-queue", headers=s_hdr).status_code, 403)

        # Unassigned second educator cannot resolve this course's report
        ac.post("/api/admin/users", headers=a_hdr, json={
            "email": "p3_other_edu@autolearn.local",
            "password": "OtherEdu@2026",
            "display_name": "Unassigned Educator",
            "role": "educator",
        })
        ec2, e2_hdr, _ = self._login("p3_other_edu@autolearn.local", "OtherEdu@2026")
        self.assertEqual(
            ec2.post(f"/api/educator/review-queue/{report_id}/resolve", headers=e2_hdr, json={
                "status": "resolved",
                "educator_correction": "Unauthorized edit",
            }).status_code,
            403,
        )

        # Assigned educator sees report in queue and resolves it with override applied
        rq = ec.get("/api/educator/review-queue", headers=e_hdr).get_json()
        self.assertTrue(any(r["report_id"] == report_id for r in rq["reports"]))

        corrected_expl = "Verified Educator Explanation: Vectorized NumPy broadcasting avoids Python loop overhead."
        res_ok = ec.post(f"/api/educator/review-queue/{report_id}/resolve", headers=e_hdr, json={
            "status": "resolved",
            "educator_correction": corrected_expl,
            "educator_notes": "Updated explanation with clearer wording.",
            "apply_override": True,
        })
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.get_json()["report"]["status"], "resolved")

        # Student sees educator's correction in /api/reports/my
        updated_my = sc.get("/api/reports/my", headers=s_hdr).get_json()["reports"]
        self.assertEqual(updated_my[0]["educator_correction"], corrected_expl)

        # Course quiz question explanation in DB reflects the authoritative override
        edu_quiz = ec.get(f"/api/courses/ai_ml_core/quizzes/{quiz_id}", headers=e_hdr).get_json()["quiz"]
        updated_q = next(q for q in edu_quiz["questions"] if q["question_id"] == question_id)
        self.assertEqual(updated_q["explanation"], corrected_expl)

        # Course-grounded assistant picks up the educator verified override
        qa_override = sc.post("/api/assistant/ask", headers=s_hdr, json={
            "question": "Explain vectorized NumPy broadcasting and Python loop overhead",
            "course_id": "ai_ml_core",
        }).get_json()
        self.assertTrue(qa_override["grounded"])
        self.assertTrue(any(c["resource_type"] == "educator_override" for c in qa_override["citations"]))


if __name__ == "__main__":
    unittest.main()
