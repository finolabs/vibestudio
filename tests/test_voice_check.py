"""voice_check.py: Whisper (a stub) first, Gemini (recorded answers) on the doubtful sentences, then a person."""
import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_fixtures as F  # noqa: E402
from helpers import two_spellings  # noqa: E402

import voice_check  # noqa: E402
import voice_splice  # noqa: E402
import voice_take  # noqa: E402

DAY = datetime.date(2026, 12, 22)


def no_wait(_s):
    pass


def behind_middle_link(root, take):
    """root/dir/mid -> root/elsewhere/sub and root/elsewhere/take -> take; root/dir/take is a plain folder.

    The returned root/dir/mid/../take is the take link to the system, and the plain folder as text."""
    os.makedirs(os.path.join(root, "elsewhere", "sub"))
    os.makedirs(os.path.join(root, "dir", "take"))
    os.symlink(os.path.join(root, "elsewhere", "sub"), os.path.join(root, "dir", "mid"))
    os.symlink(take, os.path.join(root, "elsewhere", "take"))
    return os.path.join(root, "dir", "mid", "..", "take")


class Checked(unittest.TestCase):
    """A two-chapter take read with a recorded answer, then aligned with the Whisper stub."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.keys = F.write_keys(self.dir)
        self.billing = os.path.join(self.dir, "BILLING.md")
        self.take = F.make_take(os.path.join(self.dir, "take-r1"))
        self.accent = os.path.join(self.dir, "accent.json")
        with open(self.accent, "w", encoding="utf-8") as f:
            json.dump(F.ACCENT, f, ensure_ascii=False)
        argv = ["read", self.take, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
        code, _, err = F.quiet(voice_take.main, argv, transport=F.Transport((200, F.tts_answer())),
                               wait=no_wait, today=DAY)
        self.assertEqual(code, 0, err)

    def align(self, *extra, heard=F.HEARD):
        self.backend = F.StubWhisper(heard)
        return F.quiet(voice_check.main, ["align", self.take, "--language", "vi", *extra], backend=self.backend)

    def hear(self, *extra, transport):
        argv = ["hear", self.take, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--paid-key", F.PAID_NAME,
                "--model", "listen-a", "--model", "listen-b", "--billing", self.billing, *extra]
        return F.quiet(voice_check.main, argv, transport=transport, wait=no_wait, today=DAY)

    def load(self, name):
        with open(os.path.join(self.take, name), encoding="utf-8") as f:
            return json.load(f)


class Step1Whisper(Checked):
    def test_flags_the_wrong_word_and_clears_the_accent_sound(self):
        code, out, err = self.align("--accent-sounds", self.accent)
        self.assertEqual(code, 0, err)
        doubts = self.load("doubts.json")
        self.assertEqual([d["script"] for d in doubts], ["Tôi bán hàng mỗi ngày."])
        self.assertIn("bàn", doubts[0]["whisper"])
        self.assertIn("1 of 3 sentences", out)

    def test_without_the_accent_list_the_accent_sound_is_a_doubt(self):
        code, _, err = self.align()
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.load("doubts.json")), 2)

    def test_first_word_after_a_pause_starts_where_the_silence_ends(self):
        self.align()
        words = self.load("words.json")
        first = words["02"][0]
        self.assertEqual(first[2], "Không")
        # the stub put it 0.1 s inside the pause that ends near 2.0 s
        self.assertGreater(first[0], 1.95)
        self.assertLess(first[0], 2.1)
        second_sentence = words["02"][6]
        self.assertEqual(second_sentence[2], "Tôi")
        self.assertGreater(second_sentence[0], 3.75)

    def test_kept_files_are_not_redone(self):
        self.align()
        with open(os.path.join(self.take, "heard.json"), "w", encoding="utf-8") as f:
            json.dump(F.HEARD[:5], f, ensure_ascii=False)  # a person trimmed it; it stays
        self.align()
        self.assertEqual(len(self.load("heard.json")), 5)

    def test_a_collapsed_last_chapter_fails_by_name(self):
        with open(os.path.join(self.take, "chapters.json"), "w", encoding="utf-8") as f:
            json.dump({"01": [0.0, 5.3], "02": [5.3, 5.32]}, f)
        code, _, err = self.align()
        self.assertEqual(code, 2)
        self.assertIn("02", err)
        self.assertFalse(os.path.exists(os.path.join(self.take, "words.json")))

    def test_align_refuses_a_link_at_its_outputs(self):
        victim = os.path.join(self.dir, "victim.txt")
        with open(victim, "w", encoding="utf-8") as f:
            f.write("keep me")
        os.symlink(victim, os.path.join(self.take, "words.json"))
        code, _, err = self.align()
        self.assertEqual(code, 2)
        self.assertIn("words.json", err)
        self.assertEqual(self.backend.align_calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.take, "heard.json")))
        with open(victim, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep me")

    def test_align_refuses_a_take_folder_that_is_a_link(self):
        link = os.path.join(self.dir, "take-link")
        os.symlink(self.take, link)
        backend = F.StubWhisper(F.HEARD)
        for given in (link, link + "/", link + "/.", link + "/./", os.path.join(self.dir, ".", "take-link")):
            code, _, err = F.quiet(voice_check.main, ["align", given, "--language", "vi"], backend=backend)
            self.assertEqual(code, 2, given)
            self.assertIn(link, err)
            self.assertIn("link", err)
        self.assertEqual(backend.align_calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.take, "heard.json")))

    def test_align_refuses_a_take_link_behind_dot_dot_after_a_linked_middle_folder(self):
        given = behind_middle_link(self.dir, self.take)
        backend = F.StubWhisper(F.HEARD)
        code, _, err = F.quiet(voice_check.main, ["align", given, "--language", "vi"], backend=backend)
        self.assertEqual(code, 2, err)
        self.assertIn("link", err)
        self.assertEqual(backend.align_calls, [])
        for name in ("heard.json", "words.json", "doubts.json"):
            self.assertFalse(os.path.exists(os.path.join(self.take, name)), name)

    def test_align_refuses_a_playlist_in_place_of_the_sound(self):
        os.rename(os.path.join(self.take, "full.mp3"), os.path.join(self.take, "private.mp3"))
        with open(os.path.join(self.take, "full.mp3"), "w", encoding="utf-8") as f:
            f.write("ffconcat version 1.0\nfile 'private.mp3'\n")
        code, _, err = self.align()
        self.assertEqual(code, 2)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertFalse(os.path.exists(os.path.join(self.take, "heard.json")), "Whisper never opens it")

    def test_the_sound_named_is_the_sound_opened(self):
        given, real, collapsed = two_spellings(self.dir)
        for folder, segments in ((real, [(0.5, True), (1.0, False), (0.5, True)]), (collapsed, [(2.0, True)])):
            with open(os.path.join(folder, "t.raw"), "wb") as f:
                f.write(F.pcm(segments))
            voice_take.to_mp3(os.path.join(folder, "t.raw"), os.path.join(folder, "t.mp3"))
        path = os.path.join(given, "t.mp3")
        self.assertEqual(len(voice_check.silences(path)), 1)
        self.assertEqual(voice_check.clip(path, 0, 2), voice_check.clip(os.path.join(real, "t.mp3"), 0, 2))
        self.assertEqual(voice_splice.decode(path), voice_splice.decode(os.path.join(real, "t.mp3")))

    def test_edges_and_silence_parsing(self):
        log = ("silence_start: 1.2\nsilence_end: 1.6 | silence_duration: 0.4\n"
               "silence_start: 1.61\nsilence_end: 2.0 | silence_duration: 0.39\n")
        sil = voice_check.parse_silences(log)
        self.assertEqual(sil, [(1.2, 2.0)])
        times = voice_check.fix_edges([[1.9, 2.3, 0.9], [0.8, 1.5, 0.9]], sil)
        self.assertEqual(times, [[2.0, 2.3, 0.9], [0.8, 1.2, 0.9]])


class Step2Gemini(Checked):
    def test_only_the_doubtful_sentence_is_sent_cut_out_without_the_script(self):
        self.align("--accent-sounds", self.accent)
        t = F.Transport((200, F.text_answer("001: Tôi bàn hàng mỗi ngày.")))
        code, out, err = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(t.calls), 1)
        parts = t.calls[0]["body"]["contents"][0]["parts"]
        self.assertEqual(sum(1 for p in parts if "inlineData" in p), 1)
        sent = json.dumps(t.calls[0]["body"], ensure_ascii=False)
        self.assertNotIn("bán hàng", sent, "the script never goes to the listener")
        self.assertIn("southern accent", sent)
        self.assertIn("1 sentences for a person", out)
        self.assertIn("Tôi bán hàng mỗi ngày.", out)
        second = self.load("second.json")
        self.assertFalse(second[0]["agrees"])

    def test_gemini_clears_a_sentence_whisper_misheard(self):
        self.align("--accent-sounds", self.accent)
        t = F.Transport((200, F.text_answer("001: tôi bán hàng mỗi ngày")))
        code, out, _ = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual(code, 0)
        self.assertIn("0 sentences for a person", out)

    def test_accent_sound_heard_by_gemini_is_dropped_before_the_person(self):
        heard = [list(w) for w in F.HEARD]
        heard[7][2] = "bàn"  # Whisper hears a wrong word in the second sentence, Gemini only the accent
        self.align("--accent-sounds", self.accent, heard=heard)
        answer = "001: Hổng phải bảng nào cũng đẹp.\n002: Tôi bàn hàng mỗi ngày."
        t = F.Transport((200, F.text_answer(answer)))
        code, out, _ = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual(code, 0)
        second = self.load("second.json")
        self.assertEqual([(r["agrees"], r["accent"]) for r in second], [(False, True), (False, False)])
        self.assertIn("1 sentences for a person", out)
        self.assertNotIn("Hổng phải", out)

    def test_there_is_no_way_to_send_cleared_sentences(self):
        self.align("--accent-sounds", self.accent)
        t = F.Transport((200, F.text_answer("001: a\n002: b\n003: c")))
        with self.assertRaises(SystemExit):
            self.hear("--all", "--accent-sounds", self.accent, transport=t)
        self.assertEqual(t.calls, [])

    def test_a_playlist_in_place_of_the_sound_is_never_sent(self):
        self.align("--accent-sounds", self.accent)
        os.rename(os.path.join(self.take, "full.mp3"), os.path.join(self.take, "private.mp3"))
        with open(os.path.join(self.take, "full.mp3"), "w", encoding="utf-8") as f:
            f.write("ffconcat version 1.0\nfile 'private.mp3'\n")
        t = F.Transport((200, F.text_answer("001: x")))
        code, _, _ = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual((code, t.calls), (2, []))

    def test_a_usage_record_of_the_wrong_shape_stops_before_the_call(self):
        self.align("--accent-sounds", self.accent)
        for text in ("[]", '{"checks": {}}', '"x"', "{broken", "[" * 100000):
            with self.subTest(text[:20]):
                path = os.path.join(self.take, "usage.json")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                t = F.Transport((200, F.text_answer("001: x")))
                code, _, err = self.hear("--accent-sounds", self.accent, transport=t)
                self.assertEqual((code, t.calls), (2, []))
                self.assertIn("usage.json", err)
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(f.read(), text)

    def test_a_billing_file_that_cannot_be_written_stops_before_the_call(self):
        self.align("--accent-sounds", self.accent)
        self.billing = os.path.join(self.dir, "no-such-folder", "BILLING.md")
        t = F.Transport((200, F.text_answer("001: x")))
        code, _, err = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual((code, t.calls), (2, []))
        self.assertIn("BILLING.md", err)

    def test_an_answer_with_odd_usage_is_still_recorded(self):
        self.align("--accent-sounds", self.accent)
        for n, answer in enumerate(([], {"usageMetadata": [1]}, {"usageMetadata": {"candidatesTokenCount": "x"}}), 1):
            code, _, _ = self.hear("--accent-sounds", self.accent, transport=F.Transport((200, answer)))
            self.assertEqual(code, 2)
            self.assertEqual(len(self.load("usage.json")["checks"]), n)
            with open(self.billing, encoding="utf-8") as f:
                self.assertEqual(sum(1 for r in f if r.startswith("| 22/12/2026")), n + 1)

    def billed(self):
        with open(self.billing, encoding="utf-8") as f:
            return sum(1 for r in f if r.startswith("| 22/12/2026"))

    def test_text_that_is_not_utf8_never_costs_the_usage_record_or_the_billing_row(self):
        self.align("--accent-sounds", self.accent)
        path = os.path.join(self.take, "usage.json")
        old = {"key": "free", "checks": [{"note": "bản \ud800"}]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        answer = F.text_answer("001: Tôi bán hàng mỗi ngày.")
        answer["usageMetadata"]["note"] = "\udfff"
        code, _, err = self.hear("--accent-sounds", self.accent, transport=F.Transport((200, answer)))
        self.assertEqual(code, 0, err)
        record = self.load("usage.json")
        self.assertEqual((record["key"], record["checks"][0]), ("free", old["checks"][0]))
        self.assertEqual(record["checks"][1]["usage"]["note"], "\udfff")
        self.assertEqual(self.billed(), 2)  # the read and this check

    def test_a_usage_record_that_cannot_be_replaced_stays_whole_and_the_call_is_billed(self):
        self.align("--accent-sounds", self.accent)
        before = self.load("usage.json")
        with mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device")):
            code, _, err = self.hear("--accent-sounds", self.accent,
                                     transport=F.Transport((200, F.text_answer("001: x"))))
        self.assertEqual(code, 2)
        self.assertIn("usage.json", err)
        self.assertEqual((self.load("usage.json"), self.billed()), (before, 2))
        self.assertEqual([n for n in os.listdir(self.take) if n.startswith("tmp")], [])

    def test_a_take_folder_that_takes_no_new_file_stops_before_the_call(self):
        self.align("--accent-sounds", self.accent)
        os.chmod(self.take, 0o500)
        self.addCleanup(os.chmod, self.take, 0o700)
        t = F.Transport((200, F.text_answer("001: x")))
        code, _, err = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual((code, t.calls), (2, []), err)

    def test_the_paid_key_is_sent_once(self):
        self.align("--accent-sounds", self.accent)
        busy = (429, {"error": {"message": "quota"}})
        t = F.Transport(*[busy] * 6, (503, {"error": {"message": "busy"}}),
                        (200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
        code, _, err = self.hear("--accent-sounds", self.accent, "--paid", transport=t)
        self.assertEqual(code, 3)
        self.assertEqual(len(t.calls), 7)
        self.assertEqual(self.load("usage.json")["checks"], [])

    def test_hear_refuses_a_link_at_its_outputs(self):
        self.align("--accent-sounds", self.accent)
        victim = os.path.join(self.dir, "victim.txt")
        with open(victim, "w", encoding="utf-8") as f:
            f.write("keep me")
        os.symlink(victim, os.path.join(self.take, "second.json"))
        t = F.Transport((200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
        code, _, err = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual(code, 2)
        self.assertIn("second.json", err)
        self.assertEqual(t.calls, [])
        with open(victim, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep me")

    def test_hear_refuses_a_take_folder_that_is_a_link(self):
        self.align("--accent-sounds", self.accent)
        link = os.path.join(self.dir, "take-link")
        os.symlink(self.take, link)
        for given in (link, link + "/", link + "/.", link + "/./", os.path.join(self.dir, ".", "take-link")):
            t = F.Transport((200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
            argv = ["hear", given, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--model", "listen-a",
                    "--billing", self.billing, "--accent-sounds", self.accent]
            code, _, err = F.quiet(voice_check.main, argv, transport=t, wait=no_wait, today=DAY)
            self.assertEqual(code, 2, given)
            self.assertIn(link, err)
            self.assertEqual(t.calls, [], given)
            self.assertFalse(os.path.exists(os.path.join(self.take, "second.json")), given)

    def test_hear_refuses_a_take_link_behind_dot_dot_after_a_linked_middle_folder(self):
        self.align("--accent-sounds", self.accent)
        given = behind_middle_link(self.dir, self.take)
        t = F.Transport((200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
        argv = ["hear", given, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--model", "listen-a",
                "--billing", self.billing, "--accent-sounds", self.accent]
        code, _, err = F.quiet(voice_check.main, argv, transport=t, wait=no_wait, today=DAY)
        self.assertEqual(code, 2, err)
        self.assertEqual(t.calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.take, "second.json")))

    def test_free_key_with_retries_then_next_model_and_never_paid_without_the_flag(self):
        self.align("--accent-sounds", self.accent)
        busy = (429, {"error": {"message": "quota"}})
        t = F.Transport(*[busy] * 6)
        code, _, err = self.hear("--accent-sounds", self.accent, transport=t)
        self.assertEqual(code, 3)
        self.assertIn("--paid", err)
        self.assertEqual(len(t.calls), 6)  # three tries on each of the two models
        self.assertTrue(all("listen-" in c["url"] for c in t.calls))
        with open(self.billing, encoding="utf-8") as f:
            self.assertEqual(sum(1 for r in f if r.startswith("| 22/12/2026")), 1)  # only the read
        self.assertEqual(self.load("usage.json")["checks"], [])

    def test_paid_only_after_the_free_key_is_refused(self):
        self.align("--accent-sounds", self.accent)
        busy = (429, {"error": {"message": "quota"}})
        t = F.Transport(*[busy] * 6, (200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
        code, _, err = self.hear("--accent-sounds", self.accent, "--paid", transport=t)
        self.assertEqual(code, 0, err)
        check = self.load("usage.json")["checks"][0]
        self.assertEqual((check["key"], check["model"]), ("paid", "listen-a"))
        with open(self.billing, encoding="utf-8") as f:
            rows = [r for r in f if r.startswith("| 22/12/2026")]
        self.assertEqual(len(rows), 2)  # the read and this check
        self.assertIn("| paid |", rows[1])
        self.assertIn("price unknown", rows[1])

    def test_free_check_writes_usage_and_one_billing_row(self):
        self.align("--accent-sounds", self.accent)
        t = F.Transport((200, F.text_answer("001: Tôi bán hàng mỗi ngày.")))
        self.hear("--accent-sounds", self.accent, transport=t)
        check = self.load("usage.json")["checks"][0]
        self.assertEqual((check["key"], check["sentences"]), ("free", 1))
        self.assertEqual(self.load("usage.json")["key"], "free")  # the read's record is kept
        with open(self.billing, encoding="utf-8") as f:
            self.assertEqual(sum(1 for r in f if r.startswith("| 22/12/2026")), 2)

    def test_hear_needs_a_model(self):
        self.align()
        argv = ["hear", self.take, "--key-file", self.keys, "--free-key", F.FREE_NAME, "--billing", self.billing]
        code, _, err = F.quiet(voice_check.main, argv, transport=F.Transport(), wait=no_wait, today=DAY)
        self.assertEqual(code, 2)
        self.assertIn("--model", err)


class HeardAsSent(unittest.TestCase):
    def test_a_take_heard_as_sent_is_right_when_a_spoken_form_is_a_key(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "pron.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("cat=dog\ndog=fish\n")
        say = voice_take.pron(path)
        self.assertEqual(voice_check.compare("cat", "dog", say, []), "same", "the script's cat is sent as dog; dog is heard")
        self.assertEqual(voice_check.compare("cat", "cat", say, []), "same", "the recogniser writes the name as written")
        self.assertEqual(voice_check.compare("cat", "fish", say, []), "differs", "a wrong take is still reported")
        words = {"01": [[0.0, 1.0, "cat."]]}
        self.assertEqual(voice_check.doubtful(words, [[0.0, 1.0, "dog."]], say, []), [])
        todo = voice_check.doubtful(words, [[0.0, 1.0, "fish."]], say, [])
        self.assertEqual([d["whisper"] for d in todo], ["fish."])


if __name__ == "__main__":
    unittest.main()
