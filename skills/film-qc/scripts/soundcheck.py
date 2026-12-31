#!/usr/bin/env python3
"""Check a film's sound register (FILM_DIR/sound.json) against its cue file, and its mix against both.

  register FILM_DIR --cues CUES.json [--final]
          a sounding cue with no sound, a sound tied to no such cue, a missing file, an empty source or licence,
          two ids alike; with --final, a sound that is not approved
  mix     FILM_DIR MIX --cues CUES.json [--effects STEM]
          MIX (the finished film or its sound): a silence longer than the limit, a shot far from the mix's own
          loudness, a mix that ends early; with STEM (the effects alone), a sounding cue where nothing starts

It does not judge whether a sound fits; a person listens.
One line per finding or check: FOUND, CLEAN or NOT CHECKED, with the film time and the number. What a check
lacks makes it NOT CHECKED, never CLEAN. The register and the measures are described in references/sound.md.
Exit: 0 nothing found, 1 any FOUND, 2 usage, unreadable or invalid input. Writes nothing.
"""
import array
import json
import math
import operator
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from buildcompare import is_finite, load_cues  # noqa: E402
from picturecheck import CLEAN, FOUND, NOT_CHECKED, Parser, plain  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "scripts"))
from reference import (AUDIO_IN, MAX_DURATION_S, RefError as InputError, ffmpeg, film_input, filter_log,  # noqa: E402
                       run)

KINDS = ("effect", "music", "ambience")
STATUSES = ("draft", "pending", "approved")
MARKS = ("enters", "grows", "settles")  # the cue ids a music sound may carry
NOTE = "This does not judge whether a sound fits; a person listens."
RATE = 48000
SILENT_DB = -60  # a sample below this counts as no sound
ABSOLUTE_GATE, RELATIVE_GATE = -70.0, 10.0  # LUFS and LU, the gating of ITU-R BS.1770
BLOCK_S, STEP_S = 0.4, 0.1  # ebur128's momentary block and how often it gives one
FRAME_S = 1 / 24  # "a frame" for a mix with no picture: the longest of the usual frames
STEM_RATE, HOP = 16000, 160  # the effects stem is read in 10 ms steps
BEFORE_S, AFTER_S = 0.1, 0.25  # a sound may start this long before or after its cue
RISE_DB, PAST_STEPS = 3.0, 10  # it must stand this far above the median of the 100 ms before it
FLOOR_DB = -120.0


def text_field(item, key, where, empty=False):
    v = item.get(key, "" if empty else None)
    if not isinstance(v, str) or not (empty or v.strip()):
        raise InputError(f"{where}: '{key}' must be {'text' if empty else 'a non-empty string'}")
    return v.strip()


def inside(film, name, where):
    """The path of a file the register names: relative, inside the film folder, no link on the way."""
    parts = name.replace("\\", "/").split("/")
    if os.path.isabs(name) or ".." in parts or "\0" in name:
        raise InputError(f"{where}: '{name}' is not a path inside the film folder")
    path = film
    for part in parts:
        path = os.path.join(path, part)
        if os.path.islink(path):
            raise InputError(f"{where}: '{name}' goes through a link")
    return path


def load_register(film):
    path = os.path.join(film, "sound.json")
    if os.path.islink(path):
        raise InputError(f"{path} is a link")
    if not os.path.lexists(path):
        raise InputError(f"{film}: no sound.json; this film has no sound register (see references/sound.md)")
    film_input(path)  # refuses a pipe or a folder before it is opened
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{path} is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not is_finite(data.get("version")):
        raise InputError(f"{path}: must be an object with a number 'version'")
    limits, sounds, quiet = data.get("limits", {}), data.get("sounds"), data.get("quiet", [])
    if not isinstance(limits, dict) or not isinstance(sounds, list) or not isinstance(quiet, list):
        raise InputError(f"{path}: 'limits' must be an object, 'sounds' and 'quiet' lists")
    for key in ("hole_s", "part_lu"):
        if key in limits and not (is_finite(limits[key]) and limits[key] > 0):
            raise InputError(f"{path}: limits.{key} must be a number above 0")
    for i, s in enumerate(sounds):
        where = f"{path}: sounds[{i}]"
        if not isinstance(s, dict):
            raise InputError(f"{where}: must be an object")
        for key in ("id", "file", "belongs_to"):
            text_field(s, key, where)
        s["source"], s["licence"] = (text_field(s, k, where, empty=True) for k in ("source", "licence"))
        for key, allowed in (("kind", KINDS), ("status", STATUSES)):
            if s.get(key) not in allowed:
                raise InputError(f"{where}: '{key}' must be one of {', '.join(allowed)}")
        if not isinstance(s.get("cues"), list) or not all(isinstance(c, str) for c in s["cues"]):
            raise InputError(f"{where}: 'cues' must be a list of cue ids")
        for key in MARKS:
            if key in s:
                text_field(s, key, where)
        if "gives_way_to" in s:
            text_field(s, "gives_way_to", where)
        if "level_db" in s and not is_finite(s["level_db"]):
            raise InputError(f"{where}: 'level_db' must be a number")
        s["path"] = inside(film, s["file"], where)
    for i, q in enumerate(quiet):
        where = f"{path}: quiet[{i}]"
        if not (isinstance(q, dict) and is_finite(q.get("from")) and is_finite(q.get("to")) and
                0 <= q["from"] < q["to"]):
            raise InputError(f"{where}: needs 'from' and 'to' in film seconds, 'from' first")
        text_field(q, "reason", where)
    return {"limits": limits, "sounds": sounds, "quiet": [(q["from"], q["to"]) for q in quiet]}


def load_film(args):
    register = load_register(args.film)
    film_input(args.cues)
    return register, load_cues(args.cues)


def named(s):
    """The cue ids a sound names, each once."""
    return list(dict.fromkeys(s["cues"] + [s[k] for k in MARKS if s["kind"] == "music" and k in s]))


def marked(cues):
    return any("sounds" in c for c in cues["cues"])


UNMARKED = (NOT_CHECKED, "sounding cues", "no cue in the cue file carries 'sounds'")


def check_register(register, cues, final):
    by_id = {c["id"]: c for c in cues["cues"]}
    sounds, res = register["sounds"], []

    def at(s):
        times = [f"{by_id[c]['time']:.3f}" for c in named(s) if c in by_id]
        return f"at {', '.join(times)} s" if times else "no film time (no cue)"

    alike = {}
    for s in sounds:
        alike.setdefault(s["id"], []).append(s)
    for i, same in alike.items():
        if len(same) > 1:
            where = "; ".join(map(at, same))
            res.append((FOUND, "two ids alike", f"'{i}' is the id of {len(same)} sounds, {where}"))
    for s in sounds:
        who = f"sound {s['id']}"
        for c in named(s):
            if c not in by_id:
                res.append((FOUND, who, f"names cue '{c}', which is not in the cue file (no film time)"))
            elif by_id[c].get("sounds") is False:
                res.append((FOUND, who, f"names cue '{c}' at {by_id[c]['time']:.3f} s, which has 'sounds': false"))
        if s["kind"] == "effect" and not s["cues"]:
            res.append((FOUND, who, "an effect with no cue (no film time)"))
        if not os.path.isfile(s["path"]):
            res.append((FOUND, who, f"file '{s['file']}' is missing, {at(s)}"))
        for key in ("source", "licence"):
            if not s[key]:
                res.append((FOUND, who, f"empty {key}, {at(s)}"))
        if s["status"] != "approved":
            res.append((FOUND if final else NOT_CHECKED, who,
                        f"approval: status is {s['status']}, {at(s)}" + ("" if final else "; --final asks for it")))
    if marked(cues):
        have = {c for s in sounds for c in named(s)}
        sounding = [c for c in cues["cues"] if c.get("sounds")]
        res += [(FOUND, "sounding cue", f"'{c['id']}' at {c['time']:.3f} s has no sound")
                for c in sounding if c["id"] not in have]
    else:
        res.append(UNMARKED)
    if not any(v == FOUND for v, *_ in res):
        res.append((CLEAN, "register", f"{len(sounds)} sounds against {len(cues['cues'])} cues, "
                                       f"0 to {cues['end']:.3f} s"))
    return res


def frame_length(path):
    """One frame of the picture in the mix, or FRAME_S when it has none."""
    out, _ = run(["ffprobe", "-v", "error", *AUDIO_IN, "-select_streams", "V:0", "-show_entries",
                  "stream=avg_frame_rate", "-of", "json", film_input(path)])
    for s in json.loads(out).get("streams") or []:
        num, _, den = s.get("avg_frame_rate", "0/0").partition("/")
        if float(num) > 0 and float(den or 1) > 0:
            return float(den or 1) / float(num)
    return FRAME_S


def sound_in(path):
    # A second past the limit is read, so that a longer file is seen to be longer and not cut to it.
    return [*AUDIO_IN, "-i", film_input(path), "-t", str(MAX_DURATION_S + 1), "-map", "0:a:0", "-vn"]


def within_limit(path, seconds):
    if seconds > MAX_DURATION_S:
        raise InputError(f"{path}: longer than the limit of {MAX_DURATION_S} s")


def measure(path, hole_s):
    """One pass over the mix: (seconds, [(start, end)] of silence, [(start, momentary LUFS)] of 400 ms blocks)."""
    chain = [f"aresample={RATE}:async=1:first_pts=0", "astats=measure_perchannel=none"]
    if hole_s:
        chain.append(f"silencedetect=n={SILENT_DB}dB:d={hole_s}")
    chain += ["ebur128=metadata=1:framelog=verbose", "ametadata=print:key=lavfi.r128.M:file=-"]
    out, err = ffmpeg("-v", "info", *sound_in(path), "-af", ",".join(chain), "-f", "null", "-")
    samples = re.search(r"Number of samples:\s*(\d+)", filter_log(err, "astats"))
    if not samples or not int(samples[1]):
        raise InputError(f"{path}: no sound could be read")
    length = int(samples[1]) / RATE
    within_limit(path, length)
    log = filter_log(err, "silencedetect")
    starts = [max(0.0, float(x)) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", log)]
    silences = [(a, ends[i] if i < len(ends) else length) for i, a in enumerate(starts)]
    # A value belongs to the 400 ms that end with its own 100 ms frame; the first three blocks are not full.
    blocks = [(float(t) + STEP_S - BLOCK_S, float(v))
              for t, v in re.findall(r"pts_time:(-?[\d.]+)\s*\nlavfi\.r128\.M=(-?[\d.]+)", out)]
    return length, silences, [(a, v) for a, v in blocks if a >= -1e-3]


def gated(values):
    """Integrated loudness of momentary blocks, or None when all are under the gate."""
    def mean(vs):
        return 10 * math.log10(sum(10 ** (v / 10) for v in vs) / len(vs))

    loud = [v for v in values if v > ABSOLUTE_GATE]
    if not loud:
        return None
    gate = mean(loud) - RELATIVE_GATE
    return mean([v for v in loud if v > gate])


def uncovered(start, end, quiet, slack):
    """The parts of start-end that no quiet span covers; a span reaches `slack` past its own ends."""
    parts = [(start, end)]
    for a, b in quiet:
        parts = [p for s, e in parts for p in ((s, min(e, a - slack)), (max(s, b + slack), e)) if p[1] > p[0]]
    # What a span does not reach is reported from the span's own edge, not from the slack's.
    edge = {b + slack: b for _, b in quiet}
    edge.update({a - slack: a for a, _ in quiet})
    return [(edge.get(s, s), edge.get(e, e)) for s, e in parts]


def levels(path):
    """Level in dBFS of each 10 ms of the effects stem, all channels together."""
    out, _ = ffmpeg("-v", "error", *sound_in(path), "-af", f"aresample={STEM_RATE}:async=1:first_pts=0", "-ac", "2",
                    "-f", "s16le", "-", binary=True)
    samples = array.array("h")
    samples.frombytes(out[:len(out) // 4 * 4])
    if sys.byteorder == "big":
        samples.byteswap()
    within_limit(path, len(samples) / 2 / STEM_RATE)
    res = []
    for i in range(0, len(samples), 2 * HOP):
        part = samples[i:i + 2 * HOP]
        power = sum(map(operator.mul, part, part)) / len(part) / 32768 ** 2
        res.append(10 * math.log10(power) if power > 10 ** (FLOOR_DB / 10) else FLOOR_DB)
    return res


def rise(steps, at):
    """The largest rise, in dB, of an audible step near `at` above the median of the 100 ms before it."""
    best = 0.0
    step = HOP / STEM_RATE
    for i in range(max(0, int((at - BEFORE_S) / step)), min(len(steps), int((at + AFTER_S) / step) + 1)):
        if steps[i] > SILENT_DB:
            past = sorted([FLOOR_DB] * max(0, PAST_STEPS - i) + steps[max(0, i - PAST_STEPS):i])
            best = max(best, steps[i] - max(SILENT_DB, (past[4] + past[5]) / 2))
    return best


def check_effects(register, cues, stem):
    if not marked(cues):
        return [UNMARKED]
    if stem is None:
        return [(NOT_CHECKED, "sounding cues", "needs --effects, the effects alone")]
    steps = levels(stem)
    sounding = [c for c in cues["cues"] if c.get("sounds")]
    res, looked = [], 0
    for c in sounding:
        kinds = {s["kind"] for s in register["sounds"] if c["id"] in named(s)}
        where = f"'{c['id']}' at {c['time']:.3f} s"
        if kinds and "effect" not in kinds:
            res.append((NOT_CHECKED, "sounding cue", f"{where} is named by {', '.join(sorted(kinds))} only, "
                                                     "which the effects stem does not hold"))
            continue
        looked += 1
        got = rise(steps, c["time"])
        if got < RISE_DB:
            res.append((FOUND, "sounding cue", f"{where}: nothing starts from {max(0, c['time'] - BEFORE_S):.3f} to "
                                               f"{c['time'] + AFTER_S:.3f} s; the level rises {got:.1f} dB "
                                               f"(at least {RISE_DB:g})"))
    if not looked:
        res.append((NOT_CHECKED, "sounding cues", f"none looked at, 0 to {cues['end']:.3f} s"))
    elif not any(v == FOUND for v, *_ in res):
        res.append((CLEAN, "sounding cues", f"a sound starts at each of {looked} looked at, 0 to {cues['end']:.3f} s"))
    return res


def check_mix(register, cues, mix, stem):
    hole_s, part_lu = (register["limits"].get(k) for k in ("hole_s", "part_lu"))
    quiet, end, res = register["quiet"], cues["end"], []
    frame = frame_length(mix)
    length, silences, blocks = measure(mix, hole_s)
    over = f"0 to {length:.3f} s"

    short = end - length
    res.append((FOUND if short > frame + 1e-3 else CLEAN, "length",
                f"the mix ends at {length:.3f} s, the film at {end:.3f} s: {max(0, short):.3f} s short "
                f"(at most a frame, {frame:.3f} s)"))

    if hole_s is None:
        res.append((NOT_CHECKED, "holes", f"{over}: limits.hole_s is not given"))
    else:
        holes = [p for a, b in silences for p in uncovered(a, b, quiet, frame) if p[1] - p[0] > hole_s]
        res += [(FOUND, "hole", f"{a:.3f}-{b:.3f} s: {b - a:.2f} s with no sound (at most {hole_s:g} s)")
                for a, b in holes] or \
               [(CLEAN, "holes", f"{over}: no undeclared silence longer than {hole_s:g} s")]

    whole = gated([v for _, v in blocks])
    if part_lu is None:
        res.append((NOT_CHECKED, "parts", f"{over}: limits.part_lu is not given"))
    elif whole is None:
        res.append((NOT_CHECKED, "parts", f"{over}: the whole mix is under {ABSOLUTE_GATE:g} LUFS"))
    else:
        parts, read = [], 0
        for s in sorted(cues["shots"], key=lambda s: s["start"]):
            a, b = s["start"], s["end"]
            where = f"shot {s['id']}"
            span = f"{a:.3f}-{b:.3f} s"
            if not uncovered(a, b, quiet, frame):
                continue
            mine = [v for t, v in blocks if t >= a - 1e-3 and t + BLOCK_S <= b + 1e-3]
            if not mine:
                parts.append((NOT_CHECKED, where, f"{span}: {max(0, min(b, length) - a):.2f} s of sound is too short "
                                                  "for a loudness reading"))
                continue
            read += 1
            own = gated(mine)
            if own is None:
                parts.append((FOUND, where, f"{span}: under {ABSOLUTE_GATE:g} LUFS, the mix is {whole:.1f} LUFS"))
            elif abs(own - whole) > part_lu:
                parts.append((FOUND, where, f"{span}: {own:.1f} LUFS, {abs(own - whole):.1f} LU "
                                            f"{'under' if own < whole else 'over'} the mix's {whole:.1f} "
                                            f"(at most {part_lu:g})"))
        if not read:
            parts.append((NOT_CHECKED, "parts", f"{over}: 0 shots read"))
        elif not any(v == FOUND for v, *_ in parts):
            parts.append((CLEAN, "parts", f"{over}: {read} shots read, each within {part_lu:g} LU of the mix's "
                                          f"{whole:.1f} LUFS"))
        res += parts
    return res + check_effects(register, cues, stem)


def main(argv=None):
    ap = Parser(description="Check a film's sound register and mix against its cue file. " + NOTE)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("register")
    m = sub.add_parser("mix")
    for p in (r, m):
        p.add_argument("film", metavar="FILM_DIR")
    m.add_argument("mix", metavar="MIX", help="the finished film or its sound")
    for p in (r, m):
        p.add_argument("--cues", required=True)
    r.add_argument("--final", action="store_true", help="every sound must be approved")
    m.add_argument("--effects", metavar="STEM", help="the effects alone")
    args = ap.parse_args(argv)
    try:
        register, cues = load_film(args)
        if args.cmd == "register":
            res = check_register(register, cues, args.final)
        else:
            res = check_mix(register, cues, args.mix, args.effects)
        out = "\n".join([*(f"{verdict:<12} {plain(name)}: {plain(text)}" for verdict, name, text in res), NOTE])
        out.encode("utf-8")  # a lone surrogate from a JSON file stops here, before half a report is out
    except (InputError, OSError, ValueError, RecursionError) as exc:
        print(f"soundcheck: {plain(exc)}", file=sys.stderr)
        return 2
    print(out)
    return 1 if any(v == FOUND for v, *_ in res) else 0


if __name__ == "__main__":
    sys.exit(main())
