#!/usr/bin/env python3
"""Delivery check for a finished film against the profile's `delivery` block.

  delivery.py FILM --profile FILE [--target SECONDS]

One PASS or FAIL line per check, with what was found and what was asked:
video codec, frame size, sound, faststart, length, loudness, true peak.
Checks that need a person are printed as MANUAL and never count as passed.

Exit: 0 all pass, 1 any fail, 2 usage, bad profile or unreadable film.
Reads the film only; writes nothing.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import filmdocs  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "scripts"))
from reference import SAFE_IN, RefError as InputError, film_input  # noqa: E402

STRING, INTEGER, NUMBER = "a string", "an integer", "a number"
FIELDS = [  # (field, kind)
    ("video_codec", STRING), ("video_profile", STRING), ("pix_fmt", STRING),
    ("frame_sizes", "a list of [width, height] integer pairs"),
    ("audio_codec", STRING), ("sample_rate", INTEGER), ("channels", INTEGER),
    ("max_s", NUMBER), ("target_tolerance", NUMBER),
    ("loudness_lufs", NUMBER), ("loudness_tolerance_lu", NUMBER), ("true_peak_max_dbtp", NUMBER),
]


EPSILON = 1e-9  # a value exactly on a tolerance passes despite float rounding


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _ok(kind, v):
    if kind == STRING:
        return isinstance(v, str) and v != ""
    if kind == INTEGER:
        return _is_int(v)
    if kind == NUMBER:
        return _is_number(v)
    return (isinstance(v, list) and v != []
            and all(isinstance(p, list) and len(p) == 2 and all(_is_int(x) for x in p) for p in v))


def delivery_targets(profile):
    """Return the validated `delivery` block or raise InputError naming the field."""
    d = profile.get("delivery") if isinstance(profile, dict) else None
    if not isinstance(d, dict):
        raise InputError("profile field delivery: missing or not an object")
    for name, kind in FIELDS:
        if name not in d:
            raise InputError(f"profile field delivery.{name}: missing")
        if not _ok(kind, d[name]):
            raise InputError(f"profile field delivery.{name}: must be {kind}")
    manual = d.get("manual", [])
    if not (isinstance(manual, list) and all(isinstance(m, str) for m in manual)):
        raise InputError("profile field delivery.manual: must be a list of strings")
    return d


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", *SAFE_IN, film_input(path)],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode != 0:
        raise InputError(f"cannot read {path}: {r.stderr.strip() or 'ffprobe failed'}")
    return json.loads(r.stdout)


def top_boxes(path):
    """Types of the file's top-level ISO BMFF boxes, in order."""
    types = []
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 0
        while pos + 8 <= size:
            f.seek(pos)
            head = f.read(8)
            n, kind = int.from_bytes(head[:4], "big"), head[4:].decode("latin-1")
            if n == 1:
                n = int.from_bytes(f.read(8), "big")
            elif n == 0:
                n = size - pos
            if n < 8:
                break
            types.append(kind)
            pos += n
    return types


def loudness(path, index):
    """(integrated LUFS, true peak dBTP) of stream `index`, or None when ffmpeg gives no summary."""
    log = subprocess.run(["ffmpeg", "-nostats", *SAFE_IN, "-i", film_input(path), "-map", f"0:{index}", "-af", "ebur128=peak=true",
                          "-f", "null", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True).stderr
    summary = log[log.rfind("Summary:"):] if "Summary:" in log else ""
    i = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    tp = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    return (float(i.group(1)), float(tp.group(1))) if i and tp else None


def check_film(path, t, target=None):
    """Return [(ok, name, found, asked)]."""
    p = probe(path)
    streams = p.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    res = []

    def check(name, ok, found, asked):
        res.append((bool(ok), name, found, asked))

    want = f'{t["video_codec"]} {t["video_profile"]} {t["pix_fmt"]}'
    if v:
        got = (v.get("codec_name"), v.get("profile"), v.get("pix_fmt"))
        check("video codec", got == (t["video_codec"], t["video_profile"], t["pix_fmt"]),
              " ".join(str(x) for x in got), want)
        w, h = v.get("width"), v.get("height")
        check("frame size", [w, h] in t["frame_sizes"], f"{w}x{h}",
              " or ".join(f"{a_}x{b_}" for a_, b_ in t["frame_sizes"]))
    else:
        check("video codec", False, "no video track", want)
        check("frame size", False, "no video track", " or ".join(f"{a_}x{b_}" for a_, b_ in t["frame_sizes"]))

    want = f'{t["audio_codec"]} {t["sample_rate"]} Hz {t["channels"]} ch'
    if a:
        try:
            rate = int(a.get("sample_rate"))
        except (TypeError, ValueError):
            rate = None
        check("sound", (a.get("codec_name"), rate, a.get("channels")) == (t["audio_codec"], t["sample_rate"], t["channels"]),
              f'{a.get("codec_name")} {rate} Hz {a.get("channels")} ch', want)
    else:
        check("sound", False, "no sound track", want)

    boxes = top_boxes(path)
    moov = boxes.index("moov") if "moov" in boxes else None
    mdat = boxes.index("mdat") if "mdat" in boxes else None
    found = ("moov missing" if moov is None else "mdat missing" if mdat is None
             else "moov before mdat" if moov < mdat else "moov after mdat")
    check("faststart", found == "moov before mdat", found, "moov before mdat")

    try:
        d = float(p.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        d = None
    asked = f'at most {t["max_s"]:g} s'
    if target is not None:
        asked += f', {target:g} s +/-{t["target_tolerance"] * 100:g}%'
    check("length", d is not None and d <= t["max_s"]
          and (target is None or abs(d - target) <= t["target_tolerance"] * target + EPSILON),
          "unknown" if d is None else f"{d:.2f} s", asked)

    want_i = f'{t["loudness_lufs"]:g} +/-{t["loudness_tolerance_lu"]:g} LUFS'
    want_tp = f'at most {t["true_peak_max_dbtp"]:g} dBTP'
    m = loudness(path, a["index"]) if a else None
    if m is None:
        why = "no sound track" if not a else "not measured"
        check("loudness", False, why, want_i)
        check("true peak", False, why, want_tp)
    else:
        i, tp = m
        if tp == -math.inf:  # no sample above zero; a loudness of -70 is only the meter's floor
            check("loudness", False, f"silent ({i:.1f} LUFS)", want_i)
            check("true peak", False, f"silent ({tp:.1f} dBTP)", want_tp)
        else:
            check("loudness", abs(i - t["loudness_lufs"]) <= t["loudness_tolerance_lu"] + EPSILON,
                  f"{i:.1f} LUFS", want_i)
            check("true peak", tp <= t["true_peak_max_dbtp"], f"{tp:.1f} dBTP", want_tp)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a finished film against the profile's delivery targets.")
    ap.add_argument("film")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--target", type=float, help="intended length in seconds")
    args = ap.parse_args(argv)
    try:
        t = delivery_targets(filmdocs.load_profile(args.profile))
        if not os.path.isfile(args.film):
            raise InputError(f"cannot read {args.film}: not a file")
        res = check_film(args.film, t, args.target)
    except (InputError, OSError, ValueError) as exc:
        print(f"delivery: {exc}", file=sys.stderr)
        return 2
    for ok, name, found, asked in res:
        print(f"{'PASS' if ok else 'FAIL'}    {name:<12} {found} (asked {asked})")
    for m in t.get("manual", []):
        print(f"MANUAL  {m}")
    return 0 if all(ok for ok, *_ in res) else 1


if __name__ == "__main__":
    sys.exit(main())
