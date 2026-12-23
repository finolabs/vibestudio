import collections
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(PLUGIN, "scripts", "catalogue.py")
DATA = os.path.join(PLUGIN, "data")
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import catalogue  # noqa: E402


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def run(*args):
    proc = subprocess.run([sys.executable, SCRIPT, *args], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=60)
    return proc.returncode, proc.stdout, proc.stderr


class Shipped(unittest.TestCase):
    def test_valid(self):
        merged = catalogue.load()
        self.assertEqual(len(merged["styles"]), 53)

    def test_counts_by_kind(self):
        kinds = collections.Counter(s["kind"] for s in read("styles.json")["styles"])
        self.assertEqual(kinds, {"look": 29, "format": 9, "technique": 15})

    def test_new_looks(self):
        looks = {s["id"] for s in read("styles.json")["styles"] if s["kind"] == "look"}
        self.assertLessEqual({"storybook-illustration", "comic-panels", "line-drawing", "photo-documentary"}, looks)

    def test_sound_counts(self):
        types = collections.Counter(s["type"] for s in read("sounds.json")["sounds"])
        for t in ("music", "effects", "manner"):
            self.assertGreaterEqual(types[t], 8, t)

    def test_cli_valid(self):
        code, out, err = run("validate")
        self.assertEqual(code, 0, out + err)


class Rules(unittest.TestCase):
    """One red case per rule group, each on temporary copies of the shipped data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.styles = read("styles.json")
        self.sounds = read("sounds.json")

    def style(self, sid):
        return next(s for s in self.styles["styles"] if s["id"] == sid)

    def problems(self, overlay=None):
        for name, doc in (("styles.json", self.styles), ("sounds.json", self.sounds)):
            with open(os.path.join(self.tmp.name, name), "w", encoding="utf-8") as f:
                json.dump(doc, f)
        path = None
        if overlay is not None:
            path = os.path.join(self.tmp.name, "overlay.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(overlay, f)
        try:
            catalogue.load(self.tmp.name, path)
        except catalogue.CatalogueError as exc:
            return exc.problems
        return []

    def assertProblem(self, text, overlay=None):
        found = self.problems(overlay)
        self.assertTrue(any(text in p for p in found), found)

    def test_top_level(self):
        self.styles["version"] = 2
        self.assertProblem("\"version\": 1")

    def test_duplicate_and_reserved_ids(self):
        self.styles["styles"].append(copy.deepcopy(self.style("paper-cutout")))
        self.sounds["sounds"][0]["id"] = "none"
        found = self.problems()
        self.assertTrue(any("paper-cutout: duplicate id" in p for p in found), found)
        self.assertTrue(any("none: the id 'none' is reserved" in p for p in found), found)

    def test_duplicate_id_across_sound_types(self):
        self.sounds["sounds"][-1]["id"] = self.sounds["sounds"][0]["id"]
        self.assertProblem("duplicate id")

    def test_fields(self):
        del self.style("paper-cutout")["shows"]
        self.style("match-cut")["shows"] = {}
        found = self.problems()
        self.assertTrue(any("paper-cutout: missing field 'shows'" in p for p in found), found)
        self.assertTrue(any("match-cut: unknown field 'shows'" in p for p in found), found)

    def test_kind_and_enums(self):
        self.style("paper-cutout")["effort"] = "huge"
        self.style("risograph")["appeal"] = "sound"
        self.style("glitch")["kind"] = "effect"
        found = self.problems()
        for text in ("paper-cutout: 'effort'", "risograph: 'appeal'", "glitch: 'kind'"):
            self.assertTrue(any(text in p for p in found), (text, found))

    def test_shows(self):
        self.style("paper-cutout")["shows"]["ui"] = "great"
        self.assertProblem("paper-cutout: 'shows'")

    def test_capabilities(self):
        self.style("paper-cutout")["needs"] = ["clay"]
        self.style("risograph")["better_with"] = ["code-2d"]
        found = self.problems()
        self.assertTrue(any("paper-cutout: 'needs'" in p for p in found), found)
        self.assertTrue(any("risograph: 'code-2d' is both needed" in p for p in found), found)

    def test_refs(self):
        self.style("paper-cutout")["refs"] = []
        self.style("risograph")["refs"] = [{"title": "x", "url": "ftp://x"}]
        found = self.problems()
        self.assertTrue(any("paper-cutout: a look needs at least one reference" in p for p in found), found)
        self.assertTrue(any("risograph: 'refs'" in p for p in found), found)

    def test_materials(self):
        self.style("paper-cutout")["material"] = ["velvet"]
        self.assertProblem("paper-cutout: material 'velvet' is not in the materials list")

    def test_look_shares_material_with_a_palette(self):
        self.sounds["materials"].append("velvet")
        self.style("paper-cutout")["material"] = ["velvet"]
        self.assertProblem("paper-cutout: shares no material word")

    def test_music(self):
        music = next(s for s in self.sounds["sounds"] if s["type"] == "music")
        music["bpm"] = [120, 90]
        music["vocals"] = "no"
        found = self.problems()
        self.assertTrue(any("'bpm'" in p for p in found), found)
        self.assertTrue(any("'vocals'" in p for p in found), found)

    def test_overlay_ids(self):
        overlay = {"fit": {"no-such-style": {"level": "high", "reason": "x"},
                           "paper-cutout": {"level": "great", "reason": "x"}},
                   "names": {"no-such-id": "x"},
                   "styles": [copy.deepcopy(self.style("risograph"))],
                   "sounds": [copy.deepcopy(self.sounds["sounds"][0])],
                   "sound_rules": "not a list"}
        found = self.problems(overlay)
        for text in ("fit: no-such-style: no such style", "fit: paper-cutout: must be",
                     "names: no-such-id: no such style or sound", "risograph: house style repeats a shipped id",
                     "house sound repeats a shipped id", "'sound_rules' must be a list"):
            self.assertTrue(any(text in p for p in found), (text, found))

    def test_cli_invalid_and_unreadable(self):
        self.style("paper-cutout")["effort"] = "huge"
        self.problems()
        code, out, _ = run("validate", "--data", self.tmp.name)
        self.assertEqual(code, 1)
        self.assertIn("paper-cutout", out)
        code, _, _ = run("validate", "--data", os.path.join(self.tmp.name, "missing"))
        self.assertEqual(code, 2)
        code, _, _ = run("check")
        self.assertEqual(code, 2)


class Overlay(unittest.TestCase):
    def test_merge(self):
        house_look = dict(read("styles.json")["styles"][0], id="house-look", name="House look")
        house_sound = dict(read("sounds.json")["sounds"][0], id="house-music")
        overlay = {"fit": {"paper-cutout": {"level": "low", "reason": "too slow for us"}},
                   "names": {"paper-cutout": "Giấy cắt", "house-music": "Nhạc nhà"},
                   "styles": [house_look], "sounds": [house_sound],
                   "sound_rules": ["effects carry the hook"], "own_project_data": {"anything": 1}}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "overlay.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(overlay, f, ensure_ascii=False)
            merged = catalogue.load(overlay_path=path)
        styles = {s["id"]: s for s in merged["styles"]}
        self.assertEqual(styles["paper-cutout"]["fit"], {"level": "low", "reason": "too slow for us"})
        self.assertNotIn("fit", styles["risograph"])
        self.assertTrue(styles["house-look"]["house"])
        self.assertIn("house-music", {s["id"] for s in merged["sounds"]})
        self.assertEqual(merged["sound_rules"], ["effects carry the hook"])
        self.assertEqual(merged["names"]["paper-cutout"], "Giấy cắt")


if __name__ == "__main__":
    unittest.main()
