#!/usr/bin/env python3
"""Lint a film's shot list (SHOTS.md) against ASSETS.md and a project profile.

Usage: shotlint.py --film DIR --profile FILE [--step N] [--json]
Exit: 0 no P0, 1 any P0, 2 usage or unreadable input. Reads only; writes nothing.
"""
import argparse
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filmdocs  # noqa: E402

TOL = 0.05
SEVERITIES = ("P0", "P1", "P2")


def finding(rule, severity, shot, column, message):
    return {"rule": rule, "severity": severity, "shot": shot, "column": column, "message": message}


def word_rx(term):
    return re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", re.IGNORECASE)


def negated(text, start, negations):
    clause = re.split(r"[.!?;:](?=\s|$)", text[:start])[-1]
    before = re.findall(r"[\w'.-]+", clause.lower())[-3:]
    return any(w in negations for w in before)


def new_marker_rx(marker):
    if marker.startswith("**") and marker.endswith("**") and len(marker) > 4:
        return re.compile(re.escape(marker[:-2]) + r":?\*\*", re.IGNORECASE)
    return re.compile(re.escape(marker), re.IGNORECASE)


def shot_size(cell, sizes):
    """Earliest size word in the cell; on a tie the longest (sizes are longest first)."""
    best = None
    for word in sizes:
        m = word_rx(word).search(cell)
        if m and (best is None or m.start() < best[1]):
            best = (word, m.start())
    return best[0] if best else None


def lint(film, profile, step):
    check_structure(profile)
    findings = []
    shots_path = filmdocs.document(film, "SHOTS.md")
    assets_path = filmdocs.document(film, "ASSETS.md")
    shots_text = filmdocs.read(shots_path)
    assets_text = filmdocs.read(assets_path)

    table = filmdocs.shot_table(shots_text)
    if table is None:
        return [finding("parse", "P0", "-", "-", "SHOTS.md has no table whose first column is 'Shot'")], 0
    cols = {key: filmdocs.column(table["headers"], prefix) for key, prefix in filmdocs.SHOT_COLUMNS.items()}
    for key, col in cols.items():
        if col is None:
            findings.append(finding("parse", "P0", "-", key, f"SHOTS.md table has no '{key}' column"))
    if any(c is None for c in cols.values()):
        return findings, len(table["rows"])
    for err in table["errors"]:
        findings.append(finding("parse", "P0", f"line {err['line']}", "-", f"SHOTS.md line {err['line']}: {err['message']}"))

    assets = {}
    atable = filmdocs.find_table(assets_text, "Name")
    if atable is None:
        findings.append(finding("parse", "P0", "-", "-", "ASSETS.md has no table whose first column is 'Name'"))
    else:
        status_col = filmdocs.column(atable["headers"], "Status")
        for row in atable["rows"]:
            assets[row["Name"].replace("`", "").strip()] = row.get(status_col, "") if status_col else ""

    prefixes = profile["asset_prefixes"]
    negations = [n.lower() for n in profile["negations"]]
    late = step is not None and step >= 11
    gate_sev = "P0" if late else "P1"
    new_rx = new_marker_rx(profile["new_marker"])
    timed = []

    for row in table["rows"]:
        shot = row[cols["shot"]].replace("`", "").strip()
        secs = filmdocs.parse_seconds(row[cols["seconds"]])
        if secs is None:
            findings.append(finding("parse", "P0", shot, cols["seconds"],
                                    f"line {row['_line']}: cannot read seconds '{row[cols['seconds']]}'"))
        else:
            timed.append((shot, secs, row))

        size_cell = row[cols["size"]]
        notes = row[cols["notes"]]
        assets_cell = row[cols["assets"]]

        for colname, text in ((cols["size"], size_cell), (cols["notes"], notes)):
            seen = set()
            for term in profile["banned_camera_terms"]:
                for m in word_rx(term).finditer(text):
                    if not negated(text, m.start(), negations) and term.lower() not in seen:
                        seen.add(term.lower())
                        findings.append(finding("BANNED", "P0", shot, colname, f"banned camera term '{m.group(0)}'"))

        if shot_size(size_cell, profile["shot_sizes"]) is None and not any(
                p.lower() in size_cell.lower() for p in profile["same_camera_phrases"]):
            findings.append(finding("A1", "P1", shot, cols["size"], f"no known shot size in '{size_cell}'"))

        for marker in profile["placeholder_markers"]:
            for m in re.finditer(re.escape(marker), notes, re.IGNORECASE):
                rest = notes[m.end():].lstrip("* ")
                end = re.search(r"[.!?](\s|$)", rest)
                quote = rest[:end.start() + 1] if end else rest
                findings.append(finding("placeholder", "P1", shot, cols["notes"], f"{marker} {quote.strip()}"))

        for m in new_rx.finditer(assets_cell):
            words = assets_cell[m.end():].split()[:6]
            findings.append(finding("asset-new", gate_sev, shot, cols["assets"],
                                    f"new item not yet approved: {' '.join(words)}"))

        for tok in filmdocs.asset_tokens(assets_cell, prefixes):
            base, token = tok["base"], tok["token"]
            if base not in assets:
                findings.append(finding("asset-unknown", "P1", shot, cols["assets"], f"`{token}` is not in ASSETS.md"))
                continue
            status = assets[base]
            if not status.strip().lower().startswith("approved"):
                findings.append(finding("asset-unapproved", gate_sev, shot, cols["assets"],
                                        f"`{token}` status is '{status}', not Approved"))
            if tok["version"] is None:
                findings.append(finding("asset-unpinned", "P1", shot, cols["assets"], f"`{token}` has no -vNN version"))
            else:
                m = re.search(r"\bv(\d+)\b", status)
                if m and int(m.group(1)) != int(tok["version"]):
                    findings.append(finding("asset-version", "P1", shot, cols["assets"],
                                            f"`{token}` pins v{tok['version']}, ASSETS.md says '{status}'"))

    # Timing: start at 0, no gaps or overlaps.
    if timed:
        first_shot, (a0, _), _ = timed[0]
        if abs(a0) > TOL:
            findings.append(finding("timing", "P0", first_shot, cols["seconds"], f"first shot starts at {a0:g}, not 0"))
        for (_, (_, b1), _), (shot, (a2, _), _) in zip(timed, timed[1:]):
            if a2 - b1 > TOL:
                findings.append(finding("timing", "P0", shot, cols["seconds"], f"gap {b1:g}–{a2:g} before this shot"))
            elif b1 - a2 > TOL:
                findings.append(finding("timing", "P0", shot, cols["seconds"], f"overlap {a2:g}–{b1:g} with the shot before"))

        durs = [(shot, b - a) for shot, (a, b), _ in timed]
        run_len = int(profile["equal_duration_run"])
        i = 0
        while i < len(durs):
            j = i
            while j + 1 < len(durs) and abs(durs[j + 1][1] - durs[i][1]) <= TOL:
                j += 1
            if j - i + 1 >= run_len:
                findings.append(finding("F28", "P2", durs[i][0], cols["seconds"],
                                        f"{j - i + 1} shots in a row last {durs[i][1]:g} s ({durs[i][0]}–{durs[j][0]})"))
            i = j + 1

        same = [p.lower() for p in profile["same_camera_phrases"]]
        sizes = [(shot, shot_size(row[cols["size"]], profile["shot_sizes"]), row[cols["size"]].lower())
                 for shot, _, row in timed]
        for (s1, z1, t1), (s2, z2, t2) in zip(sizes, sizes[1:]):
            if z1 and z1 == z2 and not any(p in t1 or p in t2 for p in same):
                findings.append(finding("A3", "P2", s2, cols["size"], f"same shot size '{z1}' as shot {s1}, not marked as one camera"))

        if durs[0][1] > profile["hook_window_s"] + TOL:
            findings.append(finding("J38", "P2", durs[0][0], cols["seconds"],
                                    f"first shot lasts {durs[0][1]:g} s, longer than the {profile['hook_window_s']} s hook window"))

        asl = sum(d for _, d in durs) / len(durs)
        lo, hi = profile["asl_band_s"]
        if not lo <= asl <= hi:
            findings.append(finding("F28", "P2", "film", "-", f"average shot length {asl:.2f} s is outside {lo}–{hi} s"))

    findings += line_overrun(film, profile, timed, cols["seconds"])
    findings += terms(film, profile)
    findings += crosses_axis(profile, table, cols)
    findings += one_opening(profile, table, cols)
    findings += narrator_bridge(profile, table, cols)
    return findings, len(table["rows"]) + len(table["errors"])


def syllables(text):
    """Whitespace-separated words that contain a letter (one syllable per word in Vietnamese)."""
    words = re.sub(r"[^\w\s]", " ", text.replace("`", "")).split()
    return sum(1 for w in words if re.search(r"[^\W\d_]", w))


def line_overrun(film, profile, timed, seconds_col):
    """F29: each script row's narration must fit the seconds of its shots."""
    cfg = profile.get("script")
    if not cfg:
        return [finding("lineOverrun", "P2", "film", "-", "line overrun not checked: the profile has no 'script' block")]
    path = filmdocs.document(film, cfg["file"])
    table = filmdocs.find_table(filmdocs.read(path), cfg["id_column"]) if os.path.isfile(path) else None
    if table is None or filmdocs.column(table["headers"], cfg["narration_column"]) is None:
        return [finding("lineOverrun", "P2", "film", "-",
                        f"line overrun not checked: no {cfg['file']} table with columns "
                        f"'{cfg['id_column']}' and '{cfg['narration_column']}'")]
    narr_col = filmdocs.column(table["headers"], cfg["narration_column"])
    out = []
    for row in table["rows"]:
        sid = row[cfg["id_column"]].replace("`", "").strip()
        matched = [(shot, b - a) for shot, (a, b), _ in timed if re.fullmatch(re.escape(sid) + r"[A-Za-z]*", shot)]
        if not matched:
            out.append(finding("lineOverrun", "P1", sid, cfg["id_column"], f"script row {sid} has no shot in SHOTS.md"))
            continue
        count = syllables(row[narr_col])
        needed = count / cfg["syllables_per_s"]
        available = sum(d for _, d in matched)
        if needed > available + cfg["slack_s"]:
            out.append(finding("lineOverrun", "P1", matched[0][0] if len(matched) == 1 else sid, seconds_col,
                               f"narration of script row {sid} has {count} syllables, needs {needed:.1f} s "
                               f"at {cfg['syllables_per_s']:g}/s, its shots last {available:g} s"))
    return out


def plain(text):
    """Text to compare: no backticks, composed letters, single spaces."""
    return " ".join(unicodedata.normalize("NFC", text.replace("`", "")).split())


def terms(film, profile):
    """Each row of the terms table names a script row whose narration holds its standard term."""
    cfg = profile.get("terms")
    if not cfg:
        return []

    def note(reason):
        return [finding("terms", "P2", "film", "-", f"terms not checked: {reason}")]

    path = filmdocs.document(film, cfg["file"])
    found = filmdocs.tables(filmdocs.read(path)) if os.path.isfile(path) else []
    wanted = [cfg[key] for key in ("name_column", "term_column", "row_column")]
    cols = [filmdocs.column(found[0]["headers"], name) for name in wanted] if found else [None]
    if None in cols:
        return note(f"no {cfg['file']} table with columns " + ", ".join(f"'{name}'" for name in wanted))
    script = profile.get("script")
    if not script:
        return note("the profile has no 'script' block")
    path = filmdocs.document(film, script["file"])
    table = filmdocs.find_table(filmdocs.read(path), script["id_column"]) if os.path.isfile(path) else None
    narr_col = filmdocs.column(table["headers"], script["narration_column"]) if table else None
    if narr_col is None:
        return note(f"no {script['file']} table with columns '{script['id_column']}' and "
                    f"'{script['narration_column']}'")
    lines = {}
    for row in table["rows"]:
        sid = row[script["id_column"]].replace("`", "").strip()
        lines.setdefault(sid, []).append(plain(row[narr_col]))
    name_col, term_col, row_col = cols
    out = [finding("terms", "P1", "film", "-", f"{cfg['file']} line {err['line']}: {err['message']}")
           for err in found[0]["errors"]]
    for row in found[0]["rows"]:
        name, term = plain(row[name_col]), plain(row[term_col])
        sid = row[row_col].replace("`", "").strip()
        if is_blank(term) or is_blank(sid):
            out.append(finding("terms", "P1", "film" if is_blank(sid) else sid,
                               term_col if is_blank(term) else row_col,
                               f"'{name}' has no {'term' if is_blank(term) else 'script row'}"))
        elif sid not in lines:
            out.append(finding("terms", "P1", sid, row_col, f"'{name}': there is no script row {sid}"))
        elif not any(word_rx(term).search(line) for line in lines[sid]):
            out.append(finding("terms", "P1", sid, term_col,
                               f"'{name}': the narration of script row {sid} does not say '{term}'"))
    return out


def crosses_axis(profile, table, cols):
    """B5–B8: a declared screen direction or azimuth must not change between shots without a marked break."""
    axis = [c for c in (filmdocs.column(table["headers"], name) for name in profile.get("axis_columns", [])) if c]
    if not axis:
        return [finding("crossesAxis", "P2", "film", "-", "B5–B8 not checked: the shot list declares no "
                        "screen direction or azimuth column")]
    markers = [m.lower() for m in profile.get("axis_break_markers", [])]
    out = []
    rows = table["rows"]
    for col in axis:
        for r1, r2 in zip(rows, rows[1:]):
            v1, v2 = r1[col].strip(), r2[col].strip()
            if not v1 or not v2 or v1.lower() == v2.lower():
                continue
            if any(m in (r1[cols["notes"]] + " " + r2[cols["notes"]]).lower() for m in markers):
                continue
            s1, s2 = (r[cols["shot"]].replace("`", "").strip() for r in (r1, r2))
            out.append(finding("crossesAxis", "P1", s2, col, f"{col} changes from '{v1}' in shot {s1} to '{v2}' "
                               "with no axis break marked in Notes"))
    return out


STRUCTURE_FIELDS = (("part_column", str), ("opening_words", list), ("bridge_words", list), ("narrator_column", str))


def check_structure(profile):
    """Raise ValueError naming the field when a present 'structure' block has a missing or wrong-typed field."""
    if "structure" not in profile:
        return
    cfg = profile["structure"]
    if not isinstance(cfg, dict):
        raise ValueError("profile field 'structure' must be an object")
    for name, kind in STRUCTURE_FIELDS:
        value = cfg.get(name)
        ok = isinstance(value, kind) and (kind is not list or all(isinstance(w, str) and w.strip() for w in value))
        if not ok or (kind is str and not value.strip()):
            want = "a list of non-empty strings" if kind is list else "a non-empty string"
            raise ValueError(f"profile field 'structure.{name}' must be {want}")


def exact_column(headers, name):
    """The header equal to name (trimmed, case-insensitive), else None."""
    return next((h for h in headers if h.strip().lower() == name.strip().lower()), None)


def structure_columns(profile, table, rule, label, need_narrator):
    """(cfg, part column, narrator column), or a one-item list with the P2 'not checked' finding."""
    cfg = profile.get("structure")
    if not cfg:
        return [finding(rule, "P2", "film", "-", f"{label} not checked: the profile has no 'structure' block")]
    part = exact_column(table["headers"], cfg["part_column"])
    narr = exact_column(table["headers"], cfg["narrator_column"]) if need_narrator else None
    missing = [cfg["part_column"]] if part is None else []
    if need_narrator and narr is None:
        missing.append(cfg["narrator_column"])
    if missing:
        return [finding(rule, "P2", "film", "-", f"{label} not checked: the shot list has no "
                        + " or ".join(f"'{m}'" for m in missing) + " column")]
    return cfg, part, narr


def has_word(text, words):
    return any(word_rx(w).search(text) for w in words)


def one_opening(profile, table, cols):
    """A film has one opening part; consecutive shots with the same part text are one part."""
    got = structure_columns(profile, table, "oneOpening", "one opening", False)
    if isinstance(got, list):
        return got
    cfg, part_col, _ = got
    openings, empty = [], []
    prev = None
    for row in table["rows"]:
        text = row[part_col].replace("`", "").strip()
        shot = row[cols["shot"]].replace("`", "").strip()
        if is_blank(text):
            empty.append(shot)
        if text.lower() != prev and has_word(text, cfg["opening_words"]):
            openings.append((shot, text))
        prev = text.lower()
    out = []
    if len(openings) > 1:
        (s1, t1), (s2, t2) = openings[0], openings[1]
        out.append(finding("oneOpening", "P1", s2, part_col, f"second opening '{t2}' at shot {s2}; the film already "
                           f"opened with '{t1}' at shot {s1}"
                           + (f" ({len(openings)} openings in all)" if len(openings) > 2 else "")))
    if empty:
        out.append(finding("oneOpening", "P2", "film", part_col, "one opening not checked on shots with no "
                           f"'{part_col}': {', '.join(empty)}"))
    return out


def is_blank(cell):
    """True for an empty cell or a lone dash."""
    return cell.replace("`", "").strip() in ("", "-", "–", "—")


def narrator_bridge(profile, table, cols):
    """When the narrator changes between narrated shots, a bridge shot stands at the change."""
    got = structure_columns(profile, table, "narratorBridge", "narrator bridge", True)
    if isinstance(got, list):
        return got
    cfg, part_col, narr_col = got
    rows = table["rows"]
    narrated = [i for i, r in enumerate(rows) if not is_blank(r[narr_col])]
    if not narrated:
        return [finding("narratorBridge", "P2", "film", narr_col, "narrator bridge not checked: no shot names a "
                        f"narrator in '{narr_col}'")]
    out = []
    for i, j in zip(narrated, narrated[1:]):
        n1, n2 = (rows[k][narr_col].replace("`", "").strip() for k in (i, j))
        if n1.lower() == n2.lower():
            continue
        if any(has_word(rows[k][part_col], cfg["bridge_words"]) for k in range(i, j + 1)):
            continue
        s1, s2 = (rows[k][cols["shot"]].replace("`", "").strip() for k in (i, j))
        out.append(finding("narratorBridge", "P1", s2, narr_col, f"narrator changes from '{n1}' (shot {s1}) to "
                           f"'{n2}' (shot {s2}) with no bridge shot at the change"))
    return out


def markdown(film, findings, rows):
    lines = [f"# Shot-list lint: {os.path.basename(os.path.normpath(film))}", "",
             f"Rows parsed: {rows}. Findings: " + ", ".join(
                 f"{sev} {sum(f['severity'] == sev for f in findings)}" for sev in SEVERITIES), ""]
    for sev in SEVERITIES:
        group = [f for f in findings if f["severity"] == sev]
        lines.append(f"## {sev} ({len(group)})")
        lines.append("")
        for f in group:
            lines.append(f"- shot {f['shot']} · {f['rule']} · {f['column']}: {f['message']}")
        if not group:
            lines.append("- none")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--film", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--step", type=int)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        profile = filmdocs.load_profile(args.profile)
        findings, rows = lint(args.film, profile, args.step)
    except (OSError, ValueError, KeyError) as exc:
        print(f"shotlint: cannot read input: {exc}", file=sys.stderr)
        return 2
    order = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: order[f["severity"]])
    if args.json:
        print(json.dumps({"rows": rows, "findings": findings}, ensure_ascii=False, indent=2))
    else:
        print(markdown(args.film, findings, rows))
    return 1 if any(f["severity"] == "P0" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
