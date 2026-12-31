#!/usr/bin/env python3
"""Read voice candidates for one speaker, measure them, and read a short scene turn by turn.

Usage:
  audition.py run --plan P --out DIR --key-file F --key-name N [--paid]
  audition.py measure --dir DIR/<speaker> [--against DIR2/<speaker2>]
  audition.py scene --plan S --out DIR --key-file F --key-name N [--paid]

run writes DIR/<speaker>/<letter>.mp3 and <letter>.json (voice, model, direction, usage, cost).
A call that was answered but gave no sample keeps its cost in <name>-stopped-<n>.json.
It never overwrites a sample and resumes where a refused run stopped. A paid call needs both
"paid_agreed": true in the plan and --paid for the key; a refused free call stops the run.
measure gives flags, not scores. Exit 0 done, 2 bad usage or error, 3 refused (quota or cap).
"""
import argparse
import base64
import datetime
import json
import math
import operator
import os
import re
import statistics
import subprocess
import sys
import tempfile

import gemini
import voice_take

TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PCM_RATE, PCM_BYTES = 24000, 2  # what the TTS answer holds: base64 PCM, 24 kHz, mono, 16-bit
GAP_S = 0.3
PRICE_MODEL = "gemini-3.8-flash-tts"  # every candidate is estimated at this model's output price
TOKENS_PER_10S = 250  # audio tokens the provider counts for 10 s of speech
PLANNING_WPS = 2.0  # slow reading speed, to over-estimate a call's length before making it
PITCH_RATE = 8000
FRAME_S = 0.04
PITCH_MIN, PITCH_MAX = 70.0, 500.0
VOICING_ENERGY = 0.1  # a frame is voiced above this share of the loudest frame's RMS ...
VOICING_PERIODICITY = 0.5  # ... and with a normalised autocorrelation peak above this
TIMEOUT_S = 600
SPEAKER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LETTER_RE = re.compile(r"^[A-Z]$")
NO_AUDIO = "the TTS answer holds no audio"
FLAG_NOTE = "These are flags for a listener, not scores. Listening decides."


class UsageError(Exception):
    pass


class Refused(Exception):
    pass


# ---- plans


def _text(v):
    return isinstance(v, str) and v.strip() != ""


def _read_json(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise UsageError(f"{what} {path}: cannot read as JSON: {exc}") from None


def _amount(v):
    """A finite number >= 0. JSON as Python reads it also holds NaN, Infinity and integers too large for a float."""
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
    except OverflowError:
        return False


def _money(plan, where):
    cap, agreed = plan.get("film_cap_usd"), plan.get("paid_agreed")
    if not _amount(cap):
        raise UsageError(f"{where}: 'film_cap_usd' must be a finite number >= 0")
    if not isinstance(agreed, bool):
        raise UsageError(f"{where}: 'paid_agreed' must be true or false")


def _reading(item, where, fields):
    """Every reading names voice, model and direction; there is no default for any of them."""
    if not isinstance(item, dict):
        raise UsageError(f"{where}: must be an object")
    for k in fields:
        if not _text(item.get(k)):
            raise UsageError(f"{where}: '{k}' is missing; every reading names its own {', '.join(fields)}")


def check_plan(plan, where="plan"):
    if not isinstance(plan, dict):
        raise UsageError(f"{where}: must be a JSON object")
    _money(plan, where)
    if not (_text(plan.get("speaker")) and SPEAKER_RE.match(plan["speaker"])):
        raise UsageError(f"{where}: 'speaker' must be an id of letters, digits, '-' or '_'")
    if not _text(plan.get("excerpt")):
        raise UsageError(f"{where}: 'excerpt' must be non-empty text")
    cands = plan.get("candidates")
    if not isinstance(cands, list) or not cands:
        raise UsageError(f"{where}: 'candidates' must be a non-empty list")
    seen = set()
    for i, c in enumerate(cands):
        cw = f"{where}: candidate {i + 1}"
        _reading(c, cw, ["letter", "voice", "model", "direction"])
        if not LETTER_RE.match(c["letter"]) or c["letter"] in seen:
            raise UsageError(f"{cw}: 'letter' must be one unused capital letter")
        seen.add(c["letter"])
    return plan


def check_scene(plan, where="scene plan"):
    if not isinstance(plan, dict):
        raise UsageError(f"{where}: must be a JSON object")
    _money(plan, where)
    turns = plan.get("turns")
    if not isinstance(turns, list) or not turns:
        raise UsageError(f"{where}: 'turns' must be a non-empty list")
    for i, t in enumerate(turns):
        _reading(t, f"{where}: turn {i + 1}", ["speaker", "voice", "model", "direction", "text"])
    return plan


# ---- money


def price_per_10s(day):
    rate = voice_take.rate_on(PRICE_MODEL, day)
    if rate is None:
        raise UsageError(f"no price for {PRICE_MODEL} in {voice_take.PRICES}; the film's cap needs one")
    return TOKENS_PER_10S * rate["out"] / 1e6


def cost(seconds, day):
    return round(seconds / 10.0 * price_per_10s(day), 6)


def call_cost(pcm, usage, day):
    """The cost of one answered call: by its sound, or by its tokens when it brought none."""
    return cost(pcm_seconds(pcm), day) if pcm else voice_take.cost_usd(PRICE_MODEL, usage, day)


def spent(out_dir):
    """Sum the cost of paid calls recorded in every .json under out_dir. A record that cannot be counted is an
    error: skipping it would let the next call pass the cap."""
    total = 0.0
    for root, _, files in os.walk(out_dir):
        for name in files:
            if not name.endswith(".json"):
                continue
            path = os.path.join(root, name)
            rec = _read_json(path, "cost record")
            if isinstance(rec, dict) and rec.get("paid") is True:
                if not _amount(rec.get("estimated_cost_usd")):
                    raise UsageError(f"{path}: a paid call without a valid 'estimated_cost_usd'; the cap needs it")
                total += rec["estimated_cost_usd"]
    return total


class Wallet:
    """Decides free or paid, and refuses a paid call that would pass the film's cap."""

    def __init__(self, plan, paid, out_dir, today):
        if paid and not plan["paid_agreed"]:
            raise UsageError("--paid given but the plan has \"paid_agreed\": false; "
                             "a paid call needs the owner's agreement for this film")
        price_per_10s(today)  # a missing price stops here, before any call
        for root, dirs, _ in os.walk(out_dir):
            for path in (os.path.join(root, d) for d in dirs):
                if os.path.islink(path):
                    raise UsageError(f"{path} is a symbolic link; the spend recorded behind it would not be counted. "
                                     "Put the folder itself there")
        self.paid, self.cap, self.day, self.out_dir = paid, float(plan["film_cap_usd"]), today, out_dir

    def allow(self, text):
        if not self.paid:
            return
        guess = cost(len(text.split()) / PLANNING_WPS, self.day)
        so_far = spent(self.out_dir)
        if so_far + guess > self.cap:
            raise Refused(f"cap: USD {so_far:.4f} spent and this call is estimated at USD {guess:.4f}, "
                          f"above the film's cap of USD {self.cap:.2f}; ask the owner before going on")


# ---- calls and audio


def tts(key, voice, model, direction, text, paid, transport, wait):
    """One call. Return its sound, empty when the answer holds none, and its usage; the caller records both first."""
    body = {"contents": [{"parts": [{"text": direction.strip() + "\n" + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    kw = {"transport": transport, "retry": not paid}  # a paid call is checked against the cap once, so it is sent once
    if wait is not None:
        kw["wait"] = wait
    answer = gemini.post(TTS_URL.format(model=model), body, key, **kw)
    try:
        pcm = base64.b64decode(answer["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    except (KeyError, IndexError, TypeError, ValueError):
        pcm = b""
    return pcm, voice_take.usage_of(answer)


def run_cmd(cmd, binary=False):
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise UsageError(f"{cmd[0]} took longer than {TIMEOUT_S} s") from None
    except OSError as exc:
        raise UsageError(f"cannot run {cmd[0]}: {exc}") from None
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        raise UsageError(f"{cmd[0]} failed: {err.splitlines()[-1] if err else proc.returncode}")
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def write_mp3(pcm, path):
    """Convert PCM to mp3 at `path`; refuse if `path` exists. ffmpeg reads only our temp file."""
    folder = os.path.dirname(path)
    fd, raw = tempfile.mkstemp(suffix=".pcm", dir=folder)
    fd2, mp3 = tempfile.mkstemp(suffix=".mp3", dir=folder)
    os.close(fd2)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(pcm)
        run_cmd(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                 "-protocol_whitelist", "file", "-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1",
                 "-i", "file:" + raw, "-codec:a", "libmp3lame", "-b:a", "192k", "file:" + mp3])
        try:
            os.link(mp3, path)
        except FileExistsError:
            raise UsageError(f"{path} exists; not overwritten") from None
    finally:
        for p in (raw, mp3):
            if os.path.exists(p):
                os.remove(p)


def record_paths(folder, name):
    """(where a call's record is kept until its sound is saved, where it goes then). Whatever would keep the
    record from being written stops here, before the call."""
    final = os.path.join(folder, name + ".json")
    if os.path.lexists(final):
        raise UsageError(f"{final} exists without {name}.mp3; move it away and run again")
    with tempfile.TemporaryFile(dir=folder):
        pass
    n = 1
    while os.path.lexists(os.path.join(folder, f"{name}-stopped-{n}.json")):
        n += 1
    return os.path.join(folder, f"{name}-stopped-{n}.json"), final


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def pcm_seconds(pcm):
    return len(pcm) / (PCM_RATE * PCM_BYTES)


# ---- run


def run(plan, out_dir, key, paid, transport=None, wait=None, today=None):
    """Read every candidate that has no sample yet. Return the letters made."""
    check_plan(plan)
    out_dir = os.path.realpath(out_dir)  # tempfile collapses a '..' that follows a linked folder
    today = today or datetime.date.today()
    wallet = Wallet(plan, paid, out_dir, today)
    folder = os.path.join(out_dir, plan["speaker"])
    os.makedirs(folder, exist_ok=True)
    made = []
    for c in plan["candidates"]:
        mp3 = os.path.join(folder, c["letter"] + ".mp3")
        if os.path.lexists(mp3):
            continue
        wallet.allow(plan["excerpt"])
        kept, final = record_paths(folder, c["letter"])
        try:
            pcm, usage = tts(key, c["voice"], c["model"], c["direction"], plan["excerpt"], paid, transport,
                             wait)
        except gemini.GeminiError as exc:
            if exc.status in gemini.RETRY_STATUSES:
                kind = "paid" if paid else "free"
                raise Refused(f"the {kind} key was refused at candidate {c['letter']} ({exc}). "
                              f"Samples made so far are kept; run again later to resume"
                              + ("" if paid else ", or ask the owner to agree a paid call for this film")
                              + ". No other key was tried.") from None
            raise
        write_json(kept, {
            "speaker": plan["speaker"], "letter": c["letter"], "voice": c["voice"], "model": c["model"],
            "direction": c["direction"], "excerpt": plan["excerpt"], "paid": paid,
            "audio_seconds": round(pcm_seconds(pcm), 3), "usage": usage, "date": today.isoformat(),
            "price_per_10s_usd": price_per_10s(today), "estimated_cost_usd": call_cost(pcm, usage, today)})
        if not pcm:
            raise UsageError(NO_AUDIO)
        write_mp3(pcm, mp3)
        os.rename(kept, final)
        made.append(c["letter"])
    return made


def scene(plan, out_dir, key, paid, transport=None, wait=None, today=None):
    """Read the turns one by one and join them with GAP_S of silence into out_dir/scene.mp3."""
    check_scene(plan)
    out_dir = os.path.realpath(out_dir)
    today = today or datetime.date.today()
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "scene.mp3")
    if os.path.lexists(target):
        raise UsageError(f"{target} exists; not overwritten")
    wallet = Wallet(plan, paid, out_dir, today)
    kept, final = record_paths(out_dir, "scene")
    gap = b"\x00" * int(PCM_RATE * GAP_S) * PCM_BYTES
    parts, turns = [], []

    def record(complete):
        total = round(sum(t["estimated_cost_usd"] for t in turns), 6)
        return {"turns": turns, "paid": paid, "complete": complete, "date": today.isoformat(),
                "price_per_10s_usd": price_per_10s(today), "estimated_cost_usd": total}

    for i, t in enumerate(plan["turns"]):
        wallet.allow(t["text"])
        try:
            pcm, usage = tts(key, t["voice"], t["model"], t["direction"], t["text"], paid, transport, wait)
        except gemini.GeminiError as exc:
            if exc.status in gemini.RETRY_STATUSES:
                raise Refused(f"the {'paid' if paid else 'free'} key was refused at turn {i + 1} ({exc}). "
                              "No other key was tried.") from None
            raise
        parts.append(pcm)
        turns.append({"speaker": t["speaker"], "voice": t["voice"], "model": t["model"],
                      "direction": t["direction"], "text": t["text"], "usage": usage,
                      "audio_seconds": round(pcm_seconds(pcm), 3), "estimated_cost_usd": call_cost(pcm, usage, today)})
        write_json(kept, record(False))
        if not pcm:
            raise UsageError(NO_AUDIO)
    write_mp3(gap.join(parts), target)
    write_json(kept, record(True))
    os.rename(kept, final)
    return target


# ---- measure


MP3_IN = ["-protocol_whitelist", "file", "-format_whitelist", "mp3"]


def duration(path):
    out = run_cmd(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", "mp3",
                   "-show_entries", "format=duration", "-of", "json", "file:" + path])
    try:
        return float(json.loads(out)["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise UsageError(f"{path}: ffprobe gives no duration") from None


def decode(path, audio_in=MP3_IN):
    raw = run_cmd(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *audio_in, "-i", "file:" + path,
                   "-map", "0:a:0", "-ac", "1", "-ar", str(PITCH_RATE), "-f", "s16le", "pipe:1"], binary=True)
    n = len(raw) // 2
    return list(memoryview(raw[:n * 2]).cast("h"))


def pitch_track(samples, rate=PITCH_RATE):
    return [pitch for _, pitch in voiced_frames(samples, rate)]


def voiced_frames(samples, rate=PITCH_RATE):
    """(number, pitch in Hz) of each voiced 40 ms frame, by plain autocorrelation."""
    size = int(rate * FRAME_S)
    lo, hi = int(rate / PITCH_MAX), int(rate / PITCH_MIN)
    frames = [samples[i:i + size] for i in range(0, len(samples) - size + 1, size)]
    rms = [math.sqrt(sum(map(operator.mul, f, f)) / size) for f in frames]
    loud = max(rms, default=0)
    voiced = []
    for n, (f, r) in enumerate(zip(frames, rms)):
        if loud == 0 or r < VOICING_ENERGY * loud:
            continue
        mean = sum(f) / size
        x = [v - mean for v in f]
        sq = [0.0]
        for v in x:
            sq.append(sq[-1] + v * v)
        if sq[-1] == 0:
            continue
        ac = {}
        for lag in range(lo - 1, hi + 2):
            norm = math.sqrt((sq[size - lag] - sq[0]) * (sq[size] - sq[lag])) or 1.0
            ac[lag] = sum(map(operator.mul, x, x[lag:])) / norm
        top = max(range(lo, hi + 1), key=ac.get)
        best = ac[top]
        if best < VOICING_PERIODICITY:
            continue
        # the first peak near the best one, so a multiple of the period is not taken for it
        lag = next((k for k in range(lo, hi + 1)
                    if ac[k] >= 0.9 * best and ac[k] >= ac[k - 1] and ac[k] >= ac[k + 1]), top)
        y0, y1, y2 = ac[lag - 1], ac[lag], ac[lag + 1]
        den = y0 - 2 * y1 + y2
        shift = 0.5 * (y0 - y2) / den if den else 0.0
        voiced.append((n, rate / (lag + max(-0.5, min(0.5, shift)))))
    return voiced


def measure_one(mp3):
    secs = duration(mp3)
    pitches = pitch_track(decode(mp3))
    meta_path = mp3[:-4] + ".json"
    words = None
    if os.path.exists(meta_path):
        meta = _read_json(meta_path, "sample record")
        if isinstance(meta, dict) and _text(meta.get("excerpt")):
            words = len(meta["excerpt"].split())
    median = statistics.median(pitches) if pitches else None
    movement = statistics.pstdev([12 * math.log2(p / median) for p in pitches]) if len(pitches) > 1 else None
    return {"seconds": round(secs, 3),
            "words_per_second": round(words / secs, 3) if words and secs else None,
            "median_pitch_hz": round(median, 2) if median else None,
            "pitch_movement_semitones": round(movement, 3) if movement is not None else None,
            "voiced_frames": len(pitches)}


def measure(folder, against=None):
    target = os.path.join(folder, "measure.json")
    if os.path.islink(target):
        raise UsageError(f"{target} is a symbolic link; remove it and run again")

    def samples(d):
        if not os.path.isdir(d):
            raise UsageError(f"{d}: no such folder")
        names = sorted(n for n in os.listdir(d) if n.endswith(".mp3") and LETTER_RE.match(n[:-4]))
        if not names:
            raise UsageError(f"{d}: no samples (<letter>.mp3)")
        return {n[:-4]: measure_one(os.path.join(d, n)) for n in names}

    result = {"note": FLAG_NOTE, "speaker": os.path.basename(os.path.normpath(folder)), "candidates": samples(folder)}
    if against:
        other = samples(against)
        dist = {}
        for a, ma in result["candidates"].items():
            for b, mb in other.items():
                if ma["median_pitch_hz"] and mb["median_pitch_hz"]:
                    dist.setdefault(a, {})[b] = round(abs(12 * math.log2(ma["median_pitch_hz"] / mb["median_pitch_hz"])), 2)
        result["against"] = {"speaker": os.path.basename(os.path.normpath(against)),
                             "median_pitch_distance_semitones": dist}
    write_json(target, result)
    return result


def report(result):
    lines = [FLAG_NOTE, f"speaker {result['speaker']}"]
    for letter, m in result["candidates"].items():
        lines.append(f"  {letter}: {m['words_per_second']} words/s, median pitch {m['median_pitch_hz']} Hz, "
                     f"pitch movement {m['pitch_movement_semitones']} semitones, {m['seconds']} s")
    if "against" in result:
        lines.append(f"pitch distance to {result['against']['speaker']} (semitones):")
        for a, row in result["against"]["median_pitch_distance_semitones"].items():
            lines.append(f"  {a}: " + ", ".join(f"{b} {d}" for b, d in row.items()))
    return "\n".join(lines)


# ---- command line


def main(argv=None, transport=None, wait=None, today=None):
    p = argparse.ArgumentParser(description="Audition voice candidates and measure them.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "scene"):
        s = sub.add_parser(name)
        s.add_argument("--plan", required=True)
        s.add_argument("--out", required=True)
        s.add_argument("--key-file", required=True)
        s.add_argument("--key-name", required=True)
        s.add_argument("--paid", action="store_true", help="the named key is paid; the plan must agree")
    m = sub.add_parser("measure")
    m.add_argument("--dir", required=True)
    m.add_argument("--against")
    args = p.parse_args(argv)
    try:
        if args.cmd == "measure":
            print(report(measure(args.dir, args.against)))
            return 0
        plan = _read_json(args.plan, "plan")
        (check_plan if args.cmd == "run" else check_scene)(plan)
        Wallet(plan, args.paid, args.out, today or datetime.date.today())
        key = gemini.load_key(args.key_file, args.key_name)
        if args.cmd == "run":
            made = run(plan, args.out, key, args.paid, transport, wait, today)
            print(f"made {', '.join(made) or 'nothing new'} in {os.path.join(args.out, plan['speaker'])}")
        else:
            print(f"wrote {scene(plan, args.out, key, args.paid, transport, wait, today)}")
        return 0
    except Refused as exc:
        print(exc, file=sys.stderr)
        return 3
    except (UsageError, gemini.GeminiError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"cannot write: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
