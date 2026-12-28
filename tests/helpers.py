"""Shared paths and helpers for the film-qc tests."""
import hashlib
import json
import os
import subprocess
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(TESTS)
SKILL = os.path.join(PLUGIN, "skills", "film-qc")
SCRIPTS = os.path.join(SKILL, "scripts")
PROFILE = os.path.join(SKILL, "references", "profile.example.json")
FIXTURES = os.path.join(TESTS, "fixtures")
BAD_FILM = os.path.join(FIXTURES, "bad-film")
CLEAN_FILM = os.path.join(FIXTURES, "clean-film")
SCRIPT_FILM = os.path.join(FIXTURES, "script-film")


def run_script(name, *args, env=None, timeout=300):
    """Run a skill script; return (exit code, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, name), *args],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


def lint_json(film, *extra, profile=PROFILE):
    code, out, err = run_script("shotlint.py", "--film", film, "--profile", profile, "--json", *extra)
    return code, json.loads(out) if out.strip() else None, err


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   stdin=subprocess.DEVNULL, check=True, capture_output=True)


def tree_hash(root):
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            h.update(os.path.relpath(path, root).encode())
            with open(path, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def two_spellings(root):
    """(given, real, collapsed): given is root/x/link/../clips, which the system resolves to the folder `real`;
    dropping the '..' from the text names the folder `collapsed` instead."""
    real, collapsed = os.path.join(root, "y", "clips"), os.path.join(root, "x", "clips")
    for folder in (real, collapsed, os.path.join(root, "y", "sub")):
        os.makedirs(folder)
    os.symlink(os.path.join(root, "y", "sub"), os.path.join(root, "x", "link"))
    return os.path.join(root, "x", "link", "..", "clips"), real, collapsed


def image_width(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width", "-of", "csv=p=0", path],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
    return int(out.strip())
