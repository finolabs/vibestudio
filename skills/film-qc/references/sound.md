# Sound register

`sound.json` in the film's folder lists every sound the film uses: where it comes from, under which licence, and which cues of the [cue file](cues.md) it belongs to. `scripts/soundcheck.py` checks it, and the mix, against the cue file.

It does not judge whether a sound fits. A person listens.

## Fields

| Field | Meaning |
|---|---|
| `version` | Format version, a number. This page describes `1`. |
| `limits` | `hole_s`: the longest silence that needs no reason, in seconds. `part_lu`: how far, in LU, a shot's loudness may be from the whole mix. Both above 0. Neither has a built-in value: a missing one makes its check NOT CHECKED. |
| `sounds` | A list, one entry per sound, see below. |
| `quiet` | Silences and quiet parts that are meant: `{"from", "to", "reason"}` in film seconds. May be empty. |

Each sound:

| Field | Meaning |
|---|---|
| `id` | Its name, unique in the register. |
| `file` | A path inside the film folder, relative, without `..` or links. |
| `kind` | `effect`, `music` or `ambience`. |
| `status` | `draft`, `pending` or `approved`. |
| `belongs_to` | What the sound stands for (a character, an app, the film's theme). |
| `source` | Where it comes from. |
| `licence` | Text such as "own work, made by build_x.py", or the licence's name with its address. |
| `cues` | The ids of the cues it sounds at. An effect needs at least one. |
| `enters`, `grows`, `settles` | Optional, music only: the cue where the theme enters, grows and settles. |
| `level_db` | Optional: its level against the voice. Recorded, not checked. |
| `gives_way_to` | Optional: what it is turned down for. Recorded, not checked. |

Unknown fields are ignored.

## Example

```json
{
  "version": 1,
  "limits": {"hole_s": 0.8, "part_lu": 7},
  "sounds": [
    {"id": "paper-tap", "file": "sounds/paper-tap.wav", "kind": "effect", "status": "approved",
     "belongs_to": "the Pebble Notes app", "source": "synthesised for this film",
     "licence": "own work, made by build_tap.py", "cues": ["02-click-copy", "02-sent"], "level_db": -14},
    {"id": "theme", "file": "sounds/theme.wav", "kind": "music", "status": "pending",
     "belongs_to": "the film", "source": "composed for this film",
     "licence": "own work, made by build_theme.py", "cues": [], "enters": "03-turn-1", "gives_way_to": "voice"}
  ],
  "quiet": [{"from": 11.6, "to": 12.4, "reason": "the logo holds in silence"}]
}
```

## `register FILM_DIR --cues CUES.json [--final]`

FOUND: a cue with `"sounds": true` that no sound names; a sound naming a cue that is not in the cue file or has `"sounds": false`; an effect with no cue; a missing file; an empty `source` or `licence`; two ids alike. A `draft` or `pending` sound is listed as NOT CHECKED, and is FOUND with `--final`.

## `mix FILM_DIR MIX --cues CUES.json [--effects STEM]`

`MIX` is the finished film or its sound. `STEM` is the effects alone, on the film's own timeline. Either one longer than 1800 s (30 minutes) is refused.

| Check | Measure |
|---|---|
| length | The mix's sound ends more than a frame before the cue file's `end`. A frame is the mix's own picture frame, or 1/24 s when it has no picture. |
| holes | A stretch longer than `limits.hole_s` in which every channel stays under -60 dB, after what `quiet` covers is taken away. A `quiet` span reaches one frame past its ends. |
| parts | Each shot's integrated loudness (ITU-R BS.1770 gating of ffmpeg's `ebur128` momentary values) is further than `limits.part_lu` from the whole mix's. A shot wholly inside `quiet` is left out. A shot with no full 400 ms block, so anything under 0.4 s and some up to 0.5 s, is NOT CHECKED. |
| sounding cues | Needs `--effects`. The stem is read in 10 ms steps. From 0.10 s before the cue to 0.25 s after it, some step must be above -60 dB and at least 3 dB above the median of the 100 ms before that step, or the cue is FOUND. A cue named only by music or ambience is NOT CHECKED, as the stem does not hold it. |

Limits of the last measure: a sound that fades in slowly, or starts under a louder one that is still ringing, may be reported although it is there; another effect starting inside the window counts for this cue. Listen at the time named. The 3 dB was set on one film, so a soft or overlapped sound may still be reported.

## Result

One line per finding or check: FOUND, CLEAN or NOT CHECKED. Exit 0 nothing found, 1 at least one FOUND, 2 bad usage or an unreadable or invalid file, which includes a film with no `sound.json`.
