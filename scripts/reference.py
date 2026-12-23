#!/usr/bin/env python3
"""Measure the cuts of a film to follow and extract its frames.

Usage:
  reference.py overview --film FILE --out DIR
  reference.py frames --film FILE --start S --end S --out DIR

overview writes cuts.json and up to 4 contact sheets (sheet-01.png ...) with the time on each tile.
frames writes every frame between S and E (at most 2 s) as frame-<seconds>s.png.
The film comes from outside: it must be a regular local file of at most 30 minutes, and ffmpeg may
open nothing but that file. --out must be new or empty. Exit 0 done, 2 any error (one line).
"""
import argparse
import json
import math
import os
import re
import stat
import struct
import subprocess
import sys
import zlib

MAX_DURATION_S = 30 * 60
MAX_PASSAGE_S = 2.0
TIMEOUT_S = 600
THRESHOLD = 0.3
TILE_W = 240
COLS, ROWS, MAX_SHEETS = 10, 6, 4
MAX_ASPECT = 4  # longer side over shorter side
MAX_SIDE = 8192
MAX_PASSAGE_FRAMES = 240
# Demuxers for ordinary single-file video. Playlists (hls, concat), image sequences and
# other containers that can name further files are refused.
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,flv,mpegts"
SAFE_IN = ["-protocol_whitelist", "file", "-format_whitelist", FORMATS]
# A take or a music track may also be a plain audio file; still local files only, no playlists.
AUDIO_IN = ["-protocol_whitelist", "file", "-format_whitelist", FORMATS + ",mp3,wav,flac,ogg,aac"]
STILLS = ((b"\x89PNG", "png_pipe"), (b"\xff\xd8\xff", "jpeg_pipe"), (b"BM", "bmp_pipe"))  # first bytes, demuxer
GLYPHS = {  # 3x5 pixel digits for the time labels
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
    "8": "111101111101111", "9": "111101111001111", ":": "000010000010000", ".": "000000000000010",
}


class RefError(Exception):
    pass


def run(cmd, binary=False):
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RefError(f"{cmd[0]} took longer than {TIMEOUT_S} s") from None
    except OSError as exc:
        raise RefError(f"cannot run {cmd[0]}: {exc}") from None
    err = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        last = err.strip().splitlines()[-1] if err.strip() else f"exit {proc.returncode}"
        raise RefError(f"{cmd[0]} cannot read the film: {last}")
    return (proc.stdout if binary else proc.stdout.decode("utf-8", "replace")), err


def ffmpeg(*args, binary=False):
    return run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", *args], binary=binary)


def filter_log(err, name):
    """Only the stderr lines that the named filter logged. ffmpeg indents the film's own metadata,
    so a forged value in a tag such as title never starts a line with a filter's prefix."""
    rx = re.compile(rf"^\[(?:Parsed_)?{name}(?:_\d+)? @ 0x[0-9a-f]+\] ")
    return "\n".join(line for line in err.splitlines() if rx.match(line))


def film_input(path):
    """The film as an ffmpeg input that cannot be read as an option or another protocol. The path stays as given:
    collapsing a '..' that follows a linked folder would name another file than the one checked."""
    try:
        st = os.stat(path)
    except OSError as exc:
        raise RefError(f"film {path}: {exc.strerror}") from None
    if not stat.S_ISREG(st.st_mode):
        raise RefError(f"film {path}: not a regular file")
    return "file:" + path


def media_in(path):
    """ffmpeg input arguments for a film or a still. A still is known by its first bytes and read as that one
    image: left to itself, ffmpeg reads a name such as a%02d.jpg as a sequence of other files."""
    src = film_input(path)
    with open(path, "rb") as f:
        head = f.read(12)
    kind = "webp_pipe" if head[:4] == b"RIFF" and head[8:] == b"WEBP" else next(
        (demuxer for magic, demuxer in STILLS if head.startswith(magic)), None)
    return [*(["-protocol_whitelist", "file", "-f", kind] if kind else SAFE_IN), "-i", src]


SHOWN = "stream=width,height:stream_side_data=rotation:stream_tags=rotate"  # what shown_size reads, for ffprobe


def shown_size(stream):
    """(width, height) of the picture as shown: ffmpeg turns it upright, so a quarter turn swaps the stored sides."""
    w, h = int(stream["width"]), int(stream["height"])
    turns = [d.get("rotation") for d in stream.get("side_data_list", []) if "rotation" in d]
    turn = int(float(turns[0] if turns else stream.get("tags", {}).get("rotate", 0)))
    return (h, w) if turn % 180 == 90 else (w, h)


def probe(src):
    out, _ = run(["ffprobe", "-v", "error", *SAFE_IN, "-select_streams", "v:0", "-show_entries",
                  SHOWN + ":format=duration", "-of", "json", src])
    try:
        data = json.loads(out)
        (w, h), dur = shown_size(data["streams"][0]), float(data["format"]["duration"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise RefError("the film has no video stream with a known duration") from None
    if min(w, h) < 1 or max(w, h) > MAX_SIDE or max(w, h) > MAX_ASPECT * min(w, h):
        raise RefError(f"the film's frame is {w}x{h}; the limits are {MAX_SIDE} px a side and {MAX_ASPECT}:1")
    if dur > MAX_DURATION_S:
        raise RefError(f"the film lasts {dur:.0f} s; the limit is {MAX_DURATION_S} s")
    return w, h, dur


def out_dir(path, keep=()):
    """Create the output folder; one that exists may hold only the files named in keep."""
    if os.path.exists(path):
        if not os.path.isdir(path) or set(os.listdir(path)) - set(keep):
            raise RefError(f"--out {path} must be a new or empty folder" + "".join(f" ({k} may be in it)" for k in keep))
    else:
        try:
            os.makedirs(path)
        except OSError as exc:
            raise RefError(f"--out {path}: {exc.strerror}") from None
    return path


def png(path, w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def stamp(buf, bw, x0, y0, label, scale=3):
    """Write label in white on a black box into the RGB bytearray buf of width bw."""
    cw = 4 * scale
    box_w, box_h = len(label) * cw + scale, 7 * scale
    for y in range(y0, y0 + box_h):
        for x in range(x0, x0 + box_w):
            buf[(y * bw + x) * 3:(y * bw + x) * 3 + 3] = b"\x00\x00\x00"
    for i, ch in enumerate(label):
        g = GLYPHS[ch]
        for gy in range(5):
            for gx in range(3):
                if g[gy * 3 + gx] == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            x = x0 + scale + i * cw + gx * scale + dx
                            y = y0 + scale + gy * scale + dy
                            buf[(y * bw + x) * 3:(y * bw + x) * 3 + 3] = b"\xff\xff\xff"


def clock(t):
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def overview(film, out, keep=()):
    src = film_input(film)
    w, h, dur = probe(src)
    out_dir(out, keep)
    _, err = ffmpeg(*SAFE_IN, "-i", src, "-map", "0:v:0", "-t", str(MAX_DURATION_S), "-an", "-vf",
                    f"select='gt(scene,{THRESHOLD})',showinfo", "-f", "null", "-")
    cuts = [round(float(x), 3) for x in re.findall(r"pts_time:\s*([0-9.]+)", filter_log(err, "showinfo"))]
    shots = len(cuts) + 1
    with open(os.path.join(out, "cuts.json"), "w", encoding="utf-8") as f:
        json.dump({"duration_s": round(dur, 3), "cuts": cuts, "shots": shots,
                   "average_shot_s": round(dur / shots, 3), "threshold": THRESHOLD}, f, indent=2)

    per_sheet = COLS * ROWS
    step = max(1.0, dur / (per_sheet * MAX_SHEETS))
    tw, th = TILE_W, max(2, int(round(TILE_W * h / w / 2)) * 2)
    raw, _ = ffmpeg(*SAFE_IN, "-i", src, "-map", "0:v:0", "-t", str(MAX_DURATION_S), "-an", "-vf",
                    f"fps=1/{step:.6f}:round=up,scale={tw}:{th}", "-frames:v", str(per_sheet * MAX_SHEETS), "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "pipe:1", binary=True)
    size = tw * th * 3
    tiles = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)][:per_sheet * MAX_SHEETS]
    pad = 4
    sheets = []
    for n in range(0, len(tiles), per_sheet):
        group = tiles[n:n + per_sheet]
        cols = min(COLS, len(group))
        rows = math.ceil(len(group) / cols)
        sw, sh = cols * (tw + pad) + pad, rows * (th + pad) + pad
        buf = bytearray(b"\xff" * (sw * sh * 3))
        for k, tile in enumerate(group):
            x0, y0 = pad + (k % cols) * (tw + pad), pad + (k // cols) * (th + pad)
            for y in range(th):
                o = ((y0 + y) * sw + x0) * 3
                buf[o:o + tw * 3] = tile[y * tw * 3:(y + 1) * tw * 3]
            stamp(buf, sw, x0, y0, clock((n + k) * step), scale=2 if th < 120 else 3)
        name = f"sheet-{len(sheets) + 1:02d}.png"
        png(os.path.join(out, name), sw, sh, buf)
        sheets.append(name)
    print(f"{shots} shots, {len(cuts)} cuts, average {dur / shots:.2f} s; {len(tiles)} tiles every "
          f"{step:g} s in {len(sheets)} sheets -> {os.path.abspath(out)}")


def frames(film, start, end, out):
    src = film_input(film)
    _, _, dur = probe(src)
    if not (0 <= start < end <= dur + 1e-6) or end - start > MAX_PASSAGE_S + 1e-9:
        raise RefError(f"--start and --end must lie within the film (0 to {dur:.2f} s), "
                       f"start before end, at most {MAX_PASSAGE_S:g} s apart")
    out_dir(out)
    pattern = os.path.join(out, "raw-%05d.png")
    _, err = ffmpeg(*SAFE_IN, "-ss", f"{start:.3f}", "-i", src, "-map", "0:v:0", "-t", f"{end - start:.3f}", "-an",
                    "-vf", "showinfo", "-fps_mode", "passthrough", "-frames:v", str(MAX_PASSAGE_FRAMES),
                    "file:" + pattern)
    times = [float(x) for x in re.findall(r"pts_time:\s*(-?[0-9.]+)", err)]
    names = sorted(n for n in os.listdir(out) if n.startswith("raw-"))
    for i, name in enumerate(names):
        t = start + (times[i] if i < len(times) else 0.0)
        os.replace(os.path.join(out, name), os.path.join(out, f"frame-{i + 1:03d}-{t:09.3f}s.png"))
    print(f"{len(names)} frames from {start:g} s to {end:g} s -> {os.path.abspath(out)}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Measure cuts and extract frames of a film to follow.")
    sub = p.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("overview")
    f = sub.add_parser("frames")
    for s in (o, f):
        s.add_argument("--film", required=True)
        s.add_argument("--out", required=True)
    f.add_argument("--start", type=float, required=True)
    f.add_argument("--end", type=float, required=True)
    args = p.parse_args(argv)
    try:
        if args.cmd == "overview":
            overview(args.film, args.out)
        else:
            frames(args.film, args.start, args.end, args.out)
    except RefError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
