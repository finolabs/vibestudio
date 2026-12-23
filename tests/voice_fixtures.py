"""Shared fixtures for the voice tests: a synthetic key file, recorded-shape answers, a two-chapter take."""
import base64
import contextlib
import io
import json
import math
import os
import struct
import sys

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))

RATE = 24000
FREE_NAME, PAID_NAME = "TEST_FREE_KEY", "TEST_PAID_KEY"

# Two chapters, one sentence each in chapter 01, two in chapter 02 (Vietnamese is content).
SCRIPT = ("Rows as read in this take.\n\n"
          "| 01 | 01 | Bạn có ý tưởng hay. |\n"
          "| 02 | 02 | Không phải bản nào cũng đẹp. Tôi bán hàng mỗi ngày. |\n")
DIRECTIONS = {"voice": "VoiceA", "model": "gemini-3.8-flash-tts", "accent": "southern", "gender": "male",
              "tone": "warm and lively", "chapters": {"01": "curious", "02": "playful"}}


def pcm(segments):
    """16-bit mono PCM: a list of (seconds, tone on)."""
    out = bytearray()
    for secs, on in segments:
        for n in range(int(secs * RATE)):
            out += struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * n / RATE)) if on else 0)
    return bytes(out)


# Speech in [0, 1.2] (chapter 01), a pause, speech in [2.0, 3.2] and [3.8, 5.0] (chapter 02).
AUDIO = pcm([(1.2, True), (0.8, False), (1.2, True), (0.6, False), (1.2, True), (0.3, False)])
USAGE = {"promptTokenCount": 120, "candidatesTokenCount": 700, "totalTokenCount": 820}


def tts_answer(audio=AUDIO):
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000",
                                                                  "data": base64.b64encode(audio).decode()}}]},
                            "finishReason": "STOP"}],
            "usageMetadata": USAGE}


def text_answer(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 40}}


class Transport:
    """Stands in for the network: hands back recorded answers in order, records each request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"url": url, "body": json.loads(data) if data else None,
                           "header_names": sorted(headers), "timeout": timeout})
        status, answer = self.answers.pop(0)
        return status, json.dumps(answer).encode()


def write_keys(folder):
    path = os.path.join(folder, "keys.env")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"{FREE_NAME}=synthetic-free\n{PAID_NAME}=synthetic-paid\n")
    return path


def make_take(folder, directions=None):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "script-read.md"), "w", encoding="utf-8") as f:
        f.write(SCRIPT)
    with open(os.path.join(folder, "directions.json"), "w", encoding="utf-8") as f:
        json.dump(DIRECTIONS if directions is None else directions, f, ensure_ascii=False)
    return folder


def quiet(fn, *a, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*a, **kw)
    return code, out.getvalue(), err.getvalue()


class StubWhisper:
    """Stands in for local Whisper. `heard` is what it hears; align times the script's words evenly
    inside each span it is given, starting 0.1 s early so the silence fix has something to move."""

    def __init__(self, heard, length=5.3):
        self.heard, self.length, self.align_calls = heard, length, []

    def duration(self, path):
        return self.length

    def transcribe(self, path):
        return [list(w) for w in self.heard]

    def align(self, path, start, end, words):
        self.align_calls.append((round(start, 2), round(end, 2), list(words)))
        speech = [(0.0, 1.2), (2.0, 3.2), (3.8, 5.0)]
        spans = [(max(a, start), min(b, end)) for a, b in speech if b > start and a < end]
        per = max(1, -(-len(words) // len(spans)))
        out = []
        for n, w in enumerate(words):
            a, b = spans[min(n // per, len(spans) - 1)]
            k, step = n % per, (b - a) / per
            out.append([a + k * step - (0.1 if k == 0 and a > 0 else 0), a + (k + 1) * step, 0.9])
        return out


# What Whisper hears: chapter 01 right; chapter 02's first sentence only differs by the accent
# ("hổng phải", "bảng"); its second sentence has a wrong word ("bàn" for "bán").
HEARD = [[0.0, 0.2, "Bạn"], [0.2, 0.4, "có"], [0.4, 0.6, "ý"], [0.6, 0.9, "tưởng"], [0.9, 1.2, "hay."],
         [2.0, 2.2, "Hổng"], [2.2, 2.4, "phải"], [2.4, 2.6, "bảng"], [2.6, 2.8, "nào"], [2.8, 3.0, "cũng"],
         [3.0, 3.2, "đẹp."], [3.8, 4.0, "Tôi"], [4.0, 4.3, "bàn"], [4.3, 4.6, "hàng"], [4.6, 4.8, "mỗi"],
         [4.8, 5.0, "ngày."]]
ACCENT = [["không phải", "hổng phải"], ["bản", "bảng"]]
