"""Shared Gemini API access for the vibestudio scripts: read a key, send requests with retries.
A request carries the key and never follows a redirect.

The key value is never printed, logged or put in an exception message. Callers name both the
key file and the variable; there is no default for either.
"""
import json
import re
import time
import urllib.error
import urllib.request

TIMEOUT_S = 180
RETRY_STATUSES = (429, 503)
WAITS_S = (20, 60)  # between the 3 tries
BODY_CHARS = 300
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class GeminiError(Exception):
    """A failed call or an unreadable key. `status` is the HTTP status, or None."""

    def __init__(self, message, status=None):
        self.status = status
        super().__init__(message)


def load_key(key_file, key_name):
    """Return the value of `key_name` from a dotenv-style file (`export` and quotes allowed)."""
    if not key_file or not key_name:
        raise GeminiError("both a key file and a key name are needed")
    if not NAME_RE.match(key_name):
        raise GeminiError(f"key name {key_name!r} is not a variable name")
    line_re = re.compile(r"^\s*(?:export\s+)?" + re.escape(key_name) + r"\s*=\s*(.*?)\s*$")
    try:
        with open(key_file, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError):
        raise GeminiError(f"cannot read the key file {key_file}") from None
    for line in lines:
        m = line_re.match(line)
        if not m:
            continue
        value = m.group(1)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        if value:
            return value
    raise GeminiError(f"{key_name} is not set in {key_file}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A request carries the key, so a redirect is never followed: the 3xx comes back as the answer."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _urllib_transport(method, url, headers, data, timeout):
    """Send one request; return (status, body bytes). Network failures raise GeminiError."""
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise GeminiError(f"network error: {type(reason).__name__}") from None


def _send(method, url, body, key, transport, wait, timeout=TIMEOUT_S, retry=True):
    if not key:
        raise GeminiError("no key given")
    transport = transport or _urllib_transport
    headers = {"x-goog-api-key": key}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    tries = len(WAITS_S) + 1 if retry else 1
    for attempt in range(tries):
        status, raw = transport(method, url, headers, data, timeout)
        if 200 <= status < 300:
            try:
                return json.loads(raw.decode("utf-8"))
            except ValueError:
                raise GeminiError(f"HTTP {status}: the answer is not JSON", status) from None
        if 300 <= status < 400:
            raise GeminiError(f"HTTP {status}: a redirect, not followed with the key", status)
        text = raw.decode("utf-8", "replace").replace(key, "[key]")[:BODY_CHARS]
        if status in RETRY_STATUSES and attempt < tries - 1:
            wait(WAITS_S[attempt])
            continue
        if status in RETRY_STATUSES:
            raise GeminiError(f"HTTP {status} after {tries} tries: {text}", status)
        raise GeminiError(f"HTTP {status}: {text}", status)


def post(url, body, key, transport=None, wait=time.sleep, timeout=TIMEOUT_S, retry=True):
    """POST `body` as JSON; return the decoded answer. A whole-film read needs a longer `timeout`.
    `retry=False` sends it once: a paid call is never repeated by itself."""
    return _send("POST", url, body, key, transport, wait, timeout, retry)


def get(url, key, transport=None, wait=time.sleep):
    """GET `url`; return the decoded answer."""
    return _send("GET", url, None, key, transport, wait)
