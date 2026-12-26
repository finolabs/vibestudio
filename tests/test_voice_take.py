"""voice_take.py: the directed read, casting inputs, cost. Recorded-shape answers, no network, no real key."""
import datetime
import importlib.util
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_fixtures as F  # noqa: E402

import voice_check  # noqa: E402
import voice_take  # noqa: E402

DAY = datetime.date(2026, 12, 22)
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "voice_one_take.py")


def load_tool():
    """The repo's tools/voice_one_take.py, loaded by path. Loading makes no call and reads no key."""
    spec = importlib.util.spec_from_file_location("voice_one_take", TOOL)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def no_wait(_s):
    pass


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.keys = F.write_keys(self.dir)
        self.billing = os.path.join(self.dir, "BILLING.md")
        self.take = F.make_take(os.path.join(self.dir, "take-r1"))

    def read(self, *extra, take=None, transport=None):
        transport = transport or F.Transport((200, F.tts_answer()))
        argv = ["read", take or self.take, "--key-file", self.keys, "--free-key", F.FREE_NAME,
                "--paid-key", F.PAID_NAME, "--billing", self.billing, *extra]
        code, out, err = F.quiet(voice_take.main, argv, transport=transport, wait=no_wait, today=DAY)
        return code, out, err, transport

    def rows(self):
        with open(self.billing, encoding="utf-8") as f:
            return [line for line in f if line.startswith("| 22/12/2026")]


class DirectedRead(Base):
    def test_two_chapters_write_all_six_files_and_one_billing_row(self):
        code, _, err, t = self.read()
        self.assertEqual(code, 0, err)
        self.assertEqual(len(t.calls), 1, "the whole script goes in one call")
        backend = F.StubWhisper(F.HEARD)
        code, out, err = F.quiet(voice_check.main, ["align", self.take, "--language", "vi"], backend=backend)
        self.assertEqual(code, 0, err)
        for name in ("full.mp3", "words.json", "chapters.json", "heard.json", "usage.json", "script-read.md"):
            self.assertTrue(os.path.getsize(os.path.join(self.take, name)) > 0, name)
        self.assertEqual(len(self.rows()), 1)
        with open(os.path.join(self.take, "words.json"), encoding="utf-8") as f:
            words = json.load(f)
        self.assertEqual(list(words), ["01", "02"])
        self.assertEqual([w[2] for w in words["01"]], "Bạn có ý tưởng hay.".split())
        self.assertEqual(len(words["02"]), 11)
        with open(os.path.join(self.take, "chapters.json"), encoding="utf-8") as f:
            ch = json.load(f)
        self.assertEqual(ch["01"][0], 0.0)
        self.assertTrue(1.2 < ch["02"][0] < 2.0, ch)  # in the pause before chapter 02

    def test_one_direction_per_chapter_in_speech_metadata(self):
        _, _, _, t = self.read("--say", self._pron())
        parts = t.calls[0]["body"]["contents"][0]["parts"]
        self.assertEqual(len(parts), 2)
        self.assertTrue(parts[0]["speech_metadata"]["style"].endswith("here: curious"))
        self.assertTrue(parts[1]["speech_metadata"]["style"].endswith("here: playful"))
        for p in parts:
            style = p["speech_metadata"]["style"]
            self.assertIn("southern", style)
            self.assertIn("male", style)
            self.assertIn("warm and lively", style)
        self.assertIn("ý tuởng", parts[0]["text"])  # the pronunciation file changed what is sent
        voice = t.calls[0]["body"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]
        self.assertEqual(voice["voiceName"], "VoiceA")
        self.assertIn("gemini-3.8-flash-tts", t.calls[0]["url"])
        self.assertEqual(t.calls[0]["timeout"], voice_take.READ_TIMEOUT_S)

    def _pron(self):
        path = os.path.join(self.dir, "pron.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# written=said\ný tưởng=ý tuởng\n")
        return path

    def test_missing_chapter_direction_is_named(self):
        d = dict(F.DIRECTIONS, chapters={"01": "curious"})
        take = F.make_take(os.path.join(self.dir, "take-x"), d)
        code, _, err, t = self.read(take=take)
        self.assertEqual(code, 2)
        self.assertIn("02", err)
        self.assertEqual(t.calls, [])

    def test_sample_reads_one_line_into_a_new_small_take(self):
        out = os.path.join(self.dir, "sample-a")
        argv = ["sample", out, "--directions", os.path.join(self.take, "directions.json"), "--chapter", "02",
                "--text", "Tôi bán hàng mỗi ngày.", "--key-file", self.keys, "--free-key", F.FREE_NAME,
                "--billing", self.billing]
        t = F.Transport((200, F.tts_answer(F.pcm([(1.0, True)]))))
        code, _, err = F.quiet(voice_take.main, argv, transport=t, wait=no_wait, today=DAY)
        self.assertEqual(code, 0, err)
        parts = t.calls[0]["body"]["contents"][0]["parts"]
        self.assertEqual(len(parts), 1)
        self.assertTrue(parts[0]["speech_metadata"]["style"].endswith("here: playful"))
        self.assertEqual(voice_take.read_rows(out), [("02", "Tôi bán hàng mỗi ngày.")])
        self.assertTrue(os.path.exists(os.path.join(out, "full.mp3")))
        with open(os.path.join(out, "usage.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["key"], "free")
        self.assertEqual(len(self.rows()), 1)

    def test_sample_refuses_the_paid_key(self):
        argv = ["sample", os.path.join(self.dir, "s"), "--directions", os.path.join(self.take, "directions.json"),
                "--chapter", "01", "--text", "Một câu.", "--key-file", self.keys, "--paid", "--paid-key",
                F.PAID_NAME, "--billing", self.billing]
        t = F.Transport()
        code, _, err = F.quiet(voice_take.main, argv, transport=t, wait=no_wait, today=DAY)
        self.assertEqual(code, 2)
        self.assertIn("free key only", err)
        self.assertEqual(t.calls, [])


class CastingInputs(Base):
    def check_missing(self, field):
        d = {k: v for k, v in F.DIRECTIONS.items() if k != field}
        take = F.make_take(os.path.join(self.dir, "take-" + field), d)
        code, _, err, t = self.read(take=take)
        self.assertEqual(code, 2)
        self.assertIn(f"no {field} given", err)
        self.assertIn(f'"{field}"', err)
        self.assertEqual(t.calls, [], "nothing is sent without the casting choice")
        self.assertFalse(os.path.exists(self.billing))

    def test_missing_voice(self):
        self.check_missing("voice")

    def test_missing_accent(self):
        self.check_missing("accent")

    def test_missing_gender_and_tone(self):
        self.check_missing("gender")
        self.check_missing("tone")

    def test_arguments_fill_and_override_the_file(self):
        d = {k: v for k, v in F.DIRECTIONS.items() if k not in ("voice", "accent")}
        take = F.make_take(os.path.join(self.dir, "take-args"), d)
        code, _, err, t = self.read("--voice", "VoiceB", "--accent", "northern", "--tone", "calm", take=take)
        self.assertEqual(code, 0, err)
        body = t.calls[0]["body"]
        self.assertEqual(body["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"], "VoiceB")
        style = body["contents"][0]["parts"][0]["speech_metadata"]["style"]
        self.assertIn("northern", style)
        self.assertIn("calm", style)
        self.assertNotIn("warm and lively", style)

    def test_no_default_voice_or_accent_in_the_scripts(self):
        for name in ("voice_take.py", "voice_check.py"):
            with open(os.path.join(F.PLUGIN, "scripts", name), encoding="utf-8") as f:
                src = f.read()
            for word in ("Charon", "Algenib", "northern", "southern", "Saigon"):
                self.assertNotIn(word, src, f"{name} holds a default: {word}")


class Links(Base):
    def victim(self):
        path = os.path.join(self.dir, "victim.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("keep me")
        return path

    def assert_kept(self, path):
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep me")

    def test_read_refuses_a_link_at_any_output(self):
        for name in ("full.raw", "full.mp3", "usage.json"):
            victim = self.victim()
            link = os.path.join(self.take, name)
            os.symlink(victim, link)
            t = F.Transport((200, F.tts_answer()))
            code, _, err, _ = self.read(transport=t)
            self.assertEqual(code, 2, name)
            self.assertIn(name, err)
            self.assertIn("link", err)
            self.assertEqual(t.calls, [], name)
            self.assert_kept(victim)
            self.assertFalse(os.path.exists(self.billing))
            os.remove(link)

    def test_read_refuses_a_link_at_the_files_it_reads(self):
        for name in ("directions.json", "script-read.md"):
            path = os.path.join(self.take, name)
            outside = os.path.join(self.dir, "outside-" + name)
            os.rename(path, outside)
            os.symlink(outside, path)
            t = F.Transport((200, F.tts_answer()))
            code, _, err, _ = self.read(transport=t)
            self.assertEqual(code, 2, name)
            self.assertIn(path, err)
            self.assertIn("link", err)
            self.assertEqual(t.calls, [], name)
            os.remove(path)
            os.rename(outside, path)

    def test_read_refuses_a_take_folder_that_is_a_link(self):
        other = F.make_take(os.path.join(self.dir, "take-other"))
        link = os.path.join(self.dir, "take-link")
        os.symlink(other, link)
        for given in (link, link + "/", link + "/.", link + "/./", os.path.join(self.dir, ".", "take-link")):
            t = F.Transport((200, F.tts_answer()))
            code, _, err, _ = self.read(take=given, transport=t)
            self.assertEqual(code, 2, given)
            self.assertIn(link, err)
            self.assertIn("link", err)
            self.assertEqual(t.calls, [], given)
            self.assertFalse(os.path.exists(os.path.join(other, "usage.json")))
            self.assertFalse(os.path.exists(self.billing))

    def test_sample_refuses_a_link_as_its_folder(self):
        out = os.path.join(self.dir, "sample-link")
        os.symlink(os.path.join(self.dir, "nowhere"), out)
        for given in (out, out + "/", out + "/.", out + "/./"):
            argv = ["sample", given, "--directions", os.path.join(self.take, "directions.json"), "--chapter", "01",
                    "--text", "Một câu.", "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
            t = F.Transport((200, F.tts_answer()))
            code, _, err = F.quiet(voice_take.main, argv, transport=t, wait=no_wait, today=DAY)
            self.assertEqual(code, 2, given)
            self.assertIn(out, err)
            self.assertEqual(t.calls, [], given)
            self.assertFalse(os.path.exists(os.path.join(self.dir, "nowhere")), given)

    def middle_link(self):
        """dir/mid -> elsewhere/sub, so dir/mid/../NAME is elsewhere/NAME to the system but dir/NAME as text."""
        os.makedirs(os.path.join(self.dir, "elsewhere", "sub"))
        os.makedirs(os.path.join(self.dir, "dir"))
        os.symlink(os.path.join(self.dir, "elsewhere", "sub"), os.path.join(self.dir, "dir", "mid"))
        return os.path.join(self.dir, "elsewhere")

    def test_read_refuses_a_take_link_behind_dot_dot_after_a_linked_middle_folder(self):
        elsewhere = self.middle_link()
        other = F.make_take(os.path.join(self.dir, "take-other"))
        os.symlink(other, os.path.join(elsewhere, "take"))
        F.make_take(os.path.join(self.dir, "dir", "take"))  # what the text spelling names: a plain folder
        t = F.Transport((200, F.tts_answer()))
        code, _, err, _ = self.read(take=os.path.join(self.dir, "dir", "mid", "..", "take"), transport=t)
        self.assertEqual(code, 2, err)
        self.assertIn(os.path.join(os.path.realpath(elsewhere), "take"), err)
        self.assertEqual(t.calls, [])
        self.assertFalse(os.path.exists(os.path.join(other, "usage.json")))
        self.assertFalse(os.path.exists(self.billing))

    def test_sample_refuses_a_link_behind_dot_dot_after_a_linked_middle_folder(self):
        elsewhere = self.middle_link()
        os.symlink(os.path.join(self.dir, "nowhere"), os.path.join(elsewhere, "out"))
        argv = ["sample", os.path.join(self.dir, "dir", "mid", "..", "out"), "--directions",
                os.path.join(self.take, "directions.json"), "--chapter", "01", "--text", "Một câu.",
                "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
        t = F.Transport((200, F.tts_answer()))
        code, _, err = F.quiet(voice_take.main, argv, transport=t, wait=no_wait, today=DAY)
        self.assertEqual(code, 2, err)
        self.assertIn("link", err)
        self.assertEqual(t.calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "nowhere")))

    def test_a_plain_take_behind_a_linked_temp_folder_and_middle_folder_is_read_where_it_really_is(self):
        elsewhere = self.middle_link()
        real = F.make_take(os.path.join(elsewhere, "take"))
        os.symlink(self.take, os.path.join(self.dir, "dir", "take"))  # an unrelated link at the text spelling
        alias = os.path.join(self.dir, "tmp-alias")  # like /tmp or /var on macOS: a link above the take
        os.symlink(self.dir, alias)
        code, _, err, _ = self.read(take=os.path.join(alias, "dir", "mid", "..", "take"))
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(os.path.join(real, "full.mp3")))
        self.assertFalse(os.path.exists(os.path.join(self.take, "usage.json")))

    def test_sample_goes_where_its_path_really_is_despite_an_entry_at_the_text_spelling(self):
        elsewhere = self.middle_link()
        os.makedirs(os.path.join(self.dir, "dir", "out"))  # unrelated: not where dir/mid/../out leads
        argv = ["sample", os.path.join(self.dir, "dir", "mid", "..", "out"), "--directions",
                os.path.join(self.take, "directions.json"), "--chapter", "01", "--text", "Một câu.",
                "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
        code, _, err = F.quiet(voice_take.main, argv, transport=F.Transport((200, F.tts_answer())),
                               wait=no_wait, today=DAY)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(os.path.join(elsewhere, "out", "full.mp3")))
        self.assertEqual(os.listdir(os.path.join(self.dir, "dir", "out")), [])

    def test_a_take_path_ending_in_dot_dot_is_refused(self):
        os.makedirs(os.path.join(self.take, "sub"))
        t = F.Transport((200, F.tts_answer()))
        code, _, err, _ = self.read(take=os.path.join(self.take, "sub", ".."), transport=t)
        self.assertEqual(code, 2)
        self.assertIn("ends in '..'", err)
        self.assertEqual(t.calls, [])

    def test_a_path_through_a_missing_folder_and_dot_dot_is_refused(self):
        before = sorted(os.listdir(self.take))
        with open(os.path.join(self.dir, "a-file"), "w", encoding="utf-8"):
            pass
        for middle in ("gone", os.path.join("gone", "sub", ".."), "a-file"):
            given = os.path.join(self.dir, middle, "..", "take-r1")
            t = F.Transport((200, F.tts_answer()))
            code, _, err, _ = self.read(take=given, transport=t)
            self.assertEqual(code, 2, given)
            self.assertIn("is not a folder", err)
            self.assertEqual(t.calls, [], given)
            self.assertEqual(sorted(os.listdir(self.take)), before)

    def test_a_sample_goes_into_a_parent_folder_that_does_not_exist_yet(self):
        os.makedirs(os.path.join(self.dir, "here"))
        out = os.path.join(self.dir, "here", "..", "new", "parent", "sample")
        argv = ["sample", out, "--directions", os.path.join(self.take, "directions.json"), "--chapter", "01",
                "--text", "Một câu.", "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
        code, _, err = F.quiet(voice_take.main, argv, transport=F.Transport((200, F.tts_answer())),
                               wait=no_wait, today=DAY)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "new", "parent", "sample", "full.mp3")))


class Cost(Base):
    def usage(self, take=None):
        with open(os.path.join(take or self.take, "usage.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_free_key_unless_paid_flag(self):
        code, _, err, t = self.read()
        self.assertEqual(code, 0, err)
        u = self.usage()
        self.assertEqual((u["key"], u["key_name"]), ("free", F.FREE_NAME))
        self.assertEqual(u["usage"], F.USAGE)
        self.assertEqual(u["finish"], "STOP")
        self.assertIn("x-goog-api-key", t.calls[0]["header_names"])
        row = self.rows()[0]
        self.assertIn("| free |", row)
        self.assertIn("120 / 700", row)
        self.assertIn("$0 |", row)

    def test_paid_flag_uses_the_paid_key_and_bills_an_estimate(self):
        code, _, err, _ = self.read("--paid")
        self.assertEqual(code, 0, err)
        u = self.usage()
        self.assertEqual((u["key"], u["key_name"]), ("paid", F.PAID_NAME))
        row = self.rows()[0]
        self.assertIn("| paid |", row)
        self.assertIn("$0.0064", row)  # 120 x 0.50 + 700 x 9.00 per 1M tokens

    def test_paid_needs_a_paid_key_name(self):
        argv = ["read", self.take, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--paid",
                "--billing", self.billing]
        t = F.Transport()
        code, _, err = F.quiet(voice_take.main, argv, transport=t, wait=no_wait, today=DAY)
        self.assertEqual(code, 2)
        self.assertIn("--paid-key", err)
        self.assertEqual(t.calls, [])

    def test_second_run_on_a_paid_take_refuses(self):
        self.assertEqual(self.read("--paid")[0], 0)
        with open(os.path.join(self.take, "full.mp3"), "rb") as f:
            before = f.read()
        code, _, err, t = self.read("--paid")
        self.assertEqual(code, 2)
        self.assertIn("paid key", err)
        self.assertIn("never overwritten", err)
        self.assertEqual(t.calls, [])
        with open(os.path.join(self.take, "full.mp3"), "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(len(self.rows()), 1)

    def test_any_take_is_kept(self):
        self.assertEqual(self.read()[0], 0)
        code, _, err, t = self.read()
        self.assertEqual(code, 2)
        self.assertIn("never overwritten", err)
        self.assertEqual(t.calls, [])

    def test_refused_call_writes_nothing(self):
        t = F.Transport((400, {"error": {"message": "bad request"}}))
        code, _, err, _ = self.read(transport=t)
        self.assertEqual(code, 2)
        self.assertIn("HTTP 400", err)
        self.assertFalse(os.path.exists(os.path.join(self.take, "usage.json")))
        self.assertFalse(os.path.exists(self.billing))

    def test_the_whole_take_read_is_sent_once(self):
        t = F.Transport((503, {"error": {"message": "busy"}}), (200, F.tts_answer()))
        code, _, err, _ = self.read("--paid", transport=t)
        self.assertEqual(code, 2)
        self.assertIn("HTTP 503", err)
        self.assertEqual(len(t.calls), 1, "a paid read is never sent again by itself")

    def test_an_answer_without_audio_is_still_recorded(self):
        answer = {"candidates": [{"content": {"parts": []}, "finishReason": "OTHER"}], "usageMetadata": F.USAGE}
        code, _, err, _ = self.read("--paid", transport=F.Transport((200, answer)))
        self.assertEqual(code, 2)
        self.assertIn("no audio", err)
        u = self.usage()
        self.assertEqual((u["key"], u["usage"]), ("paid", F.USAGE))
        self.assertEqual(len(self.rows()), 1)
        self.assertIn("| paid |", self.rows()[0])
        self.assertFalse(os.path.exists(os.path.join(self.take, "full.mp3")))

    def test_a_malformed_answer_is_still_recorded(self):
        for n, candidates in enumerate(([None], "x", {"a": 1}, 5, [[]], None)):
            take = F.make_take(os.path.join(self.dir, f"take-bad{n}"))
            answer = {"usageMetadata": F.USAGE}
            if candidates is not None:
                answer["candidates"] = candidates
            code, _, err, _ = self.read("--paid", take=take, transport=F.Transport((200, answer)))
            self.assertEqual(code, 2, candidates)
            self.assertIn("no audio", err)
            u = self.usage(take)
            self.assertEqual((u["key"], u["usage"], u["finish"]), ("paid", F.USAGE, None))
            self.assertEqual(len(self.rows()), n + 1, candidates)
            self.assertFalse(os.path.exists(os.path.join(take, "full.mp3")))

    def test_a_billing_file_that_cannot_be_written_stops_before_the_call(self):
        for path in (os.path.join(self.dir, "no-such-folder", "BILLING.md"), self.dir):
            with self.subTest(path):
                self.billing = path
                code, _, err, t = self.read("--paid")
                self.assertEqual((code, t.calls), (2, []))
                self.assertIn(path, err)
                self.assertFalse(os.path.exists(os.path.join(self.take, "usage.json")))

    def test_an_answer_with_odd_usage_is_still_recorded(self):
        for n, usage in enumerate(([1], "x", {"candidatesTokenCount": "x"})):
            take = F.make_take(os.path.join(self.dir, f"take-odd{n}"))
            code, _, err, _ = self.read("--paid", take=take, transport=F.Transport((200, {"usageMetadata": usage})))
            self.assertEqual(code, 2, err)
            self.assertEqual(self.usage(take)["key"], "paid")
            self.assertEqual(len(self.rows()), n + 1)

    def test_text_that_is_not_utf8_never_costs_the_record_or_the_billing_row(self):
        path = os.path.join(self.take, "directions.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(F.DIRECTIONS, voice="V\ud800"), f)
        code, _, err, _ = self.read()
        self.assertEqual(code, 0, err)
        with open(os.path.join(self.take, "usage.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["voice"], "V\ud800")
        self.assertEqual(len(self.rows()), 1)

    def test_unknown_price_is_said(self):
        self.assertIsNone(voice_take.cost_usd("no-such-model", F.USAGE, DAY))
        self.assertEqual(voice_take.cost_usd("gemini-3.8-flash-tts", F.USAGE, datetime.date(2027, 1, 2)), 0.0127)


class PronRules:
    """The matching cases, run against each copy of pron(). Needs Base's temp folder."""

    def pron(self, rules, module=voice_take):
        path = os.path.join(self.dir, "pron.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(rules)
        return module.pron(path)

    def rules_hold(self, module):
        say = self.pron("Nonceword=Tai-mô\nAI=ây ai\n", module)
        self.assertEqual(say("Nonceword"), "Tai-mô")
        self.assertEqual(say("Hai mươi"), "Hai mươi")
        self.assertEqual(say("ai cũng hiểu"), "ai cũng hiểu")
        self.assertEqual(say("AI"), "ây ai")
        self.assertEqual(say("Noncewordx"), "Noncewordx", "whole words only")
        say = self.pron("AI=ây ai\nNonceword=Tai-mô\n", module)
        self.assertEqual(say("Nonceword"), "Tai-mô", "file order does not matter")
        self.assertEqual(say("Hai mươi"), "Hai mươi")
        self.assertEqual(say("ai cũng hiểu"), "ai cũng hiểu")
        self.assertEqual(say("AI"), "ây ai")
        self.assertEqual(self.pron("cat=dog\ndog=fish\n", module)("cat"), "dog", "one pass: no rule sees another's output")
        self.assertEqual(self.pron("Hai=A\nHai mươi=B\n", module)("Hai mươi"), "B", "longest key first")
        self.assertEqual(self.pron("Hai=A\nHai mươi=B\n", module)("Hai"), "A")
        self.assertEqual(self.pron("Hai=A\nHai=B\n", module)("Hai"), "A", "of two equal keys the first wins")
        say = self.pron("NONCEWORDLONG=non ce uốc\ntestonlyword=test only word\n", module)
        self.assertEqual(say("noncewordlong"), "non ce uốc", "a key longer than 7 letters ignores case")
        self.assertEqual(say("Testonlyword"), "test only word", "a lower-case key ignores case")
        self.assertEqual(self.pron("ai=ây ai\n", module)("ai\u0301"), "ai\u0301", "a combining mark is a word character")
        self.assertEqual(self.pron("Nonceword=Tai\\1-mô\n", module)("Nonceword"), "Tai\\1-mô", "said text is literal")
        self.assertEqual(self.pron("=x\nNonceword=Tai-mô\n", module)("Nonceword"), "Tai-mô", "an empty key is skipped")
        self.assertEqual(self.pron("%=phần trăm\n", module)("giảm 50% rồi"), "giảm 50phần trăm rồi", "a key that is a symbol matches next to a digit")
        self.assertEqual(self.pron(".com=dot com\n", module)("example.com"), "exampledot com", "a key that starts with a symbol matches after a word")
        self.assertEqual(self.pron("# Nonceword=Tai-mô\n", module)("Nonceword"), "Nonceword", "no rules: unchanged")
        self.assertEqual(module.pron(None)("Nonceword"), "Nonceword", "no file: unchanged")

    def unicode_hold(self, module):
        say = self.pron("cá=fish\n", module)
        self.assertEqual(say("ca\u0301"), "fish", "a decomposed text matches a composed key")
        self.assertEqual(self.pron("ca\u0301=fish\n", module)("cá"), "fish", "a decomposed key matches a composed text")
        self.assertEqual(module.norm("ca\u0301", say), module.norm("cá", say), "the same words in either form")
        self.assertEqual(module.norm("ca\u0301"), module.norm("cá"), "the same words without a rule file")
        self.assertEqual(module.pron(None)("ca\u0301"), "ca\u0301", "no file: the bytes stay as they are")

    def order_hold(self, module):
        for rules in ("ai=one\nAI=two\n", "AI=two\nai=one\n"):
            say = self.pron(rules, module)
            self.assertEqual(say("AI"), "two", "at equal length an all-capital key goes before one that ignores case")
            self.assertEqual(say("ai"), "one")


class Pronunciation(PronRules, Base):
    def test_voice_take_pron(self):
        self.rules_hold(voice_take)

    def test_voice_take_pron_unicode_forms_match(self):
        self.unicode_hold(voice_take)

    def test_voice_take_pron_equal_length_capitals_first(self):
        self.order_hold(voice_take)

    def test_norm_gives_equal_words_for_script_and_heard(self):
        say = self.pron("Nonceword=Tai-mô\nAI=ây ai\n")
        self.assertEqual(voice_take.norm("Nonceword, AI cũng hiểu.", say),
                         voice_take.norm("Tai-mô ây ai cũng hiểu", say))


class ToolPronunciation(PronRules, Base):
    @unittest.skipUnless(os.path.exists(TOOL), "tools/ is not in the published plugin")
    def test_voice_one_take_pron(self):
        self.rules_hold(load_tool())


if __name__ == "__main__":
    unittest.main()
