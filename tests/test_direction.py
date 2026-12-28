import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(PLUGIN, "scripts", "direction.py")
LOCAL_SHOWS = {"ui": "good", "data": "good", "people": "good", "place": "good", "object": "good",
               "process": "good", "idea": "good", "real-footage": "poor"}


def style(sid, kind, needs=("code-2d",), **extra):
    s = {"id": sid, "kind": kind, "name": sid.replace("-", " ").title(), "aliases": [], "look": "x.",
         "not_to_confuse": "x.", "good_for": ["x"], "weak_for": ["x"], "needs": list(needs), "effort": "low",
         "refs": [{"title": "x", "url": "https://example.org"}], "confidence": "verified"}
    if kind == "look":
        s.update(shows=dict(LOCAL_SHOWS), better_with=[], material=["interface"], appeal="picture",
                 refs=[{"title": "x", "url": "https://example.org"}])
    s.update(extra)
    return s


STYLES = [
    style("ui-look", "look"),
    style("other-look", "look", appeal="motion"),
    style("paper-look", "look", material=["paper"], shows=dict(LOCAL_SHOWS, ui="poor")),
    style("footage-look", "look", needs=["live-footage"]),
    style("banned-look", "look"),
    style("screen-format", "format", needs=["screen-capture"]),
    style("live-format", "format", needs=["live-footage"]),
] + [style(f"tech-{c}", "technique") for c in "abcd"]
SOUNDS = [
    {"type": "music", "id": "calm-music", "name": "Calm", "mood": ["calm"], "bpm": [60, 80], "instruments": ["piano"],
     "vocals": False, "good_for": ["x"], "weak_for": ["x"], "search": ["x"]},
    {"type": "music", "id": "song", "name": "Song", "mood": ["warm"], "bpm": [90, 100], "instruments": ["voice"],
     "vocals": True, "good_for": ["x"], "weak_for": ["x"], "search": ["x"]},
    {"type": "effects", "id": "ui-fx", "name": "UI", "material": ["interface"], "space": "room", "actions": ["tap"],
     "must_hear": ["chime"], "avoid": ["boom"], "search": ["x"]},
    {"type": "effects", "id": "paper-fx", "name": "Paper", "material": ["paper"], "space": "room", "actions": ["rip"],
     "must_hear": ["rip"], "avoid": ["boom"], "search": ["x"]},
    {"type": "manner", "id": "friend", "name": "Friend", "person": "you", "script_effect": "short.",
     "good_for": ["x"], "weak_for": ["x"]},
    {"type": "manner", "id": "teacher", "name": "Teacher", "person": "we", "script_effect": "calm.",
     "good_for": ["x"], "weak_for": ["x"]},
]
PROFILE = {"script": {"file": "SCRIPT.md", "id_column": "#", "narration_column": "Narration", "syllables_per_s": 3},
           "direction": {"capabilities": ["code-2d", "screen-capture"],
                         "banned": [{"type": "look", "id": "banned-look", "reason": "the brand avoids it"}]}}


def direction(did, look, manner, music, pace):
    acting = {"narrator": "steady"}
    return {
        "id": did, "idea": "one sentence.", "follows": None, "mixed_from": [], "inherits": None,
        "look": look, "format": None, "techniques": ["tech-a"], "palette": "ground, text, accent.",
        "motion": "slow.", "pace": pace, "manner": manner, "music": music, "effects": "ui-fx",
        "turns": {t: {"colour": "warm", "music_on": True, "acting": dict(acting)} for t in ("t1", "t2", "t3")},
        "cast": [{"speaker": "narrator", "age": "30s", "temperament": "calm", "change": "warms",
                  "not_like": "an advert", "accent": None, "accent_source": None}],
        "reasons": [{"text": "fits the goal", "source": "brief.goal"}, {"text": "shows it", "source": "must_show.m1"}],
        "contrasts": [], "trade_off": "less playful", "cost": {"effort": "medium", "paid_usd": 0, "tools": ["x"]},
        "shown": {"stills": [], "still_check": None, "motion_clip": None, "sample": None},
    }


def record():
    q = lambda a, s="user": {"answer": a, "source": s}  # noqa: E731
    return {
        "brief": {"goal": q("set up the app today"), "audience": q("shop owners", "content: page 1"),
                  "feeling": q("relief", "assumed"),
                  "publish": q([{"platform": "web", "aspect": "16:9", "length_s": 60, "sound_off": False,
                                 "master": True}]),
                  "have": q([])},
        "must_show": [
            {"id": "m1", "item": "scanning a shelf", "kind": "ui", "carried_by": ["picture"],
             "screen": {"capture": "screens/scan.png", "use": "redraw"}},
            {"id": "m2", "item": "ten minutes", "kind": "data", "carried_by": ["text", "narration"]}],
        "speakers": [{"id": "narrator", "role": "guides"}],
        "turns": [{"id": t, "feeling": f, "where": "line", "speaking": ["narrator"]}
                  for t, f in (("t1", "worried"), ("t2", "focused"), ("t3", "relieved"))],
        "references": [], "local_looks": [], "script": None, "single_reason": None, "recommended": "a",
        "directions": [direction("a", "ui-look", "friend", "calm-music", "quick"),
                       direction("b", "other-look", "teacher", "calm-music", "calm")],
        "kept": [], "chosen": None,
    }


def reference_film():
    items = [{"what": w, "found": "x", "mark": "take", "reason": "y", "source": "brief.goal"}
             for w in ("cuts", "type", "colour", "enter-leave", "easing", "transitions", "different")]
    return {"id": "r1", "use": "follow", "file": "refs/film.mp4", "not_followed": None,
            "items": items + [{"what": "sound", "mark": "not-read"}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.film = os.path.join(self.root, "film")
        self.data = os.path.join(self.root, "data")
        os.makedirs(self.film)
        os.makedirs(self.data)
        self.write(os.path.join(self.data, "styles.json"), {"version": 1, "styles": STYLES})
        self.write(os.path.join(self.data, "sounds.json"), {"version": 1, "materials": ["paper", "interface"],
                                                            "sounds": SOUNDS})
        self.profile = os.path.join(self.root, "profile.json")
        self.write(self.profile, PROFILE)

    def write(self, path, obj):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f) if not isinstance(obj, str) else f.write(obj)

    def run_cmd(self, *args):
        proc = subprocess.run([sys.executable, SCRIPT, *args], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=120)
        return proc.returncode, proc.stdout, proc.stderr

    def check(self, rec, stage="words", profile=True):
        path = os.path.join(self.film, "direction.json")
        self.write(path, rec)
        args = ["check", "--record", path, "--data", self.data, "--stage", stage, "--json"]
        if profile:
            args += ["--profile", self.profile]
        code, out, err = self.run_cmd(*args)
        self.assertIn(code, (0, 1), err)
        return code, json.loads(out)

    def rules(self, rec, **kw):
        return {p["rule"] for p in self.check(rec, **kw)[1]["problems"]}

    def assertRed(self, rec, rule, **kw):
        code, res = self.check(rec, **kw)
        self.assertEqual(code, 1)
        self.assertEqual({p["rule"] for p in res["problems"]}, {rule}, res["problems"])
        return res


class Check(Base):
    def test_valid_record_is_green(self):
        code, res = self.check(record())
        self.assertEqual((code, res["problems"]), (0, []))
        self.assertIn("narration length not checked: no script", res["notes"])

    def test_brief(self):
        r = record()
        r["brief"]["goal"]["source"] = "brief.audience"
        self.assertRed(r, "brief")
        r = record()
        r["brief"]["audience"]["answer"] = ""
        self.assertRed(r, "brief")

    def test_cells(self):
        r = record()
        del r["directions"][0]["turns"]["t2"]["colour"]
        self.assertRed(r, "cells")
        r = record()
        r["directions"][0]["turns"]["t3"]["acting"] = {}
        self.assertRed(r, "cells")

    def test_manner_none_needs_no_narrator_acting_or_cast(self):
        r = record()
        d = r["directions"][0]
        d["manner"] = "none"
        d["cast"] = []
        for c in d["turns"].values():
            c["acting"] = {}
        self.assertEqual(self.check(r)[1]["problems"], [])

    def test_cast(self):
        r = record()
        r["directions"][0]["cast"] = []
        self.assertRed(r, "cast")
        r = record()
        r["directions"][0]["cast"][0].update(accent="northern", accent_source="assumed")
        self.assertRed(r, "cast")
        r["directions"][0]["cast"][0]["accent_source"] = "user"
        self.assertEqual(self.check(r)[0], 0)

    def test_reasons(self):
        r = record()
        r["directions"][0]["reasons"][1]["source"] = "must_show.m9"
        self.assertRed(r, "reasons")
        r = record()
        r["directions"][0]["trade_off"] = ""
        self.assertRed(r, "reasons")
        r = record()
        r["directions"][0]["reasons"] = []
        self.assertRed(r, "reasons")

    def test_parts(self):
        cases = [("look", "no-such-look"), ("format", ["screen-format", "screen-format"]),
                 ("techniques", ["tech-a", "tech-b", "tech-c", "tech-d"]), ("look", "banned-look"),
                 ("format", "live-format"), ("look", "paper-look"), ("music", "no-such-music")]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                r = record()
                r["directions"][0][key] = value
                if value == "paper-look":
                    r["directions"][0]["effects"] = "paper-fx"
                self.assertRed(r, "parts")

    def test_have_supplies_a_capability(self):
        r = record()
        r["directions"][0]["format"] = "live-format"
        r["brief"]["have"]["answer"] = [{"kind": "footage", "path": "raw", "supplies": ["live-footage"]}]
        self.assertEqual(self.check(r)[0], 0)

    def test_without_direction_block_assumes_code_2d_and_screen_capture(self):
        self.write(self.profile, {"script": PROFILE["script"]})
        r = record()
        r["directions"][0]["format"] = "screen-format"
        r["directions"][1]["look"] = "banned-look"  # no ban without the block
        self.assertEqual(self.check(r)[0], 0)
        r["directions"][0]["format"] = "live-format"
        self.assertRed(r, "parts")

    def test_alternatives(self):
        r = record()
        r["directions"][1]["look"] = "ui-look"
        self.assertRed(r, "alternatives")
        r = record()
        r["directions"][1].update(manner="friend", pace="quick")
        self.assertRed(r, "alternatives")
        r = record()
        del r["directions"][1]
        self.assertRed(r, "alternatives")
        r["single_reason"] = "the content allows one look only"
        self.assertEqual(self.check(r)[0], 0)

    def test_a_mix_is_not_compared_with_its_parents(self):
        r = record()
        mix = direction("c", "ui-look", "teacher", "calm-music", "calm")
        mix["mixed_from"] = ["a", "b"]
        r["directions"].append(mix)
        self.assertEqual(self.check(r)[0], 0)

    def test_kept_directions(self):
        r = record()
        r["kept"] = ["a", "b"]
        self.assertRed(r, "alternatives")  # different manners
        r["directions"][1]["manner"] = "friend"
        self.assertEqual(self.check(r)[0], 0)  # same manner, music and pace are not judged after keeping
        r["directions"][1]["look"] = "ui-look"
        self.assertRed(r, "alternatives")
        r = record()
        r["directions"].append(direction("c", "paper-look", "friend", "song", "calm"))
        r["kept"] = ["a", "b", "c"]
        self.assertIn("shape", self.rules(r))

    def test_reference(self):
        r = record()
        r["references"] = [reference_film()]
        r["directions"][0]["follows"] = "r1"
        self.assertEqual(self.check(r)[0], 0)
        r["directions"][0]["follows"] = None
        self.assertRed(r, "reference")
        r["references"][0]["not_followed"] = "the studio cannot render its look"
        self.assertEqual(self.check(r)[0], 0)
        r["references"][0]["items"][0]["mark"] = None
        self.assertRed(r, "reference")
        r["references"][0]["items"].pop(0)
        self.assertRed(r, "reference")

    def test_music_vocals_and_its_contrast(self):
        r = record()
        r["directions"][0]["music"] = "song"
        res = self.assertRed(r, "music-vocals")
        self.assertEqual(len(res["problems"]), 3)
        for c in r["directions"][0]["turns"].values():
            c["music_on"] = False
        r["directions"][0]["turns"]["t2"]["music_on"] = True
        self.assertEqual(len(self.assertRed(r, "music-vocals")["problems"]), 1)
        contrast = {"rule": "music-vocals", "turn": "t2", "reason": "the song answers the narrator"}
        r["directions"][0]["contrasts"] = [contrast]
        self.assertEqual(self.check(r)[0], 0)

    def test_wrongly_excused_clashes(self):
        r = record()
        r["directions"][0]["music"] = "song"
        for c in r["directions"][0]["turns"].values():
            c["music_on"] = False
        r["directions"][0]["turns"]["t2"]["music_on"] = True
        wrong = [{"rule": "music-vocals", "turn": "t1", "reason": "x"},   # another turn
                 {"rule": "music-vocals", "turn": "t2", "reason": " "},   # no reason
                 {"rule": "effects-material", "turn": "t2", "reason": "x"},  # another rule
                 ]
        for c in wrong:
            with self.subTest(contrast=c):
                r["directions"][0]["contrasts"] = [c]
                self.assertRed(r, "music-vocals")
        r["directions"][0]["contrasts"] = [{"rule": "brief", "turn": None, "reason": "x"}]
        self.assertEqual(self.rules(r), {"music-vocals", "brief"})
        r["directions"][0]["contrasts"] = [{"rule": "music-vocals", "turn": "t2", "reason": "x"}]
        r["directions"][0]["turns"]["t2"]["colour"] = ""
        self.assertRed(r, "cells")  # a gap is never excused

    def test_effects_material(self):
        r = record()
        r["directions"][0]["effects"] = "paper-fx"
        self.assertRed(r, "effects-material")
        r["directions"][0]["contrasts"] = [{"rule": "effects-material", "turn": None, "reason": "paper on screens"}]
        self.assertEqual(self.check(r)[0], 0)

    def test_local_look_takes_part(self):
        r = record()
        look = style("my-look", "look", material=["paper"])
        look["local"] = True
        r["local_looks"] = [look]
        r["directions"][1]["look"] = "my-look"
        self.assertRed(r, "effects-material")
        r["directions"][1]["effects"] = "paper-fx"
        self.assertEqual(self.check(r)[0], 0)
        del r["local_looks"][0]["material"]
        self.assertIn("shape", self.rules(r))

    def test_sound_off(self):
        r = record()
        r["brief"]["publish"]["answer"].append({"platform": "feed", "aspect": "9:16", "length_s": 30,
                                                "sound_off": True, "master": False})
        self.assertEqual(self.check(r)[0], 0)
        r["must_show"][1]["carried_by"] = ["narration"]
        self.assertEqual(len(self.assertRed(r, "sound-off")["problems"]), 2)

    def test_narration_length(self):
        r = record()
        r["script"] = "SCRIPT.md"
        rows = "\n".join(f"| {i:02d} | " + " ".join(["word"] * 50) + " |" for i in range(4))  # 200 syllables
        self.write(os.path.join(self.film, "SCRIPT.md"), f"| # | Narration |\n|---|---|\n{rows}\n")
        # 200 / 3 = 66.7 s > the master's 60 s, though a longer non-master cut exists
        r["brief"]["publish"]["answer"].append({"platform": "tv", "aspect": "16:9", "length_s": 120,
                                                "sound_off": False, "master": False})
        self.assertEqual(len(self.assertRed(r, "narration-length")["problems"]), 2)
        r["brief"]["publish"]["answer"][0]["master"] = False  # now the longest, 120 s
        self.assertEqual(self.check(r)[0], 0)

    def test_narration_length_note_without_profile(self):
        r = record()
        r["script"] = "SCRIPT.md"
        code, res = self.check(r, profile=False)
        self.assertEqual(code, 0)
        self.assertTrue(any("narration length not checked" in n for n in res["notes"]))

    def test_have_and_inherits_may_point_outside_the_film(self):
        r = record()
        r["brief"]["have"]["answer"] = [{"kind": "music", "path": "/somewhere/music", "supplies": []}]
        r["directions"][0]["inherits"] = "../earlier/direction.json"
        self.assertEqual(self.check(r)[0], 0)

    def test_empty_texts(self):
        for k in ("idea", "palette", "motion"):
            r = record()
            r["directions"][0][k] = " "
            self.assertRed(r, "shape")
        for k in ("age", "temperament"):
            r = record()
            r["directions"][0]["cast"][0][k] = ""
            self.assertRed(r, "cast")

    def test_path_escapes(self):
        outside = os.path.join(self.root, "secret.png")
        self.write(outside, "x")
        os.symlink(outside, os.path.join(self.film, "link.png"))
        for bad in ("../secret.png", outside, "link.png", "screens/../../secret.png"):
            with self.subTest(path=bad):
                r = record()
                r["must_show"][0]["screen"]["capture"] = bad
                self.assertRed(r, "shape")
                r["kept"] = ["a"]
                self.assertIn("shape", self.rules(r, stage="show"))

    def test_malformed_record(self):
        broken = [[], {"brief": 3, "directions": "a"}, dict(record(), turns=[1, None, "x"]),
                  dict(record(), directions=[None, {"id": "a", "turns": [], "contrasts": [3]}]),
                  dict(record(), must_show=[{"id": "m1", "kind": "ui", "carried_by": "picture"}])]
        for rec in broken:
            with self.subTest(rec=str(rec)[:60]):
                code, res = self.check(rec)
                self.assertEqual(code, 1)
                self.assertIn("shape", {p["rule"] for p in res["problems"]})

    def script(self, text):
        self.write(os.path.join(self.film, "SCRIPT.md"), text)
        r = record()
        r["script"] = "SCRIPT.md"
        return r

    def test_narration_length_sums_every_table(self):
        rows = "\n".join(f"| {i:02d} | " + " ".join(["word"] * 50) + " |" for i in range(2))  # 100 syllables a table
        table = f"| # | Narration |\n|---|---|\n{rows}\n"
        r = self.script(table + "\nAct two\n\n" + table)  # 200 / 3 = 66.7 s > 60 s
        self.assertRed(r, "narration-length")

    def test_narration_length_notes_rows_it_cannot_read(self):
        r = self.script("| # | Narration |\n|---|---|\n| 01 | a short line |\n| 02 | split | in three |\n")
        code, res = self.check(r)
        self.assertEqual(code, 0)
        self.assertTrue(any("line 4 is not counted" in n for n in res["notes"]), res["notes"])

    def test_narration_length_counts_characters_without_a_narrator(self):
        rows = "\n".join(f"| {i:02d} | " + " ".join(["word"] * 50) + " |" for i in range(4))  # 200 syllables
        r = self.script(f"| # | Narration |\n|---|---|\n{rows}\n")
        r["speakers"].append({"id": "shopkeeper", "role": "tells her story"})
        d = r["directions"][0]
        d["manner"] = "none"
        d["cast"] = [{"speaker": "shopkeeper", "age": "40s", "temperament": "warm", "change": "x", "not_like": "x",
                      "accent": None, "accent_source": None}]
        for t in r["turns"]:
            t["speaking"] = ["narrator", "shopkeeper"]
        for c in d["turns"].values():
            c["acting"] = {"shopkeeper": "tired"}
        r["directions"][1]["turns"] = {t: dict(c, acting={"narrator": "steady", "shopkeeper": "tired"})
                                       for t, c in r["directions"][1]["turns"].items()}
        r["directions"][1]["cast"].append(dict(d["cast"][0]))
        res = self.assertRed(r, "narration-length")
        self.assertEqual({p["where"] for p in res["problems"]}, {"a", "b"})

    def test_have_items_supply_known_capabilities(self):
        for have in (["footage"], [{"kind": "footage", "path": "raw", "supplies": ["drone"]}]):
            with self.subTest(have=have):
                r = record()
                r["brief"]["have"]["answer"] = have
                self.assertRed(r, "shape")

    def test_film_to_follow_names_its_file(self):
        r = record()
        r["references"] = [dict(reference_film(), file=None)]
        r["directions"][0]["follows"] = "r1"
        self.assertRed(r, "shape")

    def test_cast_checks_every_entry(self):
        r = record()
        good = r["directions"][0]["cast"][0]
        r["directions"][0]["cast"] = [dict(good, age=""), good]
        self.assertIn("cast", self.rules(r))

    def test_cast_repeated_speaker(self):
        r = record()
        r["directions"][0]["cast"].append(dict(r["directions"][0]["cast"][0]))
        self.assertRed(r, "cast")

    def test_cast_narrator_entry_without_narration(self):
        r = record()
        d = r["directions"][0]
        d["manner"] = "none"
        for c in d["turns"].values():
            c["acting"] = {}
        self.assertRed(r, "cast")

    def test_local_look_may_have_no_reference(self):
        r = record()
        r["local_looks"] = [dict(style("my-look", "look"), refs=[], local=True)]
        r["directions"][1]["look"] = "my-look"
        self.assertEqual(self.check(r)[1]["problems"], [])

    def test_not_json_is_usage_error(self):
        path = os.path.join(self.film, "direction.json")
        self.write(path, "{not json")
        code, out, err = self.run_cmd("check", "--record", path, "--data", self.data, "--stage", "words")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class Show(Base):
    def shown_record(self):
        r = record()
        r["kept"] = ["a"]
        os.makedirs(os.path.join(self.film, "screens"), exist_ok=True)
        os.makedirs(os.path.join(self.film, "dir"), exist_ok=True)
        self.write(os.path.join(self.film, "screens", "scan.png"), "png")
        self.write(os.path.join(self.film, "dir", "s1.png"), "still")
        self.write(os.path.join(self.film, "dir", "sample.wav"), "wav")
        digest = hashlib.sha256(b"still").hexdigest()
        r["directions"][0]["shown"] = {"stills": ["dir/s1.png"], "motion_clip": None, "sample": "dir/sample.wav",
                                       "still_check": {"stills": [{"file": "dir/s1.png", "sha256": digest}],
                                                       "open": []}}
        return r

    def clip(self, seconds):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"color=red:s=64x64:d={seconds}:r=10", "-pix_fmt", "yuv420p",
                        os.path.join(self.film, "dir", "clip.mp4")],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True)

    def test_show_stage_green(self):
        self.assertEqual(self.check(self.shown_record(), stage="show")[1]["problems"], [])

    def test_screens(self):
        r = self.shown_record()
        os.remove(os.path.join(self.film, "screens", "scan.png"))
        self.assertRed(r, "screens", stage="show")
        r["must_show"][0]["screen"] = {"placeholder": True}
        self.assertEqual(self.check(r, stage="show")[0], 0)

    def test_shown(self):
        r = self.shown_record()
        r["directions"][0]["shown"]["sample"] = None
        self.assertRed(r, "shown", stage="show")
        r = self.shown_record()
        r["kept"] = []
        self.assertRed(r, "shown", stage="show")

    def test_motion_clip_length(self):
        r = self.shown_record()
        r["kept"] = ["b"]
        r["directions"][1]["shown"] = r["directions"][0]["shown"]
        self.assertRed(r, "shown", stage="show")  # other-look moves: a clip is needed
        r["directions"][1]["shown"] = dict(r["directions"][0]["shown"], motion_clip="dir/clip.mp4")
        self.clip(2)
        self.assertRed(r, "shown", stage="show")
        self.clip(4)
        self.assertEqual(self.check(r, stage="show")[0], 0)

    def test_motion_clip_may_not_name_another_file(self):
        r = self.shown_record()
        r["kept"] = ["b"]
        self.clip(4)
        playlist = os.path.join(self.film, "dir", "clip.m3u8")
        self.write(playlist, "#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:4.0,\n"
                   f"{os.path.join(self.film, 'dir', 'clip.mp4')}\n#EXT-X-ENDLIST\n")
        r["directions"][1]["shown"] = dict(r["directions"][0]["shown"], motion_clip="dir/clip.m3u8")
        res = self.assertRed(r, "shown", stage="show")
        self.assertIn("cannot be measured", res["problems"][0]["message"])

    def test_still_check(self):
        r = self.shown_record()
        r["directions"][0]["shown"]["still_check"] = None
        self.assertRed(r, "still-check", stage="show")
        r = self.shown_record()
        r["directions"][0]["shown"]["still_check"]["open"] = ["text too small"]
        self.assertRed(r, "still-check", stage="show")
        r = self.shown_record()
        self.write(os.path.join(self.film, "dir", "s1.png"), "changed")
        self.assertRed(r, "still-check", stage="show")
        r = self.shown_record()
        self.write(os.path.join(self.film, "dir", "s2.png"), "still")
        r["directions"][0]["shown"]["stills"].append("dir/s2.png")
        self.assertRed(r, "still-check", stage="show")


class Shortlist(Base):
    def shortlist(self, rec, profile=True):
        path = os.path.join(self.film, "direction.json")
        self.write(path, rec)
        args = ["shortlist", "--record", path, "--data", self.data, "--json"]
        code, out, err = self.run_cmd(*args + (["--profile", self.profile] if profile else []))
        self.assertEqual(code, 0, err)
        res = json.loads(out)
        return res, {e["id"]: e["reasons"] for e in res["removed"]}

    def test_reasons(self):
        r = record()
        r["directions"] = []
        r["local_looks"] = [dict(style("my-look", "look", shows=dict(LOCAL_SHOWS, ui="poor")), local=True)]
        res, removed = self.shortlist(r)
        self.assertFalse(res["assumed_capabilities"])
        self.assertIn("needs live-footage", removed["footage-look"][0])
        self.assertIn("needs live-footage", removed["live-format"][0])
        self.assertIn("m1 (scanning a shelf)", removed["paper-look"][0])
        self.assertIn("m1 (scanning a shelf)", removed["my-look"][0])
        self.assertIn("the brand avoids it", removed["banned-look"][0])
        self.assertEqual(set(removed), {"footage-look", "live-format", "paper-look", "my-look", "banned-look"})
        self.assertEqual({e["id"] for e in res["remain"]["look"]}, {"ui-look", "other-look"})

    def test_poor_only_when_the_picture_carries_it(self):
        r = record()
        r["must_show"][0]["carried_by"] = ["text"]
        _, removed = self.shortlist(r)
        self.assertNotIn("paper-look", removed)

    def test_have_and_assumed_capabilities(self):
        self.write(self.profile, {})
        r = record()
        r["brief"]["have"]["answer"] = [{"kind": "footage", "path": "raw", "supplies": ["live-footage"]}]
        res, removed = self.shortlist(r)
        self.assertTrue(res["assumed_capabilities"])
        self.assertNotIn("footage-look", removed)
        self.assertNotIn("banned-look", removed)
        code, out, _ = self.run_cmd("shortlist", "--record", os.path.join(self.film, "direction.json"),
                                    "--data", self.data)
        self.assertIn("assumed:", out)

    def test_direction_block_without_capabilities_assumes_the_default(self):
        self.write(self.profile, {"direction": {"banned": PROFILE["direction"]["banned"]}})
        res, removed = self.shortlist(record())
        self.assertTrue(res["assumed_capabilities"])
        self.assertEqual(res["capabilities"], ["code-2d", "screen-capture"])
        self.assertNotIn("ui-look", removed)
        self.assertIn("banned-look", removed)

    def test_brand_fit_shown_and_removes_nothing(self):
        overlay = os.path.join(self.root, "overlay.json")
        self.write(overlay, {"fit": {"ui-look": {"level": "low", "reason": "off brand"}}})
        self.write(self.profile, dict(PROFILE, direction=dict(PROFILE["direction"], overlay="overlay.json")))
        res, _ = self.shortlist(record())
        fit = {e["id"]: e["fit"] for e in res["remain"]["look"]}
        self.assertEqual(fit["ui-look"], {"level": "low", "reason": "off brand"})

    def test_shipped_data(self):
        r = record()
        r["directions"] = []
        path = os.path.join(self.film, "direction.json")
        self.write(path, r)
        code, out, err = self.run_cmd("shortlist", "--record", path, "--json")
        self.assertEqual(code, 0, err)
        removed = {e["id"] for e in json.loads(out)["removed"]}
        self.assertIn("talking-head", removed)  # needs live footage
        self.assertIn("kinetic-typography", removed)  # rated poor for ui


class Page(Base):
    def test_page_and_overwrite_guard(self):
        r = record()
        r["directions"][0]["turns"]["t2"]["colour"] = "cold blue"
        path = os.path.join(self.film, "direction.json")
        self.write(path, r)
        out = os.path.join(self.root, "DIRECTION.md")
        code, _, err = self.run_cmd("show", "--record", path, "--data", self.data, "--out", out)
        self.assertEqual(code, 0, err)
        with open(out, encoding="utf-8") as f:
            page = f.read()
        for want in ("Ui Look", "Calm", "cold blue", "(recommended)", "set up the app today",
                     "(must_show.m1: \"scanning a shelf\")", "less playful", "feeling: relief"):
            self.assertIn(want, page)
        code, _, _ = self.run_cmd("show", "--record", path, "--data", self.data, "--out", out)
        self.assertEqual(code, 0)
        self.write(out, "# my notes\n")
        code, _, err = self.run_cmd("show", "--record", path, "--data", self.data, "--out", out)
        self.assertEqual(code, 2)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read(), "# my notes\n")

    def show(self, rec, *extra):
        path = os.path.join(self.film, "direction.json")
        self.write(path, rec)
        return self.run_cmd("show", "--record", path, "--data", self.data, *extra)

    def test_out_refuses_a_link(self):
        target = os.path.join(self.root, "elsewhere.md")
        out = os.path.join(self.root, "DIRECTION.md")
        os.symlink(target, out)  # dangling
        code, _, err = self.show(record(), "--out", out)
        self.assertEqual(code, 2, err)
        self.assertFalse(os.path.exists(target))

    def test_profile_names_house_parts(self):
        overlay = os.path.join(self.root, "overlay.json")
        self.write(overlay, {"styles": [style("house-look", "look", name="Our Paper Cut")]})
        self.write(self.profile, dict(PROFILE, direction=dict(PROFILE["direction"], overlay="overlay.json")))
        r = record()
        r["directions"][0]["look"] = "house-look"
        code, out, err = self.show(r, "--profile", self.profile)
        self.assertEqual(code, 0, err)
        self.assertIn("Look: Our Paper Cut", out)

    def test_malformed_record_gives_no_traceback(self):
        r = record()
        r["directions"][0]["format"] = ["x"]
        code, out, err = self.show(r)
        self.assertEqual(code, 0, err)
        self.assertIn('Format: ["x"] (not an id)', out)
        r["turns"][0]["id"] = ["t1"]
        code, _, err = self.show(r)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_references_with_marks_reasons_and_not_followed(self):
        r = record()
        ref = reference_film()
        ref["items"][0].update(mark="change", reason="cut slower")
        r["references"] = [dict(ref, not_followed="none can render its look")]
        code, out, err = self.show(r)
        self.assertEqual(code, 0, err)
        for want in ("r1, follow: refs/film.mp4", "cuts: change", "reason: cut slower", "sound: not-read",
                     "Not followed, because: none can render its look"):
            self.assertIn(want, out)



DIRECTOR = {"name": "robot", "version": 1}


def from_director(rec):
    rec["brief"]["goal"]["source"] = "director.T1"
    rec["directions"][0]["reasons"][0]["source"] = "director.D2"
    rec["directions"][0]["cast"][0].update(accent="northern", accent_source="director.S1")
    return rec


class Director(Base):
    def shown(self, rec):
        path = os.path.join(self.film, "direction.json")
        self.write(path, rec)
        code, out, err = self.run_cmd("show", "--record", path, "--data", self.data)
        self.assertEqual(code, 0, err)
        return out

    def test_a_record_with_a_director_takes_its_rules_as_sources(self):
        rec = from_director(dict(record(), director=dict(DIRECTOR)))
        self.assertEqual(self.check(rec)[1]["problems"], [])

    def test_without_a_director_such_a_source_is_an_error(self):
        for rec in (from_director(record()), from_director(dict(record(), director=None))):
            self.assertEqual(self.rules(rec), {"brief", "reasons", "cast"})

    def test_a_source_names_a_rule(self):
        rec = dict(record(), director=dict(DIRECTOR))
        rec["directions"][0]["reasons"][0]["source"] = "director."
        self.assertRed(rec, "reasons")

    def test_wrong_shape(self):
        for bad in ("robot", [], {"name": "robot"}, {"name": "Robot", "version": 1}, {"name": "../x", "version": 1},
                    {"name": "robot", "version": "1"}, {"name": "robot", "version": True},
                    {"name": "robot", "version": 0}, dict(DIRECTOR, path="x")):
            with self.subTest(bad):
                self.assertRed(dict(record(), director=bad), "shape")

    def test_what_a_director_settles_may_be_shared(self):
        look, sound, kept = record(), record(), record()
        look["directions"][1]["look"] = "ui-look"
        sound["directions"][1].update(manner="friend", pace="quick")
        kept["directions"][1].update(manner="friend", look="ui-look")
        kept["kept"] = ["a", "b"]
        for rec, shared in ((look, "the same look"), (sound, "the same manner, music and pace"),
                            (kept, "the same look")):
            with self.subTest(shared=shared, kept=rec["kept"]):
                self.assertRed(rec, "alternatives")
                code, res = self.check(dict(rec, director=dict(DIRECTOR)))
                self.assertEqual((code, res["problems"]), (0, []))
                notes = [n for n in res["notes"] if n.startswith("alternatives: a b: ")]
                self.assertEqual(len(notes), 1, res["notes"])
                self.assertIn(shared, notes[0])
                self.assertIn("a rule of the director must be the reason", notes[0])
                self.assertIn("alternatives", self.rules(dict(rec, director={"name": "robot"})))

    def test_a_director_does_not_excuse_the_other_alternatives_rules(self):
        few, many, kept = record(), record(), record()
        del few["directions"][1]
        many["directions"] += [direction("c", "paper-look", "friend", "song", "calm"),
                               direction("d", "ui-look", "teacher", "song", "quick")]
        none = dict(record(), directions=[])
        kept["kept"] = ["a", "b"]
        for rec in (few, many, none, kept):
            self.assertIn("alternatives", self.rules(dict(rec, director=dict(DIRECTOR))))

    def test_show_prints_the_director(self):
        out = self.shown(from_director(dict(record(), director=dict(DIRECTOR))))
        self.assertIn("Director: robot, version 1", out)
        self.assertIn('(director.D2: "rule D2 of the director")', out)
        self.assertNotIn("Director:", self.shown(record()))


class SettledManner(Base):
    """The optional field 'manner': the narration manner approved before the directions."""

    def settled(self, **second):
        rec = dict(record(), manner="friend")
        rec["directions"][1].update(dict({"manner": "friend"}, **second))
        return rec

    def test_every_direction_uses_it(self):
        self.assertEqual(self.check(self.settled())[1]["problems"], [])
        res = self.assertRed(dict(record(), manner="friend"), "parts")
        self.assertEqual([p["where"] for p in res["problems"]], ["b"])

    def test_a_mix_uses_it_too(self):
        rec = self.settled()
        rec["directions"].append(dict(direction("c", "ui-look", "teacher", "calm-music", "calm"), mixed_from=["a", "b"]))
        self.assertRed(rec, "parts")

    def test_sharing_it_does_not_make_two_directions_alike(self):
        for change in ({"pace": "calm"}, {"pace": "quick", "music": "song"}):
            with self.subTest(change):
                self.assertNotIn("alternatives", self.rules(self.settled(**change)))
        res = self.assertRed(self.settled(pace="quick"), "alternatives")
        self.assertIn("the same music and pace", res["problems"][0]["message"])

    def test_none_and_wrong_values(self):
        rec = dict(record(), manner="none")
        for d in rec["directions"]:
            d.update(manner="none", cast=[])
            for c in d["turns"].values():
                c["acting"] = {}
        self.assertEqual(self.check(rec)[1]["problems"], [])
        for bad in ("", 3, ["friend"]):
            with self.subTest(bad):
                self.assertRed(dict(record(), manner=bad), "shape")
        rec = self.settled(manner="no-such-manner")
        rec["directions"][0]["manner"] = rec["manner"] = "no-such-manner"
        self.assertRed(rec, "parts")

    def test_without_it_nothing_changes(self):
        for rec in (record(), self.settled(pace="quick")):
            rec.pop("manner", None)
            self.assertEqual(self.check(rec), self.check(dict(rec, manner=None)))
        self.assertIn("the same manner, music and pace", self.check(rec)[1]["problems"][0]["message"])

    def test_show_prints_it(self):
        path = os.path.join(self.film, "direction.json")
        for rec, there in ((self.settled(), True), (record(), False)):
            self.write(path, rec)
            code, out, err = self.run_cmd("show", "--record", path, "--data", self.data)
            self.assertEqual(code, 0, err)
            self.assertEqual("Narration manner, settled before the directions: Friend" in out, there)

    def test_show_prints_an_unknown_one_on_one_line_without_control_characters(self):
        path = os.path.join(self.film, "direction.json")
        self.write(path, dict(record(), manner="odd\x1b[2J\n## Brief\u2028|x"))
        code, out, err = self.run_cmd("show", "--record", path, "--data", self.data)
        self.assertEqual(code, 0, err)
        self.assertIn("settled before the directions: odd [2J ## Brief \\|x (unknown)\n", out)
        self.assertNotRegex(out, "[\x1b\u2028]")


if __name__ == "__main__":
    unittest.main()
