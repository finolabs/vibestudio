#!/usr/bin/env python3
"""Measure a finished film against a platform's row, for the video-review skill.

Usage:
  review.py measure --film FILE --platform ID --out DIR [--data DIR]
  review.py apply --film FILE --plan PLAN.json --out DIR [--compare T1,T2,...]

measure writes DIR/measure.json (format, picture, sound, the hook, and a check row for every value
outside the platform's row), plus cuts.json and contact sheets from reference.py overview.
It measures only: no judgement, no score. DIR must be new or hold nothing but review.json, which is kept.
apply runs the plan's operations in order on a copy and writes DIR/<name>-reviewed.mp4 and apply.json:
  {"operations": [{"cut": [[start, end], ...]}, {"loudness": {"lufs": X, "true_peak": Y}},
                  {"music": {"file": PATH, "gain_db": G, "duck": true}}, {"subtitles": {"file": SRT}}]}
cut keeps the ranges in the order given, so a reorder is a cut. Subtitles become a soft track: this
ffmpeg has no filter to burn text in, and must come last. Paths in the plan are relative to the
plan's folder and must stay inside it.
The film, music and subtitle files are untrusted input and are read through reference.py's hardened
input. The input file is never written; its SHA-256 is checked before and after.
Exit 0 done, 2 any error (one line).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import catalogue  # noqa: E402
import detect  # noqa: E402
import reference  # noqa: E402
from reference import AUDIO_IN, SAFE_IN, RefError, film_input, run  # noqa: E402

BLACK_YAVG = 16  # as film-qc's profile
FREEZE_S = 3.0
SILENCE_DB, SILENCE_S = -50, 1.0
SPEECH_DB = -40  # sound below this over the whole hook counts as no speech-level sound
HOOK_S = 3.0
LOUDNESS_TOL_LU = 1.0
ASPECT_TOL = 0.01
MAX_SRT_BYTES = 1_000_000
SRT_TIME = re.compile(r"^(\d{2}):([0-5]\d):([0-5]\d),(\d{3}) --> (\d{2}):([0-5]\d):([0-5]\d),(\d{3})$")
ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]
LRA = 11
DUCK = "threshold=0.05:ratio=8:attack=20:release=300"
NOT_BURNED = "subtitles were added as a soft track (mov_text), not burned in: this ffmpeg has no subtitles, ass or drawtext filter"


def load_platform(data_dir, pid):
    path = os.path.join(data_dir or catalogue.DATA_DIR, "platforms.json")
    try:
        doc = catalogue._read(path)
    except catalogue.UnreadableError as exc:
        raise RefError(str(exc)) from None
    problems = []
    rows = catalogue.check_platforms(doc, problems)
    if problems:
        raise RefError(f"{path}: {problems[0]}")
    for r in rows:
        if r["id"] == pid:
            return r
    raise RefError(f"--platform {pid}: not in {path}; known: {', '.join(r['id'] for r in rows)}")


def source_of(row, field):
    for s in row["sources"]:
        if field in s["fields"]:
            return s["url"]
    return None


def streams(src):
    out, _ = run(["ffprobe", "-v", "error", *SAFE_IN, "-show_entries", "stream=codec_type,avg_frame_rate",
                  "-of", "json", src])
    data = json.loads(out).get("streams", [])
    video = next((s for s in data if s.get("codec_type") == "video"), {})
    num, _, den = video.get("avg_frame_rate", "0/1").partition("/")
    fps = round(float(num) / float(den), 3) if den and float(den) else None
    return fps, any(s.get("codec_type") == "audio" for s in data)


def ratio(text):
    a, b = text.split(":")
    return float(a) / float(b)


def measure(film, pid, out, data_dir=None):
    row = load_platform(data_dir, pid)
    src = film_input(film)
    w, h, dur = reference.probe(src)
    fps, has_audio = streams(src)
    reference.overview(film, out, keep=("review.json",))  # the interview is written there first
    with open(os.path.join(out, "cuts.json"), encoding="utf-8") as f:
        cuts = json.load(f)["cuts"]

    first = detect.yavg(film, None, safe=True)
    bounds = [0.0, *cuts, dur]
    shots = [(round(a, 3), round(b, 3)) for a, b in zip(bounds, bounds[1:])]
    hold_limit = row["max_hold_s"]
    holds = [] if hold_limit is None else [s for s in shots if s[1] - s[0] > hold_limit]
    picture = {"first_frame_yavg": first, "black_first_frame": first <= BLACK_YAVG,
               "black_ranges": detect.blacks(film),
               "frozen": detect.freezes(film, 0.0, dur, FREEZE_S, safe=True),
               "holds_over_limit": holds}

    hook_end = min(HOOK_S, dur)
    if has_audio:
        silences = detect.silences(film, SILENCE_DB, SILENCE_S)
        sound = {"loudness": detect.loudness(film), "silences": [(a, dur if b is None else b) for a, b in silences],
                 "clipping_share": detect.clipping(film)}
        quiet = detect.silences(film, SPEECH_DB, hook_end - 0.05)
        speech = not any(a <= 0.05 and (b is None or b >= hook_end - 0.05) for a, b in quiet)
    else:
        sound, speech = None, False
    later = detect.yavg(film, max(0.0, hook_end - 0.1), safe=True)
    hook = {"seconds": hook_end, "scene_changes": len(detect.changes(film, 0.0, hook_end)),
            "speech_level_sound": speech, "luma_change": round(abs(later - first), 3)}

    checks = []

    def check(cid, field, where, measured, limit):
        checks.append({"id": cid, "where": where, "measured": measured, "limit": limit,
                       "source": source_of(row, field)})

    aspect = round(w / h, 4)
    if row["aspects"] is not None and not any(abs(aspect - ratio(a)) <= ASPECT_TOL * ratio(a) for a in row["aspects"]):
        check("aspect", "aspects", "whole film", f"{w}:{h}", row["aspects"])
    if row["max_length_s"] is not None and dur > row["max_length_s"]:
        check("length", "max_length_s", "whole film", round(dur, 3), row["max_length_s"])
    for a, b in holds:
        check("hold", "max_hold_s", [a, b], round(b - a, 3), hold_limit)
    if sound:
        lufs, peak = sound["loudness"]["integrated_lufs"], sound["loudness"]["true_peak_dbtp"]
        target = row["loudness_lufs"]
        if target is not None and (lufs is None or abs(lufs - target) > LOUDNESS_TOL_LU):
            check("loudness", "loudness_lufs", "whole film", lufs, f"{target} ±{LOUDNESS_TOL_LU:g}")
        if row["true_peak_dbtp"] is not None and peak is not None and peak > row["true_peak_dbtp"]:
            check("true-peak", "true_peak_dbtp", "whole film", peak, row["true_peak_dbtp"])

    result = {"film": os.path.abspath(film), "platform": row["id"],
              "format": {"width": w, "height": h, "aspect": aspect, "fps": fps, "duration_s": round(dur, 3),
                         "sound": has_audio},
              "picture": picture, "sound": sound, "hook": hook,
              "platform_row": {k: row[k] for k in catalogue.PLATFORM_VALUES}, "checks": checks}
    with open(os.path.join(out, "measure.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"measure: {len(checks)} checks outside the {row['id']} row -> {os.path.abspath(out)}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def srt_seconds(hh, mm, ss, ms):
    return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000


def check_srt(path):
    """Read an SRT as text and check it: numbered cues, HH:MM:SS,mmm times, start before end."""
    film_input(path)
    if os.path.getsize(path) > MAX_SRT_BYTES:
        raise RefError(f"subtitles {path}: larger than {MAX_SRT_BYTES} bytes")
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read().replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError) as exc:
        raise RefError(f"subtitles {path}: cannot read as UTF-8 text: {exc}") from None
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    if not blocks:
        raise RefError(f"subtitles {path}: no cues")
    for n, block in enumerate(blocks, 1):
        lines = block.split("\n")
        if len(lines) < 3 or lines[0].strip() != str(n):
            raise RefError(f"subtitles {path}: cue {n} must be its number, a time line and text")
        m = SRT_TIME.match(lines[1].strip())
        if not m:
            raise RefError(f"subtitles {path}: cue {n}: time line must be HH:MM:SS,mmm --> HH:MM:SS,mmm")
        if srt_seconds(*m.groups()[:4]) >= srt_seconds(*m.groups()[4:]):
            raise RefError(f"subtitles {path}: cue {n}: start must come before end")
    return len(blocks)


def check_music(path):
    src = film_input(path)
    out, _ = run(["ffprobe", "-v", "error", *AUDIO_IN, "-select_streams", "a:0", "-show_entries",
                  "stream=codec_type:format=duration", "-of", "json", src])
    try:
        data = json.loads(out)
        dur = float(data["format"]["duration"]) if data["streams"] else None
    except (ValueError, KeyError, TypeError):
        dur = None
    if dur is None:
        raise RefError(f"music {path}: no sound stream with a known duration")
    if dur > reference.MAX_DURATION_S:
        raise RefError(f"music {path}: lasts {dur:.0f} s; the limit is {reference.MAX_DURATION_S} s")
    return src


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def read_plan(plan_path, dur):
    """The plan's operations, checked, with file paths resolved against the plan's folder."""
    try:
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, ValueError) as exc:
        raise RefError(f"--plan {plan_path}: cannot read: {exc}") from None
    ops = plan.get("operations") if isinstance(plan, dict) else None
    if not isinstance(ops, list) or not ops:
        raise RefError("the plan needs a non-empty list 'operations'")
    base = os.path.dirname(os.path.abspath(plan_path))

    def inside(where, name):
        path = os.path.join(base, name)
        root = os.path.realpath(base)
        if os.path.isabs(name) or os.path.commonpath([root, os.path.realpath(path)]) != root:
            raise RefError(f"{where}: {name} must be a relative path inside the plan's folder")
        return path

    checked, length = [], dur
    for i, op in enumerate(ops):
        if not (isinstance(op, dict) and len(op) == 1):
            raise RefError(f"operation {i + 1}: must be one of cut, loudness, music, subtitles")
        (kind, arg), = op.items()
        where = f"operation {i + 1} ({kind})"
        if checked and checked[-1][0] == "subtitles":
            raise RefError(f"{where}: subtitles must come last; the other operations drop the subtitle track "
                           "and a cut would shift its times")
        if kind == "cut":
            if not (isinstance(arg, list) and arg and all(
                    isinstance(r, list) and len(r) == 2 and all(is_num(x) for x in r)
                    and 0 <= r[0] < r[1] <= length + 1e-6 for r in arg)):
                raise RefError(f"{where}: must list [start, end] ranges within 0 to {length:.3f} s")
            arg = [[float(a), float(b)] for a, b in arg]
            length = sum(b - a for a, b in arg)
        elif kind == "loudness":
            if not (isinstance(arg, dict) and set(arg) == {"lufs", "true_peak"} and is_num(arg["lufs"])
                    and -70 <= arg["lufs"] <= -5 and is_num(arg["true_peak"]) and -9 <= arg["true_peak"] <= 0):
                raise RefError(f"{where}: must be {{\"lufs\": -70 to -5, \"true_peak\": -9 to 0}}")
        elif kind == "music":
            if not (isinstance(arg, dict) and set(arg) == {"file", "gain_db", "duck"} and isinstance(arg["file"], str)
                    and is_num(arg["gain_db"]) and -60 <= arg["gain_db"] <= 12 and isinstance(arg["duck"], bool)):
                raise RefError(f"{where}: must be {{\"file\": path, \"gain_db\": -60 to 12, \"duck\": true|false}}")
            arg = dict(arg, file=inside(where, arg["file"]))
            check_music(arg["file"])
        elif kind == "subtitles":
            if not (isinstance(arg, dict) and set(arg) == {"file"} and isinstance(arg["file"], str)):
                raise RefError(f"{where}: must be {{\"file\": path to an .srt}}")
            arg = dict(arg, file=inside(where, arg["file"]))
            check_srt(arg["file"])
        else:
            raise RefError(f"operation {i + 1}: unknown operation {kind!r}")
        checked.append((kind, arg))
    return checked


def encode(*args):
    reference.ffmpeg("-y", *args)


def op_cut(src, dst, ranges, has_audio):
    parts, labels = [], ""
    for i, (a, b) in enumerate(ranges):
        parts.append(f"[0:v:0]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{i}]")
        labels += f"[v{i}]"
        if has_audio:
            parts.append(f"[0:a:0]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS[a{i}]")
            labels += f"[a{i}]"
    parts.append(f"{labels}concat=n={len(ranges)}:v=1:a={1 if has_audio else 0}[v]" + ("[a]" if has_audio else ""))
    maps = ["-map", "[v]"] + (["-map", "[a]"] if has_audio else [])
    encode(*SAFE_IN, "-i", src, "-filter_complex", ";".join(parts), *maps, *ENCODE, "file:" + dst)


def op_loudness(src, dst, target):
    i, tp = target["lufs"], target["true_peak"]
    _, err = reference.ffmpeg(*SAFE_IN, "-i", src, "-map", "0:a:0", "-af",
                              f"loudnorm=I={i}:TP={tp}:LRA={LRA}:print_format=json", "-f", "null", "-")
    # Only loudnorm's own block: the film's metadata is printed to stderr too and may hold a forged object.
    starts = [m.end() for m in re.finditer(r"^\[Parsed_loudnorm_\d+ @ 0x[0-9a-f]+\]", err, re.M)]
    m = re.search(r"\{[^{}]*\}", err[starts[-1]:]) if starts else None
    try:
        k = json.loads(m.group(0))
        k = {key: str(k[key]) for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    except (AttributeError, ValueError, KeyError, TypeError):
        raise RefError("loudnorm gave no measurement") from None
    bad = [key for key, v in k.items() if not re.fullmatch(r"-?(\d+(\.\d+)?|inf)", v)]
    if bad:
        raise RefError(f"loudnorm gave an unreadable measurement for {', '.join(bad)}")
    if k["input_i"] == "-inf":
        raise RefError("the film's sound is silent (loudness -inf LUFS), so it cannot be levelled")
    af =(f"loudnorm=I={i}:TP={tp}:LRA={LRA}:measured_I={k['input_i']}:measured_TP={k['input_tp']}:"
          f"measured_LRA={k['input_lra']}:measured_thresh={k['input_thresh']}:offset={k['target_offset']}:"
          "linear=true,aresample=48000")
    encode(*SAFE_IN, "-i", src, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy", "-af", af,
           "-c:a", "aac", "-b:a", "192k", "file:" + dst)


def op_music(src, dst, music, has_audio, dur):
    m = f"[1:a:0]volume={music['gain_db']}dB[m]"
    if not has_audio:
        graph = f"{m};[m]atrim=0:{dur:.3f}[a]"
    elif music["duck"]:
        graph = (f"{m};[0:a:0]asplit=2[sc][main];[m][sc]sidechaincompress={DUCK}[md];"
                 "[main][md]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        graph = f"{m};[0:a:0][m]amix=inputs=2:duration=first:normalize=0[a]"
    encode(*SAFE_IN, "-i", src, *AUDIO_IN, "-i", film_input(music["file"]), "-filter_complex", graph,
           "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "file:" + dst)


def op_subtitles(src, dst, srt, has_audio):
    maps = ["-map", "0:v:0"] + (["-map", "0:a:0"] if has_audio else []) + ["-map", "1:s:0"]
    encode(*SAFE_IN, "-i", src, "-protocol_whitelist", "file", "-format_whitelist", "srt", "-i", film_input(srt),
           *maps, "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text", "file:" + dst)


def map_time(t, cuts):
    """Where film time t plays after the cuts, or None if it was cut out."""
    for ranges in cuts:
        offset, found = 0.0, None
        for a, b in ranges:
            if a <= t < b:
                found = offset + t - a
                break
            offset += b - a
        if found is None:
            return None
        t = found
    return round(t, 3)


def frame(src, at, dst):
    reference.ffmpeg("-y", *SAFE_IN, "-ss", f"{at:.3f}", "-i", src, "-map", "0:v:0", "-frames:v", "1",
                     "file:" + dst)


def apply(film, plan_path, out, compare=None):
    src = film_input(film)
    _, _, dur = reference.probe(src)
    _, has_audio = streams(src)
    ops = read_plan(plan_path, dur)
    if not has_audio and any(k == "loudness" for k, _ in ops):
        raise RefError("the plan levels loudness, but the film has no sound")
    times = []
    if compare:
        try:
            times = [float(x) for x in compare.split(",")]
        except ValueError:
            raise RefError("--compare must be seconds separated by commas") from None
        if not all(0 <= t < dur for t in times):
            raise RefError(f"--compare times must lie within the film (0 to {dur:.2f} s)")
    out = os.path.realpath(reference.out_dir(out))  # tempfile collapses a '..' that follows a linked folder
    before = sha256(film)
    name = os.path.splitext(os.path.basename(film))[0] + "-reviewed"
    output = os.path.join(out, name + ".mp4")
    notes, cuts, current, length = [], [], src, dur
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        for n, (kind, arg) in enumerate(ops, 1):
            dst = os.path.join(tmp, f"step-{n}.mp4")
            if kind == "cut":
                op_cut(current, dst, arg, has_audio)
                cuts.append(arg)
                length = sum(b - a for a, b in arg)
            elif kind == "loudness":
                op_loudness(current, dst, arg)
            elif kind == "music":
                op_music(current, dst, arg, has_audio, length)
                has_audio = True
            else:
                op_subtitles(current, dst, arg["file"], has_audio)
                shutil.copyfile(arg["file"], os.path.join(out, name + ".srt"))
                notes.append(NOT_BURNED)
                if cuts:
                    notes.append("the subtitle times were used as given; they must already match the cut film")
            current = "file:" + dst
        os.replace(current[len("file:"):], output)
    after = sha256(film)
    if after != before:
        raise RefError(f"the input changed while applying: SHA-256 {before} became {after}")

    rows = []
    if times:
        cdir = os.path.join(out, "compare")
        os.makedirs(cdir)
        for t in times:
            at = map_time(t, cuts)
            b = os.path.join(cdir, f"before-{t:09.3f}s.png")
            frame(src, t, b)
            row = {"time": t, "after_time": at, "before": b, "after": None}
            if at is not None:
                row["after"] = os.path.join(cdir, f"after-{t:09.3f}s.png")
                frame("file:" + output, at, row["after"])
            else:
                notes.append(f"{t:g} s was cut out, so it has no after frame")
            missing = [side for side in ("before", "after") if row[side] and not os.path.isfile(row[side])]
            for side in missing:
                row[side] = None
            if missing:
                row["note"] = f"ffmpeg wrote no {' or '.join(missing)} frame at this time (past the last frame)"
            rows.append(row)
    record = {"input": os.path.abspath(film), "output": output, "operations": [{k: a} for k, a in ops],
              "sha256_before": before, "sha256_after": after, "compare": rows, "notes": notes}
    with open(os.path.join(out, "apply.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    print(f"apply: {len(ops)} operations -> {output}")
    for note in notes:
        print(f"note: {note}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Measure a finished film, or apply cheap fixes to a copy.")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--film", required=True)
    m.add_argument("--platform", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--data")
    a = sub.add_parser("apply")
    a.add_argument("--film", required=True)
    a.add_argument("--plan", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--compare")
    args = p.parse_args(argv)
    try:
        if args.cmd == "measure":
            measure(args.film, args.platform, args.out, args.data)
        else:
            apply(args.film, args.plan, args.out, args.compare)
    except (RefError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
