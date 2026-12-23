import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import two_spellings  # noqa: E402

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(PLUGIN, "scripts", "reference.py")
CUTS = [1.2, 2.7]


def run(*args):
    proc = subprocess.run([sys.executable, SCRIPT, *args], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


def png_size(path):
    with open(path, "rb") as f:
        return struct.unpack(">II", f.read(24)[16:24])


def tile_colour(path, k):
    """Main colour near the lower right of tile k in the first row of a 320x180 film's contact sheet."""
    with open(path, "rb") as f:
        data = f.read()
    w = png_size(path)[0]
    n = struct.unpack(">I", data[33:37])[0]  # the script writes one IDAT right after IHDR, rows unfiltered
    raw = zlib.decompress(data[41:41 + n])
    x, y = 4 + k * (240 + 4) + 230, 4 + 120
    o = y * (1 + w * 3) + 1 + x * 3
    return ["red", "green", "blue"][max(range(3), key=lambda c: raw[o + c])]


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        cls.clip = os.path.join(cls.dir, "clip.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "color=red:s=320x180:d=1.2:r=25",
                        "-f", "lavfi", "-i", "color=blue:s=320x180:d=1.5:r=25",
                        "-f", "lavfi", "-i", "testsrc=s=320x180:d=1.0:r=25",
                        "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-pix_fmt", "yuv420p", cls.clip],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def out(self, name):
        return os.path.join(self.dir, name)

    def test_overview_finds_known_cuts(self):
        code, _, err = run("overview", "--film", self.clip, "--out", self.out("ov"))
        self.assertEqual(code, 0, err)
        with open(os.path.join(self.out("ov"), "cuts.json"), encoding="utf-8") as f:
            cuts = json.load(f)
        self.assertEqual(len(cuts["cuts"]), len(CUTS))
        for got, want in zip(cuts["cuts"], CUTS):
            self.assertAlmostEqual(got, want, delta=0.1)
        self.assertEqual(cuts["shots"], 3)
        self.assertAlmostEqual(cuts["average_shot_s"], cuts["duration_s"] / 3, places=2)
        self.assertEqual(cuts["threshold"], 0.3)
        self.assertEqual(sorted(os.listdir(self.out("ov"))), ["cuts.json", "sheet-01.png"])

    def test_frames_every_frame_with_time(self):
        code, _, err = run("frames", "--film", self.clip, "--start", "1.0", "--end", "1.4", "--out", self.out("fr"))
        self.assertEqual(code, 0, err)
        names = sorted(os.listdir(self.out("fr")))
        self.assertEqual(len(names), 10)  # 0.4 s at 25 fps
        self.assertEqual(names[0], "frame-001-00001.000s.png")
        self.assertEqual(names[-1], "frame-010-00001.360s.png")

    def test_passage_longer_than_two_seconds(self):
        code, _, err = run("frames", "--film", self.clip, "--start", "0", "--end", "2.5", "--out", self.out("long"))
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertFalse(os.path.exists(self.out("long")))

    def test_out_must_be_new_or_empty(self):
        os.makedirs(self.out("full"))
        open(os.path.join(self.out("full"), "keep.txt"), "w").close()
        code, _, err = run("overview", "--film", self.clip, "--out", self.out("full"))
        self.assertEqual(code, 2)
        self.assertEqual(os.listdir(self.out("full")), ["keep.txt"])

    def test_not_a_regular_file(self):
        code, _, err = run("overview", "--film", self.dir, "--out", self.out("dir"))
        self.assertEqual(code, 2)
        self.assertIn("not a regular file", err)

    def test_extreme_frame_shape_is_refused(self):
        strip = self.out("strip.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "color=red:s=16x1600:d=1:r=5", "-pix_fmt", "yuv420p", strip],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True)
        code, _, err = run("overview", "--film", strip, "--out", self.out("strip"))
        self.assertEqual(code, 2)
        self.assertIn("16x1600", err)

    def make(self, name, *args):
        path = self.out(name)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args, path],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True)
        return path

    def test_only_the_probed_stream_is_read(self):
        both = self.make("two.mkv", "-i", self.clip, "-f", "lavfi", "-i", "color=green:s=1280x720:d=3.7:r=25",
                         "-map", "0:v", "-map", "1:v", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                         "-disposition:v:0", "0", "-disposition:v:1", "default")
        code, _, err = run("overview", "--film", both, "--out", self.out("two"))
        self.assertEqual(code, 0, err)
        with open(os.path.join(self.out("two"), "cuts.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["shots"], 3)  # the green stream has no cut
        self.assertEqual(tile_colour(os.path.join(self.out("two"), "sheet-01.png"), 0), "red")
        code, _, err = run("frames", "--film", both, "--start", "0", "--end", "0.2", "--out", self.out("two-fr"))
        self.assertEqual(code, 0, err)
        name = sorted(os.listdir(self.out("two-fr")))[0]
        self.assertEqual(png_size(os.path.join(self.out("two-fr"), name)), (320, 180))

    def test_each_tile_shows_the_frame_at_its_label(self):
        film = self.make("half.mp4", "-f", "lavfi", "-i", "color=red:s=320x180:d=0.5:r=25",
                         "-f", "lavfi", "-i", "color=blue:s=320x180:d=1:r=25",
                         "-f", "lavfi", "-i", "color=green:s=320x180:d=1.5:r=25",
                         "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-pix_fmt", "yuv420p")
        code, _, err = run("overview", "--film", film, "--out", self.out("half"))
        self.assertEqual(code, 0, err)
        path = os.path.join(self.out("half"), "sheet-01.png")
        self.assertEqual([tile_colour(path, k) for k in range(3)], ["red", "blue", "green"])  # 0.00, 1.00, 2.00

    def test_turned_film_keeps_its_shape(self):
        film = self.make("turned.mp4", "-display_rotation", "90", "-i", self.clip, "-c", "copy")
        code, _, err = run("overview", "--film", film, "--out", self.out("turned"))
        self.assertEqual(code, 0, err)
        _, h = png_size(os.path.join(self.out("turned"), "sheet-01.png"))
        th = round(240 * 320 / 180 / 2) * 2
        self.assertEqual(h, th + 8)  # one row of upright tiles, 4 px padding above and below

    def test_the_film_checked_is_the_film_opened(self):
        given, real, collapsed = two_spellings(self.out("spell"))
        os.symlink(self.clip, os.path.join(real, "f.mp4"))  # 3.7 s, itself reached through a link
        self.make(os.path.join(collapsed, "f.mp4"), "-f", "lavfi", "-i", "color=green:s=320x180:d=1:r=25")
        code, _, err = run("overview", "--film", os.path.join(given, "f.mp4"), "--out", os.path.join(given, "ov"))
        self.assertEqual(code, 0, err)
        with open(os.path.join(real, "ov", "cuts.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["shots"], 3)
        code, _, err = run("frames", "--film", os.path.join(given, "f.mp4"), "--start", "0", "--end", "0.2",
                           "--out", os.path.join(given, "fr"))
        self.assertEqual(code, 0, err)
        self.assertEqual(len(os.listdir(os.path.join(real, "fr"))), 5)

    def test_odd_file_names_are_read_as_named(self):
        for name in ("-y.mp4", "a%02d.mp4", "a:b.mp4"):
            with self.subTest(name):
                shutil.copyfile(self.clip, self.out(name))
                proc = subprocess.run([sys.executable, SCRIPT, "overview", "--film=" + name, "--out", "odd-" + name[1:]],
                                      cwd=self.dir, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_hostile_playlist_is_refused(self):
        playlist = self.out("evil.m3u8")
        with open(playlist, "w", encoding="utf-8") as f:
            f.write(f"#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:3.7,\n{self.clip}\n#EXT-X-ENDLIST\n")
        for args in (["overview"], ["frames", "--start", "0", "--end", "1"]):
            out = self.out("evil-" + args[0])
            code, _, err = run(*args, "--film", playlist, "--out", out)
            self.assertEqual(code, 2, err)
            self.assertEqual(len(err.strip().splitlines()), 1)
            self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
