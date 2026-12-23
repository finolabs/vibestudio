import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(PLUGIN, "scripts")
sys.path.insert(0, SCRIPTS)
import catalogue  # noqa: E402
import detect  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import two_spellings  # noqa: E402

URL = "https://example.org/test-platform-help"
ROW = {"id": "test-feed", "name": "Test feed", "aspects": ["9:16"], "max_length_s": 2, "loudness_lufs": -14,
       "true_peak_dbtp": -1, "safe_zone": {"top": 0.1, "bottom": 0.2, "left": 0.05, "right": 0.05},
       "max_hold_s": 1.5, "hook_s": 3, "notes": {},
       "sources": [{"fields": catalogue.PLATFORM_VALUES, "url": URL, "read": "2026-12-05"}]}


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   stdin=subprocess.DEVNULL, check=True, capture_output=True)


def review(*args):
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "review.py"), *args], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


class Measure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        # 16:9, 4 s: black 0-1, red 1-3, blue 3-4; a tone at about -21 LUFS.
        cls.film = os.path.join(d, "film.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=black:s=320x180:r=25:d=1",
               "-f", "lavfi", "-i", "color=red:s=320x180:r=25:d=2",
               "-f", "lavfi", "-i", "color=blue:s=320x180:r=25:d=1",
               "-f", "lavfi", "-i", "sine=f=997:d=4",
               "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0,format=yuv420p[v]",
               "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", cls.film)
        cls.data = os.path.join(d, "data")
        os.makedirs(cls.data)
        with open(os.path.join(cls.data, "platforms.json"), "w") as f:
            json.dump({"version": 1, "platforms": [ROW]}, f)
        out = os.path.join(d, "m")
        code, _, err = review("measure", "--film", cls.film, "--platform", "test-feed", "--out", out,
                              "--data", cls.data)
        assert code == 0, err
        cls.out = out
        with open(os.path.join(out, "measure.json")) as f:
            cls.m = json.load(f)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_format_and_overview(self):
        f = self.m["format"]
        self.assertEqual((f["width"], f["height"], f["fps"]), (320, 180, 25.0))
        self.assertAlmostEqual(f["duration_s"], 4.0, delta=0.1)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "cuts.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.out, "sheet-01.png")))
        self.assertTrue(self.m["picture"]["black_first_frame"])

    def test_hook(self):
        h = self.m["hook"]
        self.assertEqual(h["seconds"], 3.0)
        self.assertEqual(h["scene_changes"], 1)
        self.assertTrue(h["speech_level_sound"])
        self.assertGreater(h["luma_change"], 20)

    def test_checks_name_limit_and_source(self):
        rows = {c["id"]: c for c in self.m["checks"]}
        self.assertEqual(set(rows), {"aspect", "length", "hold", "loudness"})
        for c in rows.values():
            self.assertEqual(set(c), {"id", "where", "measured", "limit", "source"})
            self.assertEqual(c["source"], URL)
        self.assertEqual(rows["aspect"]["limit"], ["9:16"])
        self.assertEqual(rows["length"]["limit"], 2)
        self.assertEqual(rows["hold"]["where"], [1.0, 3.0])
        self.assertAlmostEqual(rows["loudness"]["measured"], -21.07, delta=1.0)

    def test_the_interview_in_the_same_folder_is_kept(self):
        out = os.path.join(self.tmp.name, "with-interview")
        os.makedirs(out)
        with open(os.path.join(out, "review.json"), "w") as f:
            f.write('{"version": 1}')
        args = ("measure", "--film", self.film, "--platform", "test-feed", "--out", out, "--data", self.data)
        code, _, err = review(*args)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isfile(os.path.join(out, "measure.json")))
        with open(os.path.join(out, "review.json")) as f:
            self.assertEqual(f.read(), '{"version": 1}')
        code, _, err = review(*args)
        self.assertEqual(code, 2, "an earlier measurement is there")
        self.assertIn("--out", err)

    def test_playlist_is_refused(self):
        playlist = os.path.join(self.tmp.name, "list.m3u8")
        with open(playlist, "w") as f:
            f.write(f"#EXTM3U\n#EXTINF:4,\n{self.film}\n#EXT-X-ENDLIST\n")
        code, _, err = review("measure", "--film", playlist, "--platform", "test-feed",
                              "--out", os.path.join(self.tmp.name, "p"), "--data", self.data)
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)


SRT = "1\n00:00:00,200 --> 00:00:01,500\nHello\n\n2\n00:00:02,000 --> 00:00:03,000\nAgain\n"


class Apply(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        cls.film = os.path.join(d, "film.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=4", "-f", "lavfi", "-i", "sine=f=997:d=4",
               "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", cls.film)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_result_lands_in_the_output_folder_the_system_finds(self):
        given, real, collapsed = two_spellings(os.path.join(self.tmp.name, "spell"))
        plan = os.path.join(self.tmp.name, "plan-spell.json")
        with open(plan, "w") as f:
            json.dump({"operations": [{"cut": [[0, 1]]}]}, f)
        code, _, err = review("apply", "--film", self.film, "--plan", plan, "--out", given, "--compare", "0.5")
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(real)), ["apply.json", "compare", "film-reviewed.mp4"])
        self.assertEqual(os.listdir(collapsed), [])

    def run_plan(self, ops, *extra, film=None):
        Apply.n += 1
        plan = os.path.join(self.tmp.name, f"plan-{self.n}.json")
        with open(plan, "w") as f:
            json.dump({"operations": ops}, f)
        out = os.path.join(self.tmp.name, f"out-{self.n}")
        code, stdout, err = review("apply", "--film", film or self.film, "--plan", plan, "--out", out, *extra)
        record = None
        if code == 0:
            with open(os.path.join(out, "apply.json")) as f:
                record = json.load(f)
        return code, record, stdout, err

    def duration(self, path):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     path], capture_output=True, text=True, check=True).stdout)

    def test_cut_reorders_keeps_input_and_maps_compare_times(self):
        code, rec, _, err = self.run_plan([{"cut": [[3, 4], [0, 1]]}], "--compare", "3.5,0.5,2")
        self.assertEqual(code, 0, err)
        self.assertEqual(rec["sha256_before"], rec["sha256_after"])
        self.assertTrue(rec["output"].endswith("film-reviewed.mp4"))
        self.assertAlmostEqual(self.duration(rec["output"]), 2.0, delta=0.1)
        self.assertEqual([r["after_time"] for r in rec["compare"]], [0.5, 1.5, None])
        for r in rec["compare"][:2]:
            self.assertTrue(os.path.isfile(r["before"]) and os.path.isfile(r["after"]))

    def test_compare_inside_the_last_frame_records_no_file(self):
        code, rec, _, err = self.run_plan([{"cut": [[0, 4]]}], "--compare", "3.99")
        self.assertEqual(code, 0, err)
        row = rec["compare"][0]
        for side in ("before", "after"):
            self.assertTrue(row[side] is None or os.path.isfile(row[side]), row)
        self.assertIn("note", row)

    def test_loudness_reaches_target(self):
        code, rec, _, err = self.run_plan([{"loudness": {"lufs": -16, "true_peak": -1.5}}])
        self.assertEqual(code, 0, err)
        self.assertAlmostEqual(detect.loudness(rec["output"])["integrated_lufs"], -16, delta=1.0)

    def test_forged_loudnorm_in_title_is_not_used(self):
        planted = os.path.join(self.tmp.name, "planted.txt")
        fake = {"input_i": "-20", "input_tp": "-3", "input_lra": "1", "input_thresh": "-30",
                "target_offset": f"0,ametadata=mode=print:file={planted},loudnorm=I=-16"}  # ffmpeg prints 255 chars
        film = os.path.join(self.tmp.name, "silent-title.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=2", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
               "-t", "2", "-metadata", "title=" + json.dumps(fake, separators=(",", ":")), "-c:v", "libx264", "-preset", "ultrafast",
               "-pix_fmt", "yuv420p", "-c:a", "aac", film)
        code, _, _, err = self.run_plan([{"loudness": {"lufs": -16, "true_peak": -1.5}}], film=film)
        self.assertFalse(os.path.exists(planted))
        self.assertEqual(code, 2, err)
        self.assertIn("silent", err)

    def test_music_as_mp3_or_wav_is_ducked_under_the_film(self):
        for ext in ("mp3", "wav"):
            music = os.path.join(self.tmp.name, f"music.{ext}")
            ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=6", music)
            code, rec, _, err = self.run_plan([{"music": {"file": os.path.basename(music), "gain_db": -12, "duck": True}}])
            self.assertEqual(code, 0, f"{ext}: {err}")
            self.assertEqual(rec["sha256_before"], rec["sha256_after"])
            self.assertAlmostEqual(self.duration(rec["output"]), 4.0, delta=0.2)

    def test_subtitles_become_a_soft_track(self):
        srt = os.path.join(self.tmp.name, "good.srt")
        with open(srt, "w") as f:
            f.write(SRT)
        code, rec, stdout, err = self.run_plan([{"subtitles": {"file": os.path.basename(srt)}}])
        self.assertEqual(code, 0, err)
        codec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "s", "-show_entries",
                                "stream=codec_name", "-of", "csv=p=0", rec["output"]],
                               capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(codec, "mov_text")
        self.assertTrue(os.path.isfile(rec["output"][:-4] + ".srt"))
        self.assertIn("not burned in", stdout)

    def test_operation_after_subtitles_is_refused(self):
        with open(os.path.join(self.tmp.name, "last.srt"), "w") as f:
            f.write(SRT)
        code, _, _, err = self.run_plan([{"subtitles": {"file": "last.srt"}}, {"cut": [[0, 2]]}])
        self.assertEqual(code, 2, err)
        self.assertIn("subtitles must come last", err)

    def test_plan_path_outside_its_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as other:
            srt = os.path.join(other, "outside.srt")
            with open(srt, "w") as f:
                f.write(SRT)
            for name in (srt, os.path.relpath(srt, self.tmp.name)):
                code, _, _, err = self.run_plan([{"subtitles": {"file": name}}])
                self.assertEqual(code, 2, f"{name}: {err}")
                self.assertIn("inside the plan's folder", err)

    def test_bad_srt_and_playlist_are_refused(self):
        srt = os.path.join(self.tmp.name, "bad.srt")
        with open(srt, "w") as f:
            f.write("1\n00:00:02,000 --> 00:00:01,000\nBackwards\n")
        code, _, _, err = self.run_plan([{"subtitles": {"file": os.path.basename(srt)}}])
        self.assertEqual(code, 2)
        self.assertIn("start must come before end", err)
        playlist = os.path.join(self.tmp.name, "list.m3u8")
        with open(playlist, "w") as f:
            f.write(f"#EXTM3U\n#EXTINF:4,\n{self.film}\n#EXT-X-ENDLIST\n")
        code, _, _, err = self.run_plan([{"cut": [[0, 1]]}], film=playlist)
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)


class Platforms(unittest.TestCase):
    def test_shipped_file_is_valid(self):
        proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "catalogue.py"), "validate"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_row_without_sources_is_rejected(self):
        bad = copy.deepcopy(ROW)
        del bad["sources"]
        problems = []
        catalogue.check_platforms({"version": 1, "platforms": [bad]}, problems)
        self.assertTrue(problems)

    def test_value_without_source_is_rejected(self):
        bad = copy.deepcopy(ROW)
        bad["sources"][0]["fields"] = ["aspects"]
        problems = []
        catalogue.check_platforms({"version": 1, "platforms": [bad]}, problems)
        self.assertTrue(any("'max_length_s' has a value but no source" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
