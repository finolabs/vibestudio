#!/usr/bin/env python3
"""Read a film's narration in one generation call, one acting direction per chapter.

Usage:
  voice_take.py read TAKE --key-file F --free-key N --billing FILE [--paid --paid-key M]
                [--say PRON] [--voice V] [--accent A] [--gender G] [--tone T]
  voice_take.py sample OUT --directions D --chapter K --text LINE --key-file F --free-key N
                --billing FILE [--say PRON] [--voice V] [--accent A] [--gender G] [--tone T]

TAKE holds `script-read.md` (rows `| NN | chapter | spoken line |`) and `directions.json`:
  {"voice", "model", "accent", "gender", "tone", "base" (optional), "chapters": {chapter: direction}}
The casting fields have no default: a missing one is an error naming it. --voice, --accent,
--gender and --tone override the file.

read sends the whole script in ONE call (a voice drifts between calls) and writes full.mp3 and
usage.json, then appends one row to the billing file. It uses the free key unless --paid is given.
It never overwrites a take; a take made on the paid key is named as such in the refusal.
sample reads one line on the free key into a new folder that is itself a small take.
The key is read inside the process and never printed. Exit 0 done, 2 bad usage or error.
"""
import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

import gemini

TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PCM_RATE = 24000  # what the TTS answer holds when it is not a WAV: base64 PCM, 24 kHz, mono, 16-bit
READ_TIMEOUT_S = 900  # a whole film is one long call
ROW_RE = re.compile(r"^\|\s*\d+\s*\|")
CASTING = ("voice", "model", "accent", "gender", "tone")
PRICES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gemini-prices.json")
BILLING_HEAD = ("# Voice generation cost\n\nOne row per API call. Cost is an estimate from the call's token "
                "usage and `data/gemini-prices.json`; the provider's bill is the record.\n\n"
                "| Date | Call | Model | Key | Tokens in / out | Cost |\n|---|---|---|---|---|---|\n")


class UsageError(Exception):
    pass


# ---- inputs


def read_rows(take):
    """Return [(chapter, spoken line)] from TAKE/script-read.md."""
    path = os.path.join(take, "script-read.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        raise UsageError(f"{path} is missing; write the rows `| NN | chapter | spoken line |` there") from None
    rows = []
    for line in lines:
        if ROW_RE.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3 or not cells[1] or not cells[2]:
                raise UsageError(f"{path}: row {cells[0]} needs a chapter and a spoken line")
            rows.append((cells[1], "|".join(cells[2:]).strip()))
    if not rows:
        raise UsageError(f"{path} has no `| NN | chapter | spoken line |` rows")
    return rows


def pron(path):
    """Return a function applying `written=said` pairs from PATH (one per line, # comments)."""
    pairs = []
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if "=" in line and not line.lstrip().startswith("#"):
                        a, b = line.rstrip("\n").split("=", 1)
                        if a.strip():
                            pairs.append((nfc(a.strip()), nfc(b.strip())))
        except OSError:
            raise UsageError(f"cannot read the pronunciation file {path}") from None

    if not pairs:
        return lambda text: text

    def caps(a):
        """An all-capital key of up to 7 letters (such as AI) matches capitals only; any other key ignores case."""
        return a.isupper() and sum(c.isalpha() for c in a) <= 7

    # Whole words, one pass, longest key first; at equal length an all-capital key goes first.
    # Of two keys that match the same way, the first in the file wins (the sort is stable).
    pairs.sort(key=lambda p: (-len(p[0]), not caps(p[0])))
    word = r"[\w\u0300-\u036f]"  # \w, or a combining mark: Vietnamese can be in decomposed form
    alts = []
    for a, _ in pairs:
        body = re.escape(a) if caps(a) else "(?i:" + re.escape(a) + ")"
        # A boundary only on a side where the key itself is a word character: "%" still matches in "50%".
        head = "(?<!" + word + ")" if re.match(word, a[0]) else ""
        tail = "(?!" + word + ")" if re.match(word, a[-1]) else ""
        alts.append(head + "(" + body + ")" + tail)
    rx = re.compile("|".join(alts))

    def say(text):
        out, n = rx.subn(lambda m: pairs[m.lastindex - 1][1], nfc(text))
        return out if n else text  # text no rule touches goes out as it came
    return say


def nfc(text):
    return unicodedata.normalize("NFC", text)


def norm(text, say=lambda t: t):
    """Words to compare: pronunciations applied, lower case, punctuation dropped; composed and decomposed alike."""
    return re.sub(r"[^\w ]", " ", say(nfc(text)).lower()).split()


def load_directions(path, overrides):
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except OSError:
        raise UsageError(f"{path} is missing; it names the voice, model, accent, gender, tone and "
                         "one direction per chapter") from None
    except ValueError as exc:
        raise UsageError(f"{path}: not JSON: {exc}") from None
    if not isinstance(cfg, dict):
        raise UsageError(f"{path}: must be a JSON object")
    for k, v in overrides.items():
        if v is not None:
            cfg[k] = v
    for k in CASTING:
        if not isinstance(cfg.get(k), str) or not cfg[k].strip():
            flag = "" if k == "model" else f" or --{k}"
            raise UsageError(f"no {k} given: set \"{k}\" in {path}{flag}; there is no default {k}")
    if not isinstance(cfg.get("chapters"), dict):
        raise UsageError(f"{path}: \"chapters\" must map each chapter to its acting direction")
    return cfg


def style(cfg, chapter):
    base = f"A {cfg['gender']} voice with a {cfg['accent']} accent, {cfg['tone']}"
    if isinstance(cfg.get("base"), str) and cfg["base"].strip():
        base += "; " + cfg["base"].strip()
    return f"{base}; here: {cfg['chapters'][chapter]}"


def request_body(cfg, rows, say):
    missing = sorted({k for k, _ in rows if not str(cfg["chapters"].get(k) or "").strip()})
    if missing:
        raise UsageError(f"directions.json has no direction for chapter(s) {', '.join(missing)}")
    # The model reads the text field verbatim, so each direction goes in the part's speech_metadata.
    parts = [{"text": say(t) + "\n\n", "speech_metadata": {"style": style(cfg, k)}} for k, t in rows]
    return {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg["voice"]}}}}}


def pick_key(args):
    """Return (kind, variable name). The free key unless --paid."""
    if args.paid:
        if not args.paid_key:
            raise UsageError("--paid needs --paid-key NAME, the variable that holds the paid key")
        return "paid", args.paid_key
    if not args.free_key:
        raise UsageError("--free-key NAME is needed: samples, checks and reads use the free key")
    return "free", args.free_key


# ---- money


def rate_on(model, day):
    """The model's row in the price file for a day ("in" and "out", USD per 1M tokens), or None without one."""
    try:
        with open(PRICES, encoding="utf-8") as f:
            table = json.load(f)["models"].get(model)
    except (OSError, ValueError, KeyError):
        return None
    return [r for r in table if r["from"] <= day.isoformat()][-1] if table else None


def cost_usd(model, usage, day):
    """Estimated cost of a paid call, or None when the model has no price."""
    rate = rate_on(model, day)
    if rate is None:
        return None
    tin = usage.get("promptTokenCount") or 0
    tout = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
    return round((tin * rate["in"] + tout * rate["out"]) / 1e6, 4)


def usage_of(answer):
    """The answer's token usage, or what is sound of it: a call that was answered is always recorded."""
    usage = answer.get("usageMetadata") if isinstance(answer, dict) else None
    if not isinstance(usage, dict):
        return {}
    return {k: v for k, v in usage.items() if not k.endswith("TokenCount") or (type(v) is int and 0 <= v < 10 ** 12)}


def check_writable(path, replace=False):
    """Prove, before a call is made, that its record can be written at path, or put in its place by a new file."""
    new = not os.path.lexists(path)
    try:
        with open(path, "a", encoding="utf-8"):
            pass
        if new:
            os.remove(path)
        if replace:
            with tempfile.TemporaryFile(dir=os.path.dirname(path)):
                pass
    except OSError as exc:
        raise UsageError(f"{path} cannot be written ({exc.strerror}); nothing was sent") from None


def record_bytes(record):
    """The record as UTF-8 JSON. A lone surrogate, which UTF-8 cannot hold, becomes its JSON escape (\\ud800)."""
    return json.dumps(record, indent=1, ensure_ascii=False).encode("utf-8", "backslashreplace")


def write_record(path, record):
    """Put a complete record at path, or leave the file there as it was."""
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "wb") as f:
            f.write(record_bytes(record))
        os.replace(tmp, path)
    except OSError as exc:
        raise UsageError(f"the call was answered, but {path} could not be written ({exc.strerror})") from None
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def bill(path, day, call, model, kind, usage):
    """Append one row for one call to the billing file; create it with its header if new."""
    tin = usage.get("promptTokenCount")
    tout = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
    if kind == "free":
        money = "$0"
    else:
        c = cost_usd(model, usage, day)
        money = "price unknown" if c is None else f"${c:.4f}"
    row = (f"| {day.strftime('%d/%m/%Y')} | {call.replace('|', '/')} | {model} | {kind} | "
           f"{tin if tin is not None else '?'} / {tout} | {money} |\n")
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write(BILLING_HEAD)
        f.write(row)


# ---- audio


def audio_bytes(answer):
    try:
        parts = answer["candidates"][0]["content"]["parts"]
        b = b"".join(base64.b64decode(p["inlineData"]["data"]) for p in parts if "inlineData" in p)
    except (KeyError, IndexError, TypeError, ValueError):
        raise UsageError("the TTS answer holds no audio") from None
    if not b:
        raise UsageError("the TTS answer holds no audio")
    return b


def finish_reason(answer):
    """The first candidate's finishReason, or None for a malformed answer; never raises, so usage is recorded."""
    try:
        return answer["candidates"][0].get("finishReason")
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


def to_mp3(raw_path, out):
    fmt = [] if open(raw_path, "rb").read(4) == b"RIFF" else ["-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1"]
    proc = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *fmt, "-i", raw_path, "-b:a", "192k", out],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if proc.returncode != 0:
        raise UsageError(f"ffmpeg could not write {out}; the audio is kept in {raw_path}: "
                         f"{proc.stderr.strip()[-200:]}")
    os.remove(raw_path)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
    return float(out)


# ---- read


OUTPUTS = ("full.raw", "full.mp3", "usage.json", "heard.json", "chapters.json", "words.json", "doubts.json",
           "second.json", "directions.json", "script-read.md", "splice.json")


def refuse_links(take):
    """Resolve a take folder once and return the path every later read and write must use.

    Refuse a take that is, or whose input or output file is, a symbolic link: writing would change what it
    points to, and reading or copying it would take in a file from outside the take.
    Links above the take (such as /tmp on macOS) are resolved and allowed. A '..' after something that is not a
    folder is refused: the system finds nothing there, while resolving the text would name another take."""
    path = take
    while True:  # drop trailing '/' and '.' components
        head, tail = os.path.split(path)
        if tail in ("", ".") and head and head != path:
            path = head
        else:
            break
    head, name = os.path.split(path)
    if name == "..":
        raise UsageError(f"{take} ends in '..'; name the take folder itself")
    parts = path.split(os.sep)
    for i, part in enumerate(parts):
        above = os.sep.join(parts[:i])
        if part == ".." and above and not os.path.isdir(above):
            raise UsageError(f"{take}: {above} is not a folder, so the '..' after it leads nowhere; "
                             "write the take's path without it")
    if name in ("", "."):
        real = os.path.realpath(path)
    else:
        real = os.path.join(os.path.realpath(head or "."), name)
        if os.path.islink(real):
            raise UsageError(f"{os.path.normpath(take)} ({real}) is a symbolic link; a take is written only into "
                             "a plain folder. Pass the folder it points to, or a new one.")
    for name in OUTPUTS:
        path = os.path.join(real, name)
        if os.path.islink(path):
            raise UsageError(f"{path} is a symbolic link; a take's files are written only as plain files. "
                             "Remove the link and run again.")
    return real


def refuse_existing(take):
    usage = os.path.join(take, "usage.json")
    if not (os.path.exists(os.path.join(take, "full.mp3")) or os.path.exists(usage)):
        return
    kind = None
    try:
        with open(usage, encoding="utf-8") as f:
            kind = json.load(f).get("key")
    except (OSError, ValueError, AttributeError):
        pass
    if kind == "paid":
        raise UsageError(f"{take} holds a take made on the paid key; it is never overwritten. "
                         "Read into a new folder.")
    raise UsageError(f"{take} already holds a take; it is never overwritten. Read into a new folder.")


def read(take, args, transport=None, wait=None, today=None):
    today = today or datetime.date.today()
    take = refuse_links(take)
    refuse_existing(take)
    cfg = load_directions(os.path.join(take, "directions.json"),
                          {k: getattr(args, k, None) for k in ("voice", "accent", "gender", "tone")})
    rows = read_rows(take)
    body = request_body(cfg, rows, pron(args.say))
    kind, name = pick_key(args)
    if not args.billing:
        raise UsageError("--billing FILE is needed: every answered call adds one row there")
    check_writable(args.billing)
    check_writable(os.path.join(take, "usage.json"))
    key = gemini.load_key(args.key_file, name)
    kw = {"transport": transport, "timeout": READ_TIMEOUT_S, "retry": False}  # one read is one call
    if wait is not None:
        kw["wait"] = wait
    answer = gemini.post(TTS_URL.format(model=cfg["model"]), body, key, **kw)
    usage = usage_of(answer)
    record = {"usage": usage, "finish": finish_reason(answer),
              "key": kind, "key_name": name, "model": cfg["model"], "voice": cfg["voice"],
              "date": today.isoformat(), "checks": []}
    try:
        write_record(os.path.join(take, "usage.json"), record)
    finally:
        bill(args.billing, today, f"Read `{os.path.basename(os.path.abspath(take))}`, {len(rows)} rows",
             cfg["model"], kind, usage)
    audio = audio_bytes(answer)  # after the record: a paid answer without audio is still on file
    raw = os.path.join(take, "full.raw")
    with open(raw, "wb") as f:
        f.write(audio)
    out = os.path.join(take, "full.mp3")
    to_mp3(raw, out)
    return out, usage, record["finish"]


def sample(out_dir, args, transport=None, wait=None, today=None):
    """One line on the free key, into a new folder that holds its own script-read.md and directions.json."""
    if args.paid:
        raise UsageError("samples run on the free key only; --paid is for a whole-film read")
    out_dir = refuse_links(out_dir)
    if os.path.lexists(out_dir):
        raise UsageError(f"{out_dir} exists; a sample goes into a new folder")
    cfg = load_directions(args.directions, {k: getattr(args, k, None) for k in ("voice", "accent", "gender", "tone")})
    if not str(cfg["chapters"].get(args.chapter) or "").strip():
        raise UsageError(f"{args.directions} has no direction for chapter {args.chapter}")
    if "|" in args.text or "\n" in args.text:
        raise UsageError("--text is one line without '|'")
    cfg["chapters"] = {args.chapter: cfg["chapters"][args.chapter]}
    os.makedirs(out_dir)
    with open(os.path.join(out_dir, "directions.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)
    with open(os.path.join(out_dir, "script-read.md"), "w", encoding="utf-8") as f:
        f.write(f"Sample line.\n\n| 01 | {args.chapter} | {args.text.strip()} |\n")
    return read(out_dir, args, transport, wait, today)


def main(argv=None, transport=None, wait=None, today=None):
    p = argparse.ArgumentParser(description="Read a film's narration with one direction per chapter.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("read", "sample"):
        s = sub.add_parser(name)
        s.add_argument("folder")
        s.add_argument("--key-file", required=True)
        s.add_argument("--free-key", help="variable holding the free key; used unless --paid")
        s.add_argument("--paid-key", help="variable holding the paid key")
        s.add_argument("--paid", action="store_true", help="read on the paid key (whole-film read only)")
        s.add_argument("--billing", required=True, help="billing file that gets one row per answered call")
        s.add_argument("--say", help="pronunciation file, `written=said` per line")
        for k in ("voice", "accent", "gender", "tone"):
            s.add_argument(f"--{k}")
        if name == "sample":
            s.add_argument("--directions", required=True)
            s.add_argument("--chapter", required=True)
            s.add_argument("--text", required=True)
    args = p.parse_args(argv)
    folder = args.folder.rstrip("/") or args.folder
    try:
        fn = read if args.cmd == "read" else sample
        out, usage, finish = fn(folder, args, transport, wait, today)
    except (UsageError, gemini.GeminiError) as exc:
        print(exc, file=sys.stderr)
        return 2
    try:
        secs = f"{duration(out):.1f} s"
    except (OSError, subprocess.CalledProcessError, ValueError):
        secs = "length unknown"
    print(out, secs, "tokens in", usage.get("promptTokenCount"), "out", usage.get("candidatesTokenCount"),
          "finish", finish)
    if finish and finish != "STOP":
        print(f"the call ended with {finish}: listen to the end of the take", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
