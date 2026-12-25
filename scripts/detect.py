"""Detectors shared by film-qc and video-review. Each returns plain data and raises RefError.

Every detector reads through reference.py's hardened input: a regular local file, the file protocol and
single-file formats only. probe, yavg and freezes came from film-qc's framecritic.py and also read a still;
safe=True refuses one.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reference import (MAX_DURATION_S, SAFE_IN, SHOWN, RefError, film_input, filter_log, media_in, run,  # noqa: E402
                       shown_size)

BLACK_MIN_S = 0.1
BLACK_PIX_TH = 0.10
FULL_SCALE_DB = -0.001


def _input(path, safe):
    return [*SAFE_IN, "-i", film_input(path)] if safe else media_in(path)


def _scan(path, *args):
    """Run one analysis filter over the hardened film; return ffmpeg's log."""
    _, err = run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", *_input(path, True),
                  "-t", str(MAX_DURATION_S), *args, "-f", "null", "-"])
    return err


def probe(path):
    """(width, height, seconds or None) of the picture as shown."""
    if not os.path.isfile(path):
        raise RefError(f"input not found: {path}")
    out, _ = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                  SHOWN + ":format=duration", "-of", "json", *media_in(path)])
    data = json.loads(out)
    if not data.get("streams"):
        raise RefError(f"no video stream in {path}")
    dur = data.get("format", {}).get("duration")
    return *shown_size(data["streams"][0]), float(dur) if dur not in (None, "N/A") else None


def yavg(path, at, safe=False):
    seek = [] if at is None else ["-ss", f"{at:.3f}"]
    out, _ = run(["ffmpeg", "-nostdin", "-hide_banner", *seek, *_input(path, safe), "-frames:v", "1", "-vf",
                  "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"])
    m = re.search(r"YAVG=([\d.]+)", out)
    if not m:
        raise RefError("could not measure the first frame's luma")
    return float(m.group(1))


def freezes(path, start, length, min_s, safe=False):
    try:
        min_s = float(min_s)  # formatted as a number below, so no text can reach the filter
    except (TypeError, ValueError, OverflowError):  # OverflowError: an integer too large for a float
        raise RefError(f"freeze threshold is not a number: {min_s!r}") from None
    _, err = run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
                  *_input(path, safe), "-map", "0:v:0", "-vf", f"freezedetect=n=0.003:d={min_s!r}", "-f", "null", "-"])
    err = filter_log(err, "freezedetect")
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", err)]
    return [(a, ends[i] if i < len(ends) else length) for i, a in enumerate(starts)]


def blacks(path):
    """[(start, end)] of black picture lasting at least BLACK_MIN_S."""
    err = _scan(path, "-map", "0:v:0", "-an", "-vf", f"blackdetect=d={BLACK_MIN_S}:pix_th={BLACK_PIX_TH}")
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)",
                                                           filter_log(err, "blackdetect"))]


def silences(path, noise_db, min_s):
    """[(start, end)] where the first sound stream stays below noise_db for at least min_s.
    end is None when the silence runs to the end and ffmpeg reports no end."""
    err = _scan(path, "-map", "0:a:0", "-vn", "-af", f"silencedetect=n={noise_db}dB:d={min_s}")
    err = filter_log(err, "silencedetect")
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", err)]
    return [(max(0.0, a), ends[i] if i < len(ends) else None) for i, a in enumerate(starts)]


def loudness(path):
    """Integrated loudness (LUFS), loudness range (LU) and true peak (dBTP) of the first sound stream."""
    err = _scan(path, "-map", "0:a:0", "-vn", "-af", "ebur128=peak=true")
    summary = err[err.rfind("Summary:"):]
    found = {}
    for key, rx in (("integrated_lufs", r"I:\s*(-?[\d.]+|-inf)\s*LUFS"), ("range_lu", r"LRA:\s*(-?[\d.]+)\s*LU"),
                    ("true_peak_dbtp", r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS")):
        m = re.search(rx, summary)
        if not m:
            raise RefError("ebur128 gave no loudness summary")
        found[key] = None if m.group(1) == "-inf" else float(m.group(1))
    return found


def clipping(path):
    """Share of samples at full scale, after conversion to 16 bit so overs count as full scale."""
    err = _scan(path, "-map", "0:a:0", "-vn", "-af", "aformat=sample_fmts=s16,astats=measure_perchannel=none")
    overall = err[err.rfind("Overall"):]
    try:
        peak_db = float(re.search(r"Peak level dB:\s*(-?[\d.]+|-inf)", overall).group(1))
        count = float(re.search(r"Peak count:\s*([\d.]+)", overall).group(1))
        samples = float(re.search(r"Number of samples:\s*([\d.]+)", overall).group(1))
    except (AttributeError, ValueError):
        raise RefError("astats gave no overall statistics") from None
    return round(count / samples, 6) if samples and peak_db >= FULL_SCALE_DB else 0.0


def changes(path, start, end):
    """Scene-change times (film seconds) from start up to, not including, end."""
    _, err = run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-ss", f"{start:.3f}", *_input(path, True),
                  "-t", f"{end - start:.3f}", "-map", "0:v:0", "-an", "-vf", "scdet=s=1", "-f", "null", "-"])
    times = [round(start + float(t), 3) for t in re.findall(r"lavfi\.scd\.time:\s*([\d.]+)", filter_log(err, "scdet"))]
    return [t for t in times if t < end - 1e-3]
