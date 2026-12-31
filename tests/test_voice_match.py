import array
import functools
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import unittest
import wave

from unittest import mock

from tests.helpers import PLUGIN, tree_hash
from tests.voice_fixtures import quiet

import voice_match as M

RATE = 24000
SCRIPT = os.path.join(PLUGIN, "scripts", "voice_match.py")
QUIET = array.array("h", bytes(2 * RATE // 2))


@functools.lru_cache(maxsize=None)
def period(pitch, bright, size=4096):
    """One period of a steady buzz whose pitch and brightness are known: harmonics whose power falls by one ratio, chosen so that
    the centre of the power spectrum is `bright`."""
    numbers = range(1, int(7500 / pitch) + 1)

    def centre(q):
        return sum(q ** k * k * pitch for k in numbers) / sum(q ** k for k in numbers)
    lo, hi = 1e-6, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if centre(mid) < bright else (lo, mid)
    amps = [(k, lo ** (k / 2)) for k in numbers if lo ** (k / 2) > 1e-4]
    table = [sum(a * math.sin(2 * math.pi * k * i / size + k * k) for k, a in amps) for i in range(size)]
    top = max(map(abs, table))
    return [v / top for v in table]


def voice(pitch, bright, seconds=1.0, peak=9000):
    table = period(pitch, bright)
    return array.array("h", (round(peak * table[int(n * pitch * len(table) / RATE) % len(table)])
                             for n in range(int(seconds * RATE))))


def vowel(start, end, seconds=0.4, pitch=120):
    """A pulse train through two resonances that move from `start` to `end`, each (F1, F2)."""
    n, x = int(seconds * RATE), [0.0] * int(seconds * RATE)
    for i in range(0, n, RATE // pitch):
        x[i] = 1.0
    for f0, f1 in zip(start, end):
        y1 = y2 = 0.0
        for i in range(n):
            r = math.exp(-math.pi * 80 / RATE)
            y = x[i] + 2 * r * math.cos(2 * math.pi * (f0 + (f1 - f0) * i / n) / RATE) * y1 - r * r * y2
            x[i], y2, y1 = y, y1, y
    top = max(map(abs, x))
    return array.array("h", (round(12000 * v / top) for v in x))


def write_wav(path, pcm):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return path


def read_wav(path):
    with wave.open(path, "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, RATE)
        return array.array("h", w.readframes(w.getnframes()))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.element = os.path.join(self.tmp, "keeper")
        os.makedirs(self.element)
        self.card = os.path.join(self.element, "voice.json")

    def put_card(self, **fields):
        with open(self.card, "w", encoding="utf-8") as f:
            json.dump(fields, f, ensure_ascii=False)

    def read_card(self):
        with open(self.card, encoding="utf-8") as f:
            return json.load(f)

    def take(self, folder, chapters):
        """A take folder: {chapter: [(word, sound)]}, words end to end, half a second between chapters."""
        pcm, words = QUIET[:], {}
        for k, parts in chapters.items():
            words[k] = []
            for word, sound in parts:
                start = len(pcm) / RATE
                pcm += sound
                words[k].append([round(start, 3), round(len(pcm) / RATE, 3), word])
            pcm += QUIET
        os.makedirs(folder, exist_ok=True)
        mp3 = os.path.join(folder, "full.mp3")
        delay = len(M.S.encode(pcm, mp3)) - len(pcm)
        M.S.encode(pcm[delay:], mp3)  # the times below are those of the decoded sound, as a checked take's are
        with open(os.path.join(folder, "words.json"), "w", encoding="utf-8") as f:
            json.dump(words, f, ensure_ascii=False)
        return folder

    def line(self, pitch, bright, words=3):
        return [(f"w{n}", voice(pitch, bright, 0.4)) for n in range(words)]

    def approved(self, **extra):
        """A card with three approved lines, 127 to 143 Hz and 489 to 657 Hz, measured."""
        self.take(os.path.join(self.element, "ok"), {"01": self.line(127, 489), "02": self.line(135, 560),
                                                     "03": self.line(143, 657)})
        self.put_card(references=[{"file": "ok", "mood": "calm"}], **extra)
        self.assertEqual(self.run_ok("measure", self.card)[0], 0)

    def run_ok(self, *args):
        code, out, err = quiet(M.main, list(args))
        self.assertNotEqual(code, 2, err)
        return code, out

    def assertRefused(self, *args, says=()):
        before = tree_hash(self.tmp)
        code, out, err = quiet(M.main, list(args))
        self.assertEqual((code, out, len(err.strip().splitlines())), (2, "", 1), out + err)
        for text in says:
            self.assertIn(text, err)
        self.assertEqual(tree_hash(self.tmp), before, "a refused command wrote something")


class Measure(Base):
    def test_known_pitch_and_brightness_within_5_percent(self):
        for pitch, bright in ((127, 489), (147, 1078), (161, 538), (220, 1500)):
            with self.subTest((pitch, bright)):
                path = write_wav(os.path.join(self.tmp, f"{pitch}.wav"), QUIET + voice(pitch, bright))
                m = M.measure_line(M.Take(path), M.Take(path).lines()[0])
                self.assertLess(abs(m["pitch_hz"] / pitch - 1), 0.05, m)
                self.assertLess(abs(m["brightness_hz"] / bright - 1), 0.05, m)

    def test_writes_only_measured_with_a_range_per_mood(self):
        self.take(os.path.join(self.element, "ok"), {"01": self.line(127, 489), "02": self.line(143, 657)})
        write_wav(os.path.join(self.element, "loud.wav"), voice(220, 900, 2.0))
        fields = {"voice": "VoiceA", "own": {"kept": [1, 2.5]}, "references": [
            {"file": "ok", "mood": "calm"}, {"file": "loud.wav", "mood": "alarmed", "text": "one two three four"},
            {"file": "ok", "chapter": "02"}]}
        self.put_card(**fields)
        os.chmod(self.card, 0o640)
        self.run_ok("measure", self.card)
        card = self.read_card()
        measured = card.pop("measured")
        self.assertEqual(card, fields)
        self.assertEqual(os.stat(self.card).st_mode & 0o777, 0o640)
        self.assertEqual(sorted(os.listdir(self.element)), ["loud.wav", "ok", "voice.json"])
        self.assertEqual([(x["file"], x["mood"], x["chapter"]) for x in measured["lines"]],
                         [("ok", "calm", "01"), ("ok", "calm", "02"), ("loud.wav", "alarmed", None),
                          ("ok", M.NO_MOOD, "02")])
        calm = measured["moods"]["calm"]
        self.assertEqual(calm["pitch_hz"], [measured["lines"][0]["pitch_hz"], measured["lines"][1]["pitch_hz"]])
        self.assertAlmostEqual(calm["words_per_second"][0], 2.5, delta=0.2)
        self.assertAlmostEqual(measured["moods"]["alarmed"]["words_per_second"][0], 2.0, delta=0.1)
        self.assertTrue(all(-40 < x["loudness_lufs"] < 0 for x in measured["lines"]))

    def test_words_a_second_unknown_without_words(self):
        write_wav(os.path.join(self.element, "a.wav"), voice(127, 489))
        self.put_card(references=[{"file": "a.wav"}])
        self.run_ok("measure", self.card)
        self.assertIsNone(self.read_card()["measured"]["moods"][M.NO_MOOD]["words_per_second"])

    def test_what_is_missing_is_named(self):
        self.put_card(voice="VoiceA")
        self.assertRefused("measure", self.card, says=["'references' is missing"])
        self.put_card(references=[{"mood": "calm"}, "a.wav", {"file": "a.wav", "chapter": 1}])
        self.assertRefused("measure", self.card, says=["references 1: 'file'", "references 2: 'file'",
                                                       "references 3: 'chapter' must be text"])
        self.put_card(references=[{"file": "gone.wav"}])
        self.assertRefused("measure", self.card, says=["gone.wav"])
        write_wav(os.path.join(self.element, "none.wav"), QUIET)
        self.put_card(references=[{"file": "none.wav"}])
        self.assertRefused("measure", self.card, says=["no voiced sound"])
        self.assertRefused("measure", os.path.join(self.tmp, "no.json"), says=["no such voice card"])

    def test_a_reference_outside_the_element_is_refused(self):
        outside = write_wav(os.path.join(self.tmp, "a.wav"), voice(127, 489))
        os.symlink(outside, os.path.join(self.element, "link.wav"))
        for name in ("../a.wav", outside, "link.wav", "a\0.wav"):
            with self.subTest(name):
                self.put_card(references=[{"file": name}])
                self.assertRefused("measure", self.card, says=["leads out"])

    def test_a_linked_card_is_refused(self):
        self.approved()
        link = os.path.join(self.tmp, "voice.json")
        os.symlink(self.card, link)
        self.assertRefused("measure", link, says=["symbolic link"])

    def test_one_minute_in_under_20_seconds(self):
        path = write_wav(os.path.join(self.element, "long.wav"), voice(130, 560, 60))
        self.put_card(references=[{"file": os.path.basename(path)}])
        start = time.monotonic()
        self.run_ok("measure", self.card)
        self.assertLess(time.monotonic() - start, 20)


class Compare(Base):
    def compare(self, pitch, bright, *extra):
        path = write_wav(os.path.join(self.tmp, f"{pitch}-{bright}.wav"), voice(pitch, bright, 1.2))
        out = os.path.join(self.tmp, f"{pitch}-{bright}-{len(extra)}.json")
        code, text = self.run_ok("compare", self.card, path, "--json", out, *extra)
        with open(out, encoding="utf-8") as f:
            return code, text, json.load(f)["lines"][0]

    def test_values_and_distance_without_a_verdict(self):
        self.approved()
        for pitch, bright in ((135, 560), (147, 1078), (200, 1100)):
            with self.subTest((pitch, bright)):
                code, text, line = self.compare(pitch, bright)
                self.assertEqual(code, 0, text)
                self.assertNotIn("DIFFERENT", text)
                self.assertNotIn("limit", text)
                self.assertNotIn("different", line)
                self.assertEqual(sorted(line["outside_percent"]), ["brightness_hz", "pitch_hz", "words_per_second"])
                self.assertRegex(text, r"pitch, Hz +[\d.]+ +card 12")
                self.assertIn("Listening decides", text.splitlines()[-1])

    def test_percent_from_the_nearest_edge(self):
        self.assertEqual([M.percent(v, [100, 200]) for v in (150, 100, 220, 80)], [0, 0, 10, -20])
        self.approved()
        line = self.compare(147, 1078)[2]
        self.assertAlmostEqual(line["outside_percent"]["brightness_hz"], 100 * (1078 / 657 - 1), delta=6)
        self.assertAlmostEqual(line["outside_percent"]["pitch_hz"], 100 * (147 / 143 - 1), delta=1.5)

    def test_no_limit_options_and_help_says_why(self):
        proc = subprocess.run([sys.executable, SCRIPT, "compare", "--help"], capture_output=True, text=True)
        shown = re.sub(r"\s+", " ", proc.stdout)
        self.assertIn("did not tell one character from another", shown)
        self.assertNotIn("limit", shown)
        self.assertNotIn("reference", shown)
        for option in ("--pitch-limit", "--brightness-limit"):
            with self.assertRaises(SystemExit) as stop:
                quiet(M.main, ["compare", self.card, "x", option, "5"])
            self.assertEqual(stop.exception.code, 2)

    def test_a_take_folder_gives_one_result_per_chapter(self):
        self.approved()
        new = self.take(os.path.join(self.tmp, "new"), {"04": self.line(135, 560), "05": self.line(147, 1078)})
        code, out = self.run_ok("compare", self.card, new)
        self.assertEqual(code, 0)
        self.assertIn("chapter 04:", out)
        self.assertIn("chapter 05:", out)
        code, out = self.run_ok("compare", self.card, new, "--chapter", "04")
        self.assertEqual((code, "chapter 05" in out), (0, False))
        self.assertRefused("compare", self.card, new, "--chapter", "04", "06", says=["no chapter 06", "04, 05"])

    def test_mood(self):
        self.approved()
        write_wav(os.path.join(self.element, "loud.wav"), voice(220, 1100))
        card = self.read_card()
        card["references"].append({"file": "loud.wav", "mood": "alarmed"})
        self.put_card(**card)
        self.run_ok("measure", self.card)
        self.assertEqual(self.compare(147, 1078)[2]["outside_percent"]["brightness_hz"], 0)
        self.assertGreater(self.compare(147, 1078, "--mood", "calm")[2]["outside_percent"]["brightness_hz"], 35)
        self.assertRefused("compare", self.card, os.path.join(self.element, "loud.wav"), "--mood", "sad",
                           says=["'sad'", "calm, alarmed"])

    def test_not_measured_or_changed_since(self):
        self.approved()
        take, card = os.path.join(self.element, "ok"), self.read_card()
        self.put_card(references=card["references"])
        self.assertRefused("compare", self.card, take, says=["no 'measured'", "measure"])
        self.put_card(**{**card, "references": [{"file": "ok"}]})
        self.assertRefused("compare", self.card, take, says=["changed since", "measure"])
        self.put_card(**{**card, "measured": {**card["measured"], "lines": [{"mood": "calm"}]}})
        self.assertRefused("compare", self.card, take, says=["cannot be used", "measure"])
        self.put_card(**card)
        self.run_ok("compare", self.card, take)
        with open(os.path.join(take, "full.mp3"), "ab") as f:
            f.write(b"\0")
        self.assertRefused("compare", self.card, take, says=["changed since", "measure"])

    def test_an_output_already_there_or_linked_is_refused(self):
        self.approved()
        take, there = os.path.join(self.element, "ok"), os.path.join(self.tmp, "there.json")
        with open(there, "w", encoding="utf-8") as f:
            f.write("keep me")
        link = os.path.join(self.tmp, "link.json")
        os.symlink(there, link)
        for out in (there, link):
            self.assertRefused("compare", self.card, take, "--json", out, says=["exists"])

    def test_a_take_that_cannot_be_read(self):
        self.approved()
        bad = os.path.join(self.tmp, "bad.mp3")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("not sound")
        self.assertRefused("compare", self.card, bad)
        self.assertRefused("compare", self.card, os.path.join(self.tmp, "gone"), says=["no such file"])
        take = self.take(os.path.join(self.tmp, "new"), {"01": self.line(135, 560)})
        with open(os.path.join(take, "words.json"), "w", encoding="utf-8") as f:
            f.write('{"01": [[2, 1, "w"]]}')
        self.assertRefused("compare", self.card, take, says=["chapter 01"])


GLIDE, STEADY = ((400, 2100), (800, 1200)), ((800, 1200), (800, 1200))


class Words(Base):
    def setUp(self):
        super().setUp()
        self.clip = vowel(*GLIDE)
        write_wav(os.path.join(self.element, "clips", "oa.wav"), self.clip)
        self.out = os.path.join(self.tmp, "out")

    def marked(self, *words):
        self.put_card(marked=[{"word": w, "sounds": "two syllables", "clip": "clips/oa.wav"} for w in words])

    def test_glide_and_steady_vowel_have_different_tracks(self):
        def track(sound):
            path = write_wav(os.path.join(self.tmp, "v.wav"), sound)
            return M.formants(M.Take(path).load().low)
        for (first, last), sound in ((GLIDE, vowel(*GLIDE)), (STEADY, vowel(*STEADY))):
            found = track(sound)
            for want, got in ((first, found[0]), (last, found[-1])):
                for w, g in zip(want, got):
                    self.assertLess(abs(g / w - 1), 0.15, found)
        self.assertEqual(track(QUIET), [])

    def test_every_occurrence_after_its_clip(self):
        """Whole word, case as in the card, composed and decomposed alike."""
        nfd = unicodedata.normalize("NFD", "Huế")
        other, right, wrong = voice(130, 500, 0.3), vowel(*GLIDE), vowel(*STEADY)
        take = self.take(os.path.join(self.tmp, "take"), {
            "01": [("Oa,", right), ("oa", other), ("Oan", other)], "02": [(nfd + ".", other), ("“Oa”", wrong)]})
        before = tree_hash(take)
        self.marked("Oa", "Huế", "Mai")
        code, out = self.run_ok("words", self.card, take, "--out", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(os.listdir(self.out)), ["01-Oa-01.wav", "02-Oa-02.wav", "03-Huế-02.wav"])
        self.assertEqual(tree_hash(take), before)
        self.assertIn("'Mai', said 'two syllables': does not occur", out)
        self.assertIn("chapter 01, 0.500-0.900 s", out)
        ends = re.findall(r"end (\d+)/", out)
        starts = re.findall(r"start (\d+)/", out)
        self.assertLess(int(starts[1]), int(ends[1]) - 200, out)  # the right word opens as its reference does
        self.assertLess(abs(int(starts[2]) - int(ends[2])), 100, out)  # the wrong one stays where it is
        pcm = read_wav(os.path.join(self.out, "01-Oa-01.wav"))
        n, gap = len(self.clip), round(M.WORD_GAP_S * RATE)
        self.assertEqual((pcm[:n], any(pcm[n:n + gap])), (self.clip, False))
        self.assertEqual(len(pcm) - n - gap, len(right) + 2 * round(M.MARGIN_S * RATE))
        word = pcm[n + gap + round(M.MARGIN_S * RATE):][:len(right)]
        same = sum(a * b for a, b in zip(word, right))  # near 1 below only when nothing shifted the word
        self.assertGreater(same / math.sqrt(sum(a * a for a in word) * sum(b * b for b in right)), 0.98)

    def test_a_word_of_two_words(self):
        self.assertEqual(M.find_word("Old Oa", [[0, 1, "Old"], [1, 2, "Oa!"], [2, 3, "Old"], [3, 4, "oa"]]), [(0, 1)])

    def test_no_word_found_writes_nothing(self):
        take = self.take(os.path.join(self.tmp, "take"), {"01": self.line(130, 500)})
        self.marked("Oa")
        self.assertIn("does not occur", self.run_ok("words", self.card, take, "--out", self.out)[1])
        self.assertFalse(os.path.exists(self.out))

    def test_refusals(self):
        take = self.take(os.path.join(self.tmp, "take"), {"01": [("Oa", self.clip)]})
        self.put_card(references=[{"file": "x"}])
        self.assertRefused("words", self.card, take, "--out", self.out, says=["'marked' is missing"])
        self.put_card(marked=[{"sounds": "x"}])
        self.assertRefused("words", self.card, take, "--out", self.out, says=["'word' is missing", "'clip' is missing"])
        self.marked("Oa")
        self.assertRefused("words", self.card, os.path.join(self.element, "clips", "oa.wav"), "--out", self.out,
                           says=["no words.json"])
        link = os.path.join(self.tmp, "link")
        os.makedirs(self.out)
        os.symlink(self.out, link)
        for out in (take, link):
            self.assertRefused("words", self.card, take, "--out", out, says=["exists"])
        self.assertEqual(os.listdir(self.out), [])
        with open(os.path.join(take, "words.json"), "w", encoding="utf-8") as f:
            f.write('{"01": [[90, 91, "Oa"]]}')
        self.assertRefused("words", self.card, take, "--out", self.out, says=["after the end"])


class Hostile(Base):
    def setUp(self):
        super().setUp()
        self.approved()
        self.new = self.take(os.path.join(self.tmp, "new"), {"04": [("Oa", voice(140, 600, 1.0))]})

    def test_printed_records_carry_no_control_characters(self):
        card = self.read_card()
        card["references"][0]["mood"] = "calm\x1b[2J"
        card["marked"] = [{"word": "Oa", "sounds": "OH\x07ah", "clip": "ok/full.mp3"}]
        self.put_card(**card)
        shown = self.run_ok("measure", self.card)[1]
        shown += self.run_ok("compare", self.card, self.new)[1]
        shown += self.run_ok("words", self.card, self.new, "--out", os.path.join(self.tmp, "out"))[1]
        self.assertIn("calm", shown)
        self.assertEqual(set(re.findall(r"[\x00-\x09\x0b-\x1f]", shown)), set())
        self.assertRefused("compare", self.card, self.new, "--chapter", "\x1b9", says=["no chapter  9"])

    def test_a_lone_surrogate_is_one_line(self):
        with open(self.card, "w") as f:
            json.dump({"references": [{"file": "ok\ud800"}]}, f)
        self.assertRefused("measure", self.card)
        with open(self.card, "w") as f:
            json.dump({"references": [{"file": "ok"}], "own": "\ud800"}, f)
        self.assertRefused("measure", self.card)

    def test_linked_takes_are_refused(self):
        link = os.path.join(self.tmp, "link")
        os.symlink(self.new, link)
        self.assertRefused("compare", self.card, link, says=["symbolic link"])
        for name in ("full.mp3", "words.json"):
            with self.subTest(name):
                path, real = os.path.join(self.new, name), os.path.join(self.tmp, name)
                os.rename(path, real)
                os.symlink(real, path)
                self.assertRefused("compare", self.card, self.new, says=["symbolic link"])
                os.remove(path)
                os.rename(real, path)

    def test_a_sound_over_the_limit_is_not_decoded(self):
        with mock.patch.object(M, "MAX_SOUND_S", 1), mock.patch.object(M.S, "decode") as decode:
            self.assertRefused("compare", self.card, self.new, says=["limit is 1 s"])
        decode.assert_not_called()


class Audition(Base):
    def setUp(self):
        super().setUp()
        self.approved()
        self.new = self.take(os.path.join(self.tmp, "new"), {"04": [("w", voice(140, 600, 1.0, peak=2500))]})
        self.out = os.path.join(self.tmp, "pair.wav")

    def test_both_lines_at_one_loudness(self):
        _, text = self.run_ok("audition", self.card, self.new, "--chapter", "04", "--out", self.out)
        pcm = read_wav(self.out)
        at = round(float(re.search(r"([\d.]+) s new", text).group(1)) * RATE)
        gap = round(M.LINE_GAP_S * RATE)
        self.assertFalse(any(pcm[at - gap:at]))
        first, second = pcm[:at - gap], pcm[at:]
        self.assertAlmostEqual(len(first) / RATE, 1.2 + 2 * M.MARGIN_S, delta=0.002)
        self.assertAlmostEqual(len(second) / RATE, 1.0 + 2 * M.MARGIN_S, delta=0.002)
        self.assertAlmostEqual(M.S.loudness(first), M.S.loudness(second), delta=0.2)
        self.assertEqual(second, M.Take(self.new).cut(0.5, 1.5, M.MARGIN_S))  # the quieter line is untouched

    def test_refusals(self):
        base = ["audition", self.card, self.new, "--chapter"]
        self.assertRefused(*base, "09", "--out", self.out, says=["no chapter 09"])
        self.assertRefused(*base, "04", "--out", os.path.join(self.tmp, "pair.mp3"), says=[".wav"])
        os.symlink(write_wav(os.path.join(self.tmp, "there.wav"), QUIET), self.out)
        self.assertRefused(*base, "04", "--out", self.out, says=["exists"])


if __name__ == "__main__":
    unittest.main()
