import json
import os
from unittest import TestCase
from unittest.mock import patch
import tempfile

from app.lemmatizers import default_lemmatizers, load_lemmatizers

ENTRY = {
    "title": "Custom", "uri": "http://example.org/api/", "provider": "Me",
    "bibtex": "@misc{x}", "apa": "X. (2026).", "ui": "http://example.org/ui",
}


class TestLemmatizersConfig(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _write(self, path, content):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def _env(self, **kw):
        env = {k: v for k, v in os.environ.items() if k != "PYRRHA_LEMMATIZERS_FILE"}
        env.update(kw)
        return patch.dict(os.environ, env, clear=True)

    def test_default_file_is_used(self):
        with self._env():
            titles = [s.title for s in default_lemmatizers(self.tmp.name)]
        self.assertIn("Latin", titles)

    def test_instance_file_overrides_default(self):
        self._write(os.path.join(self.tmp.name, "instance", "lemmatizers.json"), [ENTRY])
        with self._env():
            self.assertEqual([s.title for s in default_lemmatizers(self.tmp.name)], ["Custom"])

    def test_env_var_wins_over_instance_file(self):
        self._write(os.path.join(self.tmp.name, "instance", "lemmatizers.json"), [ENTRY])
        other = self._write(os.path.join(self.tmp.name, "other.json"), [dict(ENTRY, title="Env")])
        with self._env(PYRRHA_LEMMATIZERS_FILE=other):
            self.assertEqual([s.title for s in default_lemmatizers(self.tmp.name)], ["Env"])

    def test_env_var_missing_file_is_an_error(self):
        with self._env(PYRRHA_LEMMATIZERS_FILE=os.path.join(self.tmp.name, "nope.json")):
            with self.assertRaises(ValueError):
                default_lemmatizers(self.tmp.name)

    def test_malformed_json(self):
        path = self._write(os.path.join(self.tmp.name, "bad.json"), "{not json")
        with self.assertRaises(ValueError):
            load_lemmatizers(path)

    def test_not_a_list(self):
        path = self._write(os.path.join(self.tmp.name, "obj.json"), ENTRY)
        with self.assertRaises(ValueError):
            load_lemmatizers(path)

    def test_unknown_or_missing_field(self):
        path = self._write(os.path.join(self.tmp.name, "f.json"), [dict(ENTRY, bogus=1)])
        with self.assertRaises(ValueError):
            load_lemmatizers(path)
