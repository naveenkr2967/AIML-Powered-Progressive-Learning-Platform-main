"""
Phase 4 Automated Tests:
1. Web App Manifest completeness & installability metadata
2. PWA PNG app icons on disk & exact pixel dimensions
3. Versioned Service Worker cache strategy & strict no-PII / no-API caching rules
4. Offline fallback page, HTML PWA meta tags, and IndexedDB offline utility checks
5. Flask PWA static routes, cache-control headers, and API no-store preservation
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

temp_db_fd, temp_db_path = tempfile.mkstemp(suffix="_phase4_test.db")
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

FRONTEND_PUBLIC = ROOT_DIR / "frontend" / "public"
FRONTEND_SRC = ROOT_DIR / "frontend" / "src"


class TestPhase4PWA(unittest.TestCase):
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
            try:
                os.remove(temp_db_path)
            except OSError:
                pass

    def test_manifest_completeness_and_icons_on_disk(self):
        manifest_path = FRONTEND_PUBLIC / "manifest.json"
        self.assertTrue(manifest_path.is_file(), "manifest.json must exist in frontend/public")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest.get("display"), "standalone")
        self.assertEqual(manifest.get("start_url"), "/")
        self.assertEqual(manifest.get("scope"), "/")
        self.assertTrue(manifest.get("short_name"))
        self.assertTrue(manifest.get("name"))
        self.assertTrue(manifest.get("theme_color"))
        self.assertTrue(manifest.get("background_color"))

        icons = manifest.get("icons") or []
        sizes_and_purposes = {(ic.get("sizes"), ic.get("purpose", "any")) for ic in icons}
        self.assertIn(("192x192", "any"), sizes_and_purposes)
        self.assertIn(("512x512", "any"), sizes_and_purposes)
        self.assertIn(("512x512", "maskable"), sizes_and_purposes)

        for icon_entry in icons:
            rel_icon = icon_entry["src"].lstrip("/")
            icon_file = FRONTEND_PUBLIC / rel_icon
            self.assertTrue(icon_file.is_file(), f"Missing icon file: {icon_file}")
            expected_w, expected_h = [int(x) for x in icon_entry["sizes"].split("x")]
            with Image.open(icon_file) as im:
                self.assertEqual(im.size, (expected_w, expected_h))

        apple_icon = FRONTEND_PUBLIC / "icons" / "apple-touch-icon.png"
        self.assertTrue(apple_icon.is_file())
        with Image.open(apple_icon) as im:
            self.assertEqual(im.size, (180, 180))

    def test_service_worker_versioning_and_security_rules(self):
        sw_path = FRONTEND_PUBLIC / "service-worker.js"
        self.assertTrue(sw_path.is_file())
        sw_text = sw_path.read_text(encoding="utf-8")

        self.assertIn("CACHE_VERSION", sw_text)
        self.assertIn("VALID_CACHES", sw_text)
        self.assertIn("caches.delete", sw_text)
        self.assertIn("SKIP_WAITING", sw_text)
        self.assertIn("request.headers.has('Authorization')", sw_text)
        self.assertIn("url.pathname.startsWith('/api/')", sw_text)
        self.assertIn("/offline.html", sw_text)

    def test_index_html_and_offline_utilities(self):
        index_html = (FRONTEND_PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertIn("manifest.json", index_html)
        self.assertIn("apple-touch-icon.png", index_html)
        self.assertIn("viewport-fit=cover", index_html)
        self.assertIn('name="theme-color"', index_html)

        self.assertTrue((FRONTEND_PUBLIC / "offline.html").is_file())

        pwa_js = (FRONTEND_SRC / "utils" / "pwa.js").read_text(encoding="utf-8")
        self.assertIn("beforeinstallprompt", pwa_js)
        self.assertIn("applyPWAUpdate", pwa_js)
        self.assertIn("promptInstallApp", pwa_js)

        offline_store = (FRONTEND_SRC / "utils" / "offlineStore.js").read_text(encoding="utf-8")
        self.assertIn("saveCoursePackOffline", offline_store)
        self.assertIn("clearOfflineUserData", offline_store)
        self.assertIn("flushOfflineCompletions", offline_store)

    def test_flask_pwa_routes_and_cache_control_headers(self):
        client = app.test_client()

        resp_manifest = client.get("/manifest.json")
        self.assertEqual(resp_manifest.status_code, 200)
        self.assertIn("no-cache", resp_manifest.headers.get("Cache-Control", ""))
        manifest_data = json.loads(resp_manifest.data.decode("utf-8"))
        self.assertEqual(manifest_data.get("short_name"), "AutoLearn")

        resp_sw = client.get("/service-worker.js")
        self.assertEqual(resp_sw.status_code, 200)
        self.assertIn("no-cache", resp_sw.headers.get("Cache-Control", ""))
        self.assertEqual(resp_sw.headers.get("Service-Worker-Allowed"), "/")
        self.assertIn(b"APP_SHELL_CACHE", resp_sw.data)

        resp_offline = client.get("/offline.html")
        self.assertEqual(resp_offline.status_code, 200)
        self.assertIn("max-age=", resp_offline.headers.get("Cache-Control", ""))

        resp_icon = client.get("/icons/icon-192.png")
        self.assertEqual(resp_icon.status_code, 200)
        self.assertTrue(resp_icon.data.startswith(b"\x89PNG"))
        self.assertIn("max-age=", resp_icon.headers.get("Cache-Control", ""))

        # Sensitive API endpoints must ALWAYS preserve Cache-Control: no-store
        resp_api = client.get("/api/status")
        self.assertEqual(resp_api.status_code, 200)
        self.assertEqual(resp_api.headers.get("Cache-Control"), "no-store")

        resp_404 = client.get("/api/nonexistent-phase4-endpoint")
        self.assertEqual(resp_404.status_code, 404)
        self.assertEqual(resp_404.headers.get("Cache-Control"), "no-store")

        resp_json_root = client.get("/?format=json")
        self.assertEqual(resp_json_root.status_code, 200)
        root_json = resp_json_root.get_json()
        self.assertEqual(root_json.get("api_status"), "/api/status")


if __name__ == "__main__":
    unittest.main()
