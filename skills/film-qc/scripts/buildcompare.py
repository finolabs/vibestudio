#!/usr/bin/env python3
"""Check a film's cue file and compare two builds of the film shot by shot.

  check   CUES.json
          refuse a malformed cue file; each message names the entry
  compare --old OLD.mp4 --old-cues A.json --new NEW.mp4 --new-cues B.json [--json]
          per shot in both builds: its shift and a verdict (same, retimed, picture changed);
          shots only in one build are added or removed; the film's end and its shift

The cue file is defined in references/cues.md. All times are film seconds.
Exit: 0 every shot same (check: the file is valid), 1 any shot not same, 2 usage or unreadable input.
Reads the films and cue files only; writes nothing.
"""
import argparse
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "scripts"))
from reference import SAFE_IN, RefError as InputError, film_input  # noqa: E402

EPS = 1e-6
# Frames are compared as luma, scaled with an area filter to this width (height keeps the old build's aspect).
CMP_WIDTH = 320
# How the pixel threshold was chosen (measured, not guessed): two x264 encodes of the same moving test picture
# (CRF 18 and CRF 40, ultrafast, 180x320) compared at this width differ by up to about 60 luma levels on a few
# sharp edges, about 0.8% of pixels by more than 20, and under 0.01% by more than 48. A filled 30x20 box drawn
# on that picture changes 0.67% of pixels by more than 48. So a pixel counts as changed above PIXEL_DIFF levels
# and a frame as changed above CHANGED_SHARE (0.1%, about 180 pixels at 320x568, a short word at that size):
# ten times the heaviest encode noise seen, a sixth of the small box. test_buildcompare pins both sides.
PIXEL_DIFF = 48
CHANGED_SHARE = 0.001
# A change spread over the whole frame (a brightness shift) stays under PIXEL_DIFF in every pixel, so
# the frame is also compared as averages of BLOCK x BLOCK pixels, where encode noise cancels out. Measured the
# same way as above, on all four test pictures at eight frames each: the CRF 18 and CRF 40 encodes differ by at
# most 19 levels in one block average, and by more than 16 in at most 2 of the 2840 blocks. A block counts as
# changed above BLOCK_DIFF levels, and a frame as changed when more than CHANGED_SHARE of its blocks are; a
# brightness shift of 32 levels moves nearly every block by 32.
BLOCK = 8
BLOCK_DIFF = 24
# Cue files usually hold times rounded to the millisecond: a time may be off by this much, a shift by twice it,
# and a move inside a shot, which is taken from four times, by four times it.
ROUNDING = 0.0005


def shown(text, keep=""):
    """The text as it may be printed: control and other unprintable characters, except those in `keep`, as JSON
    escapes, so an id from a cue file cannot drive the terminal."""
    return "".join(c if c.isprintable() or c in keep else json.dumps(c)[1:-1] for c in text)


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_finite(v):
    """A number that fits a float and is finite; JSON integers may be too large to convert."""
    try:
        return is_num(v) and math.isfinite(v)
    except OverflowError:
        return False


def validate(data):
    """Return a list of problems with a parsed cue file; empty means valid."""
    errs = []
    if not isinstance(data, dict):
        return ["the file must be a JSON object"]
    for key in ("version", "end", "shots", "cues"):
        if key not in data:
            errs.append(f"missing field '{key}'")
    if errs:
        return errs
    if not is_num(data["version"]):
        errs.append("'version' must be a number")
    end = data["end"]
    if not is_finite(end) or end <= 0:
        errs.append(f"'end' must be a finite number above 0, got {end!r}")
        end = None
    shots, cues = data["shots"], data["cues"]
    if not isinstance(shots, list) or not shots:
        errs.append("'shots' must be a non-empty list")
        shots = []
    if not isinstance(cues, list):
        errs.append("'cues' must be a list")
        cues = []

    def entry(kind, i, item):
        name = item.get("id") if isinstance(item, dict) else None
        return f"{kind}[{i}]" + (f" '{shown(name)}'" if isinstance(name, str) else "")

    def fields(kind, i, item, names, times):
        if not isinstance(item, dict):
            errs.append(f"{kind}[{i}]: must be an object")
            return False
        ok = True
        for f in names:
            if f not in item:
                errs.append(f"{entry(kind, i, item)}: missing field '{f}'")
                ok = False
            elif f in times:
                v = item[f]
                if not is_finite(v):
                    errs.append(f"{entry(kind, i, item)}: '{f}' must be a finite number, got {v!r}")
                    ok = False
            elif not isinstance(item[f], str) or not item[f].strip():
                errs.append(f"{entry(kind, i, item)}: '{f}' must be a non-empty string")
                ok = False
        return ok

    good_shots, seen = {}, set()
    for i, s in enumerate(shots):
        if not fields("shots", i, s, ("id", "start", "end"), ("start", "end")):
            continue
        name = entry("shots", i, s)
        if s["id"] in seen:
            errs.append(f"{name}: repeated shot id")
            continue
        seen.add(s["id"])
        if s["start"] < 0:
            errs.append(f"{name}: start {s['start']} is before 0")
        if s["end"] <= s["start"]:
            errs.append(f"{name}: end {s['end']} is not after start {s['start']}")
            continue
        if end is not None and s["end"] > end + EPS:
            errs.append(f"{name}: end {s['end']} is past the film's end {end}")
        good_shots[s["id"]] = (i, s)
    ordered = sorted(good_shots.values(), key=lambda p: p[1]["start"])
    for (ia, a), (ib, b) in zip(ordered, ordered[1:]):
        if b["start"] < a["end"] - EPS:
            errs.append(f"{entry('shots', ib, b)}: starts at {b['start']}, inside {entry('shots', ia, a)}"
                        f" ({a['start']}-{a['end']}); shots overlap")

    seen = set()
    for i, c in enumerate(cues):
        if not fields("cues", i, c, ("id", "shot", "time", "what"), ("time",)):
            continue
        name = entry("cues", i, c)
        if "sounds" in c and not isinstance(c["sounds"], bool):
            errs.append(f"{name}: 'sounds' must be true or false")
        if c["id"] in seen:
            errs.append(f"{name}: repeated cue id")
            continue
        seen.add(c["id"])
        if end is not None and c["time"] > end + EPS:
            errs.append(f"{name}: time {c['time']} is past the film's end {end}")
        if c["shot"] not in seen_shot_ids(shots):
            errs.append(f"{name}: names unknown shot '{shown(c['shot'])}'")
            continue
        if c["shot"] in good_shots:
            s = good_shots[c["shot"]][1]
            if not s["start"] - EPS <= c["time"] <= s["end"] + EPS:
                errs.append(f"{name}: time {c['time']} is outside shot '{shown(c['shot'])}'"
                            f" ({s['start']}-{s['end']})")
    return errs


def seen_shot_ids(shots):
    return {s["id"] for s in shots if isinstance(s, dict) and isinstance(s.get("id"), str)}


def load_cues(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f, parse_constant=lambda c: float(c))
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}")
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{path} is not valid JSON: {exc}")
    errs = validate(data)
    if errs:
        raise InputError(f"{path} is not a valid cue file:\n  " + "\n  ".join(errs))
    return data


def run(cmd):
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    except FileNotFoundError:
        raise InputError(f"{cmd[0]} is not on the PATH")
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        raise InputError(f"{cmd[0]} failed: {tail[0]}")
    return proc.stdout


def probe(path):
    """(width, height, frames per second) of the first video stream."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,avg_frame_rate,r_frame_rate", "-of", "json", *SAFE_IN, film_input(path)])
    streams = json.loads(out).get("streams") or []
    if not streams:
        raise InputError(f"no video stream in {path}")
    s = streams[0]
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        num, _, den = str(s.get(key, "0/0")).partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        if fps > 0:
            break
    if fps <= 0:
        raise InputError(f"cannot read the frame rate of {path}")
    return int(s["width"]), int(s["height"]), fps


def frames(path, fps, first, count, size):
    """Luma bytes of `count` frames starting at frame index `first`, scaled to size."""
    first = max(first, 0)
    # An accurate seek returns the first frame at or after the time; half a frame early lands on `first`.
    at = max((first - 0.5) / fps, 0.0)
    w, h = size
    # Passthrough: by default the rawvideo output repeats the first frame to fill the half frame before it.
    raw = run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.6f}", *SAFE_IN, "-i", film_input(path),
               "-map", "0:v:0", "-fps_mode", "passthrough", "-frames:v", str(count),
               "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"])
    n = w * h
    out = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    if not out:
        raise InputError(f"no frame at {first / fps:.3f} s in {path}")
    return out


def share_over(a, b, limit):
    return sum(1 for x, y in zip(a, b) if abs(x - y) > limit) / len(a)


def block_means(f, w, h):
    bw, bh = w // BLOCK, h // BLOCK
    sums = [0] * (bw * bh)
    for y in range(bh * BLOCK):
        row, base = f[y * w:y * w + bw * BLOCK], (y // BLOCK) * bw
        for bx in range(bw):
            sums[base + bx] += sum(row[bx * BLOCK:(bx + 1) * BLOCK])
    return [s / (BLOCK * BLOCK) for s in sums]


def picture_change(a, news, size):
    """Compare the old frame `a` with one new frame, or with the two new frames on either side of the wanted
    moment. Returns (what was measured, share that differs, limit). Each measure, pixels and block averages,
    takes the closest new frame; with two new frames, a moving picture may differ from both by as much as
    they differ from each other, so that is the limit when it is above CHANGED_SHARE."""
    worst = None
    for unit, conv, diff in (("pixels", lambda f: f, PIXEL_DIFF),
                             ("blocks", lambda f: block_means(f, *size), BLOCK_DIFF)):
        old, new = conv(a), [conv(b) for b in news]
        share = min(share_over(old, b, diff) for b in new)
        limit = max([CHANGED_SHARE] + [share_over(new[0], b, diff) for b in new[1:]])
        if worst is None or share - limit > worst[1] - worst[2]:
            worst = (unit, share, limit)
    return worst


def cue_map(data, shot_id):
    return {c["id"]: c["time"] for c in data["cues"] if c["shot"] == shot_id}


def compare(args):
    old, new = load_cues(args.old_cues), load_cues(args.new_cues)
    ow, oh, ofps = probe(args.old)
    _, _, nfps = probe(args.new)
    frame = max(1 / ofps, 1 / nfps)
    one_frame = frame + 4 * ROUNDING + EPS
    size = (CMP_WIDTH, max(2, round(CMP_WIDTH * oh / ow / 2) * 2))
    old_shots = {s["id"]: s for s in old["shots"]}
    new_shots = {s["id"]: s for s in new["shots"]}
    rows = []
    for s in sorted(new["shots"], key=lambda s: s["start"]):
        o = old_shots.get(s["id"])
        if o is None:
            rows.append({"id": s["id"], "verdict": "added", "new_start": s["start"]})
            continue
        shift = s["start"] - o["start"]
        length_change = (s["end"] - s["start"]) - (o["end"] - o["start"])
        oc, nc = cue_map(old, s["id"]), cue_map(new, s["id"])
        moved = []
        for cid in sorted(set(oc) | set(nc), key=lambda c: (oc.get(c, nc.get(c)) - o["start"], c)):
            if cid not in nc:
                moved.append({"id": cid, "change": "removed"})
            elif cid not in oc:
                moved.append({"id": cid, "change": "added"})
            else:
                d = (nc[cid] - s["start"]) - (oc[cid] - o["start"])
                if abs(d) > one_frame:
                    moved.append({"id": cid, "change": round(d, 3)})
        row = {"id": s["id"], "shift": round(shift, 3)}
        if abs(length_change) > one_frame or moved:
            row.update(verdict="retimed", length_change=round(length_change, 3), cues=moved)
        else:
            # The old frame at the shot's middle, and the new frame at the same place in the shot. A shift that
            # is not a whole number of frames puts that place between two new frames, and a moving picture
            # passes the old frame somewhere between them, so both are taken (see picture_change). Only frames
            # wholly inside the new shot are used: a render may round the shot's ends either way.
            k = int(math.floor((o["start"] + o["end"]) / 2 * ofps))
            p = (k / ofps + shift) * nfps
            if abs(p - round(p)) <= 2 * ROUNDING * nfps:
                picks = [round(p)]
            else:
                picks = [math.floor(p), math.floor(p) + 1]
            first = math.ceil((s["start"] - ROUNDING) * nfps)
            last = max(first, math.floor((s["end"] + ROUNDING) * nfps) - 1)
            picks = sorted({min(max(i, first), last) for i in picks})
            a = frames(args.old, ofps, k, 1, size)[0]
            unit, share, limit = picture_change(a, frames(args.new, nfps, picks[0], len(picks), size)[:len(picks)],
                                                size)
            row.update(verdict="same" if share <= limit else "picture changed", old_time=round(k / ofps, 3),
                       measure=unit, changed_share=round(share, 5), limit=round(limit, 5))
        rows.append(row)
    for o in sorted(old["shots"], key=lambda s: s["start"]):
        if o["id"] not in new_shots:
            rows.append({"id": o["id"], "verdict": "removed", "old_start": o["start"]})
    report = {"end": {"old": old["end"], "new": new["end"], "shift": round(new["end"] - old["end"], 3)},
              "frame": round(frame, 6), "shots": rows,
              "same": all(r["verdict"] == "same" for r in rows)}
    if args.json:
        print(shown(json.dumps(report, indent=2, ensure_ascii=False), keep="\n"))
    else:
        print(f"film end: old {old['end']:.3f}  new {new['end']:.3f}  shift {report['end']['shift']:+.3f}")
        for r in rows:
            line = f"shot {shown(r['id'])}: "
            if "shift" in r:
                line += f"shift {r['shift']:+.3f}  "
            line += r["verdict"]
            if r["verdict"] == "retimed":
                parts = []
                if abs(r["length_change"]) > one_frame or not r["cues"]:
                    parts.append(f"length {r['length_change']:+.3f}")
                for c in r["cues"]:
                    ch = c["change"]
                    parts.append(f"cue {shown(c['id'])} " + (ch if isinstance(ch, str) else f"{ch:+.3f}"))
                line += ": " + "; ".join(parts)
            elif r["verdict"] == "picture changed":
                line += (f": {r['changed_share']:.2%} of {r['measure']} differ at old {r['old_time']:.3f}"
                         f" (limit {r['limit']:.2%})")
            print(line)
    return 0 if report["same"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a film's cue file and compare two builds shot by shot.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("cues")
    m = sub.add_parser("compare")
    m.add_argument("--old", required=True)
    m.add_argument("--old-cues", required=True)
    m.add_argument("--new", required=True)
    m.add_argument("--new-cues", required=True)
    m.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "check":
            data = load_cues(args.cues)
            print(f"{args.cues}: valid, {len(data['shots'])} shots, {len(data['cues'])} cues, end {data['end']}")
            return 0
        return compare(args)
    except (InputError, OSError, ValueError, KeyError) as exc:
        print(f"buildcompare {args.cmd}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
