#!/usr/bin/env python3
"""Checks on the picture: light and colour in a still, colour tags and export of a film, the picture plan.

  frame   FILE... [--white-max PCT] [--black-max PCT] [--mask MASK [--colour '#RRGGBB'] [--contrast-min L]]
          clipped white and crushed black; with a mask (white on black, one FILE) both are measured on the
          subject, and so are its colour against its sheet and its lightness against the ground around it
  file    VIDEO
          colour tags of the finished file: missing, contradictory or full range
  patch   --write PATCH.png [--size WxH]
          a picture of known colours, to put through the film's own export
  patch   --compare EXPORTED [--at SECONDS]
          the exported patch (video or still) against the colours that went in; in a video a colour tag that is
          missing, or that this script cannot decode, leaves no colour CLEAN
  plan    SPEC.md [--scenes s1,s2]
          the picture plan: a missing scene, an empty cell, a change without a reason

One line per check: FOUND, CLEAN or NOT CHECKED, with the number and the threshold. What a check lacks makes it
NOT CHECKED, never CLEAN.
Exit: 0 nothing found, 1 any FOUND, 2 usage, unreadable or invalid input.
Reads its input only; only `patch --write` writes, and only a new file of exactly the name given.
Control characters in a file or a file name are printed as spaces.
"""
import argparse
import json
import math
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import filmdocs  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "scripts"))
from reference import SAFE_IN, RefError as InputError, ffmpeg, film_input, media_in, run  # noqa: E402

FOUND, CLEAN, NOT_CHECKED = "FOUND", "CLEAN", "NOT CHECKED"
WIDTH = 540  # stills are measured at this width at most: about phone size
WHITE = 253  # every channel at or above: pure white came back as 253 from the H.264 files measured
BLACK = 2  # every channel at or below
COLOUR_MAX = 3.0  # shift in a*b* at equal lightness; how it was measured: references/picture.md
PATCH_MAX = 2.0  # CIE76 difference of a patch cell after the export; measured in references/picture.md
RING = (4, 16)  # the ground: pixels this far outside the mask
MIN_PIXELS = 50
MIN_LIGHT = 0.02  # linear light under which a pixel's colour is noise

PATCH = [(255, 255, 255), (0, 0, 0), (128, 128, 128), (224, 172, 140), (220, 40, 40), (0, 150, 80),
         (40, 70, 200), (250, 180, 20), (140, 70, 200), (120, 225, 205)]
PATCH_COLS, PATCH_ROWS = 2, 5

# One system each: primaries, the transfers that go with them, the matrices that go with them.
SYSTEMS = {
    "bt709": ({"bt709", "iec61966-2-1"}, {"bt709"}),
    "smpte170m": ({"smpte170m", "bt709"}, {"smpte170m", "bt470bg"}),
    "bt470bg": ({"bt470bg", "gamma28", "smpte170m", "bt709"}, {"bt470bg", "smpte170m"}),
    "bt2020": ({"bt2020-10", "bt2020-12", "smpte2084", "arib-std-b67"}, {"bt2020nc", "bt2020c", "ictcp"}),
}
DECODED = ("bt709", {"bt709", "iec61966-2-1"})  # primaries and transfers whose values `patch` can compare as sRGB
RGB = ("rgb", "bgr", "gbr")  # how the name of an RGB pixel format begins
MATRICES = {"bt709": "bt709", "smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020"}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
BLANK = {"", "-", "–", "—", "?", "...", "…", "tbd", "todo", "n/a"}
UNCHANGED = re.compile(r"^(same(?!.*\bbut\b)|nothing|none|no change|unchanged|first|opening(?=\W*$|\s+(scene|shot)\b)"
                       r"|như|không|cảnh đầu)\b", re.I)
REASON = re.compile(r"[,;:(–—]\s*\S|\s-\s|\b(because|since|so|as|for|to|when|vì|do|để|nên|khi)\s+\S", re.I)


def plain(text):
    """Text from a file or a file name, safe to print on one line."""
    return CONTROL.sub(" ", str(text))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error(plain(message))


def read_picture(path, at=None, filters=f"scale=w='min({WIDTH},iw)':h=-1:flags=area"):
    """(width, height, rgb bytes) of a still, or of the frame of a video at a time."""
    seek = [] if at is None else ["-ss", f"{at:.3f}"]
    out, _ = ffmpeg("-v", "error", *seek, *media_in(path), "-frames:v", "1", "-vf", filters + ",format=rgb24",
                    "-f", "image2pipe", "-c:v", "ppm", "-", binary=True)
    head = re.match(rb"P6\s(\d+) (\d+)\s255\s", out)
    if not head:
        raise InputError(f"{path}: no picture could be read" + ("" if at is None else f" at {at:g} s"))
    return int(head[1]), int(head[2]), out[head.end():]


def linear(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


LINEAR = [linear(i) for i in range(256)]


def lab(rgb, light=None):
    """CIE L*a*b* (D65) of an sRGB colour. With `light`, the colour is first brought to that linear luminance,
    as if more or less of the same light fell on it, so that shading alone changes nothing."""
    r, g, b = (LINEAR[c] for c in rgb)
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    k = 1 if light is None else light / y
    white = (0.4124 + 0.3576 + 0.1805, 1.0, 0.0193 + 0.1192 + 0.9505)
    xyz = (0.4124 * r + 0.3576 * g + 0.1805 * b, y, 0.0193 * r + 0.1192 * g + 0.9505 * b)
    fx, fy, fz = ((t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116)
                  for t in (k * v / w for v, w in zip(xyz, white)))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def luminance(rgb):
    return sum(w * LINEAR[c] for w, c in zip((0.2126, 0.7152, 0.0722), rgb))


def hex_colour(text):
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a colour such as #F4F1EA")
    return tuple(int(text.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


def number(low, high):
    def read(text):
        try:
            v = float(text)
        except ValueError:
            v = math.nan
        if not low <= v <= high:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number from {low:g} to {high:g}")
        return v
    return read


def subject_and_ground(path, w, h):
    """Pixel indexes in the mask, and in a ring around it."""
    mw, mh, raw = read_picture(path)
    if abs(mw * h - mh * w) > 2 * max(w, mw):
        raise InputError(f"mask {path}: its shape is {mw}x{mh}, the frame's is {w}x{h}")
    inside = [raw[3 * ((y * mh // h) * mw + x * mw // w)] >= 128 for y in range(h) for x in range(w)]
    subject = [i for i, v in enumerate(inside) if v]
    distance = dict.fromkeys(subject, 0)
    edge, ground = subject, []
    for d in range(1, RING[1] + 1):
        step = []
        for i in edge:
            x = i % w
            for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, i >= w), (i + w, i + w < w * h)):
                if ok and j not in distance:
                    distance[j] = d
                    step.append(j)
        if d >= RING[0]:
            ground += step
        edge = step
    return subject, ground


def limit(name, share, most, what):
    if most is None:
        return NOT_CHECKED, name, f"{share:.2f} % of {what}; no limit given, and none is built in"
    return (FOUND if share > most else CLEAN), name, f"{share:.2f} % of {what} (at most {most:g} %)"


def check_frame(path, args):
    w, h, raw = read_picture(path)
    pixels = [tuple(raw[i:i + 3]) for i in range(0, 3 * w * h, 3)]
    subject, ground, what = range(w * h), [], "the frame"
    if args.mask:
        subject, ground = subject_and_ground(args.mask, w, h)
        what = "the subject"
        if len(subject) < MIN_PIXELS:
            raise InputError(f"mask {args.mask}: it marks {len(subject)} pixels at {w}x{h}; the subject must be white")
    mine = [pixels[i] for i in subject]
    res = [limit("clipped white", 100 * sum(min(p) >= WHITE for p in mine) / len(mine), args.white_max, what),
           limit("crushed black", 100 * sum(max(p) <= BLACK for p in mine) / len(mine), args.black_max, what)]

    lit = [p for p in mine if luminance(p) >= MIN_LIGHT]
    if not args.mask or not args.colour:
        lacks = " and ".join(n for n, v in (("--mask", args.mask), ("--colour", args.colour)) if not v)
        res.append((NOT_CHECKED, "subject colour", f"needs {lacks}"))
    elif luminance(args.colour) < MIN_LIGHT or len(lit) < MIN_PIXELS:
        res.append((NOT_CHECKED, "subject colour", "too dark to tell its colour"))
    else:
        light = luminance(args.colour)
        _, a0, b0 = lab(args.colour)
        ab = [lab(p, light)[1:] for p in lit]
        a, b = (statistics.median(v[k] for v in ab) for k in (0, 1))
        # Each pixel's own shift, so that two opposite tints on one subject do not cancel out.
        shift = statistics.median(math.hypot(v[0] - a0, v[1] - b0) for v in ab)
        res.append((FOUND if shift > COLOUR_MAX else CLEAN, "subject colour",
                    f"shifted by {shift:.1f} from its sheet, mostly a* {a - a0:+.1f}, b* {b - b0:+.1f} (at most {COLOUR_MAX:g})"))

    if not args.mask:
        res.append((NOT_CHECKED, "subject on ground", "needs --mask"))
    elif len(ground) < MIN_PIXELS:
        res.append((NOT_CHECKED, "subject on ground", "no ground is seen around the subject"))
    else:
        mid = [statistics.median(lab(p)[0] for p in part) for part in (mine, [pixels[i] for i in ground])]
        text = f"L* {mid[0]:.1f} on {mid[1]:.1f}, {abs(mid[0] - mid[1]):.1f} apart"
        if args.contrast_min is None:
            res.append((NOT_CHECKED, "subject on ground", text + "; no limit given, and none is built in"))
        else:
            res.append((FOUND if abs(mid[0] - mid[1]) < args.contrast_min else CLEAN, "subject on ground",
                        text + f" (at least {args.contrast_min:g})"))
    res.append((NOT_CHECKED, "contact, light side", "no script reads them; the reviewer looks"))
    return res


def video_stream(path):
    out, _ = run(["ffprobe", "-v", "error", *SAFE_IN, "-select_streams", "v:0", "-show_entries",
                  "stream=pix_fmt,color_primaries,color_transfer,color_space,color_range", "-of", "json",
                  film_input(path)])
    streams = json.loads(out).get("streams")
    if not streams:
        raise InputError(f"{path}: no video track")
    return streams[0]


def colour_tags(v):
    """The four colour tags of a video stream, None for one that is missing."""
    tags = {name: v.get(key) for name, key in (("primaries", "color_primaries"), ("transfer", "color_transfer"),
                                              ("matrix", "color_space"), ("range", "color_range"))}
    return {k: None if t in (None, "unknown", "unspecified", "reserved") else t for k, t in tags.items()}


def check_file(path):
    v = video_stream(path)
    tags = colour_tags(v)
    missing = [k for k, t in tags.items() if t is None]
    shown = ", ".join(f"{k} {t or 'missing'}" for k, t in tags.items())
    res = [(FOUND if missing else CLEAN, "colour tags", f"{shown} (all four asked)")]

    p, t, m = tags["primaries"], tags["transfer"], tags["matrix"]
    if None in (p, t, m):
        res.append((NOT_CHECKED, "one colour system", "a tag is missing"))
    elif p not in SYSTEMS:
        res.append((NOT_CHECKED, "one colour system", f"primaries {p} are not in this script's list"))
    else:
        ok = t in SYSTEMS[p][0] and (m in SYSTEMS[p][1] or m == "gbr")
        res.append((CLEAN if ok else FOUND, "one colour system", f"{p} / {t} / {m} (asked: one system)"))

    if tags["range"] is None:
        res.append((NOT_CHECKED, "limited range", "the range tag is missing"))
    elif m == "gbr" or v.get("pix_fmt", "").startswith(RGB):
        res.append((NOT_CHECKED, "limited range", "an RGB file has no limited range to ask for"))
    else:
        res.append((CLEAN if tags["range"] == "tv" else FOUND, "limited range", f"{tags['range']} (asked: tv)"))
    return res


def write_patch(path, size):
    m = re.fullmatch(r"(\d+)x(\d+)", size)
    w, h = (int(m[1]), int(m[2])) if m else (0, 0)
    if not (64 <= w <= 8192 and 64 <= h <= 8192):
        raise InputError(f"--size {size}: give WIDTHxHEIGHT, each from 64 to 8192")
    if not path.lower().endswith(".png"):
        raise InputError(f"--write {path}: the patch is a .png file")
    if os.path.lexists(path):
        raise InputError(f"--write {path}: it exists already; choose a new name")
    xs = [w * c // PATCH_COLS for c in range(PATCH_COLS + 1)]
    ys = [h * r // PATCH_ROWS for r in range(PATCH_ROWS + 1)]
    boxes = [f"drawbox=x={xs[i % PATCH_COLS]}:y={ys[i // PATCH_COLS]}:w={xs[i % PATCH_COLS + 1] - xs[i % PATCH_COLS]}"
             f":h={ys[i // PATCH_COLS + 1] - ys[i // PATCH_COLS]}:color=0x{bytes(rgb).hex()}:t=fill"
             for i, rgb in enumerate(PATCH)]
    # -update 1: the name is taken as it stands; without it ffmpeg turns %02d into a number.
    ffmpeg("-v", "error", "-n", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:d=1,format=gbrp",
           "-frames:v", "1", "-vf", ",".join(boxes) + ",format=rgb24", "-update", "1", "file:" + path)


def compare_patch(path, at):
    """The middle of every cell, decoded the way the file's own tags ask (BT.709, limited, where one is missing).
    A film's cell is CLEAN only when all its tags are there and this script can decode them."""
    film_input(path)  # refuses a pipe or a device before it is opened
    with open(path, "rb") as f:
        head = f.read(12)
    still = head.startswith((b"\x89PNG", b"\xff\xd8\xff", b"BM")) or (head[:4] == b"RIFF" and head[8:] == b"WEBP")
    scale = "scale=w=200:h=500:flags=area+accurate_rnd+full_chroma_int"
    missing, undecoded = [], []
    if not still:
        v = video_stream(path)
        tags = colour_tags(v)
        matrix = tags["matrix"]
        missing = [k for k, t in tags.items() if t is None and not (k == "range" and matrix == "gbr")]
        if tags["primaries"] not in (None, DECODED[0]):
            undecoded.append(f"primaries {tags['primaries']}")
        if tags["transfer"] not in (None, *DECODED[1]):
            undecoded.append(f"transfer {tags['transfer']}")
        if matrix == "gbr":
            if not v.get("pix_fmt", "").startswith(RGB):
                undecoded.append(f"matrix gbr on {v.get('pix_fmt')} pixels")
        else:
            if matrix not in (None, *MATRICES):
                raise InputError(f"{path}: this script cannot decode the matrix {matrix}")
            scale += (f":in_color_matrix={MATRICES.get(matrix, 'bt709')}"
                      f":in_range={'pc' if tags['range'] == 'pc' else 'tv'}")
    w, h, raw = read_picture(path, None if still else at, scale)
    if undecoded:
        return [(NOT_CHECKED, f"#{bytes(want).hex()}", f"this script cannot decode {', '.join(undecoded)}")
                for want in PATCH]
    res = []
    for i, want in enumerate(PATCH):
        cx, cy = (2 * (i % PATCH_COLS) + 1) * w // (2 * PATCH_COLS), (2 * (i // PATCH_COLS) + 1) * h // (2 * PATCH_ROWS)
        cell = [tuple(raw[3 * (y * w + x):3 * (y * w + x) + 3])
                for y in range(cy - 15, cy + 15) for x in range(cx - 15, cx + 15)]
        got = tuple(round(statistics.fmean(p[k] for p in cell)) for k in range(3))
        d = math.dist(lab(want), lab(got))
        res.append((FOUND if d > PATCH_MAX else NOT_CHECKED if missing else CLEAN, f"#{bytes(want).hex()}",
                    f"came back as #{bytes(got).hex()}, {d:.1f} apart (at most {PATCH_MAX:g})"
                    + (f"; read as BT.709, limited, where a tag is missing: {', '.join(missing)}" if missing else "")))
    return res


def picture_plan(text):
    """The table under '### Picture plan' in '## Look', or None."""
    for look in filmdocs.sections(text):
        if look["level"] == 2 and look["title"].lower().startswith("look"):
            for part in filmdocs.sections(look["text"]):
                if part["title"].lower().startswith("picture plan"):
                    return filmdocs.find_table(part["text"], "Scene", ["Purpose", "Changed"])
    return None


def check_plan(path, scenes):
    spec = filmdocs.document(os.path.dirname(path) or ".", os.path.basename(path))
    if os.path.exists(spec) and not os.path.isfile(spec):
        raise InputError(f"{path}: not a regular file")
    table = picture_plan(filmdocs.read(spec))
    if table is None:
        return [(NOT_CHECKED, "picture plan", "no table with the first column 'Scene' under '## Look', '### Picture plan'")]
    first, rows = table["headers"][0], table["rows"]
    name = lambda row: row[first].replace("`", "").strip()  # noqa: E731
    res = [(FOUND, "row", f"line {e['line']} of the plan's section: {e['message']}") for e in table["errors"]]
    if not rows:
        return res + [(FOUND, "scenes", "the plan has no row")]

    have = {name(r).lower() for r in rows}
    if scenes is None:
        res.append((NOT_CHECKED, "scenes", f"{len(rows)} rows; give --scenes to find a missing one"))
    else:
        gone = [s for s in scenes if s.lower() not in have]
        res.append((FOUND, "scenes", "no row for " + ", ".join(gone)) if gone
                   else (CLEAN, "scenes", f"all {len(scenes)} scenes have a row"))

    empty = [f"{name(r) or 'a row without a name'}: {h}" for r in rows for h in table["headers"]
             if r[h].strip().lower() in BLANK]
    res += [(FOUND, "empty cell", e) for e in empty] or [(CLEAN, "empty cells", "0")]

    column = filmdocs.column(table["headers"], "Changed")
    if column is None:
        return res + [(NOT_CHECKED, "changes", "the plan has no column 'Changed …'")]
    bare = [r for r in rows if r[column].strip().lower() not in BLANK
            and not UNCHANGED.match(r[column].strip()) and not REASON.search(r[column])]
    res += [(FOUND, "change without a reason", f"{name(r)}: {r[column]}") for r in bare] or \
           [(CLEAN, "changes", "every change that is written has a reason")]
    return res


def main(argv=None):
    ap = Parser(description="Check light and colour in a still, a film's colour tags and export, and the picture plan.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("frame")
    p.add_argument("files", nargs="+", metavar="FILE")
    p.add_argument("--mask", help="a picture of the same shape: the subject white, the rest black")
    p.add_argument("--colour", type=hex_colour, help="the subject's own colour, from its sheet")
    p.add_argument("--white-max", type=number(0, 100), help="largest share of clipped white, in %%")
    p.add_argument("--black-max", type=number(0, 100), help="largest share of crushed black, in %%")
    p.add_argument("--contrast-min", type=number(0, 100), help="smallest step in L* between subject and ground")
    p = sub.add_parser("file")
    p.add_argument("video")
    p = sub.add_parser("patch")
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--write", metavar="PATCH.png")
    what.add_argument("--compare", metavar="EXPORTED")
    p.add_argument("--size", default="1080x1920")
    p.add_argument("--at", type=number(0, 1e6), default=0.0, help="the time of the patch in a video, in seconds")
    p = sub.add_parser("plan")
    p.add_argument("spec")
    p.add_argument("--scenes", help="the film's scenes, separated by commas")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "frame":
            if args.mask and len(args.files) > 1:
                raise InputError("--mask belongs to one frame; give one FILE")
            groups = [(f, check_frame(f, args)) for f in args.files]
        elif args.cmd == "file":
            groups = [(args.video, check_file(args.video))]
        elif args.cmd == "patch" and args.write:
            write_patch(args.write, args.size)
            print(f"wrote {plain(args.write)}; put it through the film's own export, then run patch --compare")
            return 0
        elif args.cmd == "patch":
            groups = [(args.compare, compare_patch(args.compare, args.at))]
        else:
            scenes = None if args.scenes is None else [s.strip() for s in args.scenes.split(",") if s.strip()]
            groups = [(args.spec, check_plan(args.spec, scenes or None))]
    except (InputError, OSError, ValueError) as exc:
        print(f"picturecheck: {plain(exc)}", file=sys.stderr)
        return 2
    for path, res in groups:
        if len(groups) > 1:
            print(plain(path))
        for verdict, name, text in res:
            print(f"{verdict:<12} {name}: {plain(text)}")
    return 1 if any(v == FOUND for _, res in groups for v, *_ in res) else 0


if __name__ == "__main__":
    sys.exit(main())
