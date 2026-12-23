import contextlib
import http.server
import io
import json
import logging
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import gemini  # noqa: E402

SENTINEL = "synthetic-key-sentinel-7f3a9c"


class FakeTransport:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append((method, url, dict(headers), data, timeout))
        return self.answers.pop(0)


class KeyFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "keys.env")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("# synthetic\nOTHER_KEY=nothing\n"
                    f"export TEST_KEY=\"{SENTINEL}\"\n"
                    f"PLAIN_KEY={SENTINEL} # note\n")

    def test_reads_export_and_quotes(self):
        self.assertEqual(gemini.load_key(self.path, "TEST_KEY"), SENTINEL)
        self.assertEqual(gemini.load_key(self.path, "PLAIN_KEY"), SENTINEL)

    def test_missing_names_variable_and_file_only(self):
        with self.assertRaises(gemini.GeminiError) as ctx:
            gemini.load_key(self.path, "ABSENT_KEY")
        msg = str(ctx.exception)
        self.assertIn("ABSENT_KEY", msg)
        self.assertIn(self.path, msg)
        self.assertNotIn(SENTINEL, msg)

    def test_unreadable_file(self):
        with self.assertRaises(gemini.GeminiError) as ctx:
            gemini.load_key(os.path.join(self.tmp.name, "none.env"), "TEST_KEY")
        self.assertNotIn(SENTINEL, str(ctx.exception))

    def test_no_defaults(self):
        for args in ((None, "TEST_KEY"), (self.path, None), (self.path, "")):
            with self.assertRaises(gemini.GeminiError):
                gemini.load_key(*args)


class Requests(unittest.TestCase):
    def setUp(self):
        self.waits = []
        self.out, self.err, self.log = io.StringIO(), io.StringIO(), io.StringIO()
        handler = logging.StreamHandler(self.log)
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)

    def call(self, fn, *args):
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            return fn(*args)

    def assert_quiet(self, *texts):
        for t in (self.out.getvalue(), self.err.getvalue(), self.log.getvalue(), *texts):
            self.assertNotIn(SENTINEL, t)

    def test_header_and_success(self):
        t = FakeTransport([(200, b'{"ok": true}')])
        got = self.call(gemini.post, "https://example.invalid/x", {"a": 1}, SENTINEL, t, self.waits.append)
        self.assertEqual(got, {"ok": True})
        method, _, headers, data, timeout = t.calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(headers["x-goog-api-key"], SENTINEL)
        self.assertEqual(json.loads(data), {"a": 1})
        self.assertTrue(timeout > 0)
        self.assertNotIn(SENTINEL, "https://example.invalid/x")
        self.assert_quiet()

    def test_429_retries_then_fails(self):
        body = ('{"error": "quota", "echo": "' + SENTINEL + '"}').encode()
        t = FakeTransport([(429, body)] * 3)
        with self.assertRaises(gemini.GeminiError) as ctx:
            self.call(gemini.get, "https://example.invalid/v", SENTINEL, t, self.waits.append)
        self.assertEqual(self.waits, [20, 60])
        self.assertEqual(len(t.calls), 3)
        self.assertEqual(ctx.exception.status, 429)
        self.assertIn("429", str(ctx.exception))
        self.assert_quiet(str(ctx.exception), repr(ctx.exception.args))

    def test_503_then_success(self):
        t = FakeTransport([(503, b"busy"), (200, b"{}")])
        self.assertEqual(self.call(gemini.get, "https://example.invalid/v", SENTINEL, t, self.waits.append), {})
        self.assertEqual(self.waits, [20])

    def test_other_error_carries_status_and_short_body(self):
        t = FakeTransport([(400, b"x" * 1000 + SENTINEL.encode())])
        with self.assertRaises(gemini.GeminiError) as ctx:
            self.call(gemini.post, "https://example.invalid/x", {}, SENTINEL, t, self.waits.append)
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("HTTP 400", str(ctx.exception))
        self.assertLessEqual(len(str(ctx.exception)), 320)
        self.assertEqual(self.waits, [])
        self.assert_quiet(str(ctx.exception))

    def test_no_retry_sends_once(self):
        t = FakeTransport([(503, b"busy"), (200, b"{}")])
        with self.assertRaises(gemini.GeminiError) as ctx:
            self.call(gemini.post, "https://example.invalid/x", {}, SENTINEL, t, self.waits.append,
                      gemini.TIMEOUT_S, False)
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(len(t.calls), 1)
        self.assertEqual(self.waits, [])

    def test_redirect_fails_and_the_key_goes_nowhere_else(self):
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self):
                hits.append((self.path, self.headers.get("x-goog-api-key")))
                if self.path == "/start":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/elsewhere")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"{}")
            do_GET = do_POST = _answer

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/start"
        with mock.patch.dict(os.environ, {"no_proxy": "*", "NO_PROXY": "*"}):
            with self.assertRaises(gemini.GeminiError) as ctx:
                self.call(gemini.post, url, {"a": 1}, SENTINEL, None, self.waits.append)
        self.assertEqual(ctx.exception.status, 302)
        self.assertIn("redirect", str(ctx.exception))
        self.assertEqual([p for p, _ in hits], ["/start"])
        self.assert_quiet(str(ctx.exception))

    def test_echoed_key_is_masked(self):
        t = FakeTransport([(403, ("bad key " + SENTINEL).encode())])
        with self.assertRaises(gemini.GeminiError) as ctx:
            self.call(gemini.get, "https://example.invalid/v", SENTINEL, t, self.waits.append)
        self.assertIn("[key]", str(ctx.exception))
        self.assert_quiet(str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
