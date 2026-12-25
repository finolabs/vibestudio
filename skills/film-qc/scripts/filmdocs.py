"""Shared parsing of a film's Markdown working files (stdlib only).

Sections by heading, pipe tables as lists of dicts keyed by header, shot
seconds "a–b", and asset tokens like `nv-name.variant-v01`.
"""
import json
import os
import re

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
SECONDS = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[–-]\s*(\d+(?:\.\d+)?)\s*$")

SHOT_COLUMNS = {"shot": "Shot", "seconds": "Seconds", "size": "Shot size", "assets": "Assets",
                "action": "Real product action", "notes": "Notes"}  # what the checks read: key, header prefix


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def same_folder(a, b):
    """True when a and b are one folder: the same spelling, or the same file on disk (a case-blind filesystem
    holds one folder under two spellings). A path that does not exist is the same only as its own spelling."""
    if a == b:
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def inside(film, path):
    """True when path, with every link resolved, lies in the film folder. Each folder above the path is compared
    with the film folder by identity, so the spelling of the path does not matter."""
    root = os.path.realpath(film)
    node = os.path.realpath(path)
    while True:
        if same_folder(node, root):
            return True
        parent = os.path.dirname(node)
        if parent == node:
            return False
        node = parent


def linked_in_film(film, path):
    """True when path, as written, is a link or passes through one in the film folder. A link at or above the film
    folder does not count, so a film reached through a link still works. The path is not normalised, so 'link/..'
    is checked as the link it is."""
    raw = path if os.path.isabs(path) else os.path.join(os.getcwd(), path)
    prefix = ""
    for part in raw.split("/"):
        if part in ("", "."):
            continue
        prefix += "/" + part
        if os.path.islink(prefix) and inside(film, os.path.dirname(prefix)):
            return True
    return False


def document(film, name):
    """The path of a film document. One that resolves outside the film folder, or is a link or passes through one
    in it, is refused: what the checks read goes to a model, and a film from elsewhere could link to a private file."""
    path = os.path.join(film, name)
    if not inside(film, path) or linked_in_film(film, path):
        raise ValueError(f"{name} is a link or leads outside the film folder; put the file itself in the folder")
    return path


def load_profile(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sections(text):
    """Return [{level, title, text}] where text runs from the heading line to
    the next heading of the same or a higher level."""
    lines = text.splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    out = []
    for n, (i, level, title) in enumerate(heads):
        end = len(lines)
        for j, lvl, _ in heads[n + 1:]:
            if lvl <= level:
                end = j
                break
        out.append({"level": level, "title": title, "text": "\n".join(lines[i:end]).rstrip()})
    return out


def split_row(line):
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    # A pipe inside a `code span` stays in its cell; with an odd number of
    # backticks the spans are unbalanced, so split on every unescaped pipe.
    if body.count("`") % 2 == 0:
        cells = re.split(r"(?<!\\)\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", body)
    else:
        cells = re.split(r"(?<!\\)\|", body)
    return [c.strip().replace("\\|", "|") for c in cells]


def is_separator(line):
    cells = split_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def tables(text, strip_backticks=False):
    """Return [{headers, rows, errors, line}]. Each row is a dict keyed by
    header, plus "_line" (1-based line number). A row whose cell count does
    not match the header is kept out of rows and reported in errors."""
    lines = text.splitlines()
    out = []
    i = 0
    while i < len(lines) - 1:
        if lines[i].strip().startswith("|") and is_separator(lines[i + 1]):
            headers = split_row(lines[i])
            table = {"headers": headers, "rows": [], "errors": [], "line": i + 1}
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                cells = split_row(lines[j])
                if len(cells) != len(headers):
                    table["errors"].append(
                        {"line": j + 1, "message": f"row has {len(cells)} cells, header has {len(headers)}"})
                else:
                    if strip_backticks:
                        cells = [c.replace("`", "") for c in cells]
                    row = dict(zip(headers, cells))
                    row["_line"] = j + 1
                    table["rows"].append(row)
                j += 1
            out.append(table)
            i = j
        else:
            i += 1
    return out


def column(headers, prefix):
    """First header that starts with prefix (case-insensitive), else None."""
    for h in headers:
        if h.lower().startswith(prefix.lower()):
            return h
    return None


def find_table(text, first_header, needed=()):
    """The table whose first header equals first_header (case-insensitive) and which has the most of the
    `needed` columns (header prefixes); the first such table on a tie, None when there is none."""
    found = [t for t in tables(text) if t["headers"] and t["headers"][0].lower() == first_header.lower()]
    return max(found, key=lambda t: sum(column(t["headers"], n) is not None for n in needed), default=None)


def shot_table(text):
    """The shot table of SHOTS.md, which may hold other tables whose first column is 'Shot'."""
    return find_table(text, "Shot", SHOT_COLUMNS.values())


def parse_seconds(cell):
    """'0–4', '4.0-6.4' -> (start, end) floats, or None."""
    m = SECONDS.match(cell.replace("`", ""))
    if not m:
        return None
    a, b = float(m.group(1)), float(m.group(2))
    return (a, b) if b > a else None


def asset_regex(prefixes):
    alt = "|".join(re.escape(p) for p in prefixes)
    return re.compile(
        rf"^(?P<base>(?:{alt})-[a-z0-9]+(?:-[a-z0-9]+)*?)"
        rf"(?:\.(?P<variant>[a-z0-9]+(?:-[a-z0-9]+)*?))?"
        rf"(?:-v(?P<version>\d+))?$")


def asset_tokens(cell, prefixes):
    """Backticked asset tokens in a cell: [{token, base, variant, version}]."""
    rx = asset_regex(prefixes)
    out = []
    for tok in re.findall(r"`([^`]+)`", cell):
        m = rx.match(tok.strip())
        if m:
            out.append({"token": tok.strip(), "base": m.group("base"),
                        "variant": m.group("variant"), "version": m.group("version")})
    return out
