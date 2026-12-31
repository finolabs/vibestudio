"""soundcheck.py on synthetic audio: the register against the cue file, and the mix against both."""
import array
import json
import math
import os
import sys
import tempfile
import time
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import SCRIPTS, ffmpeg, run_script  # noqa: E402
from voice_fixtures import quiet  # noqa: E402

sys.path.insert(0, SCRIPTS)
import soundcheck  # noqa: E402

RATE = 16000
END = 8.0
CUES = [("01-click", "01", 1.0), ("02-turn", "02", 3.0), ("03-send", "03", 5.0)]
BED, BEEP = 0.1, 0.4  # amplitudes of the music bed and of an effect


def write_wav(path, seconds=END, bed=BED, beeps=(1.0, 3.0, 5.0), hole=None, ending=None, beep=BEEP):
    """A 220 Hz bed with a 0.2 s 880 Hz beep at each time in `beeps`; `hole` (from, to) is digital silence;
    `ending` (from, gain) lowers everything from that time on."""
    out = array.array("h")
    for i in range(round(seconds * RATE)):
        t = i / RATE
        v = bed * math.sin(2 * math.pi * 220 * t)
        if any(b <= t < b + 0.2 for b in beeps):
            v += beep * math.sin(2 * math.pi * 880 * t)
        if hole and hole[0] <= t < hole[1]:
            v = 0
        if ending and t >= ending[0]:
            v *= ending[1]
        out.append(round(32767 * v))
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(out.tobytes())


def sound(id="beep", **more):
    return {"id": id, "file": "beep.wav", "kind": "effect", "status": "approved", "belongs_to": "the app",
            "source": "made for this film", "licence": "own work, made by build_tones.py",
            "cues": [c[0] for c in CUES], **more}


class SoundCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        write_wav(self.path("beep.wav"), 0.2, beeps=(0.0,))
        self.register()
        self.cues()

    def path(self, name):
        return os.path.join(self.dir, name)

    def register(self, sounds=None, limits=None, quiet=(), **more):
        data = {"version": 1, "limits": {"hole_s": 0.5, "part_lu": 6} if limits is None else limits,
                "sounds": [sound()] if sounds is None else sounds, "quiet": list(quiet), **more}
        with open(self.path("sound.json"), "w") as f:
            json.dump(data, f)

    def cues(self, sounding=(True, True, True), end=END, shots=None):
        shots = shots or [("01", 0, 2.0), ("02", 2.0, 4.0), ("03", 4.0, 6.0), ("04", 6.0, end)]
        cues = []
        for (cid, shot, t), flag in zip(CUES, sounding):
            cues.append({"id": cid, "shot": shot, "time": t, "what": "a beep",
                         **({} if flag is None else {"sounds": flag})})
        with open(self.path("cues.json"), "w") as f:
            json.dump({"version": 1, "end": end, "cues": cues,
                       "shots": [{"id": i, "start": a, "end": b} for i, a, b in shots]}, f)

    def mix_file(self, name="mix.wav", **how):
        write_wav(self.path(name), **how)
        return self.path(name)

    def stem(self, **how):
        return self.mix_file("effects.wav", bed=0, **how)

    def run_check(self, *args, code):
        got, out, err = run_script("soundcheck.py", *args)
        self.assertEqual(got, code, out + err)
        return out, err

    def check_register(self, *extra, code):
        return self.run_check("register", self.dir, "--cues", self.path("cues.json"), *extra, code=code)[0]

    def check_mix(self, mix, *extra, code):
        return self.run_check("mix", self.dir, mix, "--cues", self.path("cues.json"), *extra, code=code)[0]

    def assert_only(self, out, *fragments):
        """The FOUND lines, in order, each holding its fragments."""
        found = [line for line in out.splitlines() if line.startswith("FOUND")]
        self.assertEqual(len(found), len(fragments), out)
        for line, wanted in zip(found, fragments):
            for piece in wanted:
                self.assertIn(piece, line)

    def assert_not_checked(self, out, *pieces):
        lines = [line for line in out.splitlines() if line.startswith("NOT CHECKED")]
        self.assertTrue(any(all(p in line for p in pieces) for line in lines), out)


class MixTests(SoundCase):
    def test_a_clean_mix_and_register(self):
        out = self.check_mix(self.mix_file(), "--effects", self.stem(), code=0)
        self.assert_only(out)
        self.assertNotIn("NOT CHECKED", out)
        self.assertIn("does not judge whether a sound fits", out)
        self.assert_only(self.check_register("--final", code=0))

    def test_a_removed_sound(self):
        out = self.check_mix(self.mix_file(beeps=(1.0, 5.0)), "--effects", self.stem(beeps=(1.0, 5.0)), code=1)
        self.assert_only(out, ("02-turn", "3.000 s", "dB"))

    def test_a_sound_that_rises_about_4_db_passes(self):
        stem = self.mix_file("effects.wav", beep=1.23 * BED)  # over a steady bed: 10*log10(1 + 1.23**2) = 4 dB
        self.assert_only(self.check_mix(self.mix_file(), "--effects", stem, code=0))
        stem = self.mix_file("effects.wav", beep=1.23 * BED, beeps=(1.0, 5.0))
        out = self.check_mix(self.mix_file(), "--effects", stem, code=1)
        self.assert_only(out, ("02-turn", "3.000 s", "(at least 3)"))

    def test_a_hole(self):
        out = self.check_mix(self.mix_file(hole=(6.5, 7.5)), code=1)
        self.assert_only(out, ("hole", "6.500-7.500 s", "1.00 s"))

    def test_a_quiet_ending(self):
        out = self.check_mix(self.mix_file(ending=(6.0, 10 ** (-10 / 20))), code=1)
        self.assert_only(out, ("shot 04", "6.000-8.000 s", "LU"))

    def test_declared_quiet_is_not_found(self):
        self.register(quiet=[{"from": 6.0, "to": 8.0, "reason": "the logo holds in silence"}])
        self.check_mix(self.mix_file(hole=(6.5, 7.5)), code=0)
        self.check_mix(self.mix_file(ending=(6.0, 10 ** (-10 / 20))), code=0)

    def test_a_hole_partly_covered(self):
        self.register(quiet=[{"from": 6.0, "to": 6.8, "reason": "a breath"}])
        out = self.check_mix(self.mix_file(hole=(6.5, 7.5)), code=1)
        self.assert_only(out, ("hole", "6.800-7.500 s"))

    def test_a_mix_that_ends_early(self):
        out = self.check_mix(self.mix_file(seconds=7.5), code=1)
        self.assert_only(out, ("ends", "7.500 s", "0.500 s"))

    def test_a_finished_film(self):
        film = self.path("film.mp4")
        ffmpeg("-f", "lavfi", "-i", f"color=s=90x160:r=25:d={END}", "-i", self.mix_file(hole=(6.5, 7.5)),
               "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", film)
        self.assert_only(self.check_mix(film, code=1), ("hole", "6.5"))

    def test_without_the_stem(self):
        out = self.check_mix(self.mix_file(beeps=()), code=0)
        self.assert_not_checked(out, "sounding cues", "--effects")

    def test_no_cue_says_whether_it_sounds(self):
        self.cues(sounding=(None, None, None))
        out = self.check_mix(self.mix_file(), "--effects", self.stem(beeps=()), code=0)
        self.assert_not_checked(out, "sounding cues", "'sounds'")
        self.assert_not_checked(self.check_register(code=0), "sounding cues", "'sounds'")

    def test_missing_limits(self):
        self.register(limits={})
        out = self.check_mix(self.mix_file(hole=(6.5, 7.5), ending=(6.0, 0.3)), code=0)
        self.assert_not_checked(out, "limits.hole_s")
        self.assert_not_checked(out, "limits.part_lu")

    def test_a_shot_too_short_to_read(self):
        self.cues(shots=[("01", 0, 2.0), ("02", 2.0, 4.0), ("03", 4.0, 6.0), ("04", 6.0, 7.7), ("flash", 7.7, 8.0)])
        out = self.check_mix(self.mix_file(), code=0)
        self.assert_not_checked(out, "shot flash", "7.700-8.000 s")

    def test_a_cue_only_music_names_is_not_looked_for_among_effects(self):
        self.register(sounds=[sound(cues=["01-click", "03-send"]),
                              sound("theme", kind="music", cues=[], enters="02-turn")])
        out = self.check_mix(self.mix_file(), "--effects", self.stem(beeps=(1.0, 5.0)), code=0)
        self.assert_not_checked(out, "02-turn")

    def test_three_minutes_in_under_30_seconds(self):
        self.cues(end=180, shots=[("01", 0, 2), ("02", 2, 4), ("03", 4, 6)]
                  + [(f"s{i}", i * 3.0, i * 3.0 + 3) for i in range(2, 60)])
        mix = self.path("long.wav")
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=180", "-ac", "2", mix)
        start = time.monotonic()
        self.check_mix(mix, "--effects", mix, code=1)
        took = time.monotonic() - start
        print(f"\nthree minutes of sound checked in {took:.1f} s", file=sys.stderr)
        self.assertLess(took, 30)


class RegisterTests(SoundCase):
    def test_an_empty_licence(self):
        self.register(sounds=[sound(licence="  ")])
        self.assert_only(self.check_register(code=1), ("beep", "licence", "1.000"))

    def test_an_empty_source_and_a_missing_file(self):
        self.register(sounds=[sound(source="", file="gone.wav")])
        self.assert_only(self.check_register(code=1), ("gone.wav",), ("source",))

    def test_a_sounding_cue_no_sound_names(self):
        self.register(sounds=[sound(cues=["01-click", "02-turn"])])
        self.assert_only(self.check_register(code=1), ("03-send", "5.000 s"))

    def test_cues_that_do_not_match(self):
        self.cues(sounding=(True, True, False))
        self.register(sounds=[sound(cues=["01-click", "02-turn", "03-send", "09-gone"]),
                              sound("lost", cues=[])])
        self.assert_only(self.check_register(code=1), ("03-send", "5.000 s", "false"), ("09-gone",),
                         ("lost", "no cue"))

    def test_two_ids_alike(self):
        self.register(sounds=[sound(), sound()])
        self.assert_only(self.check_register(code=1), ("beep", "2 sounds"))

    def test_music_marks_name_cues(self):
        self.register(sounds=[sound(cues=["01-click", "02-turn", "03-send"]),
                              sound("theme", kind="music", cues=[], grows="07-none")])
        self.assert_only(self.check_register(code=1), ("theme", "07-none"))

    def test_draft_and_pending(self):
        self.register(sounds=[sound(status="draft"), sound("two", status="pending")])
        out = self.check_register(code=0)
        self.assert_not_checked(out, "beep", "draft")
        self.assert_not_checked(out, "two", "pending")
        self.assert_only(self.check_register("--final", code=1), ("draft",), ("pending",))

    def test_unknown_fields_are_ignored(self):
        self.register(sounds=[sound(mood="calm", level_db=-12, gives_way_to="voice")], extra=[1])
        self.check_register(code=0)


class NothingReadTests(SoundCase):
    def test_no_shot_long_enough_is_not_checked(self):
        self.cues(shots=[(f"{n + 1:02d}", n * 0.25, (n + 1) * 0.25) for n in range(32)])
        with open(self.path("cues.json")) as f:
            data = json.load(f)
        for c in data["cues"]:
            c["shot"] = f"{int(c['time'] / 0.25) + 1:02d}"
        with open(self.path("cues.json"), "w") as f:
            json.dump(data, f)
        out = self.check_mix(self.mix_file(), code=0)
        self.assert_not_checked(out, "parts", "0 shots read")
        self.assertNotIn("CLEAN        parts", out)

    def test_no_sounding_cue_looked_at_is_not_checked(self):
        ids = [c[0] for c in CUES]
        for sounding, one in (((False, False, False), sound(kind="music", cues=[])),
                              ((True, True, True), sound(kind="music", cues=ids))):
            with self.subTest(sounding):
                self.cues(sounding=sounding)
                self.register(sounds=[one])
                out = self.check_mix(self.mix_file(), "--effects", self.stem(), code=0)
                self.assert_not_checked(out, "sounding cues", "none looked at")
                self.assertNotIn("CLEAN        sounding cues", out)


class LimitTests(SoundCase):
    def test_a_mix_or_stem_over_the_limit_is_refused(self):
        mix, long = self.mix_file(), self.mix_file("long.wav", seconds=END + 2)
        args = ["mix", self.dir, "--cues", self.path("cues.json")]
        with mock.patch.object(soundcheck, "MAX_DURATION_S", int(END) + 1):
            for files in ((long,), (mix, "--effects", long)):
                with self.subTest(files):
                    code, out, err = quiet(soundcheck.main, [*args, *files])
                    self.assertEqual((code, out), (2, ""), err)
                    self.assertIn(f"limit of {int(END) + 1} s", err)

    def test_ids_are_not_counted_one_against_all(self):
        compared = []

        class Id(str):
            __hash__ = str.__hash__

            def __eq__(self, other):
                compared.append(1)
                return str.__eq__(self, other)

        sounds = [sound(Id(f"s{n}"), cues=[], path=self.path("beep.wav")) for n in range(200)]
        soundcheck.check_register({"sounds": sounds}, {"cues": [], "end": END}, False)
        self.assertLess(len(compared), len(sounds))


class RefusalTests(SoundCase):
    def refused(self, *args):
        out, err = self.run_check(*args, code=2)
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)
        return err

    def refused_register(self, fragment):
        self.assertIn(fragment, self.refused("register", self.dir, "--cues", self.path("cues.json")))

    def test_no_sound_json(self):
        os.remove(self.path("sound.json"))
        err = self.refused("register", self.dir, "--cues", self.path("cues.json"))
        self.assertIn("no sound.json", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_bad_register(self):
        for data, fragment in (({"sounds": [sound(file="../beep.wav")]}, "inside the film folder"),
                               ({"sounds": [sound(file=self.path("beep.wav"))]}, "inside the film folder"),
                               ({"sounds": [sound(kind="noise")]}, "kind"),
                               ({"sounds": [sound(status="done")]}, "status"),
                               ({"sounds": [sound(cues="01-click")]}, "cues"),
                               ({"limits": {"hole_s": "1"}}, "hole_s"),
                               ({"quiet": [{"from": 2, "to": 1, "reason": "x"}]}, "quiet[0]"),
                               ({"quiet": [{"from": 1, "to": 2, "reason": ""}]}, "reason")):
            with self.subTest(fragment):
                self.register(**data)
                self.refused_register(fragment)
        with open(self.path("sound.json"), "w") as f:
            f.write("{")
        self.refused_register("JSON")

    def test_links_are_refused(self):
        os.symlink(self.path("beep.wav"), self.path("link.wav"))
        self.register(sounds=[sound(file="link.wav")])
        self.refused_register("link")
        os.rename(self.path("sound.json"), self.path("real.json"))
        os.symlink(self.path("real.json"), self.path("sound.json"))
        self.refused_register("link")

    def test_a_sounds_flag_that_is_not_true_or_false(self):
        self.cues(sounding=("yes", True, True))
        self.refused_register("'sounds'")

    def test_hostile_json_ends_in_one_line(self):
        register = ("register", self.dir, "--cues", self.path("cues.json"))
        for name in ("sound.json", "cues.json"):
            with self.subTest(name):
                self.register()
                self.cues()
                with open(self.path(name), "w") as f:
                    f.write("[" * 100000 + "]" * 100000)
                self.assertEqual(len(self.refused(*register).strip().splitlines()), 1)
        self.cues()
        self.register(sounds=[sound("a\ud800", licence="")])
        self.assertEqual(len(self.refused(*register).strip().splitlines()), 1)

    def test_unreadable_inputs(self):
        with open(self.path("text.wav"), "w") as f:
            f.write("not sound")
        cues = ("--cues", self.path("cues.json"))
        self.refused("mix", self.dir, self.path("text.wav"), *cues)
        self.refused("mix", self.dir, self.path("gone.wav"), *cues)
        self.refused("mix", self.dir, self.mix_file(), *cues, "--effects", self.path("gone.wav"))
        self.refused("register", self.dir, "--cues", self.path("gone.json"))
        self.refused("register", self.dir)


if __name__ == "__main__":
    unittest.main()
