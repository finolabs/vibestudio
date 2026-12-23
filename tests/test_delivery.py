import copy
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, PROFILE, ffmpeg, run_script  # noqa: E402

REPO = os.path.dirname(os.path.dirname(PLUGIN))
STUDIO_PROFILE = os.path.join(REPO, "tools", "delivery-profile.json")
CHECKS = ["video codec", "frame size", "sound", "faststart", "length", "loudness", "true peak"]

TARGETS = {
    "video_codec": "h264", "video_profile": "High", "pix_fmt": "yuv420p",
    "frame_sizes": [[160, 90], [90, 160]],
    "audio_codec": "aac", "sample_rate": 48000, "channels": 2,
    "max_s": 10, "target_tolerance": 0.05,
    "loudness_lufs": -14, "loudness_tolerance_lu": 1, "true_peak_max_dbtp": -1,
    "manual": ["captions read well", "one human listen"],
}


def tone(amp, rate=48000, d=2):
    # A 1 kHz sine at amplitude 0.2 in both channels measures -14.0 LUFS, true peak about -13.5 dBTP.
    return ["-f", "lavfi", "-i", f"aevalsrc={amp}*sin(2*PI*1000*t)|{amp}*sin(2*PI*1000*t):s={rate}:d={d}"]


def make_film(path, size="160x90", audio=None, pix_fmt="yuv420p", faststart=True, video=True, d=2):
    args = []
    if video:
        args += ["-f", "lavfi", "-i", f"color=c=gray:r=25:d={d}:s={size}"]
    args += tone(0.2, d=d) if audio is None else audio
    if video:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", pix_fmt]
    if args.count("-i") > 1 or not video:
        args += ["-c:a", "aac"]
    if faststart:
        args += ["-movflags", "+faststart"]
    ffmpeg(*args, "-shortest", path)


def verdicts(stdout):
    out = {}
    for line in stdout.splitlines():
        word = line.split(None, 1)[0] if line.strip() else ""
        if word in ("PASS", "FAIL"):
            rest = line[4:].strip()
            name = next(c for c in CHECKS if rest.startswith(c))
            out[name] = word
    return out


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        cls.films = {}
        specs = {
            "good": {},
            "codec": {"pix_fmt": "yuv444p"},
            "sound": {"audio": tone(0.2, 44100)},
            "nofast": {"faststart": False},
            "quiet": {"audio": tone(0.05)},
            "peak": {"audio": tone(0.98)},
            "silent": {"audio": ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=2"]},
            "faint": {"audio": tone(0.0002)},  # below the meter's floor: it reads -70.0 LUFS
            "nosound": {"audio": []},
            "long": {"d": 2.1},
        }
        for name, kw in specs.items():
            path = os.path.join(d, name + ".mp4")
            make_film(path, **kw)
            cls.films[name] = path
        cls.films["novideo"] = os.path.join(d, "novideo.m4a")
        make_film(cls.films["novideo"], video=False)
        # A quiet first sound track and a loud second one marked default, which ffmpeg would pick.
        cls.films["twotracks"] = os.path.join(d, "twotracks.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=c=gray:r=25:d=2:s=160x90", *tone(0.05), *tone(0.2),
               "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-disposition:a:0", "0", "-disposition:a:1", "default",
               "-movflags", "+faststart", "-shortest", cls.films["twotracks"])
        # The good film with its mdat box renamed: moov is there, mdat is not.
        cls.films["nomdat"] = os.path.join(d, "nomdat.mp4")
        with open(cls.films["good"], "rb") as f:
            data = bytearray(f.read())
        pos = 0
        while data[pos + 4:pos + 8] != b"mdat":
            pos += int.from_bytes(data[pos:pos + 4], "big")
        data[pos + 4:pos + 8] = b"free"
        with open(cls.films["nomdat"], "wb") as f:
            f.write(data)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def profile(self, **changes):
        targets = copy.deepcopy(TARGETS)
        for k, v in changes.items():
            if v is None:
                targets.pop(k, None)
            else:
                targets[k] = v
        path = os.path.join(self.tmp.name, f"profile-{self.id().rsplit('.', 1)[-1]}.json")
        with open(path, "w") as f:
            json.dump({"delivery": targets}, f)
        return path

    def run_film(self, film, *extra, profile=None):
        return run_script("delivery.py", self.films.get(film, film), "--profile", profile or self.profile(), *extra)

    def assert_only_fails(self, film, failing, *extra, profile=None):
        code, out, err = self.run_film(film, *extra, profile=profile)
        self.assertNotIn("Traceback", err)
        v = verdicts(out)
        self.assertEqual(sorted(v), sorted(CHECKS), out)
        self.assertEqual(sorted(c for c in CHECKS if v[c] == "FAIL"), sorted(failing), out)
        self.assertEqual(code, 1 if failing else 0, out + err)
        return out

    def test_passing_film(self):
        out = self.assert_only_fails("good", [])
        self.assertIn("(asked h264 High yuv420p)", out)
        self.assertIn("-14.0 LUFS (asked -14 +/-1 LUFS)", out)

    def test_a_playlist_in_place_of_the_film_is_refused(self):
        path = os.path.join(self.tmp.name, "list.mp4")
        with open(path, "w") as f:
            f.write("ffconcat version 1.0\nfile 'good.mp4'\n")
        code, out, err = self.run_film(path)
        self.assertEqual((code, out), (2, ""), err)

    def test_manual_lines_are_printed_and_not_counted(self):
        code, out, _ = self.run_film("good")
        self.assertEqual(code, 0)
        self.assertIn("MANUAL  captions read well", out)
        self.assertIn("MANUAL  one human listen", out)
        self.assertEqual(sum(1 for l in out.splitlines() if l.startswith("PASS")), len(CHECKS))

    def test_each_check_fails(self):
        self.assert_only_fails("codec", ["video codec"])
        self.assert_only_fails("good", ["frame size"], profile=self.profile(frame_sizes=[[320, 180]]))
        self.assert_only_fails("sound", ["sound"])
        self.assert_only_fails("nofast", ["faststart"])
        self.assert_only_fails("good", ["length"], profile=self.profile(max_s=1.5))
        self.assert_only_fails("quiet", ["loudness"])
        self.assert_only_fails("good", ["true peak"], profile=self.profile(true_peak_max_dbtp=-20))

    def test_target_tolerance(self):
        self.assert_only_fails("good", [], "--target", "2.05")
        self.assert_only_fails("good", ["length"], "--target", "2.5")
        self.assert_only_fails("good", [], "--target", "2.5", profile=self.profile(target_tolerance=0.25))
        # 2.1 s against 2 s +/-5% is exactly on the tolerance; 2.1 - 2 is 0.10000000000000009 in floats.
        out = self.assert_only_fails("long", [], "--target", "2")
        self.assertIn("2.10 s", out)
        self.assert_only_fails("long", ["length"], "--target", "1.9")

    def test_loudness_tolerance_edge(self):
        # -14.0 against -19.8 +/-5.8 is exactly on the tolerance; the float difference is above 5.8.
        self.assert_only_fails("good", [], profile=self.profile(loudness_lufs=-19.8, loudness_tolerance_lu=5.8))
        self.assert_only_fails("good", ["loudness"], profile=self.profile(loudness_lufs=-19.9, loudness_tolerance_lu=5.8))

    def test_loudness_is_measured_on_the_checked_track(self):
        out = self.assert_only_fails("twotracks", ["loudness"])
        self.assertNotIn("-14.0 LUFS", out)

    def test_no_sound_track(self):
        out = self.assert_only_fails("nosound", ["sound", "loudness", "true peak"])
        self.assertIn("no sound track", out)

    def test_silence(self):
        for asked in (-14, -70):
            out = self.assert_only_fails("silent", ["loudness", "true peak"], profile=self.profile(loudness_lufs=asked))
            fails = [l for l in out.splitlines() if l.startswith("FAIL")]
            self.assertTrue(all("silent" in l for l in fails), out)
            self.assertIn(f"(asked {asked} +/-1 LUFS)", out)

    def test_a_faint_track_is_judged_against_the_profile(self):
        out = self.assert_only_fails("faint", [], profile=self.profile(loudness_lufs=-70))
        self.assertIn("-70.0 LUFS (asked -70 +/-1 LUFS)", out)
        out = self.assert_only_fails("faint", ["loudness"])
        self.assertNotIn("silent", out)

    def test_faststart_needs_mdat(self):
        out = self.assert_only_fails("nomdat", ["faststart"])
        self.assertIn("mdat missing", out)

    def test_no_video_track(self):
        out = self.assert_only_fails("novideo", ["video codec", "frame size"])
        self.assertIn("no video track", out)

    def test_unreadable_film_is_exit_2(self):
        junk = os.path.join(self.tmp.name, "junk.mp4")
        with open(junk, "w") as f:
            f.write("not a film")
        code, out, err = self.run_film(junk)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)
        code, _, _ = self.run_film(os.path.join(self.tmp.name, "absent.mp4"))
        self.assertEqual(code, 2)

    def test_missing_block(self):
        code, out, err = self.run_film("good", profile=PROFILE.replace("profile.example.json", "missing.json"))
        self.assertEqual(code, 2)
        path = os.path.join(self.tmp.name, "noblock.json")
        with open(path, "w") as f:
            json.dump({"grid": {}}, f)
        code, out, err = self.run_film("good", profile=path)
        self.assertEqual(code, 2)
        self.assertIn("delivery", err)
        self.assertEqual(out, "")

    def test_missing_or_wrong_field(self):
        code, _, err = self.run_film("good", profile=self.profile(loudness_lufs=None))
        self.assertEqual(code, 2)
        self.assertIn("delivery.loudness_lufs: missing", err)
        code, _, err = self.run_film("good", profile=self.profile(sample_rate="48000"))
        self.assertEqual(code, 2)
        self.assertIn("delivery.sample_rate", err)
        code, _, err = self.run_film("good", profile=self.profile(frame_sizes=[[160]]))
        self.assertEqual(code, 2)
        self.assertIn("delivery.frame_sizes", err)
        code, _, err = self.run_film("good", profile=self.profile(max_s=True))
        self.assertEqual(code, 2)
        self.assertIn("delivery.max_s", err)

    def test_example_profile_has_a_valid_block(self):
        with open(PROFILE) as f:
            block = json.load(f)["delivery"]
        for k in TARGETS:
            self.assertIn(k, block)
        path = os.path.join(self.tmp.name, "example-delivery.json")
        with open(path, "w") as f:
            json.dump({"delivery": dict(block, frame_sizes=[[160, 90]])}, f)
        self.assert_only_fails("good", [], profile=path)


@unittest.skipUnless(os.path.isfile(STUDIO_PROFILE), "no studio delivery profile in this checkout")
class StudioParityTests(unittest.TestCase):
    """The studio's values give the verdicts the check it replaces gave on the same films.

    Recorded on 23/12/2026 by running qc.py and delivery.py side by side on these
    films with no target, --target 2 and --target 2.5: all 27 runs agreed.
    """
    EXPECTED = {  # film: failing checks with no target
        "good": [], "codec": ["video codec"], "size": ["frame size"], "sound": ["sound"],
        "nofast": ["faststart"], "quiet": ["loudness"], "peak": ["loudness", "true peak"],
        "silent": ["loudness", "true peak"],  # silence fails both since the first fix round
    }

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        specs = {
            "good": {}, "codec": {"pix_fmt": "yuv444p"}, "size": {"size": "720x1280"},
            "sound": {"audio": tone(0.2, 44100)}, "nofast": {"faststart": False},
            "quiet": {"audio": tone(0.05)}, "peak": {"audio": tone(0.98)},
            "silent": {"audio": ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=2"]},
        }
        cls.films = {}
        for name, kw in specs.items():
            kw.setdefault("size", "1080x1920")
            cls.films[name] = os.path.join(d, name + ".mp4")
            make_film(cls.films[name], **kw)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_verdicts_match_the_former_check(self):
        for film, failing in self.EXPECTED.items():
            for extra, more in (([], []), (["--target", "2"], []), (["--target", "2.5"], ["length"])):
                with self.subTest(film=film, target=extra):
                    code, out, err = run_script("delivery.py", self.films[film], "--profile", STUDIO_PROFILE, *extra)
                    v = verdicts(out)
                    self.assertEqual(sorted(c for c in CHECKS if v.get(c) == "FAIL"), sorted(failing + more), out)
                    self.assertEqual(code, 1 if failing + more else 0, err)

    def test_four_manual_lines(self):
        _, out, _ = run_script("delivery.py", self.films["good"], "--profile", STUDIO_PROFILE)
        self.assertEqual(sum(1 for l in out.splitlines() if l.startswith("MANUAL")), 4)


if __name__ == "__main__":
    unittest.main()
