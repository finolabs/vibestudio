import json
import os
import shutil
import tempfile
import unicodedata
import unittest

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import BAD_FILM, CLEAN_FILM, PROFILE, SCRIPT_FILM, SCRIPTS, lint_json, run_script  # noqa: E402

sys.path.insert(0, SCRIPTS)
import filmdocs  # noqa: E402
import framecritic  # noqa: E402


def has(findings, rule, severity, shot=None):
    return any(f["rule"] == rule and f["severity"] == severity and (shot is None or f["shot"] == shot)
               for f in findings)


class BadFilm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code, cls.report, cls.err = lint_json(BAD_FILM)
        cls.findings = cls.report["findings"]

    def test_exit_1_with_p0(self):
        self.assertEqual(self.code, 1, self.err)

    def test_gap_is_p0_timing(self):
        self.assertTrue(has(self.findings, "timing", "P0", "04"))

    def test_three_equal_durations(self):
        hits = [f for f in self.findings if f["rule"] == "F28" and f["shot"] == "01"]
        self.assertEqual(len(hits), 1, self.findings)
        self.assertEqual(hits[0]["severity"], "P2")
        self.assertIn("3 shots in a row", hits[0]["message"])

    def test_unapproved_asset_p1(self):
        self.assertTrue(has(self.findings, "asset-unapproved", "P1", "02"))

    def test_version_differs(self):
        self.assertTrue(has(self.findings, "asset-version", "P1", "03"))

    def test_unpinned(self):
        self.assertTrue(has(self.findings, "asset-unpinned", "P1", "03"))

    def test_new_item(self):
        self.assertTrue(has(self.findings, "asset-new", "P1", "04"))

    def test_banned_term_p0(self):
        self.assertTrue(has(self.findings, "BANNED", "P0", "04"))

    def test_negated_banned_term_does_not_fire(self):
        self.assertFalse(any(f["rule"] == "BANNED" and f["shot"] == "02" for f in self.findings))

    def test_placeholder(self):
        hits = [f for f in self.findings if f["rule"] == "placeholder" and f["shot"] == "03"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["severity"], "P1")
        self.assertIn("the cart is drawn as a box", hits[0]["message"])
        self.assertNotIn("The rest is final", hits[0]["message"])

    def test_unknown_shot_size(self):
        self.assertTrue(has(self.findings, "A1", "P1", "05"))

    def test_markdown_report_groups_by_severity(self):
        code, out, _ = run_script("shotlint.py", "--film", BAD_FILM, "--profile", PROFILE)
        self.assertEqual(code, 1)
        self.assertLess(out.index("P0"), out.index("P1"))
        self.assertLess(out.index("P1"), out.index("P2"))


class Step11(unittest.TestCase):
    def test_unapproved_and_new_become_p0(self):
        code, report, _ = lint_json(BAD_FILM, "--step", "11")
        self.assertEqual(code, 1)
        self.assertTrue(has(report["findings"], "asset-unapproved", "P0", "02"))
        self.assertTrue(has(report["findings"], "asset-new", "P0", "04"))


class CleanFilm(unittest.TestCase):
    def test_no_findings_exit_0(self):
        code, report, err = lint_json(CLEAN_FILM)
        self.assertEqual(code, 0, err)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["rows"], 3)


def lint_clean_with_notes(notes):
    """Lint a copy of the clean film whose shot 03 Notes cell is replaced."""
    with tempfile.TemporaryDirectory() as tmp:
        film = os.path.join(tmp, "film")
        shutil.copytree(CLEAN_FILM, film)
        path = os.path.join(film, "SHOTS.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace("| Ends on the lamp. |", f"| {notes} |"))
        return lint_json(film)


class EditedCleanFilm(unittest.TestCase):
    def test_pipe_inside_code_span_is_not_a_cell_break(self):
        code, report, err = lint_clean_with_notes("Ends on `cat a | grep b`.")
        self.assertEqual(code, 0, err)
        self.assertEqual(report["findings"], [])

    def test_stray_backtick_keeps_the_row(self):
        code, report, err = lint_clean_with_notes("Ends on the lamp`s glow.")
        self.assertEqual(code, 0, err)
        self.assertEqual(report["findings"], [])

    def test_decimal_point_does_not_end_the_negation(self):
        code, report, err = lint_clean_with_notes("Never a 1.5x rotate.")
        self.assertEqual(code, 0, err)
        self.assertFalse(has(report["findings"], "BANNED", "P0", "03"))

    def test_negation_does_not_cross_a_sentence_end(self):
        code, report, err = lint_clean_with_notes("No issues. Rotate the camera.")
        self.assertEqual(code, 1, err)
        self.assertTrue(has(report["findings"], "BANNED", "P0", "03"))


class LineOverrun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code, cls.report, cls.err = lint_json(SCRIPT_FILM)
        cls.hits = [f for f in cls.report["findings"] if f["rule"] == "lineOverrun"]

    def test_narration_too_long_for_its_shot_is_p1(self):
        hit = [f for f in self.hits if f["shot"] == "03"]
        self.assertEqual(len(hit), 1, self.hits)
        self.assertEqual(hit[0]["severity"], "P1")
        self.assertIn("15 syllables", hit[0]["message"])

    def test_row_split_across_lettered_shots_that_fits_is_silent(self):
        self.assertFalse([f for f in self.hits if f["shot"] in ("01", "02", "02a", "02b")], self.hits)

    def test_script_row_without_a_shot_is_p1(self):
        hit = [f for f in self.hits if f["shot"] == "04"]
        self.assertEqual(len(hit), 1, self.hits)
        self.assertEqual(hit[0]["severity"], "P1")
        self.assertIn("no shot", hit[0]["message"])

    def test_missing_script_file_is_one_p2_note(self):
        _, report, err = lint_json(BAD_FILM)
        hits = [f for f in report["findings"] if f["rule"] == "lineOverrun"]
        self.assertEqual([f["severity"] for f in hits], ["P2"], err)
        self.assertIn("not checked", hits[0]["message"])

    def test_profile_without_script_block_is_one_p2_note(self):
        with open(PROFILE, encoding="utf-8") as f:
            profile = json.load(f)
        del profile["script"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "profile.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f)
            code, report, err = lint_json(SCRIPT_FILM, profile=path)
        self.assertEqual(code, 0, err)
        hits = [f for f in report["findings"] if f["rule"] == "lineOverrun"]
        self.assertEqual([f["severity"] for f in hits], ["P2"])


TERMS = {"file": "TERMS.md", "name_column": "Name", "term_column": "Term", "row_column": "Row"}
TERMS_TABLE = "# Terms\n\n| Name | Term | Row |\n|---|---|---|\n"


class Terms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.film = os.path.join(self.tmp.name, "film")
        shutil.copytree(SCRIPT_FILM, self.film)
        with open(PROFILE, encoding="utf-8") as f:
            self.profile = json.load(f)
        self.profile["terms"] = dict(TERMS)

    def lint(self, rows=None):
        if rows is not None:
            with open(os.path.join(self.film, "TERMS.md"), "w", encoding="utf-8") as f:
                f.write(TERMS_TABLE + rows + "\n\n| Name | Term | Row |\n|---|---|---|\n| later | absent | 99 |\n")
        path = os.path.join(self.tmp.name, "profile.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.profile, f)
        code, report, err = lint_json(self.film, profile=path)
        self.assertEqual(code, 0, err)
        return [f for f in report["findings"] if f["rule"] == "terms"]

    def test_a_term_the_narration_holds_is_silent_whatever_its_case_or_unicode_form(self):
        decomposed = unicodedata.normalize("NFD", "mái hiên")
        self.assertEqual(self.lint(f"| the robot | BUỔI SÁNG | 01 |\n| the baker | {decomposed} | `03` |\n"
                                   "| the cart | rộng | 03 |"), [])

    def test_an_empty_term_or_row_is_p1(self):
        hits = self.lint("| the robot |  | 01 |\n| the baker | chợ | - |")
        self.assertEqual([f["severity"] for f in hits], ["P1", "P1"], hits)
        self.assertIn("the robot", hits[0]["message"])
        self.assertIn("the baker", hits[1]["message"])

    def test_a_script_row_that_does_not_exist_is_p1(self):
        hits = self.lint("| the robot | chợ | 09 |")
        self.assertEqual([(f["severity"], f["shot"]) for f in hits], [("P1", "09")], hits)
        self.assertIn("no script row 09", hits[0]["message"])

    def test_a_narration_without_the_whole_term_is_p1(self):
        hits = self.lint("| the robot | ngân hàng | 01 |\n| the baker | chợ-phiên | 04 |\n| the cart | Ch | 04 |")
        self.assertEqual([(f["severity"], f["shot"]) for f in hits], [("P1", "01"), ("P1", "04"), ("P1", "04")], hits)

    def test_a_row_with_a_missing_cell_is_p1_and_not_dropped(self):
        hits = self.lint("| the robot | chợ |")
        self.assertEqual([f["severity"] for f in hits], ["P1"], hits)

    def note(self, hits):
        self.assertEqual([f["severity"] for f in hits], ["P2"], hits)
        self.assertIn("not checked", hits[0]["message"])

    def test_a_missing_file_column_or_script_block_is_one_p2_note(self):
        self.note(self.lint())
        self.profile["terms"]["term_column"] = "Missing"
        self.note(self.lint("| the robot | chợ | 04 |"))
        self.profile["terms"] = dict(TERMS)
        del self.profile["script"]
        self.note(self.lint("| the robot | chợ | 04 |"))

    def test_a_missing_script_file_or_column_is_one_p2_note(self):
        self.profile["script"]["narration_column"] = "Missing"
        self.note(self.lint("| the robot | chợ | 04 |"))
        self.profile["script"]["file"] = "NONE.md"
        self.note(self.lint("| the robot | chợ | 04 |"))

    def test_without_the_terms_block_there_is_no_finding_and_no_note(self):
        del self.profile["terms"]
        self.assertEqual(self.lint("| the robot |  |  |"), [])


class CrossesAxis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, report, _ = lint_json(SCRIPT_FILM)
        cls.hits = [f for f in report["findings"] if f["rule"] == "crossesAxis"]

    def test_direction_change_without_marker_is_p1(self):
        hit = [f for f in self.hits if f["shot"] == "02b"]
        self.assertEqual(len(hit), 1, self.hits)
        self.assertEqual(hit[0]["severity"], "P1")
        self.assertIn("Screen direction", hit[0]["message"])
        self.assertIn("left to right", hit[0]["message"].lower())
        self.assertIn("right to left", hit[0]["message"].lower())

    def test_direction_change_with_break_marker_is_silent(self):
        self.assertFalse([f for f in self.hits if f["shot"] == "03"], self.hits)

    def test_no_axis_column_is_one_p2_note(self):
        _, report, _ = lint_json(BAD_FILM)
        hits = [f for f in report["findings"] if f["rule"] == "crossesAxis"]
        self.assertEqual([f["severity"] for f in hits], ["P2"])
        self.assertIn("B5–B8", hits[0]["message"])


def lint_structure(parts, narrators=None, profile_edit=None, notes=None):
    """Lint a copy of the clean film whose shot list has one shot per part (and narrator).

    notes, one text per shot, adds 'Part notes' and 'Narrator notes' before the real columns."""
    if narrators is None:
        narrators = ["Host"] * len(parts)
    headers = ["Shot", "Seconds"] + (["Part notes", "Narrator notes"] if notes else []) + (["Part"] if parts is not None else []) + \
        (["Narrator"] if narrators is not False else []) + ["Shot size and camera angle", "Assets (name-vNN)",
                                                            "Real product action", "Notes"]
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    count = len(parts if parts is not None else narrators or notes)
    for i in range(count):
        cells = [f"{i + 1:02d}", f"{3 * i}–{3 * i + 3}"] + ([notes[i]] * 2 if notes else [])
        if parts is not None:
            cells.append(parts[i])
        if narrators is not False:
            cells.append(narrators[i])
        cells += ["Wide on the square" if i % 2 == 0 else "Close on the lamp", "`ct-house-v01`", "None", "Shot."]
        lines.append("| " + " | ".join(cells) + " |")
    with open(PROFILE, encoding="utf-8") as f:
        prof = json.load(f)
    if profile_edit:
        profile_edit(prof)
    with tempfile.TemporaryDirectory() as tmp:
        film = os.path.join(tmp, "film")
        shutil.copytree(CLEAN_FILM, film)
        with open(os.path.join(film, "SHOTS.md"), "w", encoding="utf-8") as f:
            f.write("# Shot list\n\n" + "\n".join(lines) + "\n")
        path = os.path.join(tmp, "profile.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(prof, f)
        return lint_json(film, profile=path)


def rule_hits(report, rule):
    return [f for f in report["findings"] if f["rule"] == rule]


class OneOpening(unittest.TestCase):
    def test_two_openings_flagged_at_the_second(self):
        _, report, err = lint_structure(["opening: direct hook", "story", "opening: flash-forward", "story"])
        hits = rule_hits(report, "oneOpening")
        self.assertEqual([(f["severity"], f["shot"]) for f in hits], [("P1", "03")], err)
        self.assertIn("opening: flash-forward", hits[0]["message"])

    def test_one_opening_over_several_shots_is_silent(self):
        _, report, err = lint_structure(["opening: direct hook", "Opening: direct hook", "story", "story"])
        self.assertEqual(rule_hits(report, "oneOpening"), [], err)

    def test_two_different_openings_side_by_side(self):
        _, report, err = lint_structure(["opening: direct hook", "opening: flash-forward", "story"])
        self.assertEqual([f["shot"] for f in rule_hits(report, "oneOpening")], ["02"], err)

    def test_empty_part_cells_are_one_p2_naming_the_shots(self):
        _, report, err = lint_structure(["opening", "", "story", "—"])
        hits = rule_hits(report, "oneOpening")
        self.assertEqual([f["severity"] for f in hits], ["P2"], err)
        self.assertIn("02, 04", hits[0]["message"])
        self.assertNotIn("03", hits[0]["message"])

    def test_empty_part_cell_beside_a_second_opening(self):
        _, report, err = lint_structure(["opening: direct hook", "", "opening: flash-forward"])
        hits = rule_hits(report, "oneOpening")
        self.assertEqual([(f["severity"], f["shot"]) for f in hits], [("P1", "03"), ("P2", "film")], err)
        self.assertIn("02", hits[1]["message"])


class NarratorBridge(unittest.TestCase):
    NARR = ["Host", "Host", "Baker", "Baker"]

    def bridge_hits(self, parts, narrators=None):
        _, report, err = lint_structure(parts, narrators or self.NARR)
        self.assertIsNotNone(report, err)
        return rule_hits(report, "narratorBridge")

    def test_change_without_bridge_is_p1(self):
        hits = self.bridge_hits(["opening", "story", "story", "story"])
        self.assertEqual([(f["severity"], f["shot"]) for f in hits], [("P1", "03")])
        for word in ("Host", "Baker", "02", "03"):
            self.assertIn(word, hits[0]["message"])

    def test_bridge_on_last_shot_of_old_narrator(self):
        self.assertEqual(self.bridge_hits(["opening", "bridge", "story", "story"]), [])

    def test_bridge_on_first_shot_of_new_narrator(self):
        self.assertEqual(self.bridge_hits(["opening", "story", "bridge", "story"]), [])

    def test_bridge_on_a_shot_between_them(self):
        self.assertEqual(self.bridge_hits(["opening", "story", "bridge", "story"],
                                          ["Host", "Host", "—", "Baker"]), [])

    def test_shots_without_narration_are_skipped(self):
        self.assertEqual(self.bridge_hits(["opening", "story", "story", "story"],
                                          ["Host", "", "-", "Host"]), [])
        hits = self.bridge_hits(["opening", "story", "story", "story"], ["Host", "", "–", "Baker"])
        self.assertEqual([f["shot"] for f in hits], ["04"])

    def test_no_narrator_on_any_shot_is_one_p2_note(self):
        for cells in (["", "", ""], ["—", "", "-"]):
            hits = self.bridge_hits(["opening", "story", "story"], cells)
            self.assertEqual([f["severity"] for f in hits], ["P2"], cells)
            self.assertIn("not checked", hits[0]["message"])


class StructureProfile(unittest.TestCase):
    def test_missing_block_is_one_p2_note_per_rule(self):
        code, report, err = lint_structure(["opening", "story"], profile_edit=lambda p: p.pop("structure"))
        self.assertEqual(code, 0, err)
        for rule in ("oneOpening", "narratorBridge"):
            hits = rule_hits(report, rule)
            self.assertEqual([f["severity"] for f in hits], ["P2"], rule)
            self.assertIn("not checked", hits[0]["message"])

    def test_missing_narrator_column(self):
        _, report, err = lint_structure(["opening", "opening: again"], narrators=False)
        self.assertEqual([f["severity"] for f in rule_hits(report, "oneOpening")], ["P1"], err)
        hits = rule_hits(report, "narratorBridge")
        self.assertEqual([f["severity"] for f in hits], ["P2"])
        self.assertIn("'Narrator'", hits[0]["message"])

    def test_missing_part_column(self):
        _, report, err = lint_structure(None, ["Host", "Baker"])
        for rule in ("oneOpening", "narratorBridge"):
            hits = rule_hits(report, rule)
            self.assertEqual([f["severity"] for f in hits], ["P2"], err)
            self.assertIn("'Part'", hits[0]["message"])

    def test_notes_columns_before_the_real_ones_change_nothing(self):
        parts, narrators = ["opening: a", "story", "opening: b", "story"], ["Host", "Host", "Baker", "Baker"]
        _, plain, err = lint_structure(parts, narrators)
        _, noted, err2 = lint_structure(parts, narrators, notes=["bridge", "bridge", "bridge", "bridge"])
        for rule in ("oneOpening", "narratorBridge"):
            self.assertEqual([f["severity"] for f in rule_hits(plain, rule)], ["P1"], err)
            self.assertEqual(rule_hits(noted, rule), rule_hits(plain, rule), err2)

    def test_notes_columns_do_not_stand_in_for_the_real_ones(self):
        _, report, err = lint_structure(None, False, notes=["opening: a", "opening: b"])
        for rule, names in (("oneOpening", ["'Part'"]), ("narratorBridge", ["'Part'", "'Narrator'"])):
            hits = rule_hits(report, rule)
            self.assertEqual([f["severity"] for f in hits], ["P2"], err)
            for text in ["not checked"] + names:
                self.assertIn(text, hits[0]["message"])

    def test_column_name_matches_trimmed_and_case_insensitive(self):
        _, report, err = lint_structure(["opening: a", "opening: b"],
                                        profile_edit=lambda p: p["structure"].update(part_column=" pART "))
        self.assertEqual([(f["severity"], f["column"]) for f in rule_hits(report, "oneOpening")], [("P1", "Part")], err)

    def test_wrong_type_exits_2_naming_the_field(self):
        def edit(p):
            p["structure"]["opening_words"] = "opening"
        code, _, err = lint_structure(["opening", "story"], profile_edit=edit)
        self.assertEqual(code, 2)
        self.assertIn("structure.opening_words", err)

    def test_block_of_wrong_type_exits_2(self):
        code, _, err = lint_structure(["opening"], profile_edit=lambda p: p.update(structure=[]))
        self.assertEqual(code, 2)
        self.assertIn("'structure'", err)

    def test_example_profile_names_the_fixture_columns(self):
        with open(PROFILE, encoding="utf-8") as f:
            cfg = json.load(f)["structure"]
        with open(os.path.join(CLEAN_FILM, "SHOTS.md"), encoding="utf-8") as f:
            table = filmdocs.find_table(f.read(), "Shot")
        for key in ("part_column", "narrator_column"):
            self.assertIn(cfg[key], table["headers"], key)
        code, report, err = lint_json(CLEAN_FILM)
        self.assertEqual((code, report["findings"]), (0, []), err)


class OtherShotTables(unittest.TestCase):
    """SHOTS.md may hold other tables whose first column is 'Shot'."""
    BEFORE = ("## Take times\n\n| Shot | Film s | Notes |\n|---|---|---|\n| 01 | 0-4.1 | on the word |\n\n"
              "## Holds\n\n| Shot | Seconds |\n|---|---|\n| 09 | held |\n\n")

    def film(self, edit):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        film = os.path.join(tmp.name, "film")
        shutil.copytree(CLEAN_FILM, film)
        path = os.path.join(film, "SHOTS.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(edit(text))
        return film

    def test_the_shot_table_is_found_after_the_others(self):
        film = self.film(lambda text: self.BEFORE + text)
        code, report, err = lint_json(film)
        self.assertEqual(code, 0, (report, err))
        self.assertEqual((report["findings"], report["rows"]), ([], 3))
        headers, row, secs = framecritic.shot_row(film, "02")
        self.assertEqual((row["Part"], secs), ("story", (4.0, 9.0)))

    def test_no_shot_table_still_fails(self):
        film = self.film(lambda text: self.BEFORE)
        code, report, _ = lint_json(film)
        self.assertEqual(code, 1)
        self.assertTrue(has(report["findings"], "parse", "P0"), report)
        film = self.film(lambda text: "| Shot | Film s |\n|---|---|\n| 01 | 0-4 |\n")
        with self.assertRaises(framecritic.InputError):
            framecritic.shot_row(film, "01")

    def test_a_table_with_only_shot_and_seconds_is_refused_by_both(self):
        film = self.film(lambda text: "| Shot | Seconds |\n|---|---|\n| 01 | 0-4 |\n")
        code, report, _ = lint_json(film)
        self.assertEqual(code, 1)
        self.assertTrue(has(report["findings"], "parse", "P0"), report)
        with self.assertRaises(framecritic.InputError):
            framecritic.shot_row(film, "01")


class Usage(unittest.TestCase):
    def test_missing_film_exit_2(self):
        code, _, _ = run_script("shotlint.py", "--film", "/nonexistent-film", "--profile", PROFILE)
        self.assertEqual(code, 2)


class LinkedDocuments(unittest.TestCase):
    def test_a_document_linked_from_outside_the_film_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            film = os.path.join(tmp, "film")
            shutil.copytree(CLEAN_FILM, film)
            for name in ("SHOTS.md", "ASSETS.md", "SCRIPT.md"):
                with self.subTest(name):
                    path, outside = os.path.join(film, name), os.path.join(tmp, "outside-" + name)
                    os.rename(path, outside)
                    os.symlink(outside, path)
                    code, report, err = lint_json(film)
                    os.remove(path)
                    os.rename(outside, path)
                    self.assertEqual((code, report), (2, None), err)
                    self.assertEqual(len(err.splitlines()), 1, err)
                    self.assertIn(name, err)
            link = os.path.join(tmp, "link")
            os.symlink(film, link)
            self.assertEqual(lint_json(link), lint_json(film))

    def test_a_document_linked_to_another_file_of_the_film_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            film = os.path.join(tmp, "film")
            shutil.copytree(CLEAN_FILM, film)
            for name in ("SHOTS.md", "ASSETS.md", "SCRIPT.md"):
                with self.subTest(name):
                    path, moved = os.path.join(film, name), os.path.join(film, "moved-" + name)
                    os.rename(path, moved)
                    os.symlink("moved-" + name, path)
                    code, report, err = lint_json(film)
                    os.remove(path)
                    os.rename(moved, path)
                    self.assertEqual((code, report), (2, None), err)
                    self.assertEqual(len(err.splitlines()), 1, err)
                    self.assertIn(name, err)


if __name__ == "__main__":
    unittest.main()
