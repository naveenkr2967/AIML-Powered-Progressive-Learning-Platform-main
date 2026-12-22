"""
Phase 2 Unit & API Integration Tests:
1. Course Catalog & Student Enrolment (including draft & access guards)
2. Educator Course Creation & Assignment RBAC
3. Course Resource CRUD, Metadata Validation & Student Completion
4. Quiz Creation, Answer Concealment, Deterministic Scoring, Explanations & BKT Logging
5. Student & Educator Course-Level Progress Summaries
"""

import os
import sys
import tempfile
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

temp_db_fd, temp_db_path = tempfile.mkstemp(suffix="_phase2_test.db")
os.close(temp_db_fd)
_import_orig_db_env = os.environ.get("LEARNING_DB_PATH")
os.environ["LEARNING_DB_PATH"] = temp_db_path

from app import app
if _import_orig_db_env is None:
    os.environ.pop("LEARNING_DB_PATH", None)
else:
    os.environ["LEARNING_DB_PATH"] = _import_orig_db_env
from services.learning_store import init_db, get_learner_events
from services.auth_service import seed_demo_users
from services.course_service import seed_default_courses


class TestCoursesPhase2(unittest.TestCase):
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
        token = res.get_json()["token"]
        return c, {"Authorization": f"Bearer {token}"}, res.get_json()["user"]

    def test_course_catalog_and_student_enrollment_flow(self):
        # Catalog lists 3 seeded courses
        cat_res = self.client.get("/api/courses")
        self.assertEqual(cat_res.status_code, 200)
        courses = cat_res.get_json()["courses"]
        self.assertGreaterEqual(len(courses), 3)
        self.assertTrue(any(c["course_id"] == "ai_ml_core" for c in courses))

        sc, s_hdr, _ = self._login("student@autolearn.local", "StudentDemo@2026")

        # Unenrolled student is blocked from course content and progress
        self.assertEqual(sc.get("/api/courses/ai_ml_core/content", headers=s_hdr).status_code, 403)
        self.assertEqual(sc.get("/api/courses/ai_ml_core/progress", headers=s_hdr).status_code, 403)

        # Student enrols
        enr_res = sc.post("/api/courses/ai_ml_core/enroll", headers=s_hdr)
        self.assertEqual(enr_res.status_code, 201)

        # Enrolled student can access content
        cnt_res = sc.get("/api/courses/ai_ml_core/content", headers=s_hdr)
        self.assertEqual(cnt_res.status_code, 200)
        self.assertGreater(len(cnt_res.get_json()["resources"]), 0)
        self.assertGreater(len(cnt_res.get_json()["quizzes"]), 0)

        # Educator cannot enrol as a student
        ec, e_hdr, _ = self._login("educator@autolearn.local", "EducatorDemo@2026")
        self.assertEqual(ec.post("/api/courses/ai_ml_core/enroll", headers=e_hdr).status_code, 403)

    def test_educator_course_resource_and_quiz_management_with_rbac(self):
        ec, e_hdr, _ = self._login("educator@autolearn.local", "EducatorDemo@2026")
        sc, s_hdr, _ = self._login("student@autolearn.local", "StudentDemo@2026")
        ac, a_hdr, _ = self._login("admin@autolearn.local", "AdminDemo@2026")

        # Student cannot create a course
        self.assertEqual(
            sc.post("/api/educator/courses", headers=s_hdr, json={
                "title": "Blocked Course",
                "description": "Students cannot create courses.",
                "topics": ["python"],
            }).status_code,
            403,
        )

        # Validation rejects invalid course
        self.assertEqual(
            ec.post("/api/educator/courses", headers=e_hdr, json={"title": "Hi", "description": "Short", "topics": []}).status_code,
            400,
        )

        # Educator creates a draft course
        c_res = ec.post("/api/educator/courses", headers=e_hdr, json={
            "title": "Responsible AI Systems",
            "description": "Fairness, transparency, privacy-by-design, and human oversight in EdTech.",
            "category": "AI Ethics",
            "topics": ["python", "model evaluation"],
            "is_published": False,
        })
        self.assertEqual(c_res.status_code, 201)
        course_id = c_res.get_json()["course"]["course_id"]

        # Draft course is hidden from student enrolment
        self.assertEqual(sc.post(f"/api/courses/{course_id}/enroll", headers=s_hdr).status_code, 404)

        # Publish the course
        pub_res = ec.patch(f"/api/educator/courses/{course_id}", headers=e_hdr, json={"is_published": True})
        self.assertEqual(pub_res.status_code, 200)
        self.assertTrue(pub_res.get_json()["course"]["is_published"])

        # Add & validate resource
        bad_res = ec.post(f"/api/educator/courses/{course_id}/resources", headers=e_hdr, json={
            "title": "Bad URL Resource",
            "topic": "python",
            "resource_type": "link",
            "external_url": "ftp://invalid-scheme",
        })
        self.assertEqual(bad_res.status_code, 400)

        r_res = ec.post(f"/api/educator/courses/{course_id}/resources", headers=e_hdr, json={
            "title": "Lesson 1: Transparency Principles",
            "topic": "model evaluation",
            "resource_type": "text",
            "difficulty": "beginner",
            "language": "English",
            "accessibility_notes": "Structured plain text with clear headings.",
            "content_body": "Explainability requires giving plain-language reasons for automated suggestions.",
        })
        self.assertEqual(r_res.status_code, 201)
        resource_id = r_res.get_json()["resource"]["resource_id"]

        # Update resource
        u_res = ec.patch(f"/api/educator/resources/{resource_id}", headers=e_hdr, json={
            "difficulty": "intermediate",
        })
        self.assertEqual(u_res.status_code, 200)
        self.assertEqual(u_res.get_json()["resource"]["difficulty"], "intermediate")

        # Create a second unassigned educator via Admin and verify isolation (403)
        ac.post("/api/admin/users", headers=a_hdr, json={
            "email": "other_edu@autolearn.local",
            "password": "OtherEdu@2026",
            "display_name": "Other Educator",
            "role": "educator",
        })
        ec2, e2_hdr, _ = self._login("other_edu@autolearn.local", "OtherEdu@2026")
        self.assertEqual(ec2.patch(f"/api/educator/courses/{course_id}", headers=e2_hdr, json={"title": "Hijack"}).status_code, 403)
        self.assertEqual(ec2.get(f"/api/educator/courses/{course_id}/summary", headers=e2_hdr).status_code, 403)

    def test_quiz_creation_answer_concealment_deterministic_grading_and_summaries(self):
        ec, e_hdr, _ = self._login("educator@autolearn.local", "EducatorDemo@2026")
        sc, s_hdr, student = self._login("student@autolearn.local", "StudentDemo@2026")

        # Create course, resource, quiz, and 2 questions
        course_id = ec.post("/api/educator/courses", headers=e_hdr, json={
            "title": "ML Evaluation Workshop",
            "description": "Hands-on practice with model evaluation metrics and low-stakes checks.",
            "topics": ["model evaluation"],
            "is_published": True,
        }).get_json()["course"]["course_id"]

        res_id = ec.post(f"/api/educator/courses/{course_id}/resources", headers=e_hdr, json={
            "title": "Precision vs Recall Notes",
            "topic": "model evaluation",
            "resource_type": "text",
            "content_body": "Precision measures positive predictive value; recall measures sensitivity.",
        }).get_json()["resource"]["resource_id"]

        quiz_id = ec.post(f"/api/educator/courses/{course_id}/quizzes", headers=e_hdr, json={
            "title": "Metrics Check",
            "topic": "model evaluation",
            "description": "Low-stakes formative check.",
        }).get_json()["quiz"]["quiz_id"]

        # Reject question whose correct_answer is not in options
        bad_q = ec.post(f"/api/educator/quizzes/{quiz_id}/questions", headers=e_hdr, json={
            "question_text": "Which metric checks false positives?",
            "options": ["Precision", "Recall"],
            "correct_answer": "Accuracy",
            "explanation": "Precision focuses on predicted positives.",
        })
        self.assertEqual(bad_q.status_code, 400)

        q1 = ec.post(f"/api/educator/quizzes/{quiz_id}/questions", headers=e_hdr, json={
            "question_text": "Which metric measures the proportion of predicted positives that are actually positive?",
            "topic": "model evaluation",
            "options": ["Precision", "Recall", "MAE", "Silhouette Score"],
            "correct_answer": "Precision",
            "explanation": "Precision = TP / (TP + FP).",
            "difficulty": 2,
        }).get_json()["question"]

        q2 = ec.post(f"/api/educator/quizzes/{quiz_id}/questions", headers=e_hdr, json={
            "question_text": "Which metric captures the fraction of actual positives identified?",
            "topic": "model evaluation",
            "options": ["Recall", "MSE", "R-squared", "Gini"],
            "correct_answer": "Recall",
            "explanation": "Recall = TP / (TP + FN).",
            "difficulty": 2,
        }).get_json()["question"]

        # Educator sees correct_answer when inspecting quiz
        edu_quiz = ec.get(f"/api/courses/{course_id}/quizzes/{quiz_id}", headers=e_hdr).get_json()["quiz"]
        self.assertIn("correct_answer", edu_quiz["questions"][0])

        # Student enrols, completes resource, fetches quiz (answer keys concealed!)
        sc.post(f"/api/courses/{course_id}/enroll", headers=s_hdr)
        sc.post(f"/api/courses/{course_id}/resources/{res_id}/complete", headers=s_hdr)

        stu_quiz = sc.get(f"/api/courses/{course_id}/quizzes/{quiz_id}", headers=s_hdr).get_json()["quiz"]
        self.assertNotIn("correct_answer", stu_quiz["questions"][0])
        self.assertNotIn("explanation", stu_quiz["questions"][0])

        # Student submits 1 correct, 1 incorrect -> deterministic 50.0%
        sub_res = sc.post(f"/api/courses/{course_id}/quizzes/{quiz_id}/submit", headers=s_hdr, json={
            "answers": {
                q1["question_id"]: "Precision",
                q2["question_id"]: "MSE",
            }
        })
        self.assertEqual(sub_res.status_code, 200)
        sub_data = sub_res.get_json()
        self.assertEqual(sub_data["scoring_method"], "deterministic_key_check")
        self.assertEqual(sub_data["correct_count"], 1)
        self.assertEqual(sub_data["total_questions"], 2)
        self.assertEqual(sub_data["score_pct"], 50.0)
        self.assertEqual(sub_data["item_results"][1]["correct_answer"], "Recall")
        self.assertIn("TP / (TP + FN)", sub_data["item_results"][1]["explanation"])

        # Verify BKT learning events were recorded for this student
        events = get_learner_events(student["user_id"], db_path=temp_db_path)
        self.assertGreaterEqual(len(events), 2)

        # Student progress summary reflects 100% resource completion + 50% quiz average
        s_prog = sc.get(f"/api/courses/{course_id}/progress", headers=s_hdr)
        self.assertEqual(s_prog.status_code, 200)
        p_data = s_prog.get_json()
        self.assertEqual(p_data["resources_completed"], 1)
        self.assertEqual(p_data["resource_completion_pct"], 100.0)
        self.assertEqual(p_data["avg_quiz_score_pct"], 50.0)
        self.assertEqual(len(p_data["topics_needing_practice"]), 1)

        # Educator course summary aggregates miss rates and student progress
        e_sum = ec.get(f"/api/educator/courses/{course_id}/summary", headers=e_hdr)
        self.assertEqual(e_sum.status_code, 200)
        es_data = e_sum.get_json()
        self.assertEqual(es_data["metrics"]["enrolled_students"], 1)
        self.assertEqual(es_data["metrics"]["total_quiz_attempts"], 1)
        self.assertEqual(es_data["frequently_missed_questions"][0]["question_id"], q2["question_id"])

        # Student cannot view Educator course summary
        self.assertEqual(sc.get(f"/api/educator/courses/{course_id}/summary", headers=s_hdr).status_code, 403)


if __name__ == "__main__":
    unittest.main()
