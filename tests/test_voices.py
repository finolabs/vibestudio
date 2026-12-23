import contextlib
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(PLUGIN, "data")
FIXTURES = os.path.join(PLUGIN, "tests", "fixtures", "voices")
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import catalogue  # noqa: E402
import voices  # noqa: E402

SENTINEL = "synthetic-key-sentinel-2b8e41"


def fixture(name):
    with open(os.path.join(FIXTURES, name), "rb") as f:
        return f.read()


class Library:
    """Answers like the recorded voice library: page 1, then page 2 for its token."""

    def __init__(self):
        self.urls = []

    def __call__(self, method, url, headers, data, timeout):
        self.urls.append(url)
        assert method == "GET" and headers["x-goog-api-key"] == SENTINEL
        return 200, fixture("page-2.json" if "pageToken=page-2-token" in url else "page-1.json")


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.keys = os.path.join(self.tmp.name, "keys.env")
        with open(self.keys, "w", encoding="utf-8") as f:
            f.write(f"TEST_FREE_KEY={SENTINEL}\n")

    def run_main(self, *args, transport=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = voices.main(list(args), transport=transport, wait=lambda s: None,
                               today=datetime.date(2026, 12, 5))
        return code, out.getvalue(), err.getvalue()

    def test_paging_filter_and_date(self):
        lib = Library()
        path = os.path.join(self.tmp.name, "voices.json")
        code, out, err = self.run_main("snapshot", "--key-file", self.keys, "--key-name", "TEST_FREE_KEY",
                                       "--language", "vi", "--out", path, transport=lib)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(lib.urls), 2)
        with open(path, encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["fetched"], "2026-12-05")
        self.assertEqual((snap["version"], snap["provider"], snap["language"]), (1, "gemini", "vi"))
        self.assertEqual([v["id"] for v in snap["voices"]], ["fixture-alpha", "fixture-gamma"])
        self.assertEqual(snap["voices"][0], {
            "id": "fixture-alpha", "display_name": "Fixture Alpha", "persona": "Adviser", "use": "Customer support",
            "gender": "FEMALE", "pitch": "MEDIUM", "description": "A calm adviser in her thirties.",
            "accent": "Vietnamese"})
        for text in (out, err, json.dumps(snap)):
            self.assertNotIn(SENTINEL, text)
        problems = []
        catalogue.check_voices(snap, problems)
        self.assertEqual(problems, [])

        code, out, _ = self.run_main("list", "--snapshot", path, "--gender", "male")
        self.assertEqual(code, 0)
        self.assertIn("fixture-gamma", out)
        self.assertNotIn("fixture-alpha", out)

    def test_language_tags(self):
        self.assertTrue(voices.language_matches(["vi-VN"], "vi"))
        self.assertFalse(voices.language_matches(["vi-VN"], "en"))
        self.assertFalse(voices.language_matches(["vi"], "vi-VN"))


GOOD_ROW = {"provider": "gemini", "voice": "fixture-alpha", "model": "fixture-model", "language": "vi",
            "accent_asked": "none", "heard": "even, slow, northern vowels", "weak_at": [],
            "by": "listener", "date": "2026-12-05"}


class Catalogue(unittest.TestCase):
    def test_shipped_empty_snapshot(self):
        with open(os.path.join(DATA, "voices.json"), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual((snap["voices"], snap["fetched"]), ([], None))
        merged = catalogue.load()
        self.assertEqual(merged["voices"], [])
        proc = subprocess.run([sys.executable, os.path.join(PLUGIN, "scripts", "catalogue.py"), "validate"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def overlay_problems(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "overlay.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"voice_observations": rows}, f)
            try:
                return catalogue.load(overlay_path=path), []
            except catalogue.CatalogueError as exc:
                return None, exc.problems

    def test_good_rows(self):
        tested = dict(GOOD_ROW, weak_at=["shouting"])
        merged, problems = self.overlay_problems([GOOD_ROW, tested])
        self.assertEqual(problems, [])
        self.assertEqual(len(merged["voice_observations"]), 2)

    def test_bad_rows(self):
        missing = {k: v for k, v in GOOD_ROW.items() if k != "heard"}
        _, problems = self.overlay_problems([missing, dict(GOOD_ROW, weak_at="shouting"),
                                             dict(GOOD_ROW, date="05/12/2026"), dict(GOOD_ROW, voice="")])
        for text in ("voice_observations 0: must hold exactly", "voice_observations 1: 'weak_at'",
                     "voice_observations 2: 'date'", "voice_observations 3: 'voice'"):
            self.assertTrue(any(text in p for p in problems), (text, problems))

    def test_bad_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("styles.json", "sounds.json"):
                shutil.copy(os.path.join(DATA, name), tmp)
            with open(os.path.join(tmp, "voices.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 1, "provider": "gemini", "fetched": "2026-12-05", "language": "vi",
                           "voices": [{"id": "fixture-alpha"}]}, f)
            with self.assertRaises(catalogue.CatalogueError) as ctx:
                catalogue.load(tmp)
        self.assertTrue(any("voice 0: must hold exactly" in p for p in ctx.exception.problems))


if __name__ == "__main__":
    unittest.main()
