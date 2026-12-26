#!/usr/bin/env python3
"""Check a take against its script: local Whisper first, Gemini only on the doubtful sentences, then a person.

Usage:
  voice_check.py align TAKE --language TAG [--say PRON] [--accent-sounds FILE] [--model-file PATH]
  voice_check.py hear TAKE --key-file F --free-key N --model M [--model M2] --billing FILE
                 [--paid --paid-key P] [--say PRON] [--accent-sounds FILE]

align (step 1, nothing leaves the machine) needs whisper_mlx.py's packages and writes:
  heard.json     [[start, end, word]] as Whisper heard the take without the script
  chapters.json  {chapter: [start, end]}, each start in the pause before the chapter's first word
  words.json     {chapter: [[start, end, word]]}, the script's words timed on the audio; a word whose
                 start or end falls in a measured silence is moved to the silence's edge
  doubts.json    the sentences Whisper heard differently from the script
heard.json and chapters.json are kept when they exist (fix chapters.json by hand and run again).
hear (step 2) sends only the doubtful sentences, each cut out, without the script, to Gemini on the
free key, trying each --model in turn (each with retries). --paid adds the paid key as the last try, sent once.
It writes second.json, adds the call's usage to usage.json and one row to the billing file, and
prints what both listeners heard differently: that list is for a person (step 3).
--accent-sounds is a JSON list of groups of words the cast accent says alike, from the voice board,
e.g. [["going to", "gonna"], ["either", "eether"]]; a difference that is only those is dropped.
Exit 0 done (doubts are reported, not failures), 2 bad usage or error, 3 the key stayed refused.
"""
import argparse
import base64
import datetime
import difflib
import json
import os
import re
import subprocess
import sys

import gemini
import voice_take as T
from reference import AUDIO_IN

SILENCE = "silencedetect=n=-38dB:d=0.12"
WINDOW_S = 28.0  # one Whisper window is 30 s; longer chapters are split at a sentence
HEAR_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class UsageError(Exception):
    pass


class Refused(Exception):
    pass


# ---- comparing words


def load_accent(path):
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as f:
            groups = json.load(f)
    except (OSError, ValueError) as exc:
        raise UsageError(f"accent sounds {path}: cannot read as JSON: {exc}") from None
    if not isinstance(groups, list) or not all(isinstance(g, list) and len(g) >= 2 and all(isinstance(x, str) and x.strip() for x in g)
                                               for g in groups):
        raise UsageError(f"accent sounds {path}: must be a list of groups, each two or more spellings")
    return [[T.norm(x) for x in g] for g in groups]


def canon(tokens, accent):
    """Replace every spelling in an accent group by the group's first, longest spellings first."""
    subs = sorted(((s, g[0]) for g in accent for s in g), key=lambda p: -len(p[0]))
    out, i = [], 0
    while i < len(tokens):
        for s, first in subs:
            if s and tokens[i:i + len(s)] == s:
                out += first
                i += len(s)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def compare(script, heard, say, accent):
    """'same', 'accent' (differs only by the cast accent's sounds) or 'differs'.

    What was heard is right when it is the sent text as it stands or after `say`: the recogniser may write a name either way."""
    a = T.norm(script, say)
    heard_as = [T.norm(heard), T.norm(heard, say)]
    if a in heard_as:
        return "same"
    return "accent" if any(canon(a, accent) == canon(b, accent) for b in heard_as) else "differs"


def sentences(words):
    """[(chapter, [[start, end, word]])], split after a word ending in . ? or !"""
    out = []
    for k, ws in words.items():
        cur = []
        for w in ws:
            cur.append(w)
            if w[2][-1:] in ".?!":
                out.append((k, cur))
                cur = []
        if cur:
            out.append((k, cur))
    return out


def doubtful(words, heard, say, accent):
    """Sentences Whisper heard differently from the script, with what it heard."""
    todo = []
    for k, ws in sentences(words):
        s, e = ws[0][0], ws[-1][1]
        text = " ".join(w[2] for w in ws)
        h = " ".join(w for x, y, w in heard if s - 0.1 <= (x + y) / 2 <= e + 0.1)
        verdict = compare(text, h, say, accent)
        if verdict == "differs":
            todo.append({"chapter": k, "start": s, "end": e, "script": text, "whisper": h, "verdict": verdict})
    return todo


# ---- audio


def silences(path):
    """The pauses in a take's sound. Runs before Whisper, whose own reader takes any format: a file that is not
    one plain sound file stops here."""
    proc = subprocess.run(["ffmpeg", "-nostdin", *AUDIO_IN, "-i", "file:" + path, "-af", SILENCE,
                           "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if proc.returncode != 0:
        raise UsageError(f"ffmpeg could not read {path}: {(proc.stderr.strip().splitlines() or [''])[-1]}")
    return parse_silences(proc.stderr)


def parse_silences(log):
    sil = []
    for x, y in zip(map(float, re.findall(r"silence_start: ([\d.-]+)", log)),
                    map(float, re.findall(r"silence_end: ([\d.]+)", log))):
        if sil and x - sil[-1][1] < 0.02:
            sil[-1] = (sil[-1][0], y)  # a click of a few ms does not end a pause
        else:
            sil.append((x, y))
    return sil


def fix_edges(times, sil):
    """Move word edges off measured silence: the first word after a pause starts where the pause ends."""
    for t in times:
        for x, y in sil:
            if x <= t[0] < y < t[1]:
                t[0] = y
            if t[0] < x < t[1] <= y:
                t[1] = x
    return times


# ---- step 1


def _write(path, data, indent=0):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)


def align(take, say, accent, backend):
    take = T.refuse_links(take)
    full = os.path.join(take, "full.mp3")
    if not os.path.exists(full):
        raise UsageError(f"{full} is missing; read the take first")
    rows = [(k, line.split()) for k, line in T.read_rows(take)]
    sil = silences(full)
    hp, cp = os.path.join(take, "heard.json"), os.path.join(take, "chapters.json")
    if not os.path.exists(hp):
        _write(hp, backend.transcribe(full))
    with open(hp, encoding="utf-8") as f:
        heard = json.load(f)

    A = [(k, x) for k, ws in rows for x in T.norm(" ".join(ws), say)]
    X = [x for _, x in A]

    def matched(B):  # sent word index -> time of the heard word it matches
        sm = difflib.SequenceMatcher(None, X, [x for _, x in B], autojunk=False)
        at = {}
        for i, j, n in sm.get_matching_blocks():
            at.update({i + m: B[j + m][0] for m in range(n)})
        return at
    # A heard word is read as it was written or as it is said, as in compare: keep the reading that matches more
    at = max((matched([(t, x) for t, _, w in heard for x in T.norm(w, f)]) for f in (lambda t: t, say)), key=len)

    def pause_before(i0):
        hit = [i for i in range(i0, i0 + 12) if i in at]
        if not hit:
            raise UsageError(f"Whisper heard none of the 12 words from word {i0 + 1} ({' '.join(X[i0:i0 + 4])}); "
                             "write chapters.json by hand and run again")
        t = at[hit[0]] - 0.25 * (hit[0] - i0)  # the first words were misheard: step back to where the phrase began
        mids = [(x + y) / 2 for x, y in sil if y - x >= 0.2 and abs(y - t) < 0.8]
        return min(mids, key=lambda m: abs(m - t)) if mids else t

    first, n = {}, 0
    for k, ws in rows:
        first.setdefault(k, n)
        n += len(T.norm(" ".join(ws), say))
    chapters = list(dict.fromkeys(k for k, _ in rows))
    if not os.path.exists(cp):
        st = [0.0] + [pause_before(first[k]) for k in chapters[1:]] + [backend.duration(full)]
        _write(cp, {k: [round(st[i], 3), round(st[i + 1], 3)] for i, k in enumerate(chapters)}, indent=1)
    with open(cp, encoding="utf-8") as f:
        ch = json.load(f)
    if set(ch) != set(chapters):
        raise UsageError(f"{cp} does not name the script's chapters; fix it or delete it")
    merged = {}
    for k, ws in rows:
        merged.setdefault(k, []).extend(ws)

    groups, hold = [], []
    for k in chapters:
        w = merged[k]
        s, e = ch[k]
        if e - s > WINDOW_S:  # longer than one whisper window: split at the sentence nearest the middle
            ends = [n for n in range(1, len(w)) if w[n - 1][-1] in ".?!"]
            if not ends:
                raise UsageError(f"chapter {k}: {e - s:.1f} s with no sentence end to split at")
            cut = {n: pause_before(first[k] + len(T.norm(" ".join(w[:n]), say))) for n in ends}
            n = min(ends, key=lambda n: abs(cut[n] - (s + e) / 2))
            groups += [(s, cut[n], [(k, w[:n])]), (cut[n], e, [(k, w[n:])])]
            continue
        hold.append((k, w))
        if e - s > 0.05:
            groups.append((ch[hold[0][0]][0], e, hold))
            hold = []
    untimed = [k for k, _ in hold]  # a collapsed last chapter has no group to join
    if untimed:
        raise UsageError(f"chapter {', '.join(untimed)} gets no time: its span in {cp} is 0.05 s or less; "
                         "fix chapters.json and run again")
    out, low = {}, []
    for s, e, part in groups:
        if e - s > 30:
            raise UsageError(f"{part[0][0]}: {e - s:.1f} s is over Whisper's 30 s window; fix chapters.json")
        words = [w for _, ws in part for w in ws]
        times = fix_edges(backend.align(full, s, e, words), sil)
        i = 0
        for k, ws in part:
            out.setdefault(k, []).extend([round(x, 3), round(y, 3), w] for (x, y, _), w in zip(times[i:i + len(ws)], ws))
            low += [(k, w, round(float(x), 2)) for (x, _, q), w in zip(times[i:i + len(ws)], ws) if q < 0.05]
            i += len(ws)
    _write(os.path.join(take, "words.json"), out)
    doubts = doubtful(out, heard, say, accent)
    _write(os.path.join(take, "doubts.json"), doubts, indent=1)
    bad = [k for k, v in out.items() for x, y in zip(v, v[1:]) if y[0] < x[0] or x[1] < x[0]]
    piled = [k for k, v in out.items() if any(x[0] == y[0] == z[0] for x, y, z in zip(v, v[1:], v[2:]))]
    return {"words": sum(len(v) for v in out.values()), "doubts": doubts, "out_of_order": bad,
            "piled": piled, "low": low, "sentences": len(sentences(out))}


# ---- step 2


def clip(full, s, e):
    proc = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{max(0, s - 0.12):.3f}", "-to", f"{e + 0.15:.3f}",
                           *AUDIO_IN, "-i", "file:" + full,
                           "-ac", "1", "-ar", "24000", "-c:a", "flac", "-f", "flac", "-"],
                          stdin=subprocess.DEVNULL, capture_output=True)
    if proc.returncode != 0:
        raise UsageError(f"ffmpeg could not cut {s:.1f}-{e:.1f} s from {full}")
    return proc.stdout


def hear_body(full, todo, accent_hint):
    parts = []
    for i, d in enumerate(todo, 1):
        parts += [{"text": f"Clip {i:03d}:"},
                  {"inlineData": {"mimeType": "audio/flac", "data": base64.b64encode(clip(full, d["start"], d["end"])).decode()}}]
    hint = f"The speaker has a {accent_hint} accent. " if accent_hint else ""
    parts.append({"text": hint + "Write down exactly what is said in each clip, in the language spoken, including filler "
                  "words and misread words; do not correct anything. One line per clip, as 'NNN: words'. Nothing else."})
    return {"contents": [{"parts": parts}], "generationConfig": {"temperature": 0}}


def call(body, args, transport, wait):
    """Try the free key on each model, then the paid key only with --paid. Return (answer, kind, model)."""
    tries = [("free", args.free_key, m) for m in args.model]
    if args.paid:
        if not args.paid_key:
            raise UsageError("--paid needs --paid-key NAME")
        tries.append(("paid", args.paid_key, args.model[0]))
    kw = {"transport": transport}
    if wait is not None:
        kw["wait"] = wait
    for kind, name, model in tries:
        key = gemini.load_key(args.key_file, name)
        try:
            return gemini.post(HEAR_URL.format(model=model), body, key, retry=kind == "free", **kw), kind, model
        except gemini.GeminiError as exc:
            print(f"{kind} key, {model}: {exc.status or exc}", file=sys.stderr)
            if exc.status not in gemini.RETRY_STATUSES + (500,):
                raise
    raise Refused("the paid key was refused too: run again later" if args.paid else "the free key is still refused: "
                  "run again later, or pass --paid --paid-key NAME if the check cannot wait")


def load_usage(path):
    """The take's usage record, checked before a call is made so that the call can be added to it."""
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        T.record_bytes(record)  # proves that it can be written back
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as exc:
        raise UsageError(f"{path}: cannot read as JSON: {exc}; nothing was sent") from None
    if not isinstance(record, dict) or not isinstance(record.get("checks", []), list):
        raise UsageError(f"{path}: must be an object whose \"checks\" is a list; nothing was sent")
    return record


def hear(take, args, say, accent, transport=None, wait=None, today=None):
    today = today or datetime.date.today()
    take = T.refuse_links(take)
    if not args.free_key:
        raise UsageError("--free-key NAME is needed: checks use the free key")
    if not args.model:
        raise UsageError("--model is needed: name the Gemini model that listens (repeat it to try several)")
    full = os.path.join(take, "full.mp3")
    try:
        with open(os.path.join(take, "words.json"), encoding="utf-8") as f:
            words = json.load(f)
        with open(os.path.join(take, "heard.json"), encoding="utf-8") as f:
            heard = json.load(f)
    except OSError:
        raise UsageError(f"{take} has no words.json or heard.json; run align first") from None
    todo = doubtful(words, heard, say, accent)
    print(f"{len(todo)} of {len(sentences(words))} sentences, {sum(d['end'] - d['start'] for d in todo):.0f} s of audio")
    if not todo:
        _write(os.path.join(take, "second.json"), [], indent=1)
        return []
    try:
        with open(os.path.join(take, "directions.json"), encoding="utf-8") as f:
            hint = json.load(f).get("accent")
    except (OSError, ValueError, AttributeError):
        hint = None
    up = os.path.join(take, "usage.json")
    record = load_usage(up)
    T.check_writable(up, replace=True)
    T.check_writable(args.billing)
    answer, kind, model = call(hear_body(full, todo, hint), args, transport, wait)
    usage = T.usage_of(answer)
    record.setdefault("checks", []).append({"date": today.isoformat(), "model": model, "key": kind,
                                            "sentences": len(todo), "usage": usage})
    try:
        T.write_record(up, record)
    finally:
        T.bill(args.billing, today, f"Second hearing of {len(todo)} sentences of `{os.path.basename(os.path.abspath(take))}`",
               model, kind, usage)
    try:
        text = answer["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise UsageError("the answer holds no text") from None
    got = {int(m[1]): m[2] for m in (re.match(r"\s*(?:Clip )?(\d+):\s*(.*)", line) for line in text.splitlines()) if m}
    res = []
    for i, d in enumerate(todo, 1):
        g = got.get(i, "")
        verdict = compare(d["script"], g, say, accent)
        res.append({"chapter": d["chapter"], "start": d["start"], "end": d["end"], "script": d["script"],
                    "whisper": d["whisper"], "gemini": g, "agrees": verdict == "same", "accent": verdict == "accent"})
    _write(os.path.join(take, "second.json"), res, indent=1)
    return [r for r in res if not r["agrees"] and not r["accent"]]


def main(argv=None, transport=None, wait=None, today=None, backend=None):
    p = argparse.ArgumentParser(description="Check a take: Whisper, then Gemini on the doubtful sentences.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("align")
    a.add_argument("take")
    a.add_argument("--language", required=True, help="language tag Whisper listens for, e.g. vi")
    a.add_argument("--model-file", default="~/.cache/whisper/large-v3-turbo.pt")
    h = sub.add_parser("hear")
    h.add_argument("take")
    h.add_argument("--key-file", required=True)
    h.add_argument("--free-key")
    h.add_argument("--paid-key")
    h.add_argument("--paid", action="store_true", help="try the paid key after the free key stays refused")
    h.add_argument("--model", action="append", default=[])
    h.add_argument("--billing", required=True)
    for s in (a, h):
        s.add_argument("--say")
        s.add_argument("--accent-sounds")
    args = p.parse_args(argv)
    take = args.take.rstrip("/") or args.take
    try:
        say, accent = T.pron(args.say), load_accent(args.accent_sounds)
        if args.cmd == "align":
            if backend is None:
                import whisper_mlx
                backend = whisper_mlx.Whisper(args.model_file, args.language)
            r = align(take, say, accent, backend)
            print(f"{r['words']} words timed; Whisper heard {len(r['doubts'])} of {r['sentences']} sentences differently")
            for d in r["doubts"]:
                print(f"{d['chapter']} @{d['start']:.1f}\n  script:  {d['script']}\n  whisper: {d['whisper']}")
            if r["piled"]:
                print("WRONG CHAPTER BOUNDARY, words piled on one time (fix chapters.json, run again):", r["piled"])
            if r["out_of_order"]:
                print("words out of order in:", r["out_of_order"])
            if r["low"]:
                print("low confidence:", r["low"])
            return 0
        left = hear(take, args, say, accent, transport, wait, today)
        print(f"{len(left)} sentences for a person to listen to")
        for r in left:
            print(f"{r['chapter']} @{r['start']:.1f}\n  script:  {r['script']}\n  whisper: {r['whisper']}\n  gemini:  {r['gemini']}")
        return 0
    except Refused as exc:
        print(exc, file=sys.stderr)
        return 3
    except (UsageError, T.UsageError, gemini.GeminiError, FileNotFoundError, RuntimeError, ImportError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
