import os
import tempfile
from unittest.mock import patch

from config import SQLiteTestConfig, PostgreSQLTestConfig
from tests.test_requesting.base import TestBase


class TestCustomDir(TestBase):
    """Instance-specific templates/static files are loaded from CUSTOM_DIR."""

    def create_app(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = self._tmp.name
        os.makedirs(os.path.join(root, "templates", "main"))
        os.makedirs(os.path.join(root, "static", "images"))
        with open(os.path.join(root, "templates", "main", "index.html"), "w") as f:
            f.write("{% extends 'layouts/base.html' %}{% block content %}CUSTOM-HOME"
                    "{{ url_for('custom_static', filename='images/logo.txt') }}{% endblock %}")
        with open(os.path.join(root, "static", "custom.css"), "w") as f:
            f.write("body{color:red}")
        with open(os.path.join(root, "static", "images", "logo.txt"), "w") as f:
            f.write("logo")
        for cls in (SQLiteTestConfig, PostgreSQLTestConfig):
            p = patch.object(cls, "CUSTOM_DIR", root)
            p.start()
            self.addCleanup(p.stop)
        return super().create_app()

    def test_template_override_and_css(self):
        html = self.app.test_client().get("/").get_data(as_text=True)
        self.assertIn("CUSTOM-HOME", html)
        self.assertIn("/custom-static/images/logo.txt", html)
        self.assertIn("/custom-static/custom.css", html)

    def test_custom_static_served(self):
        r = self.client.get("/custom-static/images/logo.txt")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_data(as_text=True), "logo")
        self.assertEqual(self.client.get("/custom-static/../config.py").status_code, 404)


class TestNoCustomDir(TestBase):
    def create_app(self):
        for cls in (SQLiteTestConfig, PostgreSQLTestConfig):
            p = patch.object(cls, "CUSTOM_DIR", "/nonexistent/custom")
            p.start()
            self.addCleanup(p.stop)
        return super().create_app()

    def test_defaults_unchanged(self):
        html = self.app.test_client().get("/").get_data(as_text=True)
        self.assertIn("Welcome to Pyrrha", html)
        self.assertNotIn("custom.css", html)
        self.assertEqual(self.client.get("/custom-static/custom.css").status_code, 404)
