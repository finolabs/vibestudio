#!/usr/bin/env python3
"""Make, list, check and print a director folder.

Usage:
  director.py new NAME [--home DIR]
  director.py list [--home DIR]
  director.py path NAME [--home DIR]
  director.py check NAME [--home DIR] [--json]
  director.py show NAME [--section S] [--home DIR]

check exits 0 no problem, 1 problems, 2 when the folder or the command cannot be read.
The folder is described in skills/director/references/format.md. Nothing in it is run; only director.md,
tokens.json, the cards and the voice cards are opened, and only inside the director's real folder.
"""
import argparse
import json
import os
import re
import stat
import sys
import unicodedata
from urllib.parse import unquote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "film-qc", "scripts"))
import filmdocs  # noqa: E402

NAME = re.compile(r"[a-z0-9-]{1,40}")
SECTIONS = ["Telling", "Design", "Camera", "Sound", "Opening and ending", "Work"]
CARRIED = ["Design", "Camera", "Sound", "Opening and ending"]
COLUMNS = ["Id", "Rule", "Strength", "Status", "Uses", "Source"]
STRENGTHS = ["fixed", "default", "example"]
STATUSES = ["approved", "observed", "open"]
CARD_HEADINGS = ["Purpose", "Inputs", "Allowed", "How to use", "Never", "Right and wrong"]
PROGRAMS = {".py", ".sh", ".bash", ".zsh", ".command", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".rb", ".pl", ".php",
            ".lua", ".applescript", ".ps1", ".bat", ".cmd"}
NAMED = re.compile(r"\b(element|token|reference):([\w./~-]+)")
LINK = re.compile(r"\]\(\s*(<[^>\n]*>|[^)\s]+)(?:\s+\"[^\"\n]*\")?\s*\)|^[ \t]*\[[^\]\n]+\]:[ \t]*(<[^>\n]*>|\S+)[ \t]*$", re.M)
CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]*`", re.M | re.S)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
COMMENT = re.compile(r"^[ \t]*<!--(?:(?!-->).)*-->[ \t]*(?:\n|\Z)|<!--.*?-->", re.M | re.S)  # whole lines first
SKELETON = "# Director: {name}\n\nVersion: 1\nMade from: nothing yet\n" + "".join(
    f"\n## {s}\n\n| {' | '.join(COLUMNS)} |\n|{'---|' * len(COLUMNS)}\n" for s in SECTIONS)
OUTSIDE = object()  # what read() returns for a file it will not open


class CannotRead(Exception):
    pass


def clean(value):
    """Text from the folder, without control and format characters."""
    return "".join(c for c in str(value) if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp"))


def is_program(path):
    try:
        mode = os.stat(path).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and (os.path.splitext(path)[1].lower() in PROGRAMS or bool(mode & 0o111))


def fail_walk(exc):
    raise exc


def parse(text):
    """director.md: (title name, version, made from, {section: rules or None}, [(section, unread line)])."""
    text = COMMENT.sub("", text)
    head = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]

    def field(pattern):
        m = re.search(pattern, head, re.M)
        if m:
            read.append(m.group(0))
        return m.group(1).strip() if m else None

    def lost(where, line):
        unread.append((where, f"not a row of a rules table: '{line.strip()[:60]}'"))

    read = []  # the header lines whose values were read; each is let through once
    title_name = field(r"^# Director:[ \t]*(.*)$")
    version = field(r"^Version:[ \t]*([1-9]\d*)[ \t]*$")
    made = field(r"^Made from:[ \t]*(\S.*)$")
    rules, unread, started = {s: None for s in SECTIONS}, [], False
    for block in re.split(r"^(?=#{1,2}[ \t])", text, flags=re.M):
        first, _, body = block.partition("\n")
        heading = filmdocs.HEADING.match(first)
        level, title = (len(heading.group(1)), heading.group(2)) if heading else (0, "")
        started = started or level == 2
        if level == 2 and title in SECTIONS:
            covered = set()
            for table in filmdocs.tables(body):
                span = range(table["line"], table["line"] + 2 + len(table["rows"]) + len(table["errors"]))
                covered.update(span)
                if [h.lower() for h in table["headers"]] != [c.lower() for c in COLUMNS]:
                    lost(title, body.splitlines()[table["line"] - 1])
                    continue
                rules[title] = (rules[title] or []) + [dict(zip(COLUMNS, (row[h] for h in table["headers"])))
                                                       for row in table["rows"]]
                unread += [(title, e["message"]) for e in table["errors"]]
            for n, line in enumerate(body.splitlines(), 1):
                if line.strip() and n not in covered:
                    lost(title, line)
        elif started and level:
            if level == 1 or body.strip():
                lost(title, first)
        else:
            for line in block.splitlines():
                if line in read:
                    read.remove(line)
                elif line.strip():
                    lost("director.md", line)
    return title_name, version, made, rules, unread


def uses(rule):
    items = (u.strip().strip("`").strip() for u in rule["Uses"].split(","))
    return [u for u in items if u not in ("", "-")]


def card_sections(text):
    return {s["title"]: s["text"].split("\n", 1)[1] if "\n" in s["text"] else "" for s in filmdocs.sections(text)}


class Director:
    def __init__(self, home, name):
        if not NAME.fullmatch(name):
            raise CannotRead(f"'{name}' is not a director name: lower-case letters, digits and hyphens, at most 40")
        self.name = name
        self.root = os.path.realpath(os.path.join(home, "directors", name))
        if not os.path.isdir(self.root):
            raise CannotRead(f"no director '{name}' in {os.path.join(home, 'directors')}")
        self.problems, self.notes = [], []

    def add(self, rule, where, message):
        self.problems.append({"rule": rule, "where": clean(where), "message": clean(message)})

    def note(self, rule, where, message):
        self.notes.append({"rule": rule, "where": clean(where), "message": clean(message)})

    def read(self, rel):
        """The text of a file; None when there is none; OUTSIDE when it leads out of the folder."""
        path = os.path.join(self.root, rel)
        if not filmdocs.inside(self.root, path):
            return OUTSIDE
        if not os.path.lexists(path):
            return None
        try:
            if not stat.S_ISREG(os.stat(path).st_mode):  # opening a pipe would hang
                raise CannotRead(f"{rel}: cannot be read: it is not a file")
            with open(path, encoding="utf-8-sig") as f:
                return f.read()
        except (OSError, UnicodeDecodeError) as exc:
            raise CannotRead(f"{rel}: cannot be read ({type(exc).__name__})") from None

    def walk(self):
        """(links that lead out, programs), by name. Links are not followed."""
        outside, programs = [], []
        for folder, dirs, files in os.walk(self.root, onerror=fail_walk):
            dirs[:] = sorted(d for d in dirs if d != ".git")
            for entry in sorted(dirs + files):
                path = os.path.join(folder, entry)
                rel = os.path.relpath(path, self.root)
                if os.path.islink(path) and not filmdocs.inside(self.root, path):
                    outside.append(rel)
                elif is_program(path):
                    programs.append(rel)
        return outside, programs

    def elements(self):
        """{id: card path or None when the element leads out of the folder}."""
        folder = os.path.join(self.root, "elements")
        if not filmdocs.inside(self.root, folder) or not os.path.isdir(folder):
            return {}
        out = {}
        for eid in sorted(os.listdir(folder)):
            path = os.path.join(folder, eid)
            if not eid.startswith(".") and os.path.isdir(path):
                out[eid] = f"elements/{eid}/card.md" if filmdocs.inside(self.root, path) else None
        return out

    def tokens(self):
        """{group.name: role}, or None when the file cannot be taken as a list of names."""
        text = self.read("tokens.json")
        if text is None or text is OUTSIDE:
            return {} if text is None else None
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            self.add("tokens", "tokens.json", "it must be a JSON object of groups, then names")
            return None
        out = {}
        for group, names in data.items():
            if not isinstance(names, dict):
                self.add("tokens", group, "a group must be an object of names")
                continue
            for name, token in names.items():
                token = token if isinstance(token, dict) else {}
                role = token.get("role")
                out[f"{group}.{name}"] = role if isinstance(role, str) else ""
                if token.get("value") is None or not (isinstance(role, str) and role.strip()):
                    self.add("tokens", f"{group}.{name}", "give it a 'value' and a 'role'")
        return out

    def locate(self, where, base, target):
        """A path named in the folder: report it when it leads out or is not a file."""
        path = os.path.join(self.root, base, target)
        if "\0" in target:  # the system refuses such a path
            self.add("missing", where, f"the file '{target}' is not there")
        elif os.path.isabs(target) or target.startswith("~") or not filmdocs.inside(self.root, path):
            self.add("outside", where, f"'{target}' leads out of the folder")
        elif not os.path.isfile(path):
            self.add("missing", where, f"the file '{target}' is not there")

    def named(self, where, kind, value, elements, tokens):
        if kind == "element" and value not in elements:
            self.add("missing", where, f"there is no element '{value}'")
        elif kind == "token" and tokens is not None and value not in tokens:
            self.add("missing", where, f"there is no token '{value}'")
        elif kind == "reference":
            self.locate(where, "references", value)

    def check(self):
        outside, programs = self.walk()
        for rel in outside:
            self.add("outside", rel, "the link leads out of the folder; it was not read")
        for rel in programs:
            self.note("runs", rel, "a program")
        elements, tokens = self.elements(), self.tokens()
        text = self.read("director.md")
        if text is None:
            raise CannotRead("director.md: cannot be read: it is not there")
        if text is not OUTSIDE:
            self.check_director(text, elements, tokens)
        for eid, card in elements.items():
            if card:
                folder = os.path.join(self.root, "elements", eid)
                if [f for f in os.listdir(folder) if not f.startswith(".")] == ["card.md"]:
                    self.note("described-only", f"elements/{eid}", f"the element '{eid}' holds only its card")
                self.check_card(f"elements/{eid}", card, elements, tokens)
                self.check_voice(f"elements/{eid}")

    def check_director(self, text, elements, tokens):
        title, version, made, sections, unread = parse(text)
        if title != self.name:
            self.add("shape", "director.md", f"the title must be '# Director: {self.name}'")
        if not version:
            self.add("shape", "director.md", "add 'Version:' with a whole number")
        if not made:
            self.add("shape", "director.md", "add 'Made from:' with what the rules come from")
        for section, message in unread:
            self.add("rule", section, message)
        seen, used = set(), set()
        for section, rules in sections.items():
            if rules is None:
                self.add("section", section, f"add the heading '## {section}' and its table: {', '.join(COLUMNS)}")
                continue
            if not rules:
                self.note("empty", section, "the section has no rule")
            for n, r in enumerate(rules, 1):
                rid = r["Id"]
                where = rid or f"{section} row {n}"
                for column in ("Id", "Rule", "Source"):
                    if not r[column]:
                        self.add("rule", where, f"the rule has no {column.lower()}")
                if rid and rid in seen:
                    self.add("rule", where, "the id is used twice")
                seen.add(rid)
                for column, words in (("Strength", STRENGTHS), ("Status", STATUSES)):
                    if r[column] not in words:
                        self.add("rule", where, f"the {column.lower()} must be one of {', '.join(words)}")
                if r["Strength"] == "fixed" and r["Status"] != "approved":
                    self.add("unapproved", where, "only an approved rule can be fixed")
                if r["Strength"] == "fixed" and section in CARRIED and not uses(r):
                    self.note("described-only", where, "a fixed rule that nothing in Uses carries")
                if r["Status"] == "open":
                    self.note("open", where, "the rule waits for a decision")
                for item in uses(r):
                    kind, _, value = item.partition(":")
                    if kind not in ("element", "token", "reference") or not value:
                        self.add("missing", where, f"'{item}' is not element:, token: or reference:")
                        continue
                    if kind == "element":
                        used.add(value)
                    self.named(where, kind, value, elements, tokens)
        for eid in elements:
            if eid not in used:
                self.note("unused", f"elements/{eid}", "no rule names this element")

    def check_card(self, where, rel, elements, tokens):
        text = self.read(rel)
        if text is OUTSIDE:
            return
        if text is None:
            self.add("card", where, "the element has no card.md")
            return
        sections = card_sections(text)
        for heading in CARD_HEADINGS:
            if heading not in sections:
                self.add("card", where, f"the card lacks the heading '{heading}'")
        if "Right and wrong" in sections and not LINK.search(CODE.sub("", sections["Right and wrong"])):
            self.note("pictures", where, "the card has no right and wrong yet")
        for kind, value in dict.fromkeys(NAMED.findall(FENCE.sub("", text))):
            value = value.rstrip(".")
            if value:
                self.named(where, kind, value, elements, tokens)
        for m in LINK.finditer(CODE.sub("", text)):
            target = unquote((m.group(1) or m.group(2)).strip("<>").split("#")[0])
            if target and not re.match(r"(?!file:)[a-z][a-z0-9+.-]+:", target, re.I):
                self.locate(where, os.path.dirname(rel), target)

    def check_voice(self, folder):
        """Note each reference of a voice card without word times. The card's shape is voice_match.py's to judge."""
        rel = f"{folder}/voice.json"
        try:
            text = self.read(rel)
            card = json.loads(text) if isinstance(text, str) else None
        except (CannotRead, ValueError, RecursionError):
            self.note("word-times", rel, "the voice card cannot be read, so its word times are not known")
            return
        references = card.get("references") if isinstance(card, dict) else None
        try:
            self.check_references(folder, rel, references)
        except RecursionError:  # str() of a deeply nested "file"
            self.note("word-times", rel, "the voice card cannot be read, so its word times are not known")

    def check_references(self, folder, rel, references):
        for ref in references if isinstance(references, list) else []:
            ref = ref if isinstance(ref, dict) else {"file": ref}
            name, said = str(ref.get("file")), ref.get("text")
            path = os.path.join(self.root, folder, name)
            if os.path.basename(path) == "full.mp3":
                path = os.path.dirname(path)
            words = os.path.join(path, "words.json")
            try:
                timed = "\0" not in name and filmdocs.inside(self.root, words) and os.path.isfile(words)
            except ValueError:  # a lone surrogate names no file
                timed = False
            if not timed and not (isinstance(said, str) and said.strip()):
                self.note("word-times", rel, f"the reference '{name}' has no words.json in its take, and no 'text'")

    def show(self, only):
        self.check()
        text = self.read("director.md")
        if text is OUTSIDE:
            raise CannotRead("director.md: cannot be read: it leads out of the folder")
        _, version, made, sections, _ = parse(text)
        out = []
        if self.problems:
            out.append(f"Warning: check reports {len(self.problems)} problem(s); what is shown may be incomplete.")
        out += [f"Director: {self.name}", f"Version: {version or '?'}", f"Made from: {made or '?'}"]
        for section, rules in sections.items():
            if only and section != only:
                continue
            out += ["", f"## {section}"]
            ordered = sorted(rules or [], key=lambda r: STRENGTHS.index(r["Strength"])
                             if r["Strength"] in STRENGTHS else len(STRENGTHS))
            out += [f"  {r['Id']} [{r['Strength']}, {r['Status']}] {r['Rule']} | uses: {r['Uses']} | "
                    f"source: {r['Source']}" for r in ordered] or ["  (no rule)"]
        out += ["", "## Elements"]
        for eid, rel in self.elements().items():
            card = self.read(rel) if rel else OUTSIDE
            if card is OUTSIDE:
                purpose = "(not read: leads out of the folder)"
            elif card is None:
                purpose = "(no card.md)"
            else:
                lines = card_sections(card).get("Purpose", "").splitlines()
                purpose = next((x.strip() for x in lines if x.strip()), "(no purpose)")
            out.append(f"  {eid}: {purpose}")
        tokens = self.tokens()
        out += ["", "## Tokens"] + [f"  {name}: {role}" for name, role in (tokens or {}).items()]
        out += ["", "## Programs"] + [f"  {n['where']}" for n in self.notes if n["rule"] == "runs"]
        return "\n".join(clean(line) for line in out)


def new(home, name):
    if not NAME.fullmatch(name):
        raise CannotRead(f"'{name}' is not a director name: lower-case letters, digits and hyphens, at most 40")
    folder = os.path.join(home, "directors", name)
    if os.path.lexists(folder):
        raise CannotRead(f"{folder} exists; nothing written")
    try:
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        os.mkdir(folder)
        with open(os.path.join(folder, "director.md"), "x", encoding="utf-8") as f:
            f.write(SKELETON.format(name=name))
    except OSError as exc:
        raise CannotRead(f"cannot write {folder}: {exc.strerror}") from None
    print(clean(folder))


def list_directors(home):
    base = os.path.join(home, "directors")
    if not os.path.lexists(base):
        return 0
    code = 0
    for name in sorted(os.listdir(base)):
        if not NAME.fullmatch(name) or not os.path.isdir(os.path.join(base, name)):
            continue
        try:
            d = Director(home, name)
            text = d.read("director.md")
            if not isinstance(text, str):
                raise CannotRead("director.md: cannot be read")
        except CannotRead as exc:
            print(clean(f"{name}: {exc}"), file=sys.stderr)
            code = 2
            continue
        print(clean(f"{name}  version {parse(text)[1] or '?'}  {d.root}"))
    return code


def main(argv=None):
    p = argparse.ArgumentParser(description="Make, list, check and print a director folder.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("new", "list", "path", "check", "show"):
        s = sub.add_parser(cmd)
        s.add_argument("--home", help="default: VIBESTUDIO_HOME, else ~/.vibestudio")
        if cmd != "list":
            s.add_argument("name")
        if cmd == "check":
            s.add_argument("--json", action="store_true")
        if cmd == "show":
            s.add_argument("--section", type=str.lower, choices=[x.lower() for x in SECTIONS])
    args = p.parse_args(argv)
    home = os.path.expanduser(args.home or os.environ.get("VIBESTUDIO_HOME") or "~/.vibestudio")
    sys.stdout.reconfigure(errors="replace")
    try:
        if args.cmd == "list":
            return list_directors(home)
        if args.cmd == "new":
            new(home, args.name)
            return 0
        d = Director(home, args.name)
        if args.cmd == "path":
            print(clean(d.root))
        elif args.cmd == "show":
            print(d.show(next((x for x in SECTIONS if x.lower() == args.section), None)))
        else:
            d.check()
            if args.json:
                print(json.dumps({"problems": d.problems, "notes": d.notes}, indent=2, ensure_ascii=False))
            else:
                for n in d.notes:
                    print(f"note: {n['rule']}: {n['where']}: {n['message']}")
                for x in d.problems:
                    print(f"{x['rule']}: {x['where']}: {x['message']}")
                if not d.problems:
                    print("no problems")
            return 1 if d.problems else 0
        return 0
    except (CannotRead, OSError) as exc:
        print(clean(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
