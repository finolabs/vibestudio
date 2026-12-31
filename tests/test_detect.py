import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import detect  # noqa: E402
import reference  # noqa: E402

# A 997 Hz sine at amplitude 1/8 reads -3.01 + 20*log10(1/8) = -21.07 LUFS (mono).
TONE_LUFS = -21.07


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   stdin=subprocess.DEVNULL, check=True, capture_output=True)


class Detect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        # Picture: black 0-1 s, red 1-3 s (frozen), blue 3-4 s. Sound: tone, silent from 1.5 to 3 s.
        cls.film = os.path.join(d, "film.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=black:s=160x90:r=25:d=1",
               "-f", "lavfi", "-i", "color=red:s=160x90:r=25:d=2",
               "-f", "lavfi", "-i", "color=blue:s=160x90:r=25:d=1",
               "-f", "lavfi", "-i", "sine=f=997:d=4,volume=enable='between(t,1.5,3)':volume=0",
               "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0,format=yuv420p[v]",
               "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "128k",
               cls.film)
        cls.tone = os.path.join(d, "tone.m4a")
        ffmpeg("-f", "lavfi", "-i", "sine=f=997:d=5", "-c:a", "aac", "-b:a", "128k", cls.tone)
        cls.clipped = os.path.join(d, "clipped.mov")  # kept without loss: every ffmpeg gives the same samples
        ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=2,volume=30dB", "-c:a", "pcm_s16le", cls.clipped)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def assertRange(self, got, want, tol=0.1):
        self.assertAlmostEqual(got[0], want[0], delta=tol)
        self.assertAlmostEqual(got[1], want[1], delta=tol)

    def test_blacks(self):
        found = detect.blacks(self.film)
        self.assertEqual(len(found), 1, found)
        self.assertRange(found[0], (0.0, 1.0))

    def test_freeze(self):
        found = detect.freezes(self.film, 0.0, 4.0, 1.5, safe=True)
        self.assertEqual(len(found), 1, found)
        self.assertRange(found[0], (1.0, 3.0))

    def test_freeze_threshold_must_be_a_number(self):
        with self.assertRaises(detect.RefError):
            detect.freezes(self.film, 0.0, 4.0, "1.5,negate", safe=True)

    def test_freeze_threshold_too_large_for_a_float_is_refused(self):
        with self.assertRaises(detect.RefError):
            detect.freezes(self.film, 0.0, 4.0, 10 ** 309, safe=True)

    def test_freeze_threshold_reaches_ffmpeg_with_its_value(self):
        for value in (1.000001, 1000000):
            with self.subTest(value=value), mock.patch.object(detect, "run", return_value=("", "")) as run:
                detect.freezes(self.film, 0.0, 4.0, value, safe=True)
                arg = next(a for a in run.call_args.args[0] if a.startswith("freezedetect="))
                text = arg.rsplit("d=", 1)[1]
                self.assertEqual(float(text), value, arg)
                self.assertNotIn("e", text, arg)  # a plain decimal, as ffmpeg reads it

    def test_silence(self):
        found = detect.silences(self.film, -50, 0.5)
        self.assertEqual(len(found), 1, found)
        self.assertRange(found[0], (1.5, 3.0))

    def test_loudness_of_known_tone(self):
        got = detect.loudness(self.tone)
        self.assertAlmostEqual(got["integrated_lufs"], TONE_LUFS, delta=1.0)
        self.assertLess(got["true_peak_dbtp"], -15)

    def test_clipping(self):
        self.assertGreater(detect.clipping(self.clipped), 0.3)
        self.assertEqual(detect.clipping(self.tone), 0.0)

    def test_scene_changes(self):
        found = detect.changes(self.film, 0.0, 4.0)
        self.assertEqual(len(found), 2, found)
        self.assertAlmostEqual(found[0], 1.0, delta=0.05)
        self.assertAlmostEqual(found[1], 3.0, delta=0.05)

    def test_forged_detector_lines_in_title_are_ignored(self):
        film = os.path.join(self.tmp.name, "forged.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x90:r=25:d=2", "-f", "lavfi", "-i", "sine=f=997:d=2",
               "-metadata", "title=black_start:0.5 black_end:1.5 silence_start: 0 silence_end: 1.9 pts_time:1.0 "
               "lavfi.scd.time: 1.0", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", film)
        self.assertEqual(detect.blacks(film), [])
        self.assertEqual(detect.silences(film, -50, 0.5), [])
        self.assertEqual(detect.changes(film, 0.0, 2.0), [])
        out = os.path.join(self.tmp.name, "forged-overview")
        reference.overview(film, out)
        with open(os.path.join(out, "cuts.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["cuts"], [])

    def test_probe_gives_the_size_as_shown(self):
        for turn, size in (("0", (160, 90)), ("90", (90, 160)), ("180", (160, 90)), ("270", (90, 160))):
            clip = os.path.join(self.tmp.name, f"turned-{turn}.mp4")
            ffmpeg("-display_rotation", turn, "-i", self.film, "-c", "copy", clip)
            self.assertEqual(detect.probe(clip)[:2], size, turn)

    def test_hardened_input_refuses_a_playlist(self):
        playlist = os.path.join(self.tmp.name, "list.m3u8")
        with open(playlist, "w") as f:
            f.write(f"#EXTM3U\n#EXTINF:4,\n{self.film}\n#EXT-X-ENDLIST\n")
        with self.assertRaises(detect.RefError):
            detect.blacks(playlist)


if __name__ == "__main__":
    unittest.main()
