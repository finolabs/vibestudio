import json
import os
import shutil
import subprocess
import tempfile
import unittest

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import CLEAN_FILM, PROFILE, ffmpeg, image_width, run_script  # noqa: E402

SIZE = "180x320"  # 9:16, small to keep the tests fast


def make_clip(path, parts, size=SIZE):
    """parts: list of (lavfi source, seconds); concatenated into one clip."""
    args, labels = [], ""
    for i, (src, secs) in enumerate(parts):
        sep = ":" if "=" in src else "="
        args += ["-f", "lavfi", "-i", f"{src}{sep}s={size}:r=25:d={secs}"]
        labels += f"[{i}:v]"
    ffmpeg(*args, "-filter_complex", f"{labels}concat=n={len(parts)}:v=1:a=0,format=yuv420p[v]",
           "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", path)


class SheetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def sheet(self, shot, clip, name):
        out = os.path.join(self.dir, name)
        code, stdout, err = run_script("framecritic.py", "sheet", "--film", CLEAN_FILM, "--profile", PROFILE,
                                       "--shot", shot, "--input", clip, "--out", out)
        with open(os.path.join(out, "deterministic.json")) as f:
            findings = json.load(f)["findings"]
        return code, findings, out, err

    def test_black_first_frame_is_p0(self):
        clip = os.path.join(self.dir, "black.mp4")
        make_clip(clip, [("color=c=black", 0.5), ("testsrc2", 3.5)])
        code, findings, _, err = self.sheet("01", clip, "black")
        self.assertEqual(code, 1, err)
        self.assertTrue(any(f["rule"] == "J39" and f["severity"] == "P0" for f in findings))

    def test_still_stretch_is_p1_freeze(self):
        clip = os.path.join(self.dir, "freeze.mp4")
        make_clip(clip, [("color=c=red", 4), ("testsrc2", 1)])
        code, findings, _, err = self.sheet("02", clip, "freeze")
        self.assertEqual(code, 0, err)
        hits = [f for f in findings if f["rule"] == "freeze"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["severity"], "P1")

    def test_short_clip_is_p1_duration(self):
        clip = os.path.join(self.dir, "short.mp4")
        make_clip(clip, [("testsrc2", 3)])
        code, findings, _, err = self.sheet("01", clip, "short")
        self.assertEqual(code, 0, err)
        self.assertTrue(any(f["rule"] == "duration" and f["severity"] == "P1" for f in findings))

    def test_clean_clip_has_no_findings_and_a_full_sheet(self):
        clip = os.path.join(self.dir, "clean.mp4")
        make_clip(clip, [("testsrc2", 4)])
        code, findings, out, err = self.sheet("01", clip, "clean")
        self.assertEqual(code, 0, err)
        self.assertEqual(findings, [])
        self.assertTrue(os.path.isfile(os.path.join(out, "sheet.png")))
        self.assertEqual(image_width(os.path.join(out, "sheet-360.png")), 360)
        with open(os.path.join(out, "index.json")) as f:
            index = json.load(f)
        self.assertEqual(len(index["tiles"]), 8)  # 4 s at 0.5 s steps
        self.assertEqual(index["tiles"][1]["film_time"], 0.5)

    def test_landscape_clip_gets_the_16_9_grid(self):
        clip = os.path.join(self.dir, "wide.mp4")
        make_clip(clip, [("testsrc2", 4)], size="320x180")
        code, _, out, err = self.sheet("01", clip, "wide")
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isfile(os.path.join(out, "sheet.png")))
        with open(os.path.join(out, "index.json")) as f:
            self.assertEqual(json.load(f)["aspect"], "16:9")

    def test_still_input_is_one_tile(self):
        still = os.path.join(self.dir, "still.png")
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={SIZE}", "-frames:v", "1", still)
        code, findings, out, err = self.sheet("02", still, "still")
        self.assertEqual(code, 0, err)
        with open(os.path.join(out, "index.json")) as f:
            self.assertEqual(len(json.load(f)["tiles"]), 1)
        self.assertFalse(any(f["rule"] in ("freeze", "duration") for f in findings))

    def at(self, clip, times, name, *extra):
        out = os.path.join(self.dir, name)
        code, _, err = run_script("framecritic.py", "sheet", "--film", CLEAN_FILM, "--profile", PROFILE,
                                  "--shot", "02", "--input", clip, "--out", out, "--at", times, *extra)
        return code, out, err

    def test_at_takes_the_chosen_film_times_in_the_order_given(self):
        clip = os.path.join(self.dir, "at.mp4")
        make_clip(clip, [("testsrc2", 5)])
        for name, extra, clip_times in (("plain", (), [2.2, 0.0]), ("start", ("--input-start", "3"), [3.2, 1.0])):
            with self.subTest(name):
                code, out, err = self.at(clip, "6.2,4", name, *extra)
                self.assertEqual(code, 0, err)
                with open(os.path.join(out, "index.json")) as f:
                    index = json.load(f)
                self.assertEqual([t["film_time"] for t in index["tiles"]], [6.2, 4.0])
                self.assertEqual([t["clip_time"] for t in index["tiles"]], clip_times)
                self.assertEqual(sorted(index), ["aspect", "columns", "input", "input_start", "shot",
                                                 "shot_seconds", "step_s", "still", "tiles"])

    def test_at_outside_the_shot_or_the_clip_or_not_a_number_is_refused_with_one_line(self):
        clip = os.path.join(self.dir, "at-bad.mp4")
        make_clip(clip, [("testsrc2", 2)])  # shot 02 runs from 4 s, so the clip ends at 6 s
        still = os.path.join(self.dir, "at.png")
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={SIZE}", "-frames:v", "1", still)
        cases = [(clip, "3.9"), (clip, "100"), (clip, "7"), (clip, "5,6.5"), (clip, "nan"),
                 (clip, "inf"), (clip, "two"), (clip, ""), (clip, ","), (clip, "5,"), (clip, "-1,5"), (still, "5")]
        for n, (source, times) in enumerate(cases):
            with self.subTest(times=times, source=os.path.basename(source)):
                code, out, err = self.at(source, times, f"bad-{n}")
                self.assertEqual(code, 2, err)
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertIn("--at", err)
                self.assertFalse(os.path.exists(os.path.join(out, "sheet.png")))

    def tile_colours(self, out, count):
        """The strongest channel of each tile in one row, read above the grid's caption band."""
        found = []
        for k in range(count):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(out, "sheet.png"), "-vf",
                                  f"format=rgb24,crop=1:1:{4 + k * 184 + 90}:104", "-f", "rawvideo", "-"],
                                 capture_output=True, check=True).stdout
            found.append("rgb"[raw.index(max(raw))])
        return "".join(found)

    def colour_clip(self, name, colours, rate, *encode):
        """One frame of each colour, `rate` frames a second."""
        path, raw = os.path.join(self.dir, name), os.path.join(self.dir, name + ".rgb")
        rgb = {"red": b"\xff\0\0", "lime": b"\0\xff\0", "blue": b"\0\0\xff"}
        w, h = (int(v) for v in SIZE.split("x"))
        with open(raw, "wb") as f:
            for colour in colours:
                f.write(rgb[colour] * (w * h))
        ffmpeg("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", SIZE, "-r", str(rate), "-i", raw,
               "-pix_fmt", "yuv420p", "-c:v", "libx264", *encode, path)
        return path

    def test_at_shows_the_frame_on_screen_at_that_time(self):
        clip = self.colour_clip("two.mp4", ["red", "blue"], 1)  # red at 0 s, blue at 1 s; shot 02 starts at 4 s
        cases = {"between two frames, at a frame's time and after it, at 0 and in the last frame":
                     ("4.5,4.999,5,5.001,4,5.999", (), "rrbbrb"),
                 "with --input-start": ("4,4.499,4.5,5.4", ("--input-start", "3.5"), "rrbb")}
        for n, (label, (times, extra, colours)) in enumerate(cases.items()):
            with self.subTest(label):
                code, out, err = self.at(clip, times, f"two-{n}", *extra)
                self.assertEqual(code, 0, err)
                self.assertEqual(self.tile_colours(out, len(colours)), colours)
                with open(os.path.join(out, "index.json")) as f:
                    self.assertEqual([t["film_time"] for t in json.load(f)["tiles"]],
                                     [float(t) for t in times.split(",")])

    def test_at_follows_the_shown_order_of_reordered_frames(self):
        clip = self.colour_clip("reordered.mp4", ["red", "lime", "blue"] * 4, 25,
                                "-bf", "3", "-x264-params", "b-adapt=0")
        code, out, err = self.at(clip, "4.039,4.04,4.1,4.239,4.479", "reordered")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.tile_colours(out, 5), "rgbbb")

    def test_at_before_the_first_frame_of_a_late_picture_is_refused(self):
        clip = os.path.join(self.dir, "late.mp4")
        ffmpeg("-f", "lavfi", "-i", "anullsrc=d=2", "-itsoffset", "1", "-f", "lavfi", "-i",
               f"color=red:s={SIZE}:r=25:d=1", "-map", "1:v", "-map", "0:a", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-c:a", "aac", clip)
        code, out, err = self.at(clip, "4.5", "late-early")
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("no frame at 4.5 s", err)
        self.assertFalse(os.path.exists(os.path.join(out, "sheet.png")))
        code, out, err = self.at(clip, "5.5", "late-after")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.tile_colours(out, 1), "r")

    def refused(self, clip, out):
        code, _, err = run_script("framecritic.py", "sheet", "--film", CLEAN_FILM, "--profile", PROFILE,
                                  "--shot", "01", "--input", clip, "--out", out)
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.splitlines()), 1, err)
        return err

    def test_a_link_at_any_output_is_refused_before_anything_is_written(self):
        still = os.path.join(self.dir, "still.png")
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={SIZE}", "-frames:v", "1", still)
        victim = os.path.join(self.dir, "victim.txt")
        with open(victim, "w") as f:
            f.write("keep me")
        for name in ("sheet.png", "sheet-360.png", "index.json", "deterministic.json"):
            with self.subTest(name):
                out = os.path.join(self.dir, "out-" + name)
                os.makedirs(out)
                os.symlink(victim, os.path.join(out, name))
                self.assertIn(name, self.refused(still, out))
                self.assertEqual(os.listdir(out), [name])
                with open(victim) as f:
                    self.assertEqual(f.read(), "keep me")

    def test_a_link_for_the_render_is_refused_wherever_it_lies(self):
        film = os.path.join(self.dir, "film")
        shutil.copytree(CLEAN_FILM, film)
        private = os.path.join(self.dir, "private.mp4")
        make_clip(private, [("testsrc2", 4)])
        elsewhere = os.path.join(self.dir, "elsewhere")
        os.makedirs(elsewhere)
        shutil.copyfile(private, os.path.join(elsewhere, "clip.mp4"))
        os.symlink(elsewhere, os.path.join(film, "linkdir"))
        os.symlink(private, os.path.join(film, "render.mp4"))
        os.symlink(private, os.path.join(self.dir, "outside.mp4"))
        cases = {"a linked render in the film": os.path.join(film, "render.mp4"),
                 "a render reached through a linked folder of the film": os.path.join(film, "linkdir", "clip.mp4"),
                 "a linked render outside the film": os.path.join(self.dir, "outside.mp4")}
        for n, (label, clip) in enumerate(cases.items()):
            with self.subTest(label):
                out = os.path.join(self.dir, f"out-{n}")
                code, _, err = run_script("framecritic.py", "sheet", "--film", film, "--profile", PROFILE,
                                          "--shot", "01", "--input", clip, "--out", out)
                self.assertEqual(code, 2, err)
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertFalse(os.path.exists(out))

    def test_a_render_typed_with_another_case_is_refused_through_a_linked_folder(self):
        film = os.path.join(self.dir, "Film")
        shutil.copytree(CLEAN_FILM, film)
        spelled = os.path.join(self.dir, "film")
        try:
            same = os.path.samefile(film, spelled)
        except OSError:
            same = False
        if not same:
            self.skipTest("this filesystem tells the two spellings apart")
        elsewhere = os.path.join(self.dir, "elsewhere")
        os.makedirs(elsewhere)
        make_clip(os.path.join(elsewhere, "clip.mp4"), [("testsrc2", 4)])
        os.symlink(elsewhere, os.path.join(film, "linkdir"))
        out = os.path.join(self.dir, "out-case")
        code, _, err = run_script("framecritic.py", "sheet", "--film", film, "--profile", PROFILE,
                                  "--shot", "01", "--input", os.path.join(spelled, "linkdir", "clip.mp4"),
                                  "--out", out)
        self.assertEqual(code, 2, err)
        self.assertFalse(os.path.exists(out))

    def test_freeze_s_that_is_not_a_positive_number_is_refused_before_anything_is_written(self):
        clip = os.path.join(self.dir, "clean.mp4")
        make_clip(clip, [("testsrc2", 4)])
        values = ["2,negate", True, float("inf"), 0]
        for n, value in enumerate(values):
            with self.subTest(value=repr(value)):
                with open(PROFILE, encoding="utf-8") as f:
                    data = json.load(f)
                data["freeze_s"] = value
                profile = os.path.join(self.dir, f"profile-{n}.json")
                with open(profile, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                out = os.path.join(self.dir, f"out-freeze-{n}")
                code, _, err = run_script("framecritic.py", "sheet", "--film", CLEAN_FILM, "--profile", profile,
                                          "--shot", "01", "--input", clip, "--out", out)
                self.assertEqual(code, 2, err)
                self.assertIn("freeze_s", err)
                self.assertFalse(os.path.exists(out))

    def test_a_freeze_s_too_large_for_a_float_exits_2_without_a_traceback(self):
        clip = os.path.join(self.dir, "clean-big.mp4")
        make_clip(clip, [("testsrc2", 4)])
        with open(PROFILE, encoding="utf-8") as f:
            data = json.load(f)
        data["freeze_s"] = 10 ** 309
        profile = os.path.join(self.dir, "profile-big.json")
        with open(profile, "w", encoding="utf-8") as f:
            json.dump(data, f)
        out = os.path.join(self.dir, "out-freeze-big")
        code, _, err = run_script("framecritic.py", "sheet", "--film", CLEAN_FILM, "--profile", profile,
                                  "--shot", "01", "--input", clip, "--out", out)
        self.assertEqual(code, 2, err)
        self.assertIn("freeze_s", err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(os.path.exists(out))

    def test_a_film_folder_reached_through_a_link_still_works_for_the_sheet(self):
        link = os.path.join(self.dir, "film-link")
        os.symlink(CLEAN_FILM, link)
        clip = os.path.join(self.dir, "clean.mp4")
        make_clip(clip, [("testsrc2", 4)])
        code, _, err = run_script("framecritic.py", "sheet", "--film", link, "--profile", PROFILE,
                                  "--shot", "01", "--input", clip, "--out", os.path.join(self.dir, "linked-film"))
        self.assertEqual(code, 0, err)

    def test_a_playlist_named_like_a_clip_or_a_still_is_refused(self):
        make_clip(os.path.join(self.dir, "private.mp4"), [("testsrc2", 4)])
        for name in ("clip.mp4", "clip.mkv", "clip.png"):
            with self.subTest(name):
                path, out = os.path.join(self.dir, name), os.path.join(self.dir, "out-" + name)
                with open(path, "w") as f:
                    f.write("ffconcat version 1.0\nfile 'private.mp4'\n")
                self.refused(path, out)
                self.assertFalse(os.path.exists(os.path.join(out, "sheet.png")))

    def test_a_still_named_like_a_pattern_is_read_itself(self):
        # As an image sequence, a%02d.jpg would read a01.jpg.
        for name, colour in (("a01.jpg", "black"), ("white.jpg", "white")):
            ffmpeg("-f", "lavfi", "-i", f"color={colour}:s={SIZE}", "-frames:v", "1", "-update", "1",
                   os.path.join(self.dir, name))
        still = os.path.join(self.dir, "a%02d.jpg")
        shutil.copyfile(os.path.join(self.dir, "white.jpg"), still)
        code, findings, _, err = self.sheet("02", still, "pattern")
        self.assertEqual((code, findings), (0, []), err)

    def test_the_usual_formats_are_read(self):
        for name in ("a.jpg", "a.bmp", "a.mov", "a.mkv", "a.webm"):
            with self.subTest(name):
                path = os.path.join(self.dir, name)
                one = ["-frames:v", "1", "-update", "1"] if name.endswith(("jpg", "bmp")) else []
                video = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"] if name[2:] in ("mov", "mkv") else []
                ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r=25:d=4", *one, *video, path)
                code, _, _, err = self.sheet("01", path, "out-" + name)
                self.assertEqual(code, 0, err)

    def test_a_turned_clip_gets_the_grid_of_the_picture_as_shown(self):
        flat = os.path.join(self.dir, "flat.mp4")
        make_clip(flat, [("testsrc2", 4)], size="320x180")
        for turn in ("90", "270"):
            with self.subTest(turn):
                clip = os.path.join(self.dir, f"turned-{turn}.mp4")
                ffmpeg("-display_rotation", turn, "-i", flat, "-c", "copy", clip)
                code, _, out, err = self.sheet("01", clip, "turned-" + turn)
                self.assertEqual(code, 0, err)
                with open(os.path.join(out, "index.json")) as f:
                    self.assertEqual(json.load(f)["aspect"], "9:16")


if __name__ == "__main__":
    unittest.main()
