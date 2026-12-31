import copy
import hashlib
import json
import os
import tempfile
import unittest

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ffmpeg, run_script  # noqa: E402

SIZE = "180x320"  # 9:16, small to keep the tests fast
FPS = 25
# One moving picture per shot, each starting from its own first frame, so a shot looks the same wherever it sits.
SRC = {
    "A": "testsrc2=s={s}:r={r}:d={d}",
    "B": "testsrc=s={s}:r={r}:d={d}",
    "C": "testsrc2=s={s}:r={r}:d={d},negate",
    "D": "testsrc=s={s}:r={r}:d={d},negate",
    # A still picture, and the same picture scrolling sideways 2 pixels a frame; "S+" is "S" half a frame later.
    "P": "testsrc2=s={s}:r={r}:d=0.04,loop=loop=-1:size=1,trim=duration={d}",
    "S": "testsrc2=s=720x320:r={r}:d=0.04,format=rgb24,loop=loop=-1:size=1,crop=180:320:x='t*50':y=0,"
         "trim=duration={d}",
    "S+": "testsrc2=s=720x320:r={r}:d=0.04,format=rgb24,loop=loop=-1:size=1,crop=180:320:x='(t+0.02)*50':y=0,"
          "trim=duration={d}",
}
BOX = "drawbox=x=20:y=40:w=30:h=20:color=red:t=fill"
CAPTION = "drawbox=x=20:y=260:w=140:h=24:color=white:t=fill"


def make_film(path, parts, crf=18, box_in=None, edit=None):
    """parts: list of (shot key, frames). box_in: shot key that gets a small filled box drawn on it.
    edit: (shot key, filter) to apply to that shot instead."""
    if box_in:
        edit = (box_in, BOX)
    args, pre, labels = [], [], ""
    for i, (key, n) in enumerate(parts):
        args += ["-f", "lavfi", "-i", SRC[key].format(s=SIZE, r=FPS, d=n / FPS)]
        if edit and key == edit[0]:
            pre.append(f"[{i}:v]{edit[1]}[b{i}];")
            labels += f"[b{i}]"
        else:
            labels += f"[{i}:v]"
    full = "".join(pre) + f"{labels}concat=n={len(parts)}:v=1:a=0,format=yuv420p[v]"
    ffmpeg(*args, "-filter_complex", full, "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast",
           "-crf", str(crf), path)


def cue_file(path, end, shots, cues):
    data = {"version": 1, "end": end,
            "shots": [{"id": i, "start": a, "end": b} for i, a, b in shots],
            "cues": [{"id": i, "shot": s, "time": t, "what": f"cue {i}"} for i, s, t in cues]}
    with open(path, "w") as f:
        json.dump(data, f)
    return data


OLD_SHOTS = [("A", 0, 2.0), ("B", 2.0, 4.0), ("C", 4.0, 6.0)]
OLD_CUES = [("a-1", "A", 1.0), ("b-early", "B", 2.4), ("b-word", "B", 3.0), ("c-1", "C", 5.0)]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = cls.tmp.name
        make_film(cls.p("old.mp4"), [("A", 50), ("B", 50), ("C", 50)])
        cue_file(cls.p("old.json"), 6.0, OLD_SHOTS, OLD_CUES)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def p(cls, name):
        return os.path.join(cls.d, name)

    def compare(self, new, new_cues, *extra, old="old.mp4", old_cues="old.json"):
        code, out, err = run_script("buildcompare.py", "compare", "--old", self.p(old),
                                    "--old-cues", self.p(old_cues), "--new", self.p(new),
                                    "--new-cues", self.p(new_cues), *extra)
        return code, out, err

    def compare_json(self, new, new_cues, **old):
        code, out, err = self.compare(new, new_cues, "--json", **old)
        self.assertIn(code, (0, 1), err)
        rep = json.loads(out)
        return code, rep, {r["id"]: r for r in rep["shots"]}

    def test_longer_sentence_reports_only_the_shot_whose_words_moved(self):
        # Shot B's sentence got 0.6 s longer: its picture runs on, its keyed word lands 0.4 s later in the shot,
        # and C moves down whole.
        make_film(self.p("long.mp4"), [("A", 50), ("B", 65), ("C", 50)])
        cue_file(self.p("long.json"), 6.6, [("A", 0, 2.0), ("B", 2.0, 4.6), ("C", 4.6, 6.6)],
                 [("a-1", "A", 1.0), ("b-early", "B", 2.4), ("b-word", "B", 3.4), ("c-1", "C", 5.6)])
        code, rep, shots = self.compare_json("long.mp4", "long.json")
        self.assertEqual(code, 1)
        self.assertEqual({k: v["verdict"] for k, v in shots.items()},
                         {"A": "same", "B": "retimed", "C": "same"})
        self.assertEqual(shots["B"]["cues"], [{"id": "b-word", "change": 0.4}])
        self.assertEqual(shots["B"]["length_change"], 0.6)
        self.assertEqual(shots["C"]["shift"], 0.6)
        self.assertEqual(rep["end"], {"old": 6.0, "new": 6.6, "shift": 0.6})
        code, out, err = self.compare("long.mp4", "long.json")
        self.assertEqual(code, 1, err)
        self.assertIn("film end: old 6.000  new 6.600  shift +0.600", out)
        self.assertIn("shot B: shift +0.000  retimed: length +0.600; cue b-word +0.400", out)
        self.assertIn("shot C: shift +0.600  same", out)

    def test_fractional_frame_shift_and_another_encode_are_same(self):
        # Shot A grew by half a frame in the cue file (0.02 s at 25 fps); the render rounds it to one frame.
        # The new build is also encoded much harder, so only encoder noise separates the pictures.
        make_film(self.p("frac.mp4"), [("A", 51), ("B", 50), ("C", 50)], crf=40)
        cue_file(self.p("frac.json"), 6.02, [("A", 0, 2.02), ("B", 2.02, 4.02), ("C", 4.02, 6.02)],
                 [("a-1", "A", 1.0), ("b-early", "B", 2.42), ("b-word", "B", 3.02), ("c-1", "C", 5.02)])
        code, rep, shots = self.compare_json("frac.mp4", "frac.json")
        self.assertEqual(code, 0, rep)
        self.assertTrue(all(r["verdict"] == "same" for r in shots.values()), rep)
        self.assertEqual(shots["C"]["shift"], 0.02)

    def test_a_playlist_in_place_of_a_build_is_refused(self):
        with open(self.p("list.mp4"), "w") as f:
            f.write("ffconcat version 1.0\nfile 'old.mp4'\nduration 6\n")
        code, out, err = self.compare("list.mp4", "old.json")
        self.assertEqual((code, out), (2, ""), err)
        self.assertEqual(len(err.splitlines()), 1, err)

    def test_same_picture_encoded_again_is_same(self):
        make_film(self.p("again.mp4"), [("A", 50), ("B", 50), ("C", 50)], crf=40)
        code, out, err = self.compare("again.mp4", "old.json")
        self.assertEqual(code, 0, out + err)

    def test_changed_picture_with_the_same_timing(self):
        make_film(self.p("pic.mp4"), [("A", 50), ("B", 50), ("C", 50)], box_in="B")
        code, rep, shots = self.compare_json("pic.mp4", "old.json")
        self.assertEqual(code, 1)
        self.assertEqual({k: v["verdict"] for k, v in shots.items()},
                         {"A": "same", "B": "picture changed", "C": "same"})

    def test_moving_picture_with_a_fractional_shift(self):
        # Shot B scrolls; the new build shows it half a frame later in the shot (the cue file moves it 0.02 s
        # earlier), so no new frame is the old one: the old frame lies between two new ones.
        make_film(self.p("scroll_old.mp4"), [("A", 50), ("S", 50), ("C", 50)])
        cues = [("A", 0, 1.98), ("B", 1.98, 3.98), ("C", 3.98, 5.98)]
        cue_file(self.p("scroll.json"), 5.98, cues, [("a-1", "A", 1.0), ("c-1", "C", 4.98)])
        cue_file(self.p("scroll_old.json"), 6.0, OLD_SHOTS, [("a-1", "A", 1.0), ("c-1", "C", 5.0)])
        make_film(self.p("scroll_new.mp4"), [("A", 50), ("S+", 50), ("C", 50)])
        code, rep, shots = self.compare_json("scroll_new.mp4", "scroll.json",
                                             old="scroll_old.mp4", old_cues="scroll_old.json")
        self.assertEqual({k: v["verdict"] for k, v in shots.items()}, {"A": "same", "B": "same", "C": "same"}, rep)
        self.assertEqual(shots["B"]["shift"], -0.02)
        # The same shot with a caption added is a changed picture.
        make_film(self.p("scroll_cap.mp4"), [("A", 50), ("S+", 50), ("C", 50)], edit=("S+", CAPTION))
        code, rep, shots = self.compare_json("scroll_cap.mp4", "scroll.json",
                                             old="scroll_old.mp4", old_cues="scroll_old.json")
        self.assertEqual({k: v["verdict"] for k, v in shots.items()},
                         {"A": "same", "B": "picture changed", "C": "same"}, rep)
        # And with the caption removed: the old build has it, the new one does not.
        code, rep, shots = self.compare_json("scroll_new.mp4", "scroll.json",
                                             old="scroll_cap.mp4", old_cues="scroll.json")
        self.assertEqual(shots["B"]["verdict"], "picture changed", rep)

    def test_a_frame_outside_the_shot_is_never_compared(self):
        # Shot B is two frames long and moves half a frame later; the new frame after it belongs to another shot.
        # Compared with that frame, the motion allowed would hide the caption added to B.
        make_film(self.p("short_old.mp4"), [("A", 50), ("B", 2), ("C", 48)])
        cue_file(self.p("short_old.json"), 4.0, [("A", 0, 2.0), ("B", 2.0, 2.08), ("C", 2.08, 4.0)], [])
        make_film(self.p("short_new.mp4"), [("A", 50), ("B", 2), ("D", 48)], edit=("B", CAPTION))
        cue_file(self.p("short_new.json"), 4.0, [("A", 0, 2.02), ("B", 2.02, 2.10), ("D", 2.10, 4.0)], [])
        code, rep, shots = self.compare_json("short_new.mp4", "short_new.json",
                                             old="short_old.mp4", old_cues="short_old.json")
        self.assertEqual(shots["B"]["verdict"], "picture changed", rep)
        self.assertEqual(shots["A"]["verdict"], "same", rep)

    def test_changed_two_frame_shot_before_a_shot_that_starts_with_the_old_picture(self):
        # Shot B is a still picture for two frames. The new build adds a caption to it and moves it half a frame
        # later; the shot after it now starts with B's old picture, which must not stand in for B.
        make_film(self.p("two_old.mp4"), [("B", 50), ("P", 2), ("D", 48)])
        cue_file(self.p("two_old.json"), 4.0, [("A", 0, 2.0), ("B", 2.0, 2.08), ("C", 2.08, 4.0)], [])
        make_film(self.p("two_new.mp4"), [("B", 50), ("P", 2), ("A", 48)], edit=("P", CAPTION))
        cue_file(self.p("two_new.json"), 4.0, [("A", 0, 2.02), ("B", 2.02, 2.10), ("E", 2.10, 4.0)], [])
        code, rep, shots = self.compare_json("two_new.mp4", "two_new.json",
                                             old="two_old.mp4", old_cues="two_old.json")
        self.assertEqual(code, 1)
        self.assertEqual(shots["B"]["verdict"], "picture changed", rep)

    def test_one_frame_written_to_the_millisecond_is_same(self):
        # At 30 fps frame 31 starts at 1.0333 s and frame 32 at 1.0667 s: 1.033 to 1.067 is one frame.
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=3", "-c:v", "libx264", "-preset", "ultrafast",
               self.p("ms30.mp4"))
        cue_file(self.p("ms_old.json"), 3.0, [("A", 0, 3.0)], [("a-1", "A", 1.033)])
        for time, verdict in ((1.067, "same"), (1.1, "retimed")):
            cue_file(self.p("ms_new.json"), 3.0, [("A", 0, 3.0)], [("a-1", "A", time)])
            code, rep, shots = self.compare_json("ms30.mp4", "ms_new.json", old="ms30.mp4", old_cues="ms_old.json")
            self.assertEqual(shots["A"]["verdict"], verdict, rep)

    def test_every_retimed_line_gives_a_reason(self):
        # Shot C grows by one frame (0.04 s) and a little more, in steps finer than the printed millisecond.
        seen = 0
        for n in range(12):
            end = 6.04 + n * 0.0004
            cue_file(self.p("len.json"), 6.2, [("A", 0, 2.0), ("B", 2.0, 4.0), ("C", 4.0, end)], OLD_CUES)
            _, out, err = self.compare("old.mp4", "len.json")
            for line in out.splitlines():
                if "retimed" in line:
                    seen += 1
                    self.assertRegex(line, r"retimed: length \+0\.\d{3}$")
        self.assertGreater(seen, 0)

    def test_control_characters_in_ids_never_reach_the_terminal(self):
        bad = "b\x1b[31m\x9b2J\x7f\n\u202eword"
        shots = [("A", 0, 2.0), ("B\x1b[2J", 2.0, 4.0), ("C", 4.0, 6.0)]
        cue_file(self.p("esc_old.json"), 6.0, shots, [(bad, "B\x1b[2J", 3.0)])
        cue_file(self.p("esc_new.json"), 6.0, shots, [(bad, "B\x1b[2J", 3.5)])
        cue_file(self.p("esc_bad.json"), 6.0, shots, [(bad, "B\x1b[2J", 5.0), ("c", "Z\x1b[2J", 5.0)])
        results = [self.compare("old.mp4", "esc_new.json", *extra, old_cues="esc_old.json")
                   for extra in ((), ("--json",))]
        results.append(run_script("buildcompare.py", "check", self.p("esc_bad.json")))
        self.assertEqual([r[0] for r in results], [1, 1, 2], results)
        for _, out, err in results:
            self.assertTrue(all(c.isprintable() or c == "\n" for c in out + err), repr(out + err))
        self.assertIn("cue b\\u001b[31m", results[0][1])
        self.assertEqual(json.loads(results[1][1])["shots"][1]["cues"][0]["id"], bad)

    def test_change_in_the_sampled_frame_alone(self):
        # Shot B is a still picture; the new build changes only its frame 25, the one at its middle.
        make_film(self.p("still_old.mp4"), [("A", 50), ("P", 50), ("C", 50)])
        make_film(self.p("still_new.mp4"), [("A", 50), ("P", 50), ("C", 50)],
                  edit=("P", BOX + ":enable='eq(n,25)'"))
        code, rep, shots = self.compare_json("still_new.mp4", "old.json", old="still_old.mp4")
        self.assertEqual(code, 1)
        self.assertEqual({k: v["verdict"] for k, v in shots.items()},
                         {"A": "same", "B": "picture changed", "C": "same"})

    def test_whole_frame_brightness_change(self):
        make_film(self.p("bright.mp4"), [("A", 50), ("B", 50), ("C", 50)],
                  edit=("B", "lutyuv=y='clip(val+32,0,255)'"))
        code, rep, shots = self.compare_json("bright.mp4", "old.json")
        self.assertEqual({k: v["verdict"] for k, v in shots.items()},
                         {"A": "same", "B": "picture changed", "C": "same"}, rep)
        self.assertEqual(shots["B"]["measure"], "blocks")

    def test_one_frame_of_timing_is_same(self):
        # Shot B got exactly one frame longer and its keyed word one frame later: within one frame, so same.
        make_film(self.p("one.mp4"), [("A", 50), ("B", 51), ("C", 50)])
        cue_file(self.p("one.json"), 6.04, [("A", 0, 2.0), ("B", 2.0, 4.04), ("C", 4.04, 6.04)],
                 [("a-1", "A", 1.0), ("b-early", "B", 2.4), ("b-word", "B", 3.04), ("c-1", "C", 5.04)])
        code, rep, shots = self.compare_json("one.mp4", "one.json")
        self.assertEqual(code, 0, rep)
        # Two frames is more than one: retimed.
        make_film(self.p("two.mp4"), [("A", 50), ("B", 52), ("C", 50)])
        cue_file(self.p("two.json"), 6.08, [("A", 0, 2.0), ("B", 2.0, 4.08), ("C", 4.08, 6.08)],
                 [("a-1", "A", 1.0), ("b-early", "B", 2.4), ("b-word", "B", 3.08), ("c-1", "C", 5.08)])
        code, rep, shots = self.compare_json("two.mp4", "two.json")
        self.assertEqual(code, 1)
        self.assertEqual(shots["B"]["verdict"], "retimed")
        self.assertEqual(shots["B"]["cues"], [{"id": "b-word", "change": 0.08}])
        self.assertEqual(shots["C"]["verdict"], "same")

    def test_added_and_removed_shots(self):
        make_film(self.p("swap.mp4"), [("A", 50), ("C", 50), ("D", 50)])
        cue_file(self.p("swap.json"), 6.0, [("A", 0, 2.0), ("C", 2.0, 4.0), ("D", 4.0, 6.0)],
                 [("a-1", "A", 1.0), ("c-1", "C", 3.0)])
        code, rep, shots = self.compare_json("swap.mp4", "swap.json")
        self.assertEqual(code, 1)
        self.assertEqual(shots["B"]["verdict"], "removed")
        self.assertEqual(shots["D"]["verdict"], "added")
        self.assertEqual(shots["C"]["verdict"], "same")
        self.assertEqual(shots["C"]["shift"], -2.0)
        self.assertEqual(shots["A"]["verdict"], "same")

    def test_reads_the_films_and_never_writes_them(self):
        files = ["old.mp4", "old.json"]
        before = {f: digest(self.p(f)) for f in files}
        listing = sorted(os.listdir(self.d))
        self.compare("old.mp4", "old.json")
        self.assertEqual({f: digest(self.p(f)) for f in files}, before)
        self.assertEqual(sorted(os.listdir(self.d)), listing)

    def test_unreadable_input_is_exit_2(self):
        code, _, err = self.compare("missing.mp4", "old.json")
        self.assertEqual(code, 2)
        self.assertIn("buildcompare compare", err)
        bad = self.p("bad.json")
        with open(bad, "w") as f:
            json.dump({"version": 1}, f)
        code, _, err = self.compare("old.mp4", "bad.json")
        self.assertEqual(code, 2)
        self.assertIn("missing field 'end'", err)
        code, _, _ = run_script("buildcompare.py", "compare", "--old", self.p("old.mp4"))
        self.assertEqual(code, 2)


VALID = {
    "version": 1, "end": 6.0,
    "shots": [{"id": "A", "start": 0, "end": 2.0}, {"id": "B", "start": 2.0, "end": 4.0},
              {"id": "C", "start": 4.0, "end": 6.0}],
    "cues": [{"id": "a-1", "shot": "A", "time": 1.0, "what": "a click"},
             {"id": "b-1", "shot": "B", "time": 3.0, "what": "a turn"}],
}


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, data=None, raw=None):
        path = os.path.join(self.tmp.name, "cues.json")
        with open(path, "w") as f:
            f.write(raw if raw is not None else json.dumps(data))
        return run_script("buildcompare.py", "check", path)

    def test_valid_file_passes(self):
        code, out, err = self.check(VALID)
        self.assertEqual(code, 0, err)
        self.assertIn("valid, 3 shots, 2 cues", out)

    def test_each_refusal_names_the_entry(self):
        def edit(fn):
            d = copy.deepcopy(VALID)
            fn(d)
            return d

        cases = {
            "missing top field": (edit(lambda d: d.pop("end")), "missing field 'end'"),
            "missing shot field": (edit(lambda d: d["shots"][1].pop("start")), "shots[1] 'B': missing field 'start'"),
            "missing cue field": (edit(lambda d: d["cues"][0].pop("what")), "cues[0] 'a-1': missing field 'what'"),
            "time not a number": (edit(lambda d: d["cues"][1].update(time="3.0")),
                                  "cues[1] 'b-1': 'time' must be a finite number"),
            "time is a boolean": (edit(lambda d: d["shots"][0].update(end=True)),
                                  "shots[0] 'A': 'end' must be a finite number"),
            "repeated shot id": (edit(lambda d: d["shots"][2].update(id="B")), "shots[2] 'B': repeated shot id"),
            "repeated cue id": (edit(lambda d: d["cues"][1].update(id="a-1")), "cues[1] 'a-1': repeated cue id"),
            "cue outside its shot": (edit(lambda d: d["cues"][1].update(time=4.5)),
                                     "cues[1] 'b-1': time 4.5 is outside shot 'B'"),
            "cue names unknown shot": (edit(lambda d: d["cues"][0].update(shot="Z")),
                                       "cues[0] 'a-1': names unknown shot 'Z'"),
            "overlapping shots": (edit(lambda d: d["shots"][2].update(start=3.5)),
                                  "shots[2] 'C': starts at 3.5, inside shots[1] 'B'"),
            "shot past the end": (edit(lambda d: d["shots"][2].update(end=6.5)),
                                  "shots[2] 'C': end 6.5 is past the film's end"),
            "cue past the end": (edit(lambda d: (d["shots"][2].update(end=7.0), d["cues"][1].update(shot="C", time=6.8))),
                                 "cues[1] 'b-1': time 6.8 is past the film's end"),
            "end not finite": (edit(lambda d: d.update(end=float("inf"))), "'end' must be a finite number"),
            "time too large for a float": (edit(lambda d: d["cues"][1].update(time=10 ** 400)),
                                           "cues[1] 'b-1': 'time' must be a finite number"),
            "end too large for a float": (edit(lambda d: d.update(end=10 ** 400)),
                                          "'end' must be a finite number above 0"),
        }
        for name, (data, message) in cases.items():
            with self.subTest(name):
                code, _, err = self.check(data)
                self.assertEqual(code, 2, err)
                self.assertIn(message, err)

    def test_a_sounds_flag_that_is_not_true_or_false_is_refused(self):
        data = json.loads(json.dumps(VALID))
        data["cues"][0]["sounds"] = "yes"
        code, _, err = self.check(data)
        self.assertEqual(code, 2)
        self.assertIn("'sounds' must be true or false", err)

    def test_nan_and_infinity_in_the_file_are_refused(self):
        raw = json.dumps(VALID).replace('"time": 3.0', '"time": NaN').replace('"end": 2.0', '"end": Infinity')
        code, _, err = self.check(raw=raw)
        self.assertEqual(code, 2)
        self.assertIn("cues[1] 'b-1': 'time' must be a finite number, got nan", err)
        self.assertIn("shots[0] 'A': 'end' must be a finite number, got inf", err)

    def test_not_json_is_exit_2(self):
        code, _, err = self.check(raw="{not json")
        self.assertEqual(code, 2)
        self.assertIn("is not valid JSON", err)


if __name__ == "__main__":
    unittest.main()
