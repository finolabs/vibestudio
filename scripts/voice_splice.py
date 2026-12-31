#!/usr/bin/env python3
"""Put a new reading of one sentence into a finished take, fitted into the pauses around it.

Usage:
  voice_splice.py TAKE OUT --chapter K --old "the sentence as in the script" --new NEWTAKE

TAKE is a checked take and NEWTAKE a checked sample whose script is the new sentence; both hold
full.mp3, words.json and script-read.md, and TAKE also chapters.json. --old must match exactly one run of words in chapter K.
OUT is a new folder; TAKE and NEWTAKE are only read.

Fit: the new sentence keeps at least MIN_PAUSE_S of pause on each side (or the original pause, when
that was shorter). A longer sentence starts sooner first, then ends later; when both pauses hold it,
every other word keeps its time. A shorter one keeps its start and leaves the rest as pause. Only
when the pauses cannot hold it does every later word move, all by the same, smallest amount.

The sound is cut in measured silence with short fades at the joins, the new sentence's gain is matched
to the old sentence's loudness, and a longer pause is filled from the take's own pause, else with
digital silence. OUT gets full.mp3, script-read.md (the row changed), words.json, chapters.json,
directions.json when TAKE has it, and splice.json (sources, cut points, gain, shift per part).
Exit 0 done, 2 bad usage or error.
"""
import argparse
import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import voice_check as C
import voice_take as T
from reference import AUDIO_IN, TIMEOUT_S

RATE = T.PCM_RATE
MIN_PAUSE_S = 0.3  # the least pause kept on each side of the new sentence, unless the original was shorter
FADE_S = 0.02  # fade at each join
PAD_S = 0.05  # the new reading's own quiet kept before and after its measured sound (soft onsets, breaths)
EDGE_TOL_S = 0.05  # how far a measured silence may lie past a word's time and still be the pause before it
LENGTH_TOL_S = 0.02
NEEDED = ("full.mp3", "words.json", "script-read.md")
OUT_FILES = ("full.mp3", "script-read.md", "words.json", "chapters.json", "directions.json", "splice.json")


class UsageError(Exception):
    pass


# ---- inputs


def need(take, names=NEEDED):
    for name in names:
        path = os.path.join(take, name)
        if not os.path.isfile(path):
            raise UsageError(f"{path} is missing; a take to splice is read and checked first "
                             f"({', '.join(names)})")


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise UsageError(f"{path}: cannot read as JSON: {exc}") from None


def is_word(w):
    """[start, end, word] with times a film can hold (which also refuses NaN and infinity)."""
    return (isinstance(w, list) and len(w) == 3 and isinstance(w[2], str)
            and all(isinstance(t, (int, float)) and 0 <= t < 1e6 for t in w[:2]))


def checked_words(take):
    """(rows, words) with words.json in script order; its words must be the script's words."""
    rows = T.read_rows(take)
    words = load_json(os.path.join(take, "words.json"))
    if not isinstance(words, dict):
        raise UsageError(f"{take}/words.json must map each chapter to its words")
    order = list(dict.fromkeys(k for k, _ in rows))
    for k in order:
        script = [w for c, line in rows if c == k for w in line.split()]
        entries = words.get(k, [])
        if not isinstance(entries, list) or not all(is_word(w) for w in entries):
            raise UsageError(f"{take}/words.json chapter {k} must be a list of [start, end, word] with times in "
                             "seconds; check the take again")
        got = [w[2] for w in entries]
        if got != script:
            raise UsageError(f"{take}/words.json chapter {k} does not hold the script's words; check the take again")
    return rows, {k: [list(w) for w in words[k]] for k in order}


def timed(cmd, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_S, **kw)
    except subprocess.TimeoutExpired:
        raise UsageError(f"{cmd[0]} took longer than {TIMEOUT_S} s") from None


def decode(path):
    proc = timed(["ffmpeg", "-nostdin", "-v", "error", *AUDIO_IN, "-i", "file:" + path,
                  "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise UsageError(f"ffmpeg could not read {path}: {proc.stderr.decode(errors='replace').strip()[-200:]}")
    a = array.array("h")
    a.frombytes(proc.stdout[:len(proc.stdout) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def loudness(pcm):
    """Integrated loudness in LUFS (ffmpeg ebur128), or the RMS level in dBFS for a clip too short to gate."""
    data = pcm.tobytes() if sys.byteorder == "little" else _swapped(pcm)
    proc = timed(["ffmpeg", "-nostdin", "-hide_banner", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                  "-af", "ebur128", "-f", "null", "-"], input=data)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", proc.stderr.decode(errors="replace"))
    if proc.returncode == 0 and found and float(found[-1]) > -69:
        return float(found[-1])
    rms = math.sqrt(sum(x * x for x in pcm) / max(1, len(pcm))) / 32768
    return 20 * math.log10(rms) if rms > 0 else -90.0


def encode(pcm, path):
    """Write PCM to an MP3 and return it decoded again, as every later reader sees it."""
    enc = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                          "-i", "-", "-b:a", "192k", path],
                         input=pcm.tobytes() if sys.byteorder == "little" else _swapped(pcm), capture_output=True)
    if enc.returncode != 0:
        raise UsageError(f"ffmpeg could not write {path}: {enc.stderr.decode(errors='replace').strip()[-200:]}")
    return decode(path)


def _swapped(pcm):
    b = array.array("h", pcm)
    b.byteswap()
    return b.tobytes()


# ---- where the sound is


def pause(sil, left, right, length):
    """The measured silence between a sound that ends near `left` and one that starts near `right`.

    left None is the start of the file, right None its end. Returns (end of the sound before, start of the
    sound after); (left, left) style zero pauses at the file's edges when no silence is measured there."""
    if left is None:
        lead = [s for s in sil if s[0] <= 0.01 and s[1] <= right + EDGE_TOL_S]
        return (0.0, lead[0][1]) if lead else (0.0, 0.0)
    if right is None:
        tail = [s for s in sil if s[1] >= length - 0.01 and s[0] >= left - EDGE_TOL_S]
        return (tail[-1][0], length) if tail else (length, length)
    # its middle must lie between the two words: a silence inside a sentence is not the pause beside it
    near = [s for s in sil if s[0] < right + EDGE_TOL_S and s[1] > left - EDGE_TOL_S
            and left <= (s[0] + s[1]) / 2 <= right]
    if not near:
        return None
    x, y = max(near, key=lambda s: min(s[1], right + EDGE_TOL_S) - max(s[0], left - EDGE_TOL_S))
    return x, y


def find_run(words, old):
    toks = old.split()
    if not toks:
        raise UsageError("--old is empty")
    hits = [i for i in range(len(words) - len(toks) + 1) if [w[2] for w in words[i:i + len(toks)]] == toks]
    return hits, len(toks)


# ---- the fit


def fit(x1, y1, x2, y2, d):
    """Place a sound of length d where the old one filled [y1, x2], between pauses [x1, y1] and [x2, y2].

    Returns (start, pause after, shift): start sooner first, then end later, then shift what follows."""
    p1, p2, d0 = y1 - x1, y2 - x2, x2 - y1
    m1, m2 = min(MIN_PAUSE_S, p1), min(MIN_PAUSE_S, p2)
    if d <= d0:
        return y1, p2 + (d0 - d), 0.0
    extra = d - d0
    a = min(extra, max(0.0, p1 - m1))
    b = min(extra - a, max(0.0, p2 - m2))
    return y1 - a, p2 - b, extra - a - b


def fade(seg, n_in, n_out):
    seg = array.array("h", seg)
    n = len(seg)
    n_in, n_out = min(n_in, n // 2), min(n_out, n // 2)
    for i in range(n_in):
        seg[i] = int(seg[i] * i / n_in)
    for i in range(n_out):
        seg[n - 1 - i] = int(seg[n - 1 - i] * i / n_out)
    return seg


def gained(seg, db):
    g = 10 ** (db / 20)
    return array.array("h", (max(-32768, min(32767, int(round(v * g)))) for v in seg))


def r3(v):
    return round(v, 3)


# ---- the splice


def splice(take, out, chapter, old, new_take):
    take, new_take, out = T.refuse_links(take), T.refuse_links(new_take), T.refuse_links(out)
    if os.path.lexists(out):
        raise UsageError(f"{out} exists; a splice goes into a new folder")
    parent = os.path.dirname(out)
    if not os.path.isdir(parent):
        raise UsageError(f"{parent} is not a folder; OUT's parent must exist")
    need(take, NEEDED + ("chapters.json",))
    need(new_take)
    notes = []
    if os.path.exists(os.path.join(take, "splice.json")):
        notes.append(f"{take} was itself spliced: its sound is decoded and encoded again once more")

    rows, words = checked_words(take)
    if chapter not in words:
        raise UsageError(f"chapter {chapter} is not in {take}/script-read.md")
    hits, n = find_run(words[chapter], old)
    if len(hits) != 1:
        what = "no run" if not hits else f"{len(hits)} runs"
        raise UsageError(f"--old matches {what} of words in chapter {chapter}; it must match exactly one, "
                         "written as in the script")
    i, j = hits[0], hits[0] + n  # the old sentence is words[chapter][i:j]
    new_rows, new_words = checked_words(new_take)
    nw = [w for k in new_words for w in new_words[k]]
    new_text = " ".join(line for _, line in new_rows)
    if not nw:
        raise UsageError(f"{new_take} holds no words")

    # the script row that holds the old sentence
    count, row_at = 0, None
    for r, (k, line) in enumerate(rows):
        if k != chapter:
            continue
        m = len(line.split())
        if count <= i and j <= count + m:
            row_at = (r, i - count)
        count += m
    if row_at is None:
        raise UsageError("--old runs across two script rows; splice one sentence within one row")

    full, new_full = os.path.join(take, "full.mp3"), os.path.join(new_take, "full.mp3")
    x, y = decode(full), decode(new_full)
    L, Ln = len(x) / RATE, len(y) / RATE
    sil, nsil = C.silences(full), C.silences(new_full)

    flat = [(k, w) for k in words for w in words[k]]
    at = next(n0 for n0, (k, w) in enumerate(flat) if k == chapter and w is words[chapter][i])
    prev = flat[at - 1][1] if at > 0 else None
    nxt = flat[at + n][1] if at + n < len(flat) else None
    a0, b0 = words[chapter][i][0], words[chapter][j - 1][1]
    pre = pause(sil, prev[1] if prev else None, a0, L)
    post = pause(sil, b0, nxt[0] if nxt else None, L)
    for side, p in (("before", pre), ("after", post)):
        if p is None:
            raise UsageError(f"no measured pause {side} the sentence in {full}; it cannot be cut without "
                             "cutting a word")
    x1, y1 = pre
    x2, y2 = post
    npre, npost = pause(nsil, None, nw[0][0], Ln), pause(nsil, nw[-1][1], None, Ln)
    na, nb = npre[1], npost[0]
    if nb <= na:
        raise UsageError(f"{new_full}: no sound measured between its first and last word")

    s, p2_new, shift = fit(x1, y1, x2, y2, nb - na)
    d = nb - na
    # sample indices from here on
    S = lambda t: int(round(t * RATE))  # noqa: E731
    fade_n = S(FADE_S)
    pad1 = min(PAD_S, na, (s - x1) / 2)
    pad2 = min(PAD_S, Ln - nb, p2_new / 2)
    c0 = S(s - pad1)  # the old take is kept up to here
    clip = y[S(na - pad1):S(nb + pad2)]
    shift_n = S(shift)
    tail_start_out = S(y2) + shift_n  # where the next sound starts in OUT
    gap_n = tail_start_out - (c0 + len(clip))  # pause left to fill after the clip
    avail = S(y2) - S(x2)  # the old take's own measured pause after the old sentence
    if gap_n <= avail:
        keep = gap_n
    else:  # not enough: the second half of the old pause, then digital silence
        keep = max(0, min(gap_n, S(y2) - S((x2 + y2) / 2)))
    c1, silence_n = S(y2) - keep, gap_n - keep

    old_db = loudness(x[S(y1):S(x2)]) if x2 > y1 else None
    new_db = loudness(y[S(na):S(nb)])
    gain = round(old_db - new_db, 1) if old_db is not None else 0.0

    head = fade(x[:c0], 0, fade_n) if c0 > 0 else array.array("h")
    body = fade(gained(clip, gain), fade_n, fade_n)
    filler = array.array("h", bytes(2 * silence_n))
    tail = fade(x[c1:], fade_n, 0) if c1 < len(x) else array.array("h")
    z = head + body + filler + tail

    # words, chapters, script
    start_out = c0 / RATE + pad1  # where the new sound starts in OUT
    lo, hi = c0 / RATE, (c0 + len(clip)) / RATE
    new_ws = [[r3(min(max(a - na + start_out, lo), hi)), r3(min(max(b - na + start_out, lo), hi)), w]
              for a, b, w in nw]
    out_words = {}
    for k, ws in words.items():
        if k == chapter:
            out_words[k] = ws[:i] + new_ws + [[r3(a + shift), r3(b + shift), w] for a, b, w in ws[j:]]
        elif list(words).index(k) > list(words).index(chapter):
            out_words[k] = [[r3(a + shift), r3(b + shift), w] for a, b, w in ws]
        else:
            out_words[k] = ws
    r, w0 = row_at
    lines_new = [(k, line) for k, line in rows]
    toks = rows[r][1].split()
    lines_new[r] = (chapter, " ".join(toks[:w0] + new_text.split() + toks[w0 + n:]))

    # check before writing
    fl = [w for k in out_words for w in out_words[k]]
    if not all(a <= b for a, b, _ in fl) or not all(p[1] <= q[0] + 1e-6 for p, q in zip(fl, fl[1:])):
        raise UsageError("internal check failed: word times out of order; nothing written")
    for k in out_words:
        if [w[2] for w in out_words[k]] != [w for c, line in lines_new if c == k for w in line.split()]:
            raise UsageError(f"internal check failed: chapter {k}'s words differ from the script; nothing written")
    expected = L + shift_n / RATE
    if abs(len(z) / RATE - expected) > LENGTH_TOL_S:
        raise UsageError(f"internal check failed: {len(z) / RATE:.3f} s made, {expected:.3f} s expected; "
                         "nothing written")

    end_new = start_out + d
    chapters = None
    cp = os.path.join(take, "chapters.json")
    if os.path.exists(cp):
        ch = load_json(cp)

        def move(t):
            if t >= y2 - 1e-6:
                return r3(t + shift)
            if x2 - 1e-6 <= t:  # in the pause after the sentence
                t2 = t + shift
                return r3(t2 if t2 > end_new else (end_new + y2 + shift) / 2)
            if x1 - 1e-6 <= t <= y1 + 1e-6 and t > start_out:  # in the pause before it, now after its start
                return r3((x1 + start_out) / 2)
            return t
        chapters = {k: [move(a), move(b)] for k, (a, b) in ch.items()}

    parts = shift_parts(words, chapter, i, j, x1, y1, x2, y2, L, start_out, shift, prev, nxt)
    record = {"take": take, "new_take": new_take, "chapter": chapter, "old": old, "new": new_text,
              "cut_out_old": [r3(c0 / RATE), r3(c1 / RATE)], "put_in_new": [r3(na - pad1), r3(nb + pad2)],
              "gain_db": gain, "silence_added_s": r3(silence_n / RATE), "min_pause_s": MIN_PAUSE_S,
              "length": [r3(L), r3(len(z) / RATE)], "shift": parts}

    tmp = tempfile.mkdtemp(prefix=f".{os.path.basename(out)}.partial-", dir=parent)
    try:
        mp3 = os.path.join(tmp, "full.mp3")
        delay = len(encode(z, mp3)) - len(z)
        if 0 < delay < RATE // 10:  # the encoder's start delay: drop that much of the head so no word moves later
            encode(z[delay:], mp3)
        got = len(decode(mp3)) / RATE
        if abs(got - expected) > LENGTH_TOL_S:
            raise UsageError(f"the encoded take is {got:.3f} s, {expected:.3f} s expected; nothing written")
        with open(os.path.join(take, "script-read.md"), encoding="utf-8") as f:
            text = f.read().split("\n")
        n_row = -1
        for li, line in enumerate(text):
            if T.ROW_RE.match(line):
                n_row += 1
                if n_row == r:
                    num = line.strip().strip("|").split("|")[0].strip()
                    text[li] = f"| {num} | {chapter} | {lines_new[r][1]} |"
        with open(os.path.join(tmp, "script-read.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(text))
        C._write(os.path.join(tmp, "words.json"), out_words)
        if chapters is not None:
            C._write(os.path.join(tmp, "chapters.json"), chapters, indent=1)
        if os.path.exists(os.path.join(take, "directions.json")):
            shutil.copyfile(os.path.join(take, "directions.json"), os.path.join(tmp, "directions.json"))
        C._write(os.path.join(tmp, "splice.json"), record, indent=1)
        if os.path.lexists(out):
            raise UsageError(f"{out} appeared while splicing; nothing written there")
        os.rename(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return record, notes


def label(words, chapter, i, j):
    """'chapter K words i+1-j' for a run inside one chapter."""
    return f"chapter {chapter} words {i + 1}-{j}" if j - i > 1 else f"chapter {chapter} word {i + 1}"


def shift_parts(words, chapter, i, j, x1, y1, x2, y2, L, start_out, shift, prev, nxt):
    """Each run of the film with its from and to in TAKE's time and its shift in seconds."""
    order = list(words)
    ci = order.index(chapter)
    parts = []
    before = [f"chapters {order[0]}-{order[ci - 1]}" if ci > 1 else f"chapter {order[0]}"] if ci > 0 else []
    if i > 0:
        before.append(label(words, chapter, 0, i))
    if prev is not None:
        parts.append({"part": ", ".join(before), "from": 0.0, "to": r3(x1), "shift": 0.0})
    parts.append({"part": "the sentence (" + label(words, chapter, i, j) + " in TAKE)", "from": r3(y1),
                  "to": r3(x2), "shift": r3(start_out - y1)})
    after = []
    if j < len(words[chapter]):
        after.append(label(words, chapter, j, len(words[chapter])))
    rest = order[ci + 1:]
    if rest:
        after.append(f"chapters {rest[0]}-{rest[-1]}" if len(rest) > 1 else f"chapter {rest[0]}")
    if nxt is not None:
        parts.append({"part": ", ".join(after), "from": r3(y2), "to": r3(L), "shift": r3(shift)})
    else:
        parts.append({"part": "the end of the take", "from": r3(y2), "to": r3(L), "shift": r3(shift)})
    return parts


def main(argv=None):
    p = argparse.ArgumentParser(description="Put a new reading of one sentence into a finished take.")
    p.add_argument("take")
    p.add_argument("out")
    p.add_argument("--chapter", required=True)
    p.add_argument("--old", required=True, help="the sentence to replace, as written in the script")
    p.add_argument("--new", required=True, dest="new_take", help="a checked sample whose script is the new sentence")
    args = p.parse_args(argv)
    try:
        record, notes = splice(args.take.rstrip("/") or args.take, args.out.rstrip("/") or args.out,
                               args.chapter, args.old, args.new_take.rstrip("/") or args.new_take)
    except (UsageError, T.UsageError, C.UsageError) as exc:
        print(exc, file=sys.stderr)
        return 2
    for n in notes:
        print(n)
    print(f"{args.out}: gain {record['gain_db']:+.1f} dB, "
          f"length {record['length'][0]:.3f} -> {record['length'][1]:.3f} s; shift per part:")
    for part in record["shift"]:
        print(f"  {part['part']}: {part['from']:.3f}-{part['to']:.3f} s, shift {part['shift']:+.3f} s")
    if record["shift"][-1]["shift"] == 0:
        print("no later word moved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
