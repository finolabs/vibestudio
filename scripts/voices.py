#!/usr/bin/env python3
"""Snapshot the provider's voice library for one language, and list a snapshot.

Usage:
  voices.py snapshot --key-file F --key-name N --language TAG --out FILE
  voices.py list --snapshot FILE [--gender G]

The snapshot keeps what the provider says, with no added judgement. What a listener heard goes
into the project overlay as `voice_observations`. Exit 0 done, 2 any error (one line).
"""
import argparse
import datetime
import json
import os
import sys
import urllib.parse

import gemini

VOICES_URL = "https://generativelanguage.googleapis.com/v1beta/voices"
FIELDS = ["id", "display_name", "persona", "use", "gender", "pitch", "description", "accent"]
MAX_PAGES = 50


class UsageError(Exception):
    pass


def map_voice(api):
    """Map one API voice record to (snapshot record, language tags).

    THE ONLY PLACE THAT KNOWS THE API RECORD SHAPE. The field names below are guessed from the
    provider's documentation, not from a real answer: fix them here after the first real call.
    """
    vid = api.get("name") or api.get("voiceId") or api.get("id")
    if isinstance(vid, str) and vid.startswith("voices/"):
        vid = vid[len("voices/"):]
    record = {
        "id": vid,
        "display_name": api.get("displayName"),
        "persona": api.get("persona"),
        "use": api.get("useCase", api.get("use")),
        "gender": api.get("gender"),
        "pitch": api.get("pitch"),
        "description": api.get("description"),
        "accent": api.get("accent"),
    }
    langs = api.get("languageCodes") or api.get("languages") or []
    if isinstance(langs, str):
        langs = [langs]
    return record, [x for x in langs if isinstance(x, str)]


def language_matches(tags, wanted):
    """`vi` matches `vi` and `vi-VN`; `vi-VN` matches only itself."""
    w = wanted.lower()
    return any(t.lower() == w or t.lower().startswith(w + "-") for t in tags)


def fetch(key, language, transport=None, wait=None):
    """Return the voices tagged with `language`, following nextPageToken."""
    kw = {"transport": transport}
    if wait is not None:
        kw["wait"] = wait
    voices, token = [], None
    for _ in range(MAX_PAGES):
        url = VOICES_URL + ("?" + urllib.parse.urlencode({"pageToken": token}) if token else "")
        page = gemini.get(url, key, **kw)
        if not isinstance(page, dict):
            raise UsageError("the voice library answer is not an object")
        for api in page.get("voices") or []:
            if not isinstance(api, dict):
                continue
            record, tags = map_voice(api)
            if record["id"] and language_matches(tags, language):
                voices.append(record)
        token = page.get("nextPageToken")
        if not token:
            return voices
    raise UsageError(f"the voice library has more than {MAX_PAGES} pages; stopped")


def snapshot(key, language, today=None, transport=None, wait=None):
    today = today or datetime.date.today()
    return {"version": 1, "provider": "gemini", "fetched": today.isoformat(), "language": language,
            "voices": fetch(key, language, transport, wait)}


def table(snap, gender=None):
    rows = [v for v in snap.get("voices", []) if gender is None or (v.get("gender") or "").lower() == gender.lower()]
    cols = ["id", "gender", "pitch", "persona", "use", "accent"]
    cells = [[str(v.get(c) or "-") for c in cols] for v in rows]
    widths = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(cols)]
    lines = ["  ".join(c.ljust(widths[i]) for i, c in enumerate(cols))]
    lines += ["  ".join(r[i].ljust(widths[i]) for i in range(len(cols))) for r in cells]
    lines.append(f"{len(rows)} voices, {snap.get('language') or 'no language'}, fetched {snap.get('fetched') or 'never'}")
    return "\n".join(lines)


def main(argv=None, transport=None, wait=None, today=None):
    p = argparse.ArgumentParser(description="Snapshot or list the provider's voice library.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--key-file", required=True)
    s.add_argument("--key-name", required=True)
    s.add_argument("--language", required=True)
    s.add_argument("--out", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--snapshot", required=True)
    ls.add_argument("--gender")
    args = p.parse_args(argv)
    try:
        if args.cmd == "snapshot":
            key = gemini.load_key(args.key_file, args.key_name)
            snap = snapshot(key, args.language, today, transport, wait)
            tmp = args.out + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=2, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, args.out)
            print(f"{len(snap['voices'])} voices for {args.language} written to {args.out}")
            return 0
        try:
            with open(args.snapshot, encoding="utf-8") as f:
                snap = json.load(f)
        except (OSError, ValueError) as exc:
            raise UsageError(f"snapshot {args.snapshot}: cannot read: {exc}") from None
        if not isinstance(snap, dict):
            raise UsageError(f"snapshot {args.snapshot}: must be an object")
        print(table(snap, args.gender))
        return 0
    except (UsageError, gemini.GeminiError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"cannot write: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
