import base64
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, ffmpeg  # noqa: E402

sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
from reference import png  # noqa: E402

sys.path.insert(0, os.path.join(PLUGIN, "skills", "storyboard", "scripts"))
import storyboard  # noqa: E402

SCRIPT = os.path.join(PLUGIN, "skills", "storyboard", "scripts", "storyboard.py")
W, H = 108, 192
YES = "Yes, film it like this."
SHOTS = """# Shots

| Shot | Seconds | Shot size and camera angle | Setting | Notes |
|---|---|---|---|---|
| 1a | 0–4 | {size} | {setting} | {notes} |
| 1b | 4–6 | Close-up, low | Lamp stall | - |
"""

# A 9x16 picture and what version 0.6.1 (commit 8c46f44) wrote for right_record() with it in both panels. Computed by
# that version's own code; never compute them again with a later one.
OLD_PICTURE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAkAAAAQCAAAAADhIwqfAAAAFUlEQVR42mP4BwMM5LBsQIBMvUSxAEEvixfWRYxKAAAA"
                               "AElFTkSuQmCC")
OLD_PAGE = "7e3922feea93cdeb48da24401271263d3b43086d72199cbb4b8fcb8532e446f8"
OLD_APPROVAL = {
    "by": "Ada", "date": "2026-12-31", "words": YES,
    "script": {"1": "49597dfba830b3433634919acda14135f2c44e987574cdcc480d0306092634a4",
               "2": "d5e76f4929a56a0764e83cce9cfbf11e0483d13c408b955293914bc85946f12c"},
    "scenes": {"1": "84a6e83d71a7a58b75348a1a1d95e83f0ecd0e1271b231864570f3f2fc94f5e6"},
    "panels": {"1a": "39ac94e96131d37991f88f84cca5b6a03109d990d82065a6e9d82440a7577a20",
               "1b": "14ee4c90953589048ae57dfb916a321d12697fc6f3cae9bc5a1f6af26ca30fd4"},
}


def panel(name, lines, **more):
    return {"id": name, "seconds": [0, 4], "picture": f"panels/{name}.png", "lines": lines, "action": "Ada looks up",
            "size": "medium", "angle": "eye level", "move": "still", "effects": "none", "change": "hard cut",
            "text": "none", "sound": "wind", **more}


def right_record():
    return {
        "title": "The lost lamp",
        "frame": {"size": [1080, 1920], "covered": [{"name": "platform text", "box": [0, 1440, 1080, 1920]}]},
        "script": [{"id": "1", "speaker": "Ada", "line": "Who took my lamp?"},
                   {"id": "2", "speaker": "Ben", "line": "Not me."}],
        "scenes": [{"id": "1", "title": "The empty hook", "context": "The film opens", "place": "Lamp stall",
                    "light": "Early morning", "space": "Ada behind the stall, camera in front",
                    "plan": [{"kind": "character", "at": [50, 20], "label": "Ada"},
                             {"kind": "object", "at": [50, 30], "size": [40, 10], "label": "Stall"},
                             {"kind": "room", "at": [50, 30], "size": [90, 50], "round": True},
                             {"kind": "camera", "at": [50, 52], "turn": 10, "label": "Camera"},
                             {"kind": "path", "points": [[70, 30], [90, 10]], "label": "Road"}],
                    "panels": [panel("1a", ["1", "2"]),
                               panel("1b", [], silent=True, seconds=[4, 6.5], size="close-up", angle="low")]}],
    }


class Page(HTMLParser):
    """The tags, attributes and text of a page."""
    def __init__(self, source):
        super().__init__()
        self.tags, self.attrs, self.text = [], [], ""
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [(tag, k, v) for k, v in attrs]

    def handle_data(self, data):
        self.text += data


class StoryboardCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.film = os.path.join(self.root, "film")
        os.makedirs(os.path.join(self.film, "panels"))
        self.rec = right_record()
        self.draw("1a")
        self.draw("1b")

    def path(self, name):
        return os.path.join(self.film, name)

    def draw(self, name, extra=lambda x, y: None, w=W, h=H):
        """A grey stroke in the middle of white paper; extra(x, y) may give another colour."""
        rgb = bytearray()
        for y in range(h):
            for x in range(w):
                rgb += bytes(extra(x, y) or ((60,) * 3 if 60 <= y < 64 and 20 <= x < 80 else (254,) * 3))
        png(self.path(f"panels/{name}.png"), w, h, rgb)

    def save(self, rec=None):
        with open(self.path("storyboard.json"), "w", encoding="utf-8") as f:
            json.dump(self.rec if rec is None else rec, f)

    def load(self):
        with open(self.path("storyboard.json"), encoding="utf-8") as f:
            return json.load(f)

    def run_it(self, command, *args, code, save=True):
        if save:
            self.save()
        refused = command == "approve" and code
        if refused:
            with open(self.path("storyboard.json"), "rb") as f:
                before = f.read()
        proc = subprocess.run([sys.executable, SCRIPT, command, self.path("storyboard.json"), *args],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        if refused:
            with open(self.path("storyboard.json"), "rb") as f:
                self.assertEqual(f.read(), before, "a refused approval leaves the record as it was")
        return proc.stdout, proc.stderr

    def found(self, *args, save=True):
        """The FOUND lines of a check that finds something."""
        out, _ = self.run_it("check", *args, code=1, save=save)
        return [line[13:] for line in out.splitlines() if line.startswith("FOUND")]

    def one(self, name, words, *args, save=True):
        """The check finds this one fault and no other."""
        got = self.found(*args, save=save)
        self.assertEqual(len(got), 1, got)
        self.assertTrue(got[0].startswith(name + ":"), got)
        self.assertIn(words, got[0])

    @property
    def page_file(self):
        return os.path.join(self.root, "page.html")

    def approve(self, *, code=0, page=True, save=True):
        """Write the page, unless the one already there is the one the owner read, and approve it."""
        if page:
            self.run_it("page", "--out", self.page_file, code=0, save=save)
        return self.run_it("approve", "--page", self.page_file, "--by", "Ada", "--words", YES, code=code, save=save)

    @property
    def scene(self):
        return self.rec["scenes"][0]

    @property
    def first(self):
        return self.scene["panels"][0]


class CheckTests(StoryboardCase):
    def test_a_right_storyboard_has_no_finding(self):
        out, _ = self.run_it("check", code=0)
        clean = {line[13:].split(":")[0] for line in out.splitlines() if line.startswith("CLEAN")}
        self.assertEqual(clean, {"lines", "silence", "fields", "pictures", "shape", "colour", "covered areas"})
        self.assertRegex(out, r"NOT CHECKED +approval:")

    def test_a_line_without_a_panel(self):
        self.first["lines"] = ["1"]
        self.one("lines", "line 2")

    def test_a_panel_that_names_no_line_of_the_script(self):
        self.first["lines"].append("9")
        self.one("lines", "1a")

    def test_a_panel_without_a_line_is_marked_silent(self):
        del self.scene["panels"][1]["silent"]
        self.one("silence", "1b")

    def test_a_silent_panel_has_no_line(self):
        self.first["silent"] = True
        self.one("silence", "1a")

    def test_every_empty_field_is_found(self):
        for field in ("action", "size", "angle", "move", "effects", "change", "text", "sound", "seconds"):
            for gap in (None, "", " ", "-", "tbd"):
                if field == "seconds" and gap is not None:
                    continue
                with self.subTest(field=field, gap=gap):
                    self.rec = right_record()
                    if gap is None:
                        del self.first[field]
                    else:
                        self.first[field] = gap
                    self.one("fields", field)
        for field in ("title", "context", "place", "light", "space", "plan"):
            with self.subTest(field=field):
                self.rec = right_record()
                del self.scene[field]
                self.one("fields", field)
        for field in ("speaker", "line"):
            with self.subTest(field=field):
                self.rec = right_record()
                self.rec["script"][1][field] = ""
                self.one("fields", field)

    def test_the_word_for_none_is_the_records_own(self):
        self.rec["none"] = "nada"
        self.first["effects"] = self.scene["panels"][1]["effects"] = "nada"
        for p in self.scene["panels"]:
            p["text"] = "nada"
        self.scene["plan"] = "nada"
        self.run_it("check", code=0)
        self.scene["plan"] = "none"
        self.assertIn("plan", self.run_it("check", code=2)[1])

    def test_a_storyboard_without_panels(self):
        self.scene["panels"] = []
        self.rec["script"] = []
        out, _ = self.run_it("check", code=1)
        self.assertIn("scene 1", out)
        for name in ("colour", "shape", "covered areas"):
            self.assertRegex(out, rf"NOT CHECKED +{name}:")

    def test_a_missing_picture(self):
        os.remove(self.path("panels/1b.png"))
        self.one("pictures", "1b")
        out, _ = self.run_it("check", code=1)
        self.assertRegex(out, r"NOT CHECKED +colour: 1b")

    def test_a_picture_nobody_named(self):
        del self.first["picture"]
        self.one("pictures", "1a")

    def test_an_unreadable_picture(self):
        for data in (b"not a picture", b"\x89PNG\r\n\x1a\nbroken", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b""):
            with self.subTest(data=data):
                with open(self.path("panels/1b.png"), "wb") as f:
                    f.write(data)
                self.one("pictures", "1b")

    def test_a_pipe_is_not_opened(self):
        os.remove(self.path("panels/1b.png"))
        os.mkfifo(self.path("panels/1b.png"))
        self.one("pictures", "not a regular file")

    def test_another_shape_than_the_film(self):
        self.draw("1b", w=H, h=W)
        self.assertTrue(any(f.startswith("shape: 1b") for f in self.found()))
        self.draw("1b", w=W, h=H - 6)
        self.one("shape", "1b")

    def test_colour(self):
        self.draw("1b", lambda x, y: (200, 60, 60) if 40 <= x < 44 and 90 <= y < 94 else None)
        self.one("colour", "1b")

    def test_a_faint_paper_tone_is_not_colour(self):
        self.draw("1b", lambda x, y: (244, 241, 234))
        self.run_it("check", code=0)

    def test_a_transparent_picture_is_read_on_white(self):
        self.draw("1b", lambda x, y: (200, 60, 60) if y >= 90 else None)
        ffmpeg("-i", self.path("panels/1b.png"), "-vf", "format=rgba,colorkey=0xC83C3C:0.05:0", self.path("panels/t.png"))
        self.scene["panels"][1]["picture"] = "panels/t.png"
        self.run_it("check", code=0)

    def test_drawing_in_a_covered_area(self):
        self.draw("1b", lambda x, y: (60,) * 3 if 40 <= x < 60 and 150 <= y < 165 else None)
        self.one("covered areas", "platform text")
        self.scene["panels"][1]["covered_reason"] = "-"
        self.one("covered areas", "1b")
        self.scene["panels"][1]["covered_reason"] = "The film raises her; the sketch shows where she stands"
        out, _ = self.run_it("check", code=0)
        self.assertIn("The film raises her", out)

    def test_the_word_for_none_is_no_reason_for_drawing_in_a_covered_area(self):
        self.draw("1b", lambda x, y: (60,) * 3 if 40 <= x < 60 and 150 <= y < 165 else None)
        for own, reason in (("none", "none"), ("none", " None. "), ("không có", "Không có"), ("none", "!!")):
            with self.subTest(reason=reason):
                self.rec["none"] = own
                for p in self.scene["panels"]:
                    p.update(effects=own, text=own)
                self.scene["panels"][1]["covered_reason"] = reason
                self.one("covered areas", "1b")
                self.assertIn("1b", self.approve(code=1)[0])
                self.assertNotIn("approval", self.load())

    def test_an_area_smaller_than_a_measured_pixel_is_not_called_clean(self):
        self.draw("1b", lambda x, y: (60,) * 3 if y >= 160 else None)
        for box in ([0, 1601, 1080, 1604], [0, 1504, 1080, 1506], [904, 0, 906, 1500]):
            with self.subTest(box=box):
                self.rec["frame"]["covered"] = [{"name": "hairline", "box": box}]
                out, _ = self.run_it("check", code=0)
                self.assertRegex(out, r"NOT CHECKED +covered areas: 1b: hairline")
                self.assertNotRegex(out, r"CLEAN +covered areas:")

    def test_an_area_of_one_measured_pixel_is_measured(self):
        self.draw("1b", lambda x, y: (60,) * 3 if y >= 160 else None)
        for box in ([0, 1615, 1080, 1625], [15, 1600, 25, 1920], [1070, 1910, 1080, 1920], [6.4, 1600, 16.4, 1920]):
            with self.subTest(box=box):
                self.rec["frame"]["covered"] = [{"name": "one pixel", "box": box}]
                self.one("covered areas", "one pixel")

    def test_nothing_to_look_at_is_not_called_clean(self):
        self.rec["script"] = []
        self.first.update(lines=[], silent=True)
        out, _ = self.run_it("check", code=0)
        self.assertRegex(out, r"NOT CHECKED +lines:")
        self.scene["panels"] = []
        out, _ = self.run_it("check", code=1)
        self.assertRegex(out, r"NOT CHECKED +silence:")

    def test_a_mark_in_a_covered_area(self):
        self.first["marks"] = [{"at": [10, 80], "text": "LAMPS"}]
        self.one("covered areas", "LAMPS")
        self.first["marks"][0]["at"] = [10, 40]
        self.run_it("check", code=0)

    def test_without_covered_areas_nothing_is_called_clean(self):
        self.draw("1b", lambda x, y: (60,) * 3 if y >= 150 else None)
        for areas in (None, []):
            self.rec["frame"]["covered"] = areas
            if areas is None:
                del self.rec["frame"]["covered"]
            out, _ = self.run_it("check", code=0)
            self.assertRegex(out, r"NOT CHECKED +covered areas:")

    def test_control_characters_stay_off_the_terminal(self):
        self.scene["panels"][1].update(id="1b\x1b[2J\nCLEAN", silent=False)
        out, _ = self.run_it("check", code=1)
        self.assertNotIn("\x1b", out)
        self.assertNotRegex(out, r"(?m)^CLEAN$")


class AddressedTests(StoryboardCase):
    """Ada asks Ben, Ben answers Ada, both in panel 1a."""
    def setUp(self):
        super().setUp()
        self.start()

    def start(self):
        self.rec = right_record()
        self.ask, self.answer = self.rec["script"]
        self.ask["to"], self.answer["to"] = "Ben", "Ada"
        self.first["who"] = ["Ada", "Ben"]

    def addressed(self, code=0):
        """The verdicts of the check, and its lines."""
        out, _ = self.run_it("check", code=code)
        got = [line for line in out.splitlines() if line[13:].startswith("addressed:")]
        return {line[:13].strip() for line in got}, "\n".join(got)

    def test_everyone_spoken_to_is_in_the_picture(self):
        for to in ("Ben", ["Ben", "Ada"]):
            with self.subTest(to=to):
                self.ask["to"] = to
                self.assertEqual(self.addressed()[0], {"CLEAN"})

    def test_someone_spoken_to_is_not_in_the_picture(self):
        self.first["who"] = ["Ada"]
        self.one("addressed", "Ben")
        self.first["who"] = []
        self.assertEqual(len(self.found()), 2, "an empty list says that nobody is in the picture")

    def test_one_of_several_is_not_in_the_picture(self):
        self.rec["script"].append({"id": "3", "speaker": "Cy", "line": "Nor me.", "to": ["Ada"]})
        self.first["lines"].append("3")
        self.ask["to"] = ["Ben", "Cy"]
        self.one("addressed", "Cy")

    def test_every_panel_that_speaks_the_line_is_looked_at(self):
        self.scene["panels"][1].update(silent=False, lines=["1"], who=["Ada"])
        self.one("addressed", "1b")

    def test_a_reason_keeps_someone_out_of_the_picture(self):
        self.first.update(who=["Ada"], absent_reason="Ben answers from behind the door")
        verdicts, text = self.addressed()
        self.assertEqual(verdicts, {"CLEAN"})
        self.assertIn("Ben answers from behind the door", text)

    def test_an_accepted_reason_is_not_called_clean_when_something_is_missing(self):
        self.first.update(who=["Ada"], absent_reason="Ben answers from behind the door")
        del self.answer["to"]
        verdicts, text = self.addressed()
        self.assertEqual(verdicts, {"NOT CHECKED"})
        self.assertIn("Ben answers from behind the door", text)

    def test_a_none_word_of_viewer_does_not_silence_the_viewer(self):
        self.rec["none"] = "Viewer"
        for p in self.scene["panels"]:
            p.update(effects="Viewer", text="Viewer")
        self.answer["to"] = "viewer"
        self.assertEqual(self.addressed()[0], {"CLEAN"})
        self.run_it("page", "--out", self.path("page.html"), code=0)
        with open(self.path("page.html"), encoding="utf-8") as f:
            self.assertIn("\u2192 the viewer", f.read())

    def test_a_null_to_is_as_no_to(self):
        del self.ask["to"]
        without = self.addressed()
        page = self.path("page.html")
        self.ask["to"] = None
        self.assertEqual(self.addressed(), without)
        self.run_it("page", "--out", page, code=0)

    def test_a_long_reason_is_short_in_the_check_and_whole_on_the_page(self):
        reason = "Ben answers from behind the door " * 30 + "END-OF-REASON"
        self.first.update(who=["Ada"], absent_reason=reason)
        verdicts, text = self.addressed()
        self.assertNotIn("END-OF-REASON", text)
        self.assertIn("Ben answers from behind the door", text)
        self.assertLess(max(map(len, text.splitlines())), 320)
        self.run_it("page", "--out", self.path("page.html"), code=0)
        with open(self.path("page.html"), encoding="utf-8") as f:
            self.assertIn("END-OF-REASON", f.read())

    def test_matching_addressees_looks_at_each_panel_once(self):
        looks = []

        class Lines(list):
            def __contains__(self, item):
                looks.append(1)
                return super().__contains__(item)

            def __iter__(self):
                looks.append(1)
                return super().__iter__()

        ids = [str(n) for n in range(300)]
        rec = right_record()
        rec["script"] = [{"id": i, "speaker": "Ada", "line": "Me?", "to": "Ben"} for i in ids]
        rec["scenes"][0]["panels"] = [panel(f"p{i}", Lines([i]), who=["Ada", "Ben"]) for i in ids]
        self.assertEqual([r[0] for r in storyboard.check_addressed(rec)], [storyboard.CLEAN])
        self.assertLessEqual(len(looks), 2 * len(ids))

    def test_a_gap_or_the_word_for_none_is_no_reason(self):
        self.first["who"] = ["Ada"]
        for own, reason in (("none", ""), ("none", "-"), ("none", "tbd"), ("none", " None. "), ("none", "!!"),
                            ("nada", "Nada")):
            with self.subTest(reason=reason):
                self.rec["none"] = own
                for p in self.scene["panels"]:
                    p.update(effects=own, text=own)
                self.first["absent_reason"] = reason
                self.one("addressed", "Ben")
        self.approve(code=1)
        self.assertNotIn("approval", self.load())

    def test_a_name_nobody_has_is_a_likely_misspelling(self):
        self.ask["to"] = "Bne"
        self.one("addressed", "misspelt")
        del self.first["who"]
        self.one("addressed", "misspelt")

    def test_a_reason_does_not_hide_a_likely_misspelling(self):
        self.ask["to"] = "Bne"
        self.first["absent_reason"] = "Heard from behind the door"
        verdicts, text = self.addressed()
        self.assertEqual(verdicts, {"NOT CHECKED"})
        self.assertRegex(text, "Bne.*misspelt")

    def test_a_silent_character_is_known_from_a_picture(self):
        self.scene["panels"][1]["who"] = ["The cat"]
        self.ask["to"] = "The cat"
        found = self.found()
        self.assertEqual(len(found), 1)
        self.assertNotIn("misspelt", found[0])

    def test_case_spaces_and_composed_letters_do_not_make_another_name(self):
        self.answer["speaker"] = "Ren\u00e9"
        self.ask["to"] = " rene\u0301 "
        self.first["who"] = ["Ada", "Ren\u00e9"]
        self.assertEqual(self.addressed()[0], {"CLEAN"})

    def test_a_line_to_the_viewer(self):
        self.ask["to"] = "viewer"
        self.assertEqual(self.addressed()[0], {"CLEAN"})
        self.answer["to"] = ["viewer", "Ada"]
        self.first["who"] = ["Ben"]
        self.one("addressed", "Ada")

    def test_a_record_without_the_fields_is_not_checked(self):
        self.rec = right_record()
        self.assertEqual(self.addressed()[0], {"NOT CHECKED"})
        self.first["who"] = ["Ada", "Ben"]
        self.assertEqual(self.addressed()[0], {"NOT CHECKED"})

    def test_what_is_missing_is_not_called_clean(self):
        def no_who(): del self.first["who"]
        def gap_in_who(): self.first["who"] = ["Ada", "Ben", "?"]
        def one_without_to(): del self.answer["to"]
        def no_name(): self.answer["to"] = []
        def gap(): self.answer["to"] = "tbd"
        def none(): self.answer["to"] = "None"
        for change in (no_who, gap_in_who, one_without_to, no_name, gap, none):
            with self.subTest(change=change.__name__):
                self.start()
                change()
                self.assertEqual(self.addressed()[0], {"NOT CHECKED"})

    def test_a_line_no_panel_speaks_is_not_called_clean(self):
        self.first["lines"] = ["2"]
        verdicts, text = self.addressed(code=1)
        self.assertEqual(verdicts, {"NOT CHECKED"})
        self.assertIn("line 1", text)

    def test_the_page_shows_who_is_spoken_to_and_the_reason(self):
        def text():
            self.run_it("page", "--out", self.page_file, code=0)
            with open(self.page_file, encoding="utf-8") as f:
                return Page(f.read()).text
        self.answer["to"] = ["Ada", "viewer"]
        self.first.update(who=["Ada"], absent_reason="Ben answers from behind the door")
        page = text()
        for words in ("Ada → Ben", "Ben → Ada, the viewer", "Not in the picture", "Ben answers from behind the door"):
            self.assertIn(words, page)
        self.rec["labels"] = {"viewer": "o público"}
        self.first["absent_reason"] = "None"
        self.ask["to"] = "none"
        page = text()
        self.assertIn("Ben → Ada, o público", page)
        self.assertNotIn("Not in the picture", page)
        self.assertNotIn("Ada →", page)


class InputTests(StoryboardCase):
    def refused(self, words, command="check", *args):
        _, err = self.run_it(command, *args, code=2)
        self.assertIn(words, err)

    def test_invalid_records(self):
        def frame(r): r["frame"]["size"] = [0, 5]
        def nothing(r): r.pop("frame")
        def twice(r): r["scenes"][0]["panels"][1]["id"] = "1a"
        def lines(r): r["script"].append({"id": "1", "speaker": "A", "line": "B"})
        def number(r): r["scenes"][0]["panels"][0]["action"] = 4
        def order(r): r["scenes"][0]["panels"][0]["seconds"] = [4, 4]
        def area(r): r["frame"]["covered"][0]["box"] = [0, 0, 2000, 10]
        def label(r): r["labels"] = {"contxt": "x"}
        def lang(r): r["language"] = 'en" onload="x'
        def kind(r): r["scenes"][0]["plan"][0]["kind"] = "script"
        def at(r): r["scenes"][0]["plan"][0]["at"] = ["<b>", 2]
        def path_size(r): r["scenes"][0]["plan"][4]["size"] = 5
        def none(r): r["none"] = "-"
        def scenes(r): r["scenes"] = {}
        def surrogate(r): r["title"] = "\ud800"
        def approval(r): r["approval"] = {"by": "Ada"}
        def to_number(r): r["script"][0]["to"] = 4
        def to_numbers(r): r["script"][0]["to"] = ["Ben", 4]
        def who_text(r): r["scenes"][0]["panels"][0]["who"] = "Ada"
        def who_numbers(r): r["scenes"][0]["panels"][0]["who"] = ["Ada", 4]
        def who_viewer(r): r["scenes"][0]["panels"][0]["who"] = ["Ada", "Viewer"]
        def absent(r): r["scenes"][0]["panels"][0]["absent_reason"] = ["x"]
        for change in (frame, nothing, twice, lines, number, order, area, label, lang, kind, at, path_size, none,
                       scenes, surrogate, approval, to_number, to_numbers, who_text, who_numbers,
                       who_viewer, absent):
            for command in (["check"], ["page", "--out", self.path("p.html")]):
                with self.subTest(change=change.__name__, command=command[0]):
                    self.rec = right_record()
                    change(self.rec)
                    self.refused("storyboard:", *command)
        self.assertFalse(os.path.exists(self.path("p.html")))

    def test_a_file_that_is_no_record(self):
        for data in ("", "[]", "{", '{"title": "a", "title": "b"}', "[" * 100000, '{"a": NaN}'):
            with open(self.path("storyboard.json"), "w") as f:
                f.write(data)
            _, err = self.run_it("check", code=2, save=False)
            self.assertEqual(len(err.splitlines()), 1)
        os.remove(self.path("storyboard.json"))
        self.run_it("check", code=2, save=False)
        os.mkfifo(self.path("storyboard.json"))
        self.run_it("check", code=2, save=False)

    def test_a_number_too_large_to_write_back_is_refused(self):
        self.approve()
        for number in ("1e9999", "-1e9999"):
            text = json.dumps(dict(self.rec, extra=0)).replace('"extra": 0', f'"extra": {number}')
            with open(self.path("storyboard.json"), "w") as f:
                f.write(text)
            for command in (["check"], ["page", "--out", self.path("p.html")],
                            ["approve", "--page", self.page_file, "--by", "Ada", "--words", YES]):
                with self.subTest(number=number, command=command[0]):
                    self.assertIn(number, self.run_it(*command, code=2, save=False)[1])
            with open(self.path("storyboard.json")) as f:
                self.assertEqual(f.read(), text)

    def test_a_picture_outside_the_films_folder(self):
        self.run_it("page", "--out", self.page_file, code=0)
        private = os.path.join(self.root, "private.png")
        os.rename(self.path("panels/1b.png"), private)
        os.symlink(private, self.path("panels/link.png"))
        os.symlink(self.root, self.path("folder"))
        for name in ("../private.png", private, "panels/link.png", "folder/private.png", self.path("panels/1a.png"),
                     "file:panels/1a.png\x00"):
            with self.subTest(name=name):
                self.scene["panels"][1]["picture"] = name
                self.refused("1b")
                self.refused("1b", "page", "--out", self.path("p.html"))
                self.refused("1b", "approve", "--page", self.page_file, "--by", "Ada", "--words", YES)


class PageTests(StoryboardCase):
    def page(self, *args, code=0):
        self.run_it("page", "--out", self.path("p.html"), *args, code=code)
        with open(self.path("p.html"), encoding="utf-8") as f:
            return f.read()

    def test_the_page_holds_the_whole_storyboard(self):
        self.first["marks"] = [{"at": [10, 40], "text": "LAMPS"}]
        self.rec["notes"] = ["The last line is a stand-in."]
        source = self.page()
        page = Page(source)
        for words in ("The lost lamp", "The empty hook", "Who took my lamp?", "Not me.", "Ada looks up", "hard cut",
                      "medium, eye level, still", "0:04–0:06.5", "LAMPS", "Early morning", "The last line is a stand-in.",
                      "Approving this page settles", "It does not settle", "Stall", "No line"):
            self.assertIn(words, page.text)
        self.assertEqual(page.tags.count("article"), 2)
        self.assertEqual(page.tags.count("img"), 2)
        article = source[source.index("<article"):]
        self.assertLess(article.index("<img"), article.index("Who took"))
        self.assertLess(article.index("Who took"), article.index("<dd>Ada looks up"))
        self.assertIn("break-inside:avoid", source.replace(" ", ""))

    def test_labels_come_from_the_record(self):
        self.rec["language"] = "pt-BR"
        self.rec["labels"] = {"action": "Ação", "settles": "Aprovar esta página fecha:"}
        page = Page(self.page())
        self.assertIn(("html", "lang", "pt-BR"), page.attrs)
        self.assertIn("Ação", page.text)
        self.assertIn("Aprovar esta página fecha:", page.text)
        self.assertNotIn("Approving this page settles", page.text)

    def test_a_gap_is_shown_as_a_gap(self):
        self.first["sound"] = ""
        self.assertIn("not filled in", self.page())

    def test_a_reason_is_shown_and_the_word_for_none_is_not(self):
        self.first["covered_reason"] = "The film raises her"
        self.assertIn("In a covered area", self.page())
        self.first["covered_reason"] = "None"
        self.assertNotIn("In a covered area", self.page())

    def test_a_field_of_a_plan_item_that_it_does_not_use_is_ignored(self):
        self.scene["plan"][0]["none"] = 5
        self.scene["plan"][4]["size"] = [10, 10]
        self.assertIn("Road", self.page())

    def test_text_never_becomes_markup(self):
        evil = '"><script src=https://x.example/a.js></script><img src=x onerror=alert(1)>\'</style>-->&lt;'

        def poison(v, key=None):
            if isinstance(v, dict):
                return {k: poison(x, k) for k, x in v.items()}
            if isinstance(v, list):
                return [poison(x, key) for x in v]
            if isinstance(v, str) and key not in ("picture", "kind", "side", "lines"):
                return v + evil
            return v
        clean = Page(self.page())
        self.first["marks"] = [{"at": [10, 40], "text": "LAMPS"}]
        self.first.update(covered_reason="x", absent_reason="x", who=["Ada"])
        self.rec["script"][0]["to"] = "Ben"
        self.rec["labels"] = {k: k for k in ("action", "settles", "plan", "panel")}
        self.rec["notes"] = ["n"]
        ids = {line["id"]: line["id"] + evil for line in self.rec["script"]}
        self.rec = poison(self.rec)
        for p in self.scene["panels"]:
            p["lines"] = [ids[n] for n in p["lines"]]
        page = Page(self.page())
        self.assertEqual(page.tags.count("script"), 0)
        self.assertEqual(page.tags.count("img"), clean.tags.count("img"))
        self.assertEqual({t for t in page.tags} - {t for t in clean.tags}, set(), "only tags of the clean page")
        self.assertFalse([a for a in page.attrs if a[1].startswith("on")])
        self.assertIn("onerror=alert(1)", page.text)

    def test_nothing_loads_from_the_network(self):
        source = self.page()
        page = Page(source)
        for tag, name, value in page.attrs:
            if name in ("src", "href", "xlink:href", "srcset", "action", "data"):
                self.assertTrue(value.startswith("data:image/jpeg;base64,"), (tag, name, value[:40]))
        self.assertNotRegex(source, r"@import|url\(")
        policy = [v for t, n, v in page.attrs if t == "meta" and n == "content" and "default-src" in v]
        self.assertEqual(len(policy), 1)
        self.assertIn("default-src 'none'", policy[0])

    def test_a_file_of_someone_else_is_not_overwritten(self):
        with open(self.path("p.html"), "w") as f:
            f.write("mine")
        self.assertEqual(self.page(code=2), "mine")
        self.assertIn("The lost lamp", self.page("--force"))
        self.rec["title"] = "The found lamp"
        self.assertIn("The found lamp", self.page(), "its own page is written again")

    def test_the_record_and_the_panels_are_never_the_page(self):
        for name in ("storyboard.json", "panels/1a.png"):
            self.save()
            with open(self.path(name), "rb") as f:
                before = f.read()
            self.run_it("page", "--out", self.path(name), "--force", code=2)
            with open(self.path(name), "rb") as f:
                self.assertEqual(f.read(), before)

    def test_a_link_is_not_written_through(self):
        target = os.path.join(self.root, "target.html")
        with open(target, "w") as f:
            f.write("mine")
        os.symlink(target, self.path("p.html"))
        self.assertEqual(self.page("--force", code=2), "mine")

    def test_a_missing_picture_stops_the_page(self):
        os.remove(self.path("panels/1b.png"))
        _, err = self.run_it("page", "--out", self.path("p.html"), code=2)
        self.assertIn("1b", err)
        self.assertFalse(os.path.exists(self.path("p.html")))


class ApprovalTests(StoryboardCase):
    def approve(self, **more):
        res = super().approve(**more)
        self.rec = self.load()
        return res

    def test_a_change_after_the_page_is_not_approved(self):
        def line(r): r["script"][0]["line"] = "Where is my lamp?"
        def action(r): r["scenes"][0]["panels"][0]["action"] = "Ada looks away"
        def light(r): r["scenes"][0]["light"] = "Night"
        def order(r): r["scenes"][0]["panels"].reverse()
        def title(r): r["title"] = "The found lamp"
        def note(r): r["notes"] = ["The end is open."]
        for change in (line, action, light, order, title, note):
            with self.subTest(change=change.__name__):
                self.rec = right_record()
                self.run_it("page", "--out", self.page_file, code=0)
                change(self.rec)
                _, err = self.approve(code=2, page=False)
                self.assertRegex(err, "write the page again.* show it")
                self.assertNotIn("approval", self.load())
        self.approve()

    def test_a_picture_redrawn_or_removed_after_the_page_is_not_approved(self):
        self.run_it("page", "--out", self.page_file, code=0)
        self.draw("1a", lambda x, y: (60,) * 3 if x == 50 and 70 <= y < 90 else None)
        self.approve(code=2, page=False)
        os.remove(self.path("panels/1a.png"))
        self.approve(code=2, page=False)
        self.assertNotIn("approval", self.load())
        self.draw("1a")
        self.approve(page=False)

    def test_a_page_of_another_record_is_refused(self):
        self.save(dict(self.rec, title="The other lamp"))
        self.run_it("page", "--out", self.page_file, code=0, save=False)
        _, err = self.approve(code=2, page=False)
        self.assertIn("does not show the storyboard", err)
        self.assertNotIn("approval", self.load())

    def test_an_approved_record_is_approved_again_with_the_same_page(self):
        self.approve()
        with open(self.page_file, "rb") as f:
            before = f.read()
        self.approve(page=False)
        self.run_it("page", "--out", self.page_file, code=0)
        with open(self.page_file, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_it_needs_the_page_the_owner_read(self):
        _, err = self.run_it("approve", "--by", "Ada", "--words", YES, code=2)
        self.assertIn("--page", err)
        self.run_it("page", "--out", self.page_file, code=0)
        with open(self.page_file, encoding="utf-8") as f:
            lines = f.read().split("\n")
        pages = {"empty": "", "someone else's": "<!doctype html>\n<p>mine</p>",
                 "without a fingerprint": "\n".join(lines[:2] + lines[3:])}
        for name, text in pages.items():
            with self.subTest(name):
                with open(self.page_file, "w", encoding="utf-8") as f:
                    f.write(text)
                self.approve(code=2, page=False)
        os.remove(self.page_file)
        self.approve(code=2, page=False)
        os.mkfifo(self.page_file)
        self.approve(code=2, page=False)
        self.assertNotIn("approval", self.load())

    def test_it_writes_the_approval_and_nothing_else(self):
        before = copy.deepcopy(self.rec)
        self.approve()
        approval = self.rec.pop("approval")
        self.assertEqual(self.rec, before)
        self.assertEqual((approval["by"], approval["words"]), ("Ada", YES))
        self.assertRegex(approval["date"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(sorted(os.listdir(self.film)), ["panels", "storyboard.json"])

    def test_it_refuses_a_finding(self):
        self.first["sound"] = ""
        out, _ = self.approve(code=1)
        self.assertIn("sound", out)
        self.assertNotIn("approval", self.load())

    def test_it_needs_a_name_and_words(self):
        self.run_it("page", "--out", self.page_file, code=0)
        for by, words in (("", YES), ("Ada", " ")):
            self.run_it("approve", "--page", self.page_file, "--by", by, "--words", words, code=2)
        self.assertNotIn("approval", self.load())

    def test_an_unchanged_storyboard_is_clean(self):
        self.approve()
        out, _ = self.run_it("check", code=0, save=False)
        self.assertRegex(out, r"CLEAN +approval:")
        with open(self.path("storyboard.json"), "w") as f:
            json.dump(self.rec, f, indent=7)
        self.run_it("check", code=0, save=False)

    def test_every_change_after_it_is_found(self):
        self.approve()
        approved = self.rec

        def line(r): r["script"][0]["line"] = "Where is my lamp?"
        def speaker(r): r["script"][1]["speaker"] = "Cy"
        def angle(r): r["scenes"][0]["panels"][0]["angle"] = "high"
        def place(r): r["scenes"][0]["place"] = "Harbour"
        def plan(r): r["scenes"][0]["plan"][0]["at"] = [10, 20]
        def lines(r): r["script"].reverse()
        def panels(r): r["scenes"][0]["panels"].reverse()
        def gone(r): r["scenes"][0]["panels"].pop()
        def new(r): r["scenes"][0]["panels"].append(panel("1c", [], silent=True, picture="panels/1a.png"))
        for change, words in ((line, "line 1"), (speaker, "line 2"), (angle, "panel 1a"), (place, "scene 1"),
                              (plan, "scene 1"), (lines, "order"), (panels, "order"), (gone, "panel 1b"),
                              (new, "panel 1c")):
            with self.subTest(change=change.__name__):
                self.rec = copy.deepcopy(approved)
                change(self.rec)
                self.one("approval", words)

    def test_the_fields_of_the_address_are_approved_too(self):
        self.rec["script"][0]["to"] = "Ben"
        self.first.update(who=["Ada"], absent_reason="Ben answers from behind the door")
        self.approve()
        approved = self.rec

        def to(r): r["script"][0]["to"] = ["Ben", "viewer"]
        def no_to(r): del r["script"][0]["to"]
        def who(r): r["scenes"][0]["panels"][0]["who"] = ["Ada", "Ben"]
        def reason(r): r["scenes"][0]["panels"][0]["absent_reason"] = "Ben is asleep"
        for change, words in ((to, "line 1"), (no_to, "line 1"), (who, "panel 1a"), (reason, "panel 1a")):
            with self.subTest(change=change.__name__):
                self.rec = copy.deepcopy(approved)
                change(self.rec)
                self.one("approval", words)

    def old_pictures(self):
        for name in ("1a", "1b"):
            with open(self.path(f"panels/{name}.png"), "wb") as f:
                f.write(OLD_PICTURE)

    def test_an_approval_of_version_0_6_1_stays_valid(self):
        self.old_pictures()
        self.rec["approval"] = copy.deepcopy(OLD_APPROVAL)
        out, _ = self.run_it("check", code=0)
        self.assertRegex(out, r"CLEAN +approval:")
        self.assertRegex(out, r"NOT CHECKED +addressed:")
        self.first["who"] = ["Ada", "Ben"]
        self.one("approval", "panel 1a")

    def test_a_page_of_version_0_6_1_can_still_be_approved(self):
        self.old_pictures()
        with open(self.page_file, "w", encoding="utf-8") as f:
            f.write("<!doctype html>\n<!-- generated by storyboard.py page: do not edit, it is overwritten -->\n"
                    f"<!-- shows {OLD_PAGE} -->\n<html></html>")
        self.approve(page=False)
        self.assertEqual({k: self.rec["approval"][k] for k in ("script", "scenes", "panels")},
                         {k: OLD_APPROVAL[k] for k in ("script", "scenes", "panels")})

    def test_a_panel_moved_to_another_scene_is_found(self):
        second = copy.deepcopy(self.scene)
        second.update(id="2", panels=[panel("2a", [], silent=True, picture="panels/1a.png")])
        self.rec["scenes"].append(second)
        self.approve()
        self.rec["scenes"][1]["panels"].insert(0, self.scene["panels"].pop())
        self.assertTrue(any("panel 1b" in f for f in self.found()))

    def test_a_redrawn_picture_is_found(self):
        self.approve()
        self.draw("1a", lambda x, y: (60,) * 3 if x == 50 and 70 <= y < 90 else None)
        self.one("approval", "panel 1a", save=False)

    def test_a_new_approval_replaces_the_old(self):
        self.approve()
        self.first["angle"] = "high"
        self.approve()
        self.run_it("check", code=0, save=False)


class ShotTests(StoryboardCase):
    def setUp(self):
        super().setUp()
        self.approve()
        self.rec = self.load()

    def shots(self, size="Medium, eye level", setting="The lamp stall, by the hook", notes="-", text=SHOTS):
        with open(self.path("SHOTS.md"), "w", encoding="utf-8") as f:
            f.write(text.format(size=size, setting=setting, notes=notes))
        return "--shots", self.path("SHOTS.md")

    def test_shots_that_follow_their_panels(self):
        for size in ("Medium, eye level", "Eye-level medium on Ada", "medium; EYE LEVEL"):
            with self.subTest(size=size):
                out, _ = self.run_it("check", *self.shots(size), code=0)
                self.assertRegex(out, r"CLEAN +shots:")

    def test_a_departure_without_a_reason(self):
        for more, words in (({"size": "Wide, eye level"}, "size"), ({"size": "Medium close-up, eye level"}, "size"),
                            ({"size": "Medium, low angle"}, "angle"), ({"size": "Medium"}, "angle"),
                            ({"setting": "Harbour"}, "setting"), ({"setting": "-"}, "setting"),
                            ({"size": "Wide, eye level", "notes": "departs: -"}, "size"),
                            ({"size": "Wide, eye level", "notes": "departs: none"}, "size"),
                            ({"setting": "Harbour", "notes": "Departs: None."}, "setting")):
            with self.subTest(more=more):
                self.one("shots", words, *self.shots(**more))

    def test_a_departure_with_a_reason(self):
        out, _ = self.run_it("check", *self.shots("Wide, low", notes="Departs: the hook has to be seen"), code=0)
        self.assertIn("the hook has to be seen", out)

    def test_a_shot_without_an_approved_panel(self):
        extra = SHOTS + "| 9 | 6–8 | Wide, high | Harbour | - |\n"
        self.one("shots", "9", *self.shots(text=extra))

    def test_the_panel_column_names_the_panel(self):
        text = ("| Shot | Panel | Shot size | Angle | Setting | Notes |\n|---|---|---|---|---|---|\n"
                "| 01 | 1a | medium | eye level | Lamp stall | |\n| 02 | `1a` | medium | high | Lamp stall | |\n")
        self.one("shots", "02", *self.shots(text=text))

    def test_what_is_missing_is_not_called_clean(self):
        cases = {
            "no table": "# Shots\n",
            "no setting": "| Shot | Shot size and camera angle | Notes |\n|---|---|---|\n| 1a | Medium, eye level | |\n",
            "no angle": "| Shot | Shot size | Setting | Notes |\n|---|---|---|---|\n| 1a | Medium | Lamp stall | |\n",
            "no row": "| Shot | Shot size and camera angle | Setting | Notes |\n|---|---|---|---|\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                out, _ = self.run_it("check", *self.shots(text=text), code=0)
                self.assertRegex(out, r"NOT CHECKED +shots:")
                self.assertNotRegex(out, r"CLEAN +shots:")

    def test_a_scene_without_a_place_leaves_no_setting_to_compare(self):
        for place in ("none", "None", "***"):
            with self.subTest(place=place):
                self.rec.pop("approval", None)
                self.scene["place"] = place
                self.approve()
                self.rec = self.load()
                out, _ = self.run_it("check", *self.shots(setting="Harbour"), code=0)
                self.assertRegex(out, r"NOT CHECKED +shots: 1a: .*setting")
                self.assertNotRegex(out, r"CLEAN +shots:")
                self.one("shots", "size", *self.shots("Wide, eye level"))

    def test_a_broken_row_is_found(self):
        self.one("shots", "cells", *self.shots(text=SHOTS + "| 3 | broken |\n"))

    def test_without_an_approval_or_with_a_changed_panel_there_is_nothing_to_compare_with(self):
        shots = self.shots("Wide, high")
        approval = self.rec.pop("approval")
        out, _ = self.run_it("check", *shots, code=0)
        self.assertRegex(out, r"NOT CHECKED +shots:")
        self.rec["approval"] = approval
        self.first["angle"] = "high"
        self.one("approval", "1a", *shots)

    def test_a_shot_list_outside_or_linked_is_refused(self):
        outside = os.path.join(self.root, "SHOTS.md")
        with open(outside, "w") as f:
            f.write("private")
        os.symlink(outside, self.path("LINK.md"))
        os.mkfifo(self.path("PIPE.md"))
        for path in (outside, self.path("LINK.md"), self.path("PIPE.md"), self.path("NONE.md")):
            with self.subTest(path=path):
                out, err = self.run_it("check", "--shots", path, code=2)
                self.assertNotIn("private", out + err.replace(self.root, ""))


class HelpTests(unittest.TestCase):
    def test_every_label_and_check_is_described(self):
        with open(os.path.join(PLUGIN, "skills", "storyboard", "references", "format.md"), encoding="utf-8") as f:
            text = f.read()
        sys.path.insert(0, os.path.dirname(SCRIPT))
        import storyboard
        for label in storyboard.LABELS:
            self.assertIn(f"`{label}`", text)
        record = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])
        storyboard.validate(record)


if __name__ == "__main__":
    unittest.main()
