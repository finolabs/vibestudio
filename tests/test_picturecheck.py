import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import CLEAN_FILM, ffmpeg, run_script  # noqa: E402

SHEET = (200, 120, 60)
W, H = 160, 240
HEAD = "| Scene | Purpose | Colours | Changed from the last scene, and why |\n|---|---|---|---|\n"
BT709 = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"


def shade(rgb, k):
    """The sRGB colour under k times the light."""
    out = []
    for c in rgb:
        v = (c / 255 / 12.92 if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4) * k
        out.append(min(255, round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))))
    return tuple(out)


def in_subject(x, y):
    return 40 <= x < 120 and 60 <= y < 180


def verdicts(stdout):
    """{check name: [verdict, ...]}"""
    out = {}
    for line in stdout.splitlines():
        name, sep, _ = line[13:].partition(":")
        if sep:
            out.setdefault(name, []).append(line[:12].strip())
    return out


class PictureCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def path(self, name):
        return os.path.join(self.dir, name)

    def picture(self, name, colour, w=W, h=H):
        """A PNG whose pixel at x, y is colour(x, y)."""
        ppm = self.path(name + ".ppm")
        with open(ppm, "wb") as f:
            f.write(b"P6\n%d %d\n255\n" % (w, h) + bytes(c for y in range(h) for x in range(w) for c in colour(x, y)))
        ffmpeg("-i", ppm, self.path(name + ".png"))
        return self.path(name + ".png")

    def mask(self, w=W, h=H):
        return self.picture("mask", lambda x, y: (255,) * 3 if in_subject(x * W // w, y * H // h) else (0,) * 3, w, h)

    def check(self, *args, code):
        got, out, err = run_script("picturecheck.py", *args)
        self.assertEqual(got, code, out + err)
        return verdicts(out), out, err


class FrameTests(PictureCase):
    def bands(self):
        """A quarter white, a quarter grey, half black."""
        return self.picture("f", lambda x, y: (255,) * 3 if y < H // 4 else (0,) * 3 if y >= H // 2 else (90,) * 3)

    def shaded(self, tint):
        """A subject of one colour, lit from dark on the left to bright on the right."""
        return self.picture("s", lambda x, y: shade(tint, 0.25 + (x - 40) / 80) if in_subject(x, y) else (30, 40, 90))

    def test_a_frame_alone_gives_numbers_and_no_verdict(self):
        v, out, _ = self.check("frame", self.bands(), code=0)
        self.assertEqual({x for vs in v.values() for x in vs}, {"NOT CHECKED"})
        self.assertIn("25.00 % of the frame", out)
        self.assertIn("50.00 % of the frame", out)

    def test_limits_decide_and_a_value_on_the_limit_passes(self):
        f = self.bands()
        v, _, _ = self.check("frame", f, "--white-max", "25", "--black-max", "49", code=1)
        self.assertEqual((v["clipped white"], v["crushed black"]), (["CLEAN"], ["FOUND"]))
        v, _, _ = self.check("frame", f, "--white-max", "24", "--black-max", "50", code=1)
        self.assertEqual((v["clipped white"], v["crushed black"]), (["FOUND"], ["CLEAN"]))

    def test_with_a_mask_white_outside_the_subject_does_not_count(self):
        f = self.picture("f", lambda x, y: (120, 120, 120) if in_subject(x, y) else (255,) * 3)
        v, out, _ = self.check("frame", f, "--mask", self.mask(), "--white-max", "1", code=0)
        self.assertEqual(v["clipped white"], ["CLEAN"])
        self.assertIn("0.00 % of the subject", out)

    def test_light_and_shadow_alone_are_no_colour_shift(self):
        v, _, _ = self.check("frame", self.shaded(SHEET), "--mask", self.mask(), "--colour", "#c8783c", code=0)
        self.assertEqual(v["subject colour"], ["CLEAN"])

    def test_a_tint_is_found(self):
        v, _, _ = self.check("frame", self.shaded((240, 230, 248)), "--mask", self.mask(), "--colour", "#ffffff",
                             code=1)
        self.assertEqual(v["subject colour"], ["FOUND"])

    def test_two_opposite_tints_do_not_cancel(self):
        f = self.picture("t", lambda x, y: ((250, 235, 245) if x < 80 else (235, 250, 240)) if in_subject(x, y)
                         else (30, 40, 90))
        v, _, _ = self.check("frame", f, "--mask", self.mask(), "--colour", "#ffffff", code=1)
        self.assertEqual(v["subject colour"], ["FOUND"])

    def test_a_missing_input_is_not_checked(self):
        f = self.shaded((240, 230, 248))
        for extra in ([], ["--mask", self.mask()], ["--colour", "#ffffff"]):
            with self.subTest(extra=extra):
                v, _, _ = self.check("frame", f, *extra, code=0)
                self.assertEqual(v["subject colour"], ["NOT CHECKED"])
                self.assertEqual(v["contact, light side"], ["NOT CHECKED"])

    def test_a_black_subject_has_no_colour_to_check(self):
        f = self.picture("f", lambda x, y: (5, 5, 8) if in_subject(x, y) else (200, 200, 200))
        v, _, _ = self.check("frame", f, "--mask", self.mask(), "--colour", "#ffffff", code=0)
        self.assertEqual(v["subject colour"], ["NOT CHECKED"])

    def test_the_subject_is_compared_with_the_ground_around_it(self):
        # The far ground is black; only the ring next to the subject counts.
        f = self.picture("f", lambda x, y: (240,) * 3 if in_subject(x, y)
                         else (225,) * 3 if 20 <= x < 140 and 40 <= y < 200 else (0,) * 3)
        m = self.mask()
        for extra, code, want in ((["--contrast-min", "10"], 1, "FOUND"), (["--contrast-min", "3"], 0, "CLEAN"),
                                  ([], 0, "NOT CHECKED")):
            with self.subTest(want=want):
                v, _, _ = self.check("frame", f, "--mask", m, *extra, code=code)
                self.assertEqual(v["subject on ground"], [want])

    def test_a_mask_of_another_size_fits_and_of_another_shape_is_refused(self):
        f = self.shaded(SHEET)
        self.check("frame", f, "--mask", self.mask(W * 2, H * 2), "--colour", "#c8783c", code=0)
        _, _, err = self.check("frame", f, "--mask", self.mask(200, 200), code=2)
        self.assertIn("shape", err)

    def test_bad_input_is_refused(self):
        f = self.shaded(SHEET)
        empty = self.picture("empty", lambda x, y: (0, 0, 0))
        text = self.path("text.png")
        with open(text, "w") as out:
            out.write("not a picture")
        for args in ([f, "--mask", empty], [f, f, "--mask", self.mask()], [f, "--colour", "white"],
                     [f, "--white-max", "nan"], [text], [self.path("none.png")]):
            with self.subTest(args=args):
                self.check("frame", *args, code=2)


class FileTests(PictureCase):
    def film(self, params=""):
        ffmpeg("-f", "lavfi", "-i", f"color=c=gray:r=25:d=0.2:s=160x90,format=yuv420p{params}", "-c:v", "libx264",
               self.path("a.mp4"))
        return self.path("a.mp4")

    def test_right_tags_are_clean(self):
        v, _, _ = self.check("file", self.film("," + BT709), code=0)
        self.assertEqual(v, {"colour tags": ["CLEAN"], "one colour system": ["CLEAN"], "limited range": ["CLEAN"]})

    def test_missing_tags_are_found_and_the_rest_is_not_checked(self):
        v, out, _ = self.check("file", self.film(), code=1)
        self.assertEqual((v["colour tags"], v["one colour system"]), (["FOUND"], ["NOT CHECKED"]))
        self.assertIn("primaries missing", out)

    def test_contradictory_tags_and_full_range_are_found(self):
        params = BT709.replace("colorspace=bt709", "colorspace=smpte170m").replace("range=tv", "range=pc")
        v, _, _ = self.check("file", self.film("," + params), code=1)
        self.assertEqual(v, {"colour tags": ["CLEAN"], "one colour system": ["FOUND"], "limited range": ["FOUND"]})

    def test_a_file_without_video_is_refused(self):
        ffmpeg("-f", "lavfi", "-i", "sine=d=0.2", self.path("a.m4a"))
        self.check("file", self.path("a.m4a"), code=2)


class PatchTests(PictureCase):
    """`patch` has no NOT CHECKED line: without a picture to compare it is refused."""

    def setUp(self):
        super().setUp()
        self.patch = self.path("patch.png")
        self.check("patch", "--write", self.patch, "--size", "320x480", code=0)

    def export(self, matrix):
        """The patch as a film tagged BT.709, its pixels converted with this matrix."""
        ffmpeg("-loop", "1", "-t", "0.4", "-i", self.patch, "-r", "25", "-vf",
               f"scale=out_color_matrix={matrix}:out_range=tv,format=yuv420p,{BT709}", "-c:v", "libx264",
               self.path(matrix + ".mp4"))
        return self.path(matrix + ".mp4")

    def test_the_patch_itself_and_a_right_export_are_clean(self):
        self.check("patch", "--compare", self.patch, code=0)
        v, out, _ = self.check("patch", "--compare", self.export("bt709"), "--at", "0.2", code=0)
        self.assertEqual(len(v), 10, out)

    def test_pixels_that_do_not_match_their_tags_are_found(self):
        v, _, _ = self.check("patch", "--compare", self.export("bt601"), code=1)
        self.assertEqual((v["#ffffff"], v["#009650"]), (["CLEAN"], ["FOUND"]))

    def test_nothing_to_compare_is_refused(self):
        for args in ([self.path("none.mp4")], [self.export("bt709"), "--at", "9"]):
            with self.subTest(args=args):
                v, _, _ = self.check("patch", "--compare", *args, code=2)
                self.assertEqual(v, {})

    def test_nothing_is_overwritten_and_a_bad_size_is_refused(self):
        with open(self.patch, "rb") as f:
            before = f.read()
        self.check("patch", "--write", self.patch, code=2)
        with open(self.patch, "rb") as f:
            self.assertEqual(f.read(), before)
        self.check("patch", "--write", self.path("b.png"), "--size", "10x10", code=2)


class PlanTests(PictureCase):
    def plan(self, rows, *extra, code):
        with open(self.path("SPEC.md"), "w", encoding="utf-8") as f:
            f.write("# Spec\n\n## Look\n\n- Ink.\n\n### Picture plan\n\n" + HEAD + rows + "\n## Motion\n")
        return self.check("plan", self.path("SPEC.md"), *extra, code=code)

    def test_a_film_without_a_plan_is_not_checked(self):
        v, _, _ = self.check("plan", os.path.join(CLEAN_FILM, "SPEC.md"), "--scenes", "s1", code=0)
        self.assertEqual(v, {"picture plan": ["NOT CHECKED"]})

    def test_a_full_plan_is_clean(self):
        v, _, _ = self.plan("| s1 | Meet | flat | First scene |\n| `s2` | Doubt | grey | Dusk, because no answer |\n"
                            "| s3 | Wait | grey | Same as s2 |\n", "--scenes", "s1,s2,S3", code=0)
        self.assertEqual(v, {"scenes": ["CLEAN"], "empty cells": ["CLEAN"], "changes": ["CLEAN"]})

    def test_a_change_that_begins_with_opening_needs_a_reason(self):
        v, _, _ = self.plan("| s1 | Meet | flat | Opening shadows |\n", code=1)
        self.assertEqual(v["change without a reason"], ["FOUND"])

    def test_a_change_that_begins_with_same_needs_a_reason(self):
        v, _, _ = self.plan("| s1 | Meet | flat | Same colours but dusk |\n", code=1)
        self.assertEqual(v["change without a reason"], ["FOUND"])

    def test_no_change_needs_no_reason(self):
        for text in ("Same", "Same as scene 2", "Opening", "Opening scene"):
            with self.subTest(text=text):
                v, _, _ = self.plan(f"| s1 | Meet | flat | {text} |\n", code=0)
                self.assertEqual(v["changes"], ["CLEAN"])

    def test_what_is_missing_is_found(self):
        v, out, _ = self.plan("| s1 | – | flat | |\n| s2 | Doubt | grey | Dusk |\n", "--scenes", "s1,s2,s3", code=1)
        self.assertEqual(v, {"scenes": ["FOUND"], "empty cell": ["FOUND", "FOUND"],
                             "change without a reason": ["FOUND"]})
        self.assertIn("no row for s3", out)
        self.assertIn("s2: Dusk", out)

    def test_without_the_scenes_a_missing_one_is_not_checked(self):
        for extra in ([], ["--scenes", " , "]):
            with self.subTest(extra=extra):
                v, _, _ = self.plan("| s1 | Meet | flat | First scene |\n", *extra, code=0)
                self.assertEqual(v["scenes"], ["NOT CHECKED"])

    def test_a_broken_row_and_an_empty_plan_are_found(self):
        v, _, _ = self.plan("| s1 | Meet |\n", code=1)
        self.assertEqual(v, {"row": ["FOUND"], "scenes": ["FOUND"]})

    def test_a_linked_spec_is_refused(self):
        os.symlink(os.path.join(CLEAN_FILM, "SPEC.md"), self.path("LINK.md"))
        self.check("plan", self.path("LINK.md"), code=2)


if __name__ == "__main__":
    unittest.main()
