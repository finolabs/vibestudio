import base64
import contextlib
import datetime
import inspect
import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import two_spellings  # noqa: E402
from voice_fixtures import quiet  # noqa: E402
import audition  # noqa: E402
import voice_take  # noqa: E402

FREE = "synthetic-free-sentinel-91c2"
PAID = "synthetic-paid-sentinel-5d07"
TODAY = datetime.date(2026, 12, 5)
EXCERPT = "one two three four five six seven eight nine ten"
# Names of the provider's prebuilt voices; none may appear as a default in the plugin.
KNOWN_VOICES = ["Charon", "Kore", "Puck", "Zephyr", "Aoede", "Fenrir", "Leda", "Orus"]


def tone(freq, seconds, rate=24000):
    n = int(rate * seconds)
    return struct.pack(f"<{n}h", *(int(8000 * math.sin(2 * math.pi * freq * i / rate)) for i in range(n)))


class Fake:
    """Stands in for the network. `answers` is a list of (status, pcm or body) used in turn; the last repeats."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"url": url, "key": headers["x-goog-api-key"], "body": json.loads(data)})
        status, payload = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if status != 200:
            return status, payload
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {
            "mimeType": "audio/L16;rate=24000", "data": base64.b64encode(payload).decode()}}]}}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 25}}).encode()


SCENE = {"film_cap_usd": 1.0, "paid_agreed": True, "turns": [
    {"speaker": s, "voice": "fixture-voice-a", "model": "fixture-model", "direction": "Calm.", "text": "one line"}
    for s in ("host", "guest")]}


def candidate(letter, **over):
    c = {"letter": letter, "voice": f"fixture-voice-{letter.lower()}", "model": "fixture-model",
         "direction": f"Read as test character {letter}."}
    c.update(over)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.keys = os.path.join(self.tmp.name, "keys.env")
        with open(self.keys, "w", encoding="utf-8") as f:
            f.write(f"TEST_FREE_KEY={FREE}\nTEST_PAID_KEY={PAID}\n")
        self.out = os.path.join(self.tmp.name, "auditions")

    def plan(self, candidates=None, **over):
        p = {"film_cap_usd": 1.0, "paid_agreed": False, "speaker": "host", "excerpt": EXCERPT,
             "candidates": candidates if candidates is not None else [candidate("A"), candidate("B")]}
        p.update(over)
        return p

    def write(self, name, data):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return path

    def main(self, cmd, plan, fake, paid=False, key="TEST_FREE_KEY"):
        args = [cmd, "--plan", self.write("plan.json", plan), "--out", self.out,
                "--key-file", self.keys, "--key-name", key] + (["--paid"] if paid else [])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = audition.main(args, transport=fake, wait=lambda s: None, today=TODAY)
        for text in (out.getvalue(), err.getvalue()):
            self.assertNotIn(FREE, text)
            self.assertNotIn(PAID, text)
        return code, out.getvalue(), err.getvalue()

    def files(self, speaker="host"):
        folder = os.path.join(self.out, speaker)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


class Run(Base):
    def test_missing_voice_model_or_direction_is_refused(self):
        for field in ("voice", "model", "direction"):
            c = candidate("A")
            del c[field]
            fake = Fake([(200, tone(220, 0.5))])
            code, _, err = self.main("run", self.plan([c]), fake)
            self.assertEqual(code, 2, field)
            self.assertIn(f"'{field}' is missing", err)
            self.assertEqual(fake.calls, [])

    def test_no_default_in_code(self):
        for fn in (audition.tts, audition.run, audition.scene):
            for name, prm in inspect.signature(fn).parameters.items():
                if name in ("key", "voice", "model", "direction", "paid"):
                    self.assertIs(prm.default, inspect.Parameter.empty, (fn.__name__, name))
        for folder in ("scripts", "data"):
            for root, _, names in os.walk(os.path.join(PLUGIN, folder)):
                for n in names:
                    if n.endswith((".py", ".json")):
                        with open(os.path.join(root, n), encoding="utf-8") as f:
                            text = f.read()
                        for v in KNOWN_VOICES:
                            self.assertNotIn(f'"{v}"', text, (n, v))

    def test_letter_names_usage_and_request(self):
        fake = Fake([(200, tone(220, 1.0))])
        code, _, err = self.main("run", self.plan(), fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.files(), ["A.json", "A.mp3", "B.json", "B.mp3"])
        with open(os.path.join(self.out, "host", "B.json"), encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual((rec["voice"], rec["model"], rec["direction"]),
                         ("fixture-voice-b", "fixture-model", "Read as test character B."))
        self.assertEqual(rec["usage"]["candidatesTokenCount"], 25)
        self.assertFalse(rec["paid"])
        self.assertAlmostEqual(rec["audio_seconds"], 1.0, places=2)
        self.assertAlmostEqual(rec["estimated_cost_usd"], 0.000225, places=6)
        body = fake.calls[1]["body"]
        self.assertEqual(body["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
                         "fixture-voice-b")
        self.assertIn("fixture-model", fake.calls[1]["url"])
        self.assertTrue(body["contents"][0]["parts"][0]["text"].startswith("Read as test character B."))

    def test_never_overwrites_and_resumes(self):
        refused = Fake([(200, tone(220, 0.5)), (429, b"quota")])
        code, _, err = self.main("run", self.plan([candidate("A"), candidate("B"), candidate("C")]), refused)
        self.assertEqual(code, 3)
        self.assertIn("candidate B", err)
        self.assertEqual(self.files(), ["A.json", "A.mp3"])
        a_path = os.path.join(self.out, "host", "A.mp3")
        with open(a_path, "rb") as f:
            a_before = f.read()
        fake = Fake([(200, tone(330, 0.5))])
        code, out, err = self.main("run", self.plan([candidate("A"), candidate("B"), candidate("C")]), fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("made B, C", out)
        with open(a_path, "rb") as f:
            self.assertEqual(f.read(), a_before)
        code, out, _ = self.main("run", self.plan([candidate("A"), candidate("B"), candidate("C")]), fake)
        self.assertEqual((code, len(fake.calls)), (0, 2))
        self.assertIn("nothing new", out)

    def test_refused_free_call_never_reaches_paid_key(self):
        fake = Fake([(429, b"quota")])
        code, _, err = self.main("run", self.plan(paid_agreed=True), fake)
        self.assertEqual(code, 3)
        self.assertEqual(len(fake.calls), 3)  # the retries, all on the free key
        self.assertEqual({c["key"] for c in fake.calls}, {FREE})
        self.assertIn("No other key was tried", err)
        self.assertEqual(self.files(), [])

    def test_paid_needs_agreement_and_flag(self):
        fake = Fake([(200, tone(220, 0.5))])
        code, _, err = self.main("run", self.plan(paid_agreed=False), fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 2)
        self.assertIn("paid_agreed", err)
        self.assertEqual(fake.calls, [])
        # agreed but the key is not marked paid: a free call, recorded as free
        code, _, _ = self.main("run", self.plan([candidate("A")], paid_agreed=True), fake)
        with open(os.path.join(self.out, "host", "A.json"), encoding="utf-8") as f:
            self.assertFalse(json.load(f)["paid"])
        code, _, err = self.main("run", self.plan([candidate("B")], paid_agreed=True), fake, paid=True,
                                 key="TEST_PAID_KEY")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.calls[-1]["key"], PAID)
        with open(os.path.join(self.out, "host", "B.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["paid"])

    def test_cap_stops_a_call(self):
        os.makedirs(os.path.join(self.out, "other"))
        with open(os.path.join(self.out, "other", "A.json"), "w", encoding="utf-8") as f:
            json.dump({"paid": True, "estimated_cost_usd": 0.9995}, f)
        fake = Fake([(200, tone(220, 0.5))])
        code, _, err = self.main("run", self.plan(paid_agreed=True), fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 3)
        self.assertIn("cap", err)
        self.assertEqual(fake.calls, [])

    def test_a_paid_call_is_sent_once(self):
        for status in (429, 503):
            fake = Fake([(status, b"busy")])
            code, _, err = self.main("run", self.plan(paid_agreed=True), fake, paid=True, key="TEST_PAID_KEY")
            self.assertEqual((code, len(fake.calls)), (3, 1), err)

    def test_a_cap_that_is_not_a_finite_amount_is_refused(self):
        for cap in (float("nan"), float("inf"), -1, 10 ** 400, True, "5"):
            for cmd, plan in (("run", self.plan(paid_agreed=True)), ("scene", SCENE)):
                fake = Fake([(200, tone(220, 0.5))])
                code, _, err = self.main(cmd, dict(plan, film_cap_usd=cap, paid_agreed=True), fake, paid=True,
                                         key="TEST_PAID_KEY")
                self.assertEqual((code, fake.calls), (2, []), cap)
                self.assertIn("film_cap_usd", err)

    def test_a_record_the_cap_cannot_count_stops_before_the_call(self):
        os.makedirs(os.path.join(self.out, "other"))
        for text in ('{"paid": true, "estimated_cost_usd": NaN}', '{"paid": true, "estimated_cost_usd": -5}',
                     '{"paid": true, "estimated_cost_usd": "x"}', '{"paid": true}', '{"paid": tr'):
            with open(os.path.join(self.out, "other", "A.json"), "w", encoding="utf-8") as f:
                f.write(text)
            fake = Fake([(200, tone(220, 0.5))])
            code, _, err = self.main("run", self.plan(paid_agreed=True), fake, paid=True, key="TEST_PAID_KEY")
            self.assertEqual((code, fake.calls), (2, []), text)
            self.assertIn("A.json", err)

    def test_a_call_whose_conversion_fails_is_recorded_and_read_again(self):
        fake = Fake([(200, tone(220, 1.0))])
        plan = self.plan([candidate("A")], paid_agreed=True)
        with mock.patch.object(audition, "write_mp3", side_effect=audition.UsageError("no encoder")):
            code, _, _ = self.main("run", plan, fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 2)
        self.assertEqual(self.files(), ["A-stopped-1.json"])
        self.assertAlmostEqual(audition.spent(self.out), 0.000225, places=6)
        code, _, err = self.main("run", plan, fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.files(), ["A-stopped-1.json", "A.json", "A.mp3"])
        self.assertAlmostEqual(audition.spent(self.out), 0.00045, places=6)

    def test_an_answer_without_audio_is_still_recorded(self):
        code, _, err = self.main("run", self.plan(paid_agreed=True), Fake([(200, b"")]), paid=True,
                                 key="TEST_PAID_KEY")
        self.assertEqual(code, 2)
        self.assertIn("no audio", err)
        self.assertEqual(self.files(), ["A-stopped-1.json"])
        self.assertGreater(audition.spent(self.out), 0)

    def test_a_record_that_could_not_be_written_stops_before_the_call(self):
        folder = os.path.join(self.out, "host")
        os.makedirs(folder)
        with open(os.path.join(folder, "A.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        fake = Fake([(200, tone(220, 0.5))])
        code, _, err = self.main("run", self.plan(), fake)
        self.assertEqual((code, fake.calls), (2, []))
        self.assertIn("A.json", err)
        os.remove(os.path.join(folder, "A.json"))
        os.chmod(folder, 0o500)
        self.addCleanup(os.chmod, folder, 0o700)
        code, _, err = self.main("run", self.plan(), fake)
        self.assertEqual((code, fake.calls), (2, []), err)

    def test_a_linked_folder_below_the_output_stops_before_the_call(self):
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(elsewhere)
        with open(os.path.join(elsewhere, "Z.json"), "w", encoding="utf-8") as f:
            json.dump({"paid": True, "estimated_cost_usd": 5}, f)
        for where in ("host", "other", os.path.join("plain", "deep")):
            for paid, key in ((True, "TEST_PAID_KEY"), (False, "TEST_FREE_KEY")):
                with self.subTest(where, paid=paid):
                    shutil.rmtree(self.out, ignore_errors=True)
                    link = os.path.join(self.out, where)
                    os.makedirs(os.path.dirname(link))
                    os.symlink(elsewhere, link)
                    fake = Fake([(200, tone(220, 0.5))])
                    code, _, err = self.main("run", self.plan(paid_agreed=True), fake, paid=paid, key=key)
                    self.assertEqual((code, fake.calls), (2, []), err)
                    self.assertIn(link, err)
                    self.assertEqual(os.listdir(elsewhere), ["Z.json"])

    def test_an_output_folder_that_is_a_link_still_works(self):
        real = os.path.join(self.tmp.name, "real")
        os.makedirs(real)
        os.symlink(real, self.out)
        code, _, err = self.main("run", self.plan([candidate("A")]), Fake([(200, tone(220, 0.5))]))
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(os.path.join(real, "host"))), ["A.json", "A.mp3"])

    def test_samples_land_in_the_output_folder_the_system_finds(self):
        self.out, real, collapsed = two_spellings(self.tmp.name)
        code, _, err = self.main("run", self.plan([candidate("A")]), Fake([(200, tone(220, 0.5))]))
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(os.path.join(real, "host"))), ["A.json", "A.mp3"])
        self.assertEqual(os.listdir(collapsed), [])

    def test_price_by_date(self):
        self.assertEqual(audition.cost(10, datetime.date(2026, 12, 31)), 0.00225)
        self.assertEqual(audition.cost(10, datetime.date(2027, 1, 1)), 0.0045)

    def test_price_comes_from_the_price_file(self):
        with open(voice_take.PRICES, encoding="utf-8") as f:
            table = json.load(f)
        table["models"][audition.PRICE_MODEL] = [{"from": "2000-01-01", "in": 0.5, "out": 90.0}]
        with mock.patch.object(voice_take, "PRICES", self.write("prices.json", table)):
            self.assertEqual(audition.cost(10, TODAY), 0.0225)

    def test_no_price_stops_before_any_call(self):
        fake = Fake([(200, tone(220, 0.5))])
        with mock.patch.object(voice_take, "PRICES", os.path.join(self.tmp.name, "absent.json")):
            code, _, err = self.main("run", self.plan(), fake)
        self.assertEqual(code, 2)
        self.assertIn("price", err)
        self.assertEqual(fake.calls, [])


def ffmpeg_tone(path, freq, seconds):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", f"sine=frequency={freq}:duration={seconds}:sample_rate=24000",
                    "-codec:a", "libmp3lame", "-b:a", "192k", path],
                   stdin=subprocess.DEVNULL, check=True, capture_output=True)


class Measure(Base):
    def test_tone(self):
        host, guest = os.path.join(self.tmp.name, "host"), os.path.join(self.tmp.name, "guest")
        os.makedirs(host)
        os.makedirs(guest)
        ffmpeg_tone(os.path.join(host, "A.mp3"), 220, 2)
        ffmpeg_tone(os.path.join(guest, "A.mp3"), 330, 2)
        with open(os.path.join(host, "A.json"), "w", encoding="utf-8") as f:
            json.dump({"excerpt": "five words in this excerpt"}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audition.main(["measure", "--dir", host, "--against", guest])
        self.assertEqual(code, 0)
        self.assertIn("not scores", out.getvalue())
        with open(os.path.join(host, "measure.json"), encoding="utf-8") as f:
            m = json.load(f)
        a = m["candidates"]["A"]
        self.assertLess(abs(a["median_pitch_hz"] - 220) / 220, 0.03)
        self.assertLess(a["pitch_movement_semitones"], 0.5)
        self.assertAlmostEqual(a["words_per_second"], 5 / a["seconds"], places=2)
        self.assertLess(abs(a["words_per_second"] - 2.5), 0.15)
        self.assertLess(abs(m["against"]["median_pitch_distance_semitones"]["A"]["A"] - 7.02), 0.3)
        self.assertIn("not scores", m["note"])


    def test_a_linked_measure_file_is_refused(self):
        host, victim = os.path.join(self.tmp.name, "host"), os.path.join(self.tmp.name, "victim.txt")
        os.makedirs(host)
        ffmpeg_tone(os.path.join(host, "A.mp3"), 220, 1)
        with open(victim, "w", encoding="utf-8") as f:
            f.write("keep me")
        os.symlink(victim, os.path.join(host, "measure.json"))
        code, _, err = quiet(audition.main, ["measure", "--dir", host])
        self.assertEqual(code, 2)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("measure.json", err)
        with open(victim, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep me")

    def test_the_sample_listed_is_the_sample_opened(self):
        given, real, collapsed = two_spellings(self.tmp.name)
        ffmpeg_tone(os.path.join(real, "A.mp3"), 220, 2)
        ffmpeg_tone(os.path.join(collapsed, "A.mp3"), 330, 1)
        a = audition.measure_one(os.path.join(given, "A.mp3"))
        self.assertAlmostEqual(a["seconds"], 2, delta=0.1)
        self.assertLess(abs(a["median_pitch_hz"] - 220), 7)


class Scene(Base):
    def test_turns_joined_in_order(self):
        plan = {"film_cap_usd": 1.0, "paid_agreed": False, "turns": [
            {"speaker": "host", "voice": "fixture-voice-a", "model": "fixture-model", "direction": "Calm.",
             "text": "first line"},
            {"speaker": "guest", "voice": "fixture-voice-b", "model": "fixture-model", "direction": "Bright.",
             "text": "second line"}]}
        fake = Fake([(200, tone(220, 1.0)), (200, tone(330, 1.0))])
        code, _, err = self.main("scene", plan, fake)
        self.assertEqual(code, 0, err)
        self.assertEqual([c["body"]["contents"][0]["parts"][0]["text"] for c in fake.calls],
                         ["Calm.\nfirst line", "Bright.\nsecond line"])
        path = os.path.join(self.out, "scene.mp3")
        self.assertAlmostEqual(audition.duration(path), 2.3, delta=0.1)
        samples = audition.decode(path)
        rate = audition.PITCH_RATE
        first = audition.pitch_track(samples[int(0.2 * rate):int(0.8 * rate)])
        second = audition.pitch_track(samples[int(1.5 * rate):int(2.1 * rate)])
        self.assertLess(abs(sorted(first)[len(first) // 2] - 220), 7)
        self.assertLess(abs(sorted(second)[len(second) // 2] - 330), 10)
        with open(os.path.join(self.out, "scene.json"), encoding="utf-8") as f:
            self.assertEqual([t["speaker"] for t in json.load(f)["turns"]], ["host", "guest"])
        code, _, err = self.main("scene", plan, fake)
        self.assertEqual(code, 2)
        self.assertIn("not overwritten", err)

    def scene_records(self):
        names = sorted(os.listdir(self.out))
        with open(os.path.join(self.out, names[0]), encoding="utf-8") as f:
            return names, json.load(f)

    def test_a_scene_that_stops_keeps_the_cost_of_every_call(self):
        fake = Fake([(200, tone(220, 1.0)), (200, b"")])
        code, _, err = self.main("scene", SCENE, fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 2)
        self.assertIn("no audio", err)
        names, rec = self.scene_records()
        self.assertEqual((names, len(rec["turns"]), rec["complete"]), (["scene-stopped-1.json"], 2, False))
        self.assertGreater(audition.spent(self.out), 0.000225)

    def test_a_scene_whose_conversion_fails_is_recorded(self):
        fake = Fake([(200, tone(220, 1.0))])
        with mock.patch.object(audition, "write_mp3", side_effect=audition.UsageError("no encoder")):
            code, _, _ = self.main("scene", SCENE, fake, paid=True, key="TEST_PAID_KEY")
        self.assertEqual(code, 2)
        names, rec = self.scene_records()
        self.assertEqual((names, len(rec["turns"])), (["scene-stopped-1.json"], 2))
        self.assertAlmostEqual(audition.spent(self.out), 0.00045, places=6)

    def test_a_scene_record_already_there_stops_before_the_call(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, "scene.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        fake = Fake([(200, tone(220, 1.0))])
        code, _, err = self.main("scene", SCENE, fake)
        self.assertEqual((code, fake.calls), (2, []))
        self.assertIn("scene.json", err)

    def test_turn_without_voice_is_refused(self):
        plan = {"film_cap_usd": 1.0, "paid_agreed": False,
                "turns": [{"speaker": "host", "model": "fixture-model", "direction": "Calm.", "text": "x"}]}
        fake = Fake([(200, tone(220, 0.5))])
        code, _, err = self.main("scene", plan, fake)
        self.assertEqual(code, 2)
        self.assertIn("'voice' is missing", err)
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
