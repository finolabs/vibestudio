import json
import os
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import PLUGIN, tree_hash

SCRIPT = os.path.join(PLUGIN, "scripts", "director.py")
SECTIONS = ["Telling", "Design", "Camera", "Sound", "Opening and ending", "Work"]
HEAD = "| Id | Rule | Strength | Status | Uses | Source |\n|---|---|---|---|---|---|\n"
CARD_HEADINGS = ["Purpose", "Inputs", "Allowed", "How to use", "Never", "Right and wrong"]
TOKENS = {"color": {"ground": {"value": "#f4f0ff", "role": "the ground of every scene"}}}


def director_md(rows=None, title="Director: robot", version="Version: 1", made="Made from: a film about the robot",
                drop=None):
    """A director.md with one good rule in every section; rows replaces the rows of the named sections."""
    good = {s: f"| R{i} | The robot waves | default | approved | - | owner, 2026-01-02 |\n" for i, s in
            enumerate(SECTIONS)}
    good.update(rows or {})
    parts = [f"# {title}", "", version, made, ""]
    for s in SECTIONS:
        if s != drop:
            parts.append(f"## {s}\n\n{HEAD}{good[s]}")
    return "\n".join(parts)


def row(rid="D1", rule="One pale ground", strength="default", status="approved", uses="-", source="owner, 2026-01-02"):
    return f"| {rid} | {rule} | {strength} | {status} | {uses} | {source} |\n"


def card(pictures="![right](right.png)", drop=None, extra=""):
    body = {"Purpose": "\nThe robot guides the viewer.\nNot for crowds.", "Right and wrong": pictures, "Allowed": extra}
    return "# card\n\n" + "".join(f"## {h}\n{body.get(h, 'x')}\n\n" for h in CARD_HEADINGS if h != drop)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.home = os.path.join(self.tmp, "home")
        self.root = os.path.join(self.home, "directors", "robot")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.outside)

    def put(self, rel, content="x", base=None):
        path = os.path.join(base or self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())
        return path

    def link(self, rel, target):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.symlink(target, path)

    def good(self, **md):
        md.setdefault("rows", {"Design": row(uses="element:boat, token:color.ground, reference:desk.jpg",
                                             strength="fixed")})
        self.put("director.md", director_md(**md))
        self.put("tokens.json", json.dumps(TOKENS))
        self.put("elements/boat/card.md", card())
        self.put("elements/boat/right.png")
        self.put("references/desk.jpg")

    def run_cmd(self, *args, env=None, home=True):
        args = [*args, "--home", self.home] if home else list(args)
        proc = subprocess.run([sys.executable, SCRIPT, *args], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60, env=env or {"HOME": self.tmp})
        self.assertNotIn("Traceback", proc.stderr)
        return proc.returncode, proc.stdout, proc.stderr

    def check(self):
        code, out, err = self.run_cmd("check", "robot", "--json")
        self.assertIn(code, (0, 1), err)
        return code, json.loads(out)

    def assertRed(self, rule, count=None):
        code, res = self.check()
        self.assertEqual(code, 1, res)
        self.assertEqual({p["rule"] for p in res["problems"]}, {rule}, res["problems"])
        if count:
            self.assertEqual(len(res["problems"]), count, res["problems"])
        return res["problems"]

    def assertNote(self, rule, where):
        code, res = self.check()
        self.assertEqual((code, res["problems"]), (0, []))
        self.assertIn((rule, where), [(n["rule"], n["where"]) for n in res["notes"]])

    def assertUnreadable(self, *args):
        code, out, err = self.run_cmd(*args)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)


class VoiceCard(Base):
    def voice(self, card):
        self.good()
        self.put("elements/boat/voice.json", card if isinstance(card, str) else json.dumps(card))

    def test_references_without_word_times_are_noted(self):
        self.voice({"references": [{"file": "a.mp3"}, {"file": "take"}, {"file": "../../../../outside"}, "b.mp3",
                                   {"file": "a\0b"}]})
        self.put("elements/boat/a.mp3")
        self.put("elements/boat/take/full.mp3")
        self.put("words.json", "{}", base=self.outside)
        code, res = self.check()
        self.assertEqual((code, res["problems"]), (0, []))
        self.assertEqual([(n["rule"], n["where"]) for n in res["notes"]],
                         [("word-times", "elements/boat/voice.json")] * 5)

    def test_word_times_or_text_or_no_references_give_no_note(self):
        self.put("elements/boat/take/full.mp3")
        self.put("elements/boat/take/words.json", "{}")
        for card in ({"references": [{"file": "take"}, {"file": "take/full.mp3"}, {"file": "a.mp3", "text": "Hello"}]},
                     {"voice": "VoiceA"}, {"references": "free text"}, []):
            with self.subTest(card):
                self.voice(card)
                self.assertEqual(self.check(), (0, {"problems": [], "notes": []}))

    def test_a_reference_named_with_a_lone_surrogate_is_a_note(self):
        self.voice('{"references": [{"file": "a\\ud800"}]}')
        self.assertNote("word-times", "elements/boat/voice.json")

    def test_a_deeply_nested_voice_card_is_a_note(self):
        for depth in (100000, 200000):  # read and then not printable, or not read at all
            with self.subTest(depth):
                self.voice('{"references": [{"file": %s}]}' % ("[" * depth + "]" * depth))
                self.assertNote("word-times", "elements/boat/voice.json")

    def test_an_unreadable_voice_card_is_a_note(self):
        self.voice("{")
        self.assertNote("word-times", "elements/boat/voice.json")


class Check(Base):
    def test_good_director_has_no_problem_and_no_note(self):
        self.good()
        self.assertEqual(self.check(), (0, {"problems": [], "notes": []}))
        code, out, _ = self.run_cmd("check", "robot")
        self.assertEqual((code, out), (0, "no problems\n"))

    def test_shape(self):
        for md in ({"title": "Director: baker"}, {"version": ""}, {"version": "Version: two"}, {"made": ""},
                   {"made": "Made from:"}):
            with self.subTest(md):
                self.good(**md)
                if md.get("version") == "Version: two" or md.get("made") == "Made from:":  # the line was not read
                    self.assertEqual(sorted(p["rule"] for p in self.check()[1]["problems"]), ["rule", "shape"])
                else:
                    self.assertRed("shape", 1)

    def test_section_heading_or_table_missing(self):
        self.good(drop="Camera")
        self.assertRed("section", 1)
        self.put("director.md", director_md().replace("## Sound\n\n" + HEAD, "## Sound\n\n"))
        self.assertIn("section", {p["rule"] for p in self.check()[1]["problems"]})

    def test_rule(self):
        for bad in (row(rid=""), row(rule=""), row(source=""), row(strength="strict"), row(status="done"),
                    row(rid="R0"), "| D1 | short |\n", row() + "\n" + row(rid="D2")):
            with self.subTest(bad):
                self.good(rows={"Design": bad})
                self.assertIn("rule", {p["rule"] for p in self.check()[1]["problems"]})

    def test_a_rule_outside_a_rules_table_is_reported(self):
        other = "| Id | Rule |\n|---|---|\n| D9 | The robot never runs |\n| D10 | It waits |\n"
        for bad in ("- The robot never runs\n", "The robot never runs\n", "### Never\n", other):
            with self.subTest(bad):
                self.good(rows={"Design": row(uses="element:boat") + "\n" + bad})
                self.assertEqual(self.assertRed("rule", 1)[0]["where"], "Design")
        self.assertIn("| Id | Rule |", self.check()[1]["problems"][0]["message"])
        self.assertIn("check reports", self.run_cmd("show", "robot")[1])

    def test_another_heading_or_a_line_before_the_first_section_is_reported(self):
        for extra in ("## Never\n\n- The robot runs\n- It waits\n", "# Never\n\nThe robot runs\n"):
            with self.subTest(extra):
                self.good()
                with open(os.path.join(self.root, "director.md"), "a") as f:
                    f.write("\n" + extra)
                self.assertRed("rule", 1)
        for made in ("Made from: a film\n- The robot never runs", "Made from: a film\n## Notes\nx"):
            with self.subTest(made):
                self.good(made=made)
                self.assertRed("rule", 1)

    def test_a_header_line_counts_once(self):
        for md in ({"title": "Director: robot\n# Director: robot"}, {"version": "Version: 1\nVersion: 1"},
                   {"made": "Made from: a film\nMade from: Never show a red background"}):
            with self.subTest(md):
                self.good()
                self.assertEqual(self.check()[0], 0)
                self.good(**md)
                self.assertRed("rule", 1)

    def test_comments_empty_headings_and_the_examples_pass(self):
        self.good(made="<!-- - not a rule -->\nMade from: a film\n<!--\n## Never\nx\n-->\n## Later",
                  rows={"Design": row(uses="element:boat") + "<!-- a note -->\n" + row(rid="D2") + "\n<!--\nx\n-->\n"})
        self.assertEqual(self.check()[1]["problems"], [])
        with open(os.path.join(PLUGIN, "skills", "director", "references", "format.md")) as f:
            example = f.read().split("```markdown\n")[1].split("```")[0]
        self.put("director.md", example.replace("Director: example", "Director: robot"))
        self.assertNotIn("rule", {p["rule"] for p in self.check()[1]["problems"]})

    def test_unapproved(self):
        self.good(rows={"Telling": row(strength="fixed", status="observed")})
        self.assertRed("unapproved", 1)

    def test_missing_from_uses(self):
        for uses in ("element:kite", "token:color.sky", "reference:kite.jpg", "a kite"):
            with self.subTest(uses):
                self.good(rows={"Telling": row(uses=uses)})
                self.assertRed("missing", 1)

    def test_missing_from_a_card(self):
        for extra in ("Use `element:kite`.", "Use token:color.sky.", "Use reference:kite.jpg.",
                      "![x](kite.png)", "[x]: kite.png"):
            with self.subTest(extra):
                self.good()
                self.put("elements/boat/card.md", card(extra=extra))
                self.assertRed("missing", 1)

    def test_card_names_that_are_there_and_urls_and_code(self):
        self.good()
        self.put("elements/boat/card.md", card(extra="token:color.ground, element:boat, reference:desk.jpg. "
                                               "[a](../../references/desk.jpg#top) [b](https://example.org/x) "
                                               "`list[0](x)`\n```\n[c](gone.png)\n```"))
        self.assertEqual(self.check()[0], 0)

    def test_a_nul_byte_in_a_path_and_a_bracketed_note(self):
        self.good()
        self.put("elements/boat/card.md", card(extra="[Note]: the robot waves twice"))
        self.assertEqual(self.check()[0], 0)
        for extra in ("![x](a%00.png)", "![x](a\0.png)"):
            with self.subTest(extra):
                self.put("elements/boat/card.md", card(extra=extra))
                self.assertRed("missing", 1)

    def test_card(self):
        self.good()
        self.put("elements/boat/card.md", card(drop="Never"))
        self.assertRed("card", 1)
        os.remove(os.path.join(self.root, "elements/boat/card.md"))
        self.assertRed("card", 1)

    def test_tokens(self):
        for bad in ("[]", "{", '{"color": 1}', '{"color": {"ground": "#fff"}}',
                    '{"color": {"ground": {"value": 1}}}', '{"color": {"ground": {"role": "x"}}}', "[" * 100000):
            with self.subTest(bad[:40]):
                self.good(rows={})
                self.put("tokens.json", bad)
                self.assertRed("tokens")

    def test_outside_by_a_path(self):
        self.put("secret.png", base=self.outside)
        for extra in ("![x](../../../../../outside/secret.png)", f"![x]({self.outside}/secret.png)",
                      "![x](~/secret.png)", "Use reference:../../../../outside/secret.png now"):
            with self.subTest(extra):
                self.good()
                self.put("elements/boat/card.md", card(extra=extra))
                self.assertRed("outside", 1)

    def test_outside_by_a_link_that_is_not_read(self):
        # none of the targets is UTF-8: reading one would end with exit 2
        target = self.put("t", b"\xff\xfe", base=self.outside)
        for rel in ("director.md", "tokens.json", "elements/boat/card.md", "references/more.jpg"):
            with self.subTest(rel):
                self.good(rows={})
                path = os.path.join(self.root, rel)
                if os.path.exists(path):
                    os.remove(path)
                self.link(rel, target)
                self.assertRed("outside", 1)
                os.remove(path)

    def test_outside_element_folder_is_not_listed(self):
        self.good()
        self.put("card.md", b"\xff", base=self.outside)
        self.link("elements/kite", self.outside)
        self.assertRed("outside", 1)

    def test_described_only(self):
        for section in ("Design", "Camera", "Sound", "Opening and ending"):
            with self.subTest(section):
                self.good(rows={section: row(strength="fixed"),
                                "Work": row(rid="W1", uses="element:boat", strength="fixed")})
                self.assertNote("described-only", "D1")

    def test_an_element_with_only_its_card_is_described_only(self):
        self.good()
        os.remove(os.path.join(self.root, "elements/boat/right.png"))
        self.put("elements/boat/card.md", card(pictures="None yet"))
        self.put("elements/boat/.DS_Store")
        self.assertNote("described-only", "elements/boat")
        self.put("elements/boat/boat.svg")
        self.assertNotIn("described-only", [n["rule"] for n in self.check()[1]["notes"]])

    def test_telling_and_work_need_nothing_in_uses(self):
        self.good(rows={"Telling": row(strength="fixed"), "Work": row(rid="W1", uses="element:boat", strength="fixed")})
        self.assertEqual(self.check(), (0, {"problems": [], "notes": []}))

    def test_empty(self):
        self.good(rows={"Sound": "", "Design": row(uses="element:boat")})
        self.assertNote("empty", "Sound")

    def test_open(self):
        self.good(rows={"Design": row(uses="element:boat", status="open")})
        self.assertNote("open", "D1")

    def test_unused(self):
        self.good(rows={})
        self.assertNote("unused", "elements/boat")

    def test_pictures(self):
        self.good()
        self.put("elements/boat/card.md", card(pictures="None yet"))
        self.assertNote("pictures", "elements/boat")

    def test_runs_by_name_and_nothing_is_run_or_opened(self):
        self.good()
        marker = os.path.join(self.tmp, "ran")
        script = self.put("checks/guard.py", f"open({marker!r}, 'w')")
        tool = self.put("starter/tool", f"#!/bin/sh\ntouch {marker}")
        os.chmod(tool, 0o755)
        os.mkfifo(os.path.join(self.root, "references", "pipe.wav"))  # opening it would hang
        os.chmod(script, 0)
        before = tree_hash(self.outside)
        for rel in ("checks/guard.py", "starter/tool"):
            self.assertNote("runs", rel)
        self.assertEqual(self.run_cmd("show", "robot")[0], 0)
        self.assertFalse(os.path.exists(marker))
        self.assertEqual(tree_hash(self.outside), before)

    def test_text_output_and_control_characters(self):
        self.good(rows={"Telling": row(rid="T\x1b[2J1", status="open")})
        self.put("checks/a\x1b]0;x\x07.sh")
        for args in (("check", "robot"), ("check", "robot", "--json"), ("show", "robot")):
            code, out, _ = self.run_cmd(*args)
            self.assertEqual(code, 0)
            self.assertNotRegex(out, r"[\x00-\x09\x0b-\x1f\x7f]|\\u001b")
        self.assertIn("note: open: T[2J1:", self.run_cmd("check", "robot")[1])

    def test_a_folder_that_is_a_link_is_followed(self):
        real = os.path.join(self.tmp, "kept")
        self.root, linked = real, self.root
        self.good()
        os.makedirs(os.path.dirname(linked))
        os.symlink(real, linked)
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.run_cmd("path", "robot")[1], real + "\n")


class Unreadable(Base):
    def test_no_folder_bad_name_and_bad_command(self):
        for args in (("check", "robot"), ("path", "robot"), ("show", "robot"), ("check", "../x"), ("path", "Robot"),
                     ("show", "a" * 41)):
            with self.subTest(args):
                self.assertUnreadable(*args)
        self.assertEqual(self.run_cmd("check")[0], 2)

    def test_files_that_cannot_be_read(self):
        for rel in ("director.md", "tokens.json", "elements/boat/card.md"):
            for how in ("bytes", "folder", "mode", "fifo"):
                if how == "mode" and os.geteuid() == 0:
                    continue
                with self.subTest((rel, how)):
                    self.good()
                    path = os.path.join(self.root, rel)
                    if how == "bytes":
                        self.put(rel, b"\xff\xfe")
                    elif how == "mode":
                        os.chmod(path, 0)
                    else:
                        os.remove(path)
                        os.mkdir(path) if how == "folder" else os.mkfifo(path)
                    self.assertUnreadable("check", "robot")
                    self.assertUnreadable("show", "robot")
                    os.rmdir(path) if how == "folder" else os.remove(path)

    def test_no_director_md(self):
        os.makedirs(self.root)
        self.assertUnreadable("check", "robot")


class Commands(Base):
    def test_new_writes_one_file_that_passes(self):
        before = tree_hash(self.outside)
        code, _, err = self.run_cmd("new", "robot")
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(self.root), ["director.md"])
        code, res = self.check()
        self.assertEqual((code, res["problems"]), (0, []))
        self.assertEqual([n["rule"] for n in res["notes"]], ["empty"] * 6)
        self.assertEqual(tree_hash(self.outside), before)

    def test_new_refuses_and_never_overwrites(self):
        self.put("director.md", "mine")
        self.assertUnreadable("new", "robot")
        with open(os.path.join(self.root, "director.md")) as f:
            self.assertEqual(f.read(), "mine")
        os.symlink(os.path.join(self.outside, "gone"), os.path.join(self.home, "directors", "kite"))
        for name in ("kite", "../up", "Robot", "a b", "a" * 41):
            with self.subTest(name):
                self.assertUnreadable("new", name)
        self.assertEqual(os.listdir(self.outside), [])
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, "directors"))), ["kite", "robot"])

    def test_list(self):
        self.assertEqual(self.run_cmd("list"), (0, "", ""))
        self.run_cmd("new", "robot")
        self.run_cmd("new", "baker")
        self.put("note.txt", base=os.path.join(self.home, "directors"))
        base = os.path.join(self.home, "directors")
        self.assertEqual(self.run_cmd("list")[:2], (0, f"baker  version 1  {base}/baker\n"
                                                       f"robot  version 1  {base}/robot\n"))
        self.put("director.md", b"\xff")
        code, out, err = self.run_cmd("list")
        self.assertEqual((code, out, len(err.splitlines())), (2, f"baker  version 1  {base}/baker\n", 1))

    def test_home_from_the_option_then_the_variable_then_the_user_folder(self):
        for home in ("opt", "var", ".vibestudio"):
            self.put(f"{home}/directors/{home.strip('.')}/director.md", "Version: 3", base=self.tmp)
        env = {"HOME": self.tmp, "VIBESTUDIO_HOME": os.path.join(self.tmp, "var")}
        listed = lambda *a, **kw: self.run_cmd("list", *a, home=False, **kw)[1].split()[0]  # noqa: E731
        self.assertEqual(listed("--home", os.path.join(self.tmp, "opt"), env=env), "opt")
        self.assertEqual(listed(env=env), "var")
        self.assertEqual(listed(), "vibestudio")

    def test_show(self):
        self.good(rows={"Design": row(rid="D1", rule="May be", strength="example")
                        + row(rid="D2", rule="Never break", strength="fixed", uses="element:boat"),
                        "Sound": ""})
        self.put("checks/guard.sh")
        code, out, err = self.run_cmd("show", "robot")
        self.assertEqual(code, 0, err)
        for want in ("Version: 1", "## Telling", "## Work", "boat: The robot guides the viewer.",
                     "color.ground: the ground of every scene", "checks/guard.sh"):
            self.assertIn(want, out)
        self.assertLess(out.index("D2 [fixed"), out.index("D1 [example"))
        out = self.run_cmd("show", "robot", "--section", "design")[1]
        self.assertIn("D2 [fixed", out)
        self.assertNotIn("## Telling", out)
        self.assertEqual(self.run_cmd("show", "robot", "--section", "Cooking")[0], 2)

    def test_show_says_when_check_finds_problems(self):
        self.good(rows={"Design": "| D1 | short |\n"})
        self.assertIn("check reports", self.run_cmd("show", "robot")[1])


if __name__ == "__main__":
    unittest.main()
