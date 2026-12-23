#!/usr/bin/env python3
"""Load and validate the style, sound and voice catalogues and a project's overlay.

Usage: catalogue.py validate [--data DIR] [--overlay FILE]
voices.json is checked when the data folder holds one; the overlay may hold 'voice_observations'.
Exit 0 valid, 1 invalid (one problem per line), 2 bad usage or unreadable file.
"""
import argparse
import json
import os
import re
import sys

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")

CAPABILITIES = ["code-2d", "code-3d", "character-rig", "generated-images",
                "screen-capture", "live-footage", "physical-animation"]
SHOW_KINDS = ["ui", "data", "people", "place", "object", "process", "idea", "real-footage"]
SHOW_LEVELS = ["good", "possible", "poor"]
STYLE_KINDS = ["look", "format", "technique"]
EFFORTS = ["low", "medium", "high"]
CONFIDENCE = ["verified", "secondary", "unverified"]
APPEALS = ["motion", "picture"]
FIT_LEVELS = ["high", "medium", "low"]
RESERVED = {"none"}
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

STYLE_BASE = ["id", "kind", "name", "aliases", "look", "not_to_confuse", "good_for", "weak_for",
              "needs", "effort", "refs", "confidence"]
LOOK_EXTRA = ["shows", "better_with", "material", "appeal"]
SOUND_FIELDS = {
    "music": ["type", "id", "name", "mood", "bpm", "instruments", "vocals", "good_for", "weak_for", "search"],
    "effects": ["type", "id", "name", "material", "space", "actions", "must_hear", "avoid", "search"],
    "manner": ["type", "id", "name", "person", "script_effect", "good_for", "weak_for"],
}
TEXT_FIELDS = {"name", "look", "not_to_confuse", "space", "person", "script_effect"}
LIST_FIELDS = {"aliases", "good_for", "weak_for", "mood", "instruments", "search", "actions", "must_hear", "avoid"}
VOICE_FIELDS = ["id", "display_name", "persona", "use", "gender", "pitch", "description", "accent"]
OBSERVATION_FIELDS = ["provider", "voice", "model", "language", "accent_asked", "heard", "weak_at", "by", "date"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class CatalogueError(Exception):
    """Raised with every problem found; `problems` holds one line each."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


class UnreadableError(Exception):
    """A file is missing or is not valid JSON."""


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise UnreadableError(f"{path}: cannot read: {exc}") from None


def _is_text(v):
    return isinstance(v, str) and v.strip() != ""


def _is_text_list(v):
    return isinstance(v, list) and all(_is_text(x) for x in v)


def _check_fields(where, entry, fields, out):
    for k in fields:
        if k not in entry:
            out.append(f"{where}: missing field '{k}'")
    for k in entry:
        if k not in fields:
            out.append(f"{where}: unknown field '{k}'")
    for k in fields:
        if k not in entry:
            continue
        v = entry[k]
        if k in TEXT_FIELDS and not _is_text(v):
            out.append(f"{where}: '{k}' must be non-empty text")
        if k in LIST_FIELDS and not _is_text_list(v):
            out.append(f"{where}: '{k}' must be a list of texts")


def _check_id(src, i, entry, seen, out):
    eid = entry.get("id") if isinstance(entry, dict) else None
    if not isinstance(eid, str) or not ID_RE.match(eid):
        out.append(f"{src}: entry {i}: id {eid!r} must be lowercase words joined by '-'")
        return None
    if eid in RESERVED:
        out.append(f"{src}: {eid}: the id '{eid}' is reserved")
    if eid in seen:
        out.append(f"{src}: {eid}: duplicate id")
    seen.add(eid)
    return eid


def _check_caps(where, field, v, out):
    if not isinstance(v, list) or any(c not in CAPABILITIES for c in v):
        out.append(f"{where}: '{field}' must list capabilities from {', '.join(CAPABILITIES)}")
        return []
    return v


def _check_materials(where, v, materials, out):
    if not _is_text_list(v) or not v:
        out.append(f"{where}: 'material' must be a non-empty list of words")
        return
    for w in v:
        if w not in materials:
            out.append(f"{where}: material '{w}' is not in the materials list")


def check_style(src, eid, s, materials, out, local=False):
    """local: a look of one film only, which may have no reference."""
    if not isinstance(s, dict):
        out.append(f"{src}: {eid}: entry must be an object")
        return
    kind = s.get("kind")
    where = f"{src}: {eid}"
    if kind not in STYLE_KINDS:
        out.append(f"{where}: 'kind' must be one of {', '.join(STYLE_KINDS)}")
        return
    _check_fields(where, s, STYLE_BASE + (LOOK_EXTRA if kind == "look" else []), out)
    needs = _check_caps(where, "needs", s.get("needs", []), out)
    if s.get("effort", "low") not in EFFORTS:
        out.append(f"{where}: 'effort' must be one of {', '.join(EFFORTS)}")
    if s.get("confidence", "verified") not in CONFIDENCE:
        out.append(f"{where}: 'confidence' must be one of {', '.join(CONFIDENCE)}")
    refs = s.get("refs", [])
    if not isinstance(refs, list) or not all(
            isinstance(r, dict) and set(r) == {"title", "url"} and _is_text(r["title"])
            and isinstance(r["url"], str) and r["url"].startswith(("https://", "http://")) for r in refs):
        out.append(f"{where}: 'refs' must be a list of {{title, url}} with an http(s) url")
    if kind != "look":
        return
    if isinstance(refs, list) and not refs and not local:
        out.append(f"{where}: a look needs at least one reference")
    shows = s.get("shows")
    if not isinstance(shows, dict) or set(shows) != set(SHOW_KINDS) or any(
            v not in SHOW_LEVELS for v in shows.values()):
        out.append(f"{where}: 'shows' must rate exactly {', '.join(SHOW_KINDS)} as good, possible or poor")
    better = _check_caps(where, "better_with", s.get("better_with", []), out)
    for c in set(needs) & set(better):
        out.append(f"{where}: '{c}' is both needed and in 'better_with'")
    if "material" in s:
        _check_materials(where, s["material"], materials, out)
    if s.get("appeal", "picture") not in APPEALS:
        out.append(f"{where}: 'appeal' must be motion or picture")


def check_sound(src, eid, s, materials, out):
    where = f"{src}: {eid}"
    t = s.get("type")
    if t not in SOUND_FIELDS:
        out.append(f"{where}: 'type' must be one of {', '.join(SOUND_FIELDS)}")
        return
    _check_fields(where, s, SOUND_FIELDS[t], out)
    if t == "music":
        bpm = s.get("bpm")
        if not (isinstance(bpm, list) and len(bpm) == 2 and all(isinstance(b, int) and b > 0 for b in bpm)
                and bpm[0] <= bpm[1]):
            out.append(f"{where}: 'bpm' must be [low, high], whole numbers, low <= high")
        if "vocals" in s and not isinstance(s["vocals"], bool):
            out.append(f"{where}: 'vocals' must be true or false")
    if t == "effects" and "material" in s:
        _check_materials(where, s["material"], materials, out)


def check_voices(doc, out):
    """voices.json: the provider's own words, dated. An unfetched snapshot has no date and no voices."""
    src = "voices.json"
    if not isinstance(doc, dict) or doc.get("version") != 1 or not isinstance(doc.get("voices"), list):
        out.append(f"{src}: must be an object with \"version\": 1 and a list 'voices'")
        return []
    extra = set(doc) - {"version", "provider", "fetched", "language", "voices"}
    if extra:
        out.append(f"{src}: unknown field(s) {', '.join(sorted(extra))}")
    if not _is_text(doc.get("provider")):
        out.append(f"{src}: 'provider' must be non-empty text")
    fetched, voices = doc.get("fetched"), doc["voices"]
    if fetched is None:
        if voices or doc.get("language") is not None:
            out.append(f"{src}: an unfetched snapshot ('fetched': null) holds no language and no voices")
        return []
    if not (isinstance(fetched, str) and DATE_RE.match(fetched)):
        out.append(f"{src}: 'fetched' must be YYYY-MM-DD or null")
    if not _is_text(doc.get("language")):
        out.append(f"{src}: 'language' must be non-empty text")
    seen = set()
    for i, v in enumerate(voices):
        if not isinstance(v, dict) or set(v) != set(VOICE_FIELDS):
            out.append(f"{src}: voice {i}: must hold exactly {', '.join(VOICE_FIELDS)}")
            continue
        if not _is_text(v["id"]):
            out.append(f"{src}: voice {i}: 'id' must be non-empty text")
            continue
        if v["id"] in seen:
            out.append(f"{src}: {v['id']}: duplicate id")
        seen.add(v["id"])
        for k in VOICE_FIELDS[1:]:
            if v[k] is not None and not isinstance(v[k], str):
                out.append(f"{src}: {v['id']}: '{k}' must be text or null")
    return voices


def check_observations(src, rows, out):
    """What a listener heard. An empty 'weak_at' means not tested."""
    if not isinstance(rows, list):
        out.append(f"{src}: 'voice_observations' must be a list")
        return []
    good = []
    for i, r in enumerate(rows):
        where = f"{src}: voice_observations {i}"
        if not isinstance(r, dict) or set(r) != set(OBSERVATION_FIELDS):
            out.append(f"{where}: must hold exactly {', '.join(OBSERVATION_FIELDS)}")
            continue
        bad = [k for k in OBSERVATION_FIELDS if k not in ("weak_at", "date") and not _is_text(r[k])]
        for k in bad:
            out.append(f"{where}: '{k}' must be non-empty text")
        if not isinstance(r["weak_at"], list) or not all(_is_text(w) for w in r["weak_at"]):
            out.append(f"{where}: 'weak_at' must be a list of texts (empty means not tested)")
            bad.append("weak_at")
        if not (isinstance(r["date"], str) and DATE_RE.match(r["date"])):
            out.append(f"{where}: 'date' must be YYYY-MM-DD")
            bad.append("date")
        if not bad:
            good.append(dict(r))
    return good


PLATFORM_VALUES = ["aspects", "max_length_s", "loudness_lufs", "true_peak_dbtp", "safe_zone", "max_hold_s", "hook_s"]
PLATFORM_FIELDS = ["id", "name", *PLATFORM_VALUES, "notes", "sources"]
ASPECT_RE = re.compile(r"^\d+(\.\d+)?:\d+(\.\d+)?$")
SIDES = ("top", "bottom", "left", "right")


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_platforms(doc, out):
    """platforms.json: every value comes from the platform's own page, with its URL and the date it was read;
    a value no official page gives is null, with a note saying why."""
    src = "platforms.json"
    rows = _entries(src, doc, "platforms", out)
    seen = set()
    for i, r in enumerate(rows):
        pid = _check_id(src, i, r, seen, out)
        if pid is None:
            continue
        where = f"{src}: {pid}"
        if not isinstance(r, dict) or set(r) != set(PLATFORM_FIELDS):
            out.append(f"{where}: must hold exactly {', '.join(PLATFORM_FIELDS)}")
            continue
        if not _is_text(r["name"]):
            out.append(f"{where}: 'name' must be non-empty text")
        a = r["aspects"]
        if a is not None and not (isinstance(a, list) and a and all(isinstance(x, str) and ASPECT_RE.match(x) for x in a)):
            out.append(f"{where}: 'aspects' must be null or a list like [\"16:9\", \"9:16\"]")
        for k in ("max_length_s", "loudness_lufs", "true_peak_dbtp", "max_hold_s", "hook_s"):
            if r[k] is not None and not _is_num(r[k]):
                out.append(f"{where}: '{k}' must be a number or null")
        z = r["safe_zone"]
        if z is not None and not (isinstance(z, dict) and set(z) == set(SIDES)
                                  and all(_is_num(z[k]) and 0 <= z[k] < 1 for k in SIDES)):
            out.append(f"{where}: 'safe_zone' must be null or top, bottom, left and right as fractions of the frame")
        notes = r["notes"] if isinstance(r["notes"], dict) else {}
        if not isinstance(r["notes"], dict) or not all(k in PLATFORM_VALUES and _is_text(v) for k, v in notes.items()):
            out.append(f"{where}: 'notes' must map value names to non-empty text")
        covered = set()
        if not isinstance(r["sources"], list):
            out.append(f"{where}: 'sources' must be a list")
        else:
            for j, s in enumerate(r["sources"]):
                if not (isinstance(s, dict) and set(s) == {"fields", "url", "read"} and isinstance(s["fields"], list)
                        and s["fields"] and all(f in PLATFORM_VALUES for f in s["fields"])
                        and isinstance(s["url"], str) and s["url"].startswith("https://")
                        and isinstance(s["read"], str) and DATE_RE.match(s["read"])):
                    out.append(f"{where}: source {j}: must be {{\"fields\": [value names], \"url\": https URL, "
                               f"\"read\": YYYY-MM-DD}}")
                    continue
                covered.update(s["fields"])
        for k in PLATFORM_VALUES:
            if r[k] is not None and k not in covered:
                out.append(f"{where}: '{k}' has a value but no source")
            if r[k] is None and k not in notes:
                out.append(f"{where}: '{k}' is null without a note")
    return [r for r in rows if isinstance(r, dict)]


def _entries(src, doc, key, out):
    if not isinstance(doc, dict) or doc.get("version") != 1 or not isinstance(doc.get(key), list):
        out.append(f"{src}: must be an object with \"version\": 1 and a list '{key}'")
        return []
    return doc[key]


def validate(styles_doc, sounds_doc, overlay=None, overlay_name="overlay", voices_doc=None, platforms_doc=None):
    """Return (merged catalogue, problems). voices_doc and platforms_doc are checked when given."""
    out = []
    sd = sounds_doc if isinstance(sounds_doc, dict) else {}
    materials = sd.get("materials")
    if not _is_text_list(materials) or len(set(materials)) != len(materials):
        out.append("sounds.json: 'materials' must be a list of unique words")
        materials = materials if _is_text_list(materials) else []

    styles, sounds, style_ids, sound_ids = [], [], set(), set()

    def add_styles(src, entries, house):
        for i, s in enumerate(entries):
            if house and isinstance(s, dict) and s.get("id") in style_ids:
                out.append(f"{src}: {s['id']}: house style repeats a shipped id")
                continue
            eid = _check_id(src, i, s, style_ids, out)
            if eid is None:
                continue
            check_style(src, eid, s, materials, out)
            if isinstance(s, dict):
                styles.append(dict(s, house=True) if house else dict(s))

    def add_sounds(src, entries, house):
        for i, s in enumerate(entries):
            if house and isinstance(s, dict) and s.get("id") in sound_ids:
                out.append(f"{src}: {s['id']}: house sound repeats a shipped id")
                continue
            eid = _check_id(src, i, s, sound_ids, out)
            if eid is None:
                continue
            if not isinstance(s, dict):
                out.append(f"{src}: {eid}: entry must be an object")
                continue
            check_sound(src, eid, s, materials, out)
            sounds.append(dict(s, house=True) if house else dict(s))

    add_styles("styles.json", _entries("styles.json", styles_doc, "styles", out), False)
    add_sounds("sounds.json", _entries("sounds.json", sounds_doc, "sounds", out), False)

    ov = {}
    if overlay is not None:
        if not isinstance(overlay, dict):
            out.append(f"{overlay_name}: must be an object")
        else:
            ov = overlay
        house_styles = ov.get("styles", [])
        house_sounds = ov.get("sounds", [])
        if not isinstance(house_styles, list):
            out.append(f"{overlay_name}: 'styles' must be a list")
            house_styles = []
        if not isinstance(house_sounds, list):
            out.append(f"{overlay_name}: 'sounds' must be a list")
            house_sounds = []
        add_styles(f"{overlay_name}: styles", house_styles, True)
        add_sounds(f"{overlay_name}: sounds", house_sounds, True)

    palettes = [s for s in sounds if s.get("type") == "effects" and isinstance(s.get("material"), list)]
    for s in styles:
        if s.get("kind") == "look" and isinstance(s.get("material"), list) and not any(
                set(s["material"]) & set(p["material"]) for p in palettes):
            out.append(f"styles: {s['id']}: shares no material word with any effects palette")

    fit = ov.get("fit", {})
    if not isinstance(fit, dict):
        out.append(f"{overlay_name}: 'fit' must be an object keyed by style id")
        fit = {}
    for sid, f in fit.items():
        if sid not in style_ids:
            out.append(f"{overlay_name}: fit: {sid}: no such style")
        if not (isinstance(f, dict) and set(f) == {"level", "reason"} and f["level"] in FIT_LEVELS
                and _is_text(f["reason"])):
            out.append(f"{overlay_name}: fit: {sid}: must be {{\"level\": high|medium|low, \"reason\": text}}")
    names = ov.get("names", {})
    if not isinstance(names, dict):
        out.append(f"{overlay_name}: 'names' must be an object keyed by id")
        names = {}
    for nid, n in names.items():
        if nid not in style_ids and nid not in sound_ids:
            out.append(f"{overlay_name}: names: {nid}: no such style or sound")
        if not _is_text(n):
            out.append(f"{overlay_name}: names: {nid}: must be non-empty text")
    voices = check_voices(voices_doc, out) if voices_doc is not None else []
    platforms = check_platforms(platforms_doc, out) if platforms_doc is not None else []
    observations = check_observations(overlay_name, ov.get("voice_observations", []), out)
    rules = ov.get("sound_rules", [])
    if not _is_text_list(rules):
        out.append(f"{overlay_name}: 'sound_rules' must be a list of texts")
        rules = []

    for s in styles:
        if s.get("id") in fit:
            s["fit"] = fit[s["id"]]
    merged = {"styles": styles, "sounds": sounds, "materials": materials,
              "sound_rules": list(rules), "names": dict(names),
              "voices": list(voices), "voice_observations": observations, "platforms": platforms}
    return merged, out


def _validate_files(data_dir, overlay_path):
    data_dir = data_dir or DATA_DIR
    styles_doc = _read(os.path.join(data_dir, "styles.json"))
    sounds_doc = _read(os.path.join(data_dir, "sounds.json"))
    voices_path = os.path.join(data_dir, "voices.json")
    voices_doc = _read(voices_path) if os.path.exists(voices_path) else None
    platforms_path = os.path.join(data_dir, "platforms.json")
    platforms_doc = _read(platforms_path) if os.path.exists(platforms_path) else None
    overlay = _read(overlay_path) if overlay_path else None
    return validate(styles_doc, sounds_doc, overlay,
                    os.path.basename(overlay_path) if overlay_path else "overlay", voices_doc, platforms_doc)


def load(data_dir=None, overlay_path=None):
    """Return the catalogue merged with the overlay; raise CatalogueError listing every problem."""
    try:
        merged, problems = _validate_files(data_dir, overlay_path)
    except UnreadableError as exc:
        raise CatalogueError([str(exc)]) from None
    if problems:
        raise CatalogueError(problems)
    return merged


def main(argv=None):
    p = argparse.ArgumentParser(description="Validate the vibestudio catalogues and an overlay.")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check styles.json, sounds.json and an optional overlay")
    v.add_argument("--data", help="folder holding styles.json, sounds.json and optional voices.json and platforms.json "
                                  "(default: the plugin's data)")
    v.add_argument("--overlay", help="project overlay file")
    args = p.parse_args(argv)
    try:
        merged, problems = _validate_files(args.data, args.overlay)
    except UnreadableError as exc:
        print(exc, file=sys.stderr)
        return 2
    if problems:
        print("\n".join(problems))
        return 1
    print(f"valid: {len(merged['styles'])} styles, {len(merged['sounds'])} sounds, {len(merged['voices'])} voices, "
          f"{len(merged['voice_observations'])} voice observations, {len(merged['platforms'])} platforms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
