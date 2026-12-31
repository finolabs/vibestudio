"""voice_splice.py on generated tone-and-silence takes (ffmpeg, no speech): each sentence is a run of tone
bursts at its own pitch, so where a sentence's sound lies in the output can be measured."""
import hashlib
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_fixtures as F  # noqa: E402

import voice_splice  # noqa: E402

RATE = F.RATE
WORD, INNER = 0.4, 0.1  # a word is a 0.4 s tone; words in a sentence are 0.1 s apart (too short to be a pause)
# Five sentences: two in chapter 01, three in chapter 02 (Vietnamese is content).
FILM = [("01", "Một hai.", 300), ("01", "Ba bốn.", 400), ("02", "Năm sáu.", 500), ("02", "Bảy tám.", 600),
        ("02", "Chín mười.", 700)]
LEAD, GAP, TAIL = 0.5, 1.0, 0.5
NEW_HZ = 900


def tone_pcm(segments):
    """16-bit mono PCM from (seconds, Hz or 0)."""
    out = bytearray()
    for secs, hz in segments:
        for n in range(int(round(secs * RATE))):
            out += struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * n / RATE)) if hz else 0)
    return bytes(out)


def mp3(pcm, path):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                    "-b:a", "192k", path], input=pcm, check=True)


def build(folder, sentences, lead=LEAD, gap=GAP, tail=TAIL, chapters=True):
    """A checked take: full.mp3, script-read.md (one row per chapter), words.json, chapters.json, directions.json."""
    os.makedirs(folder)
    segs, words, t = [(lead, 0)], {}, lead
    ends = []
    for n, (k, text, hz) in enumerate(sentences):
        toks = text.split()
        for m, w in enumerate(toks):
            segs.append((WORD, hz))
            words.setdefault(k, []).append([round(t, 3), round(t + WORD, 3), w])
            t += WORD
            if m < len(toks) - 1:
                segs.append((INNER, 0))
                t += INNER
        ends.append(t)
        if n < len(sentences) - 1:
            segs.append((gap, 0))
            t += gap
    segs.append((tail, 0))
    pcm = tone_pcm(segs)
    mp3(pcm, os.path.join(folder, "full.mp3"))
    # Time the words on the audio as decoded, as the check does: the encoder delays the start a little.
    off = (len(voice_splice.decode(os.path.join(folder, "full.mp3"))) - len(pcm) // 2) / RATE
    words = {k: [[round(a + off, 3), round(b + off, 3), w] for a, b, w in ws] for k, ws in words.items()}
    length = round(t + tail + off, 3)
    order = list(dict.fromkeys(k for k, _, _ in sentences))
    rows = "".join(f"| {n + 1:02d} | {k} | {' '.join(s for c, s, _ in sentences if c == k)} |\n" for n, k in enumerate(order))
    with open(os.path.join(folder, "script-read.md"), "w", encoding="utf-8") as f:
        f.write("Rows as read in this take.\n\n" + rows)
    with open(os.path.join(folder, "words.json"), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    if chapters:
        bounds = [0.0] + [round((words[a][-1][1] + words[b][0][0]) / 2, 3) for a, b in zip(order, order[1:])] + [length]
        with open(os.path.join(folder, "chapters.json"), "w", encoding="utf-8") as f:
            json.dump({k: [bounds[i], bounds[i + 1]] for i, k in enumerate(order)}, f)
        with open(os.path.join(folder, "directions.json"), "w", encoding="utf-8") as f:
            json.dump(F.DIRECTIONS, f)
    return folder


def raw_take(folder, segs, times, rows):
    """A checked take from (seconds, Hz or 0) segments and word times in the PCM's own time."""
    os.makedirs(folder)
    pcm = tone_pcm(segs)
    mp3(pcm, os.path.join(folder, "full.mp3"))
    off = (len(voice_splice.decode(os.path.join(folder, "full.mp3"))) - len(pcm) // 2) / RATE
    words = {k: [[round(a + off, 3), round(b + off, 3), w] for a, b, w in ws] for k, ws in times.items()}
    with open(os.path.join(folder, "script-read.md"), "w", encoding="utf-8") as f:
        f.write("Rows as read in this take.\n\n" + rows)
    for name, data in (("words.json", words), ("directions.json", F.DIRECTIONS),
                       ("chapters.json", {k: [0.0, round(len(pcm) / 2 / RATE + off, 3)] for k in times})):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    return folder


def sample(folder, chapter, n_words, hz=NEW_HZ):
    words = ["Mới"] * (n_words - 1) + ["xong."]
    return build(folder, [(chapter, " ".join(words), hz)], lead=0.3, tail=0.3, chapters=False)


def digest(folder):
    out = {}
    for n in sorted(os.listdir(folder)):
        with open(os.path.join(folder, n), "rb") as f:
            out[n] = hashlib.sha256(f.read()).hexdigest()
    return out


class Splice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.take = build(os.path.join(self.dir, "take-r1"), FILM)
        self.out = os.path.join(self.dir, "take-r2")
        self.old_audio = voice_splice.decode(os.path.join(self.take, "full.mp3"))
        self.old_words = self.load(self.take, "words.json")
        self.off = self.old_words["01"][0][0] - LEAD  # the encoder's start delay
        self.length = len(self.old_audio) / RATE

    def load(self, folder, name):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return json.load(f)

    def run_splice(self, chapter, old, n_words, out=None, take=None):
        new = sample(os.path.join(self.dir, f"new-{chapter}-{n_words}-{len(os.listdir(self.dir))}"), chapter, n_words)
        before = (digest(take or self.take), digest(new))
        code, outp, err = F.quiet(voice_splice.main, [take or self.take, out or self.out, "--chapter", chapter,
                                                      "--old", old, "--new", new])
        self.assertEqual(before, (digest(take or self.take), digest(new)), "TAKE and NEWTAKE are only read")
        return code, outp, err

    def audio(self):
        return voice_splice.decode(os.path.join(self.out, "full.mp3"))

    @staticmethod
    def level(pcm, a, b):
        seg = pcm[int(a * RATE):int(b * RATE)]
        return math.sqrt(sum(v * v for v in seg) / max(1, len(seg)))

    @staticmethod
    def pitch(pcm, a, b):
        ups, low = [], False
        for n, v in enumerate(pcm[int(a * RATE):int(b * RATE)]):  # the coder's noise in a silence stays within +-500
            if v < -500:
                low = True
            elif v > 500 and low:
                ups.append(n)
                low = False
        periods = [q - p for p, q in zip(ups, ups[1:]) if q - p < RATE // 100]  # a longer step spans a silence
        return len(periods) * RATE / sum(periods) if periods else 0.0

    def same_sound(self, new, old, a, b, shift=0.0):
        """The sound of [a, b] in TAKE is in OUT at [a + shift, b + shift]: same pitch, same level."""
        self.assertAlmostEqual(self.pitch(new, a + shift, b + shift), self.pitch(old, a, b), delta=15)
        self.assertAlmostEqual(self.level(new, a + shift, b + shift), self.level(old, a, b),
                               delta=0.05 * self.level(old, a, b) + 50)

    def flat(self, words):
        return [w for k in words for w in words[k]]

    def check_later(self, sentence_end_word, shift):
        """Every word after the sentence moved by `shift`, its sound with it; every word before kept its place."""
        new_words, new = self.load(self.out, "words.json"), self.audio()
        old_flat, new_flat = self.flat(self.old_words), self.flat(new_words)
        tail_old = old_flat[sentence_end_word:]
        tail_new = new_flat[len(new_flat) - len(tail_old):] if tail_old else []
        for (a, b, w), (a2, b2, w2) in zip(tail_old, tail_new):
            self.assertEqual(w, w2)
            self.assertAlmostEqual(a2, a + shift, places=3)
            self.assertAlmostEqual(b2, b + shift, places=3)
            self.same_sound(new, self.old_audio, a + 0.03, b - 0.03, shift)
        return new_words, new


class Fits(Splice):
    def test_longer_middle_sentence_the_pauses_hold(self):
        code, out, err = self.run_splice("02", "Bảy tám.", 3)  # 1.4 s for 0.9 s
        self.assertEqual(code, 0, err)
        self.assertIn("no later word moved", out)
        new_words, new = self.check_later(8, 0.0)
        self.assertEqual(len(new), len(self.old_audio), "the take keeps its length")
        ws = new_words["02"]
        self.assertEqual([w[2] for w in ws], ["Năm", "sáu.", "Mới", "Mới", "xong.", "Chín", "mười."])
        self.assertAlmostEqual(ws[2][0], self.off + 6.2 - 0.5, delta=0.02)  # started sooner, by all of the difference
        self.assertAlmostEqual(ws[4][1], self.off + 7.1, delta=0.02)
        self.assertAlmostEqual(self.pitch(new, ws[2][0] + 0.05, ws[4][1] - 0.05), NEW_HZ, delta=30)
        for x, y, _ in self.old_words["02"][:2]:  # the sentence before it is untouched
            self.same_sound(new, self.old_audio, x + 0.03, y - 0.03)
        rec = self.load(self.out, "splice.json")
        self.assertEqual([p["shift"] for p in rec["shift"]][-1], 0.0)
        self.assertLess(abs(rec["gain_db"]), 1.0, "same loudness in, same loudness out")
        with open(os.path.join(self.out, "script-read.md"), encoding="utf-8") as f:
            self.assertIn("| 02 | 02 | Năm sáu. Mới Mới xong. Chín mười. |", f.read())
        self.assertEqual(self.load(self.out, "chapters.json"), self.load(self.take, "chapters.json"))
        self.assertEqual(self.load(self.out, "directions.json"), F.DIRECTIONS)

    def test_shorter_last_sentence_of_a_chapter_keeps_its_start(self):
        code, out, err = self.run_splice("01", "Ba bốn.", 1)  # 0.4 s for 0.9 s
        self.assertEqual(code, 0, err)
        self.assertIn("no later word moved", out)
        new_words, new = self.check_later(4, 0.0)
        self.assertEqual(len(new), len(self.old_audio))
        self.assertEqual(new_words["01"][2][:2], self.old_words["01"][2][:2])
        self.assertLess(self.level(new, self.off + 2.85, self.off + 4.25), 100, "the rest is pause")
        self.assertEqual(self.load(self.out, "chapters.json"), self.load(self.take, "chapters.json"))

    def test_first_sentence_of_the_film_starts_sooner_in_the_lead(self):
        code, out, err = self.run_splice("01", "Một hai.", 3)  # +0.5 s; the lead gives 0.2, the pause after 0.3
        self.assertEqual(code, 0, err)
        self.assertIn("no later word moved", out)
        new_words, new = self.check_later(2, 0.0)
        self.assertEqual(len(new), len(self.old_audio))
        # the lead keeps the minimum pause from the file's start; the pause after gives the rest
        self.assertAlmostEqual(new_words["01"][0][0], 0.3, delta=0.02)
        self.assertAlmostEqual(new_words["01"][2][1], self.old_words["01"][1][1] + 0.5 - (LEAD + self.off - 0.3),
                               delta=0.02)
        self.assertLess(self.level(new, 0.0, self.off + 0.25), 100)


class Pauses(Splice):
    def test_a_pause_edge_a_little_past_the_word_time_still_cuts(self):
        ws = self.old_words["02"]
        for w in ws[2:4]:  # "Bảy tám." timed 40 ms early: the measured pause ends after its first word's start
            w[0], w[1] = round(w[0] - 0.04, 3), round(w[1] - 0.04, 3)
        with open(os.path.join(self.take, "words.json"), "w", encoding="utf-8") as f:
            json.dump(self.old_words, f, ensure_ascii=False)
        code, _, err = self.run_splice("02", "Bảy tám.", 3)
        self.assertEqual(code, 0, err)

    def test_the_takes_own_pause_fills_a_gap_as_long_as_it(self):
        take = build(os.path.join(self.dir, "short-gaps"), FILM, gap=0.2)
        new = build(os.path.join(self.dir, "same"), [("02", "Mới xong.", NEW_HZ)], lead=0.3, tail=0.0,
                    chapters=False)  # as long as "Bảy tám.", its sound running to the end of its file
        code, _, err = F.quiet(voice_splice.main, [take, self.out, "--chapter", "02", "--old", "Bảy tám.",
                                                   "--new", new])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.load(self.out, "splice.json")["silence_added_s"], 0.0)


class Shifts(Splice):
    def test_longer_first_sentence_of_a_chapter_shifts_what_follows_once(self):
        code, out, err = self.run_splice("02", "Năm sáu.", 6)  # 2.9 s for 0.9 s: 1.4 s of pause to give, 0.6 short
        self.assertEqual(code, 0, err)
        self.assertNotIn("no later word moved", out)
        rec = self.load(self.out, "splice.json")
        shift = rec["shift"][-1]["shift"]
        self.assertAlmostEqual(shift, 0.6, delta=0.02)
        self.assertIn(f"{shift:+.3f}", out)
        new_words, new = self.check_later(6, shift)
        self.assertAlmostEqual(len(new) / RATE, self.length + shift, delta=0.02)
        self.assertEqual(new_words["01"], self.old_words["01"], "words before it do not move")
        for x, y, _ in self.old_words["01"]:
            self.same_sound(new, self.old_audio, x + 0.03, y - 0.03)
        ws = new_words["02"]
        self.assertAlmostEqual(ws[0][0], self.off + 4.3 - 0.7, delta=0.02)
        self.assertAlmostEqual(ws[6][0] - ws[5][1], 0.3, delta=0.02, msg="the minimum pause after it")
        self.assertEqual([p["shift"] for p in rec["shift"]][:2], [0.0, -0.7])
        self.assertEqual(rec["shift"][2]["part"], "chapter 02 words 3-6")
        ch = self.load(self.out, "chapters.json")
        self.assertLess(ch["02"][0], ws[0][0])
        self.assertEqual(ch["01"][1], ch["02"][0])
        self.assertAlmostEqual(ch["02"][1], self.length + shift, delta=0.01)

    def test_longer_last_sentence_of_the_film_lengthens_the_take(self):
        code, out, err = self.run_splice("02", "Chín mười.", 6)  # +2.0 s: 0.7 before, 0.2 of the tail, 1.1 longer
        self.assertEqual(code, 0, err)
        new_words, new = self.check_later(10, 0.0)
        self.assertAlmostEqual(len(new) / RATE, self.length + 1.1, delta=0.02)
        ws = new_words["02"]
        self.assertEqual(new_words["01"] + ws[:4], self.old_words["01"] + self.old_words["02"][:4])
        self.assertAlmostEqual(ws[4][0], self.off + 8.1 - 0.7, delta=0.02)
        self.assertLess(self.level(new, ws[-1][1] + 0.02, len(new) / RATE), 100)
        rec = self.load(self.out, "splice.json")
        self.assertEqual(rec["shift"][-1]["part"], "the end of the take")
        self.assertAlmostEqual(rec["shift"][-1]["shift"], 1.1, delta=0.02)


class Refusals(Splice):
    def refused(self, code, err, text):
        self.assertEqual(code, 2)
        self.assertIn(text, err)
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual([n for n in os.listdir(self.dir) if "partial" in n], [], "no half-made OUT")

    def test_a_playlist_in_place_of_a_takes_sound_is_refused(self):
        path = os.path.join(self.dir, "list.mp3")
        mp3(tone_pcm([(1, 300)]), os.path.join(self.dir, "private.mp3"))
        with open(path, "w", encoding="utf-8") as f:
            f.write("ffconcat version 1.0\nfile 'private.mp3'\n")
        with self.assertRaises(voice_splice.UsageError):
            voice_splice.decode(path)

    def test_no_match(self):
        code, _, err = self.run_splice("02", "Một ba.", 2)
        self.refused(code, err, "matches no run")

    def test_wrong_chapter_is_no_match(self):
        code, _, err = self.run_splice("02", "Một hai.", 2)
        self.refused(code, err, "matches no run")

    def test_two_matches(self):
        take = build(os.path.join(self.dir, "twice"), FILM[:3] + [("02", "Năm sáu.", 600)])
        code, _, err = self.run_splice("02", "Năm sáu.", 2, take=take)
        self.refused(code, err, "matches 2 runs")

    def test_out_exists(self):
        os.makedirs(self.out)
        code, _, err = self.run_splice("02", "Bảy tám.", 3)
        self.assertEqual(code, 2)
        self.assertIn("exists", err)
        self.assertEqual(os.listdir(self.out), [])

    def test_missing_file_is_named(self):
        new = sample(os.path.join(self.dir, "new-x"), "02", 2)
        os.remove(os.path.join(new, "words.json"))
        code, _, err = F.quiet(voice_splice.main, [self.take, self.out, "--chapter", "02", "--old", "Bảy tám.",
                                                   "--new", new])
        self.refused(code, err, os.path.join(new, "words.json"))

    def test_link_out_is_refused(self):
        os.makedirs(os.path.join(self.dir, "real"))
        os.symlink(os.path.join(self.dir, "real"), self.out)
        code, _, err = self.run_splice("02", "Bảy tám.", 3)
        self.assertEqual(code, 2)
        self.assertIn("symbolic link", err)
        self.assertEqual(os.listdir(os.path.join(self.dir, "real")), [])

    def test_take_without_chapters_is_refused(self):
        os.remove(os.path.join(self.take, "chapters.json"))
        code, _, err = self.run_splice("02", "Bảy tám.", 3)
        self.refused(code, err, os.path.join(self.take, "chapters.json"))

    def test_missing_chapters_message_lists_it_with_the_others(self):
        os.remove(os.path.join(self.take, "chapters.json"))
        code, _, err = self.run_splice("02", "Bảy tám.", 3)
        self.refused(code, err, "(full.mp3, words.json, script-read.md, chapters.json)")

    def test_malformed_words_are_refused_in_one_line(self):
        path = os.path.join(self.take, "words.json")
        good = self.load(self.take, "words.json")
        cases = [{**good, "02": 5}, {**good, "02": None}, {**good, "02": [3]}, {**good, "02": [[0.5, 0.9]]},
                 {**good, "02": [["0.5", 0.9, "Năm"]]}, {**good, "02": [[float("nan"), 0.9, "Năm"]]},
                 {**good, "02": [[0.5, 10 ** 400, "Năm"]]}, {**good, "02": [[0.5, 0.9, 7]]}, [good]]
        for bad in cases:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(bad, f)
            code, _, err = self.run_splice("02", "Bảy tám.", 3)
            self.refused(code, err, path)
            self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_a_link_at_a_file_the_splice_reads_is_refused(self):
        secret = os.path.join(self.dir, "outside.txt")
        with open(secret, "w", encoding="utf-8") as f:
            f.write("not the take's")
        for name in ("directions.json", "script-read.md", "splice.json"):
            path = os.path.join(self.take, name)
            kept = path + ".kept"
            if os.path.exists(path):
                os.rename(path, kept)
            os.symlink(secret, path)
            code, _, err = self.run_splice("02", "Bảy tám.", 3)
            self.refused(code, err, path)
            self.assertIn("symbolic link", err)
            os.remove(path)
            if os.path.exists(kept):
                os.rename(kept, path)

    def test_a_silence_inside_the_sentence_is_not_the_pause_before_it(self):
        # the word before ends at 1.00 s; the sentence starts at 1.10 s with 30 ms of sound, then 200 ms of
        # silence; the 100 ms between them is too short to measure, so there is no pause to cut in
        take = os.path.join(self.dir, "inner")
        segs = [(0.6, 0), (0.4, 300), (0.1, 0), (0.03, 400), (0.2, 0), (0.17, 400), (0.1, 0), (0.4, 400),
                (1.0, 0), (0.4, 500), (0.5, 0)]
        times = {"01": [[0.6, 1.0, "Một."], [1.1, 1.5, "Hai"], [1.6, 2.0, "ba."], [3.0, 3.4, "Bốn."]]}
        raw_take(take, segs, times, "| 01 | 01 | Một. Hai ba. Bốn. |\n")
        code, _, err = self.run_splice("01", "Hai ba.", 1, take=take)
        self.refused(code, err, "no measured pause before the sentence")

    def test_a_spliced_take_says_it_is_encoded_again(self):
        self.assertEqual(self.run_splice("02", "Bảy tám.", 3)[0], 0)
        out2 = os.path.join(self.dir, "take-r3")
        code, out, err = self.run_splice("01", "Ba bốn.", 1, out=out2, take=self.out)
        self.assertEqual(code, 0, err)
        self.assertIn("encoded again", out)


if __name__ == "__main__":
    unittest.main()
