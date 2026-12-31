# Cue file

One JSON file per build of a film holds the film's times: where each shot starts and ends, and when each cue happens (a click, a page turn, typed text, a word the picture is keyed to). Nobody copies these times by hand.

- **Written by** the film's build, every time it builds, from the same values it uses to place the picture. When a narration line changes length, the build moves the shots and writes the new times here.
- **Read by** the sound mix, which places each sound effect at its cue's `time` instead of holding literal seconds, and by `scripts/buildcompare.py`, which compares two builds of the film, and by `scripts/soundcheck.py`, which checks the sound register and the mix ([sound.md](sound.md)). While no cue carries `sounds`, it does not check whether sounding cues are heard.
- A word that the picture or a sound is keyed to belongs here as a cue (for example a click that lands on a spoken word). Then the mix and the compare follow the word when the take changes.

`buildcompare.py check CUES.json` refuses a file that breaks the rules below and names the entry.

## Fields

All times are film seconds from the film's first frame, as finite numbers. Times are compared with a tolerance of one microsecond for rounding; when `buildcompare.py` picks the frames to compare, and when it decides whether a move is more than one frame, it also allows for times rounded to the millisecond.

| Field | Type | Meaning |
|---|---|---|
| `version` | number | Format version. This page describes `1`. |
| `end` | number | The film's end: the time of its last frame's end. Nothing lies past it. |
| `shots` | list | Every shot, each `{"id", "start", "end"}`. `id` is a non-empty string, unique among shots. `start` ≥ 0, `end` > `start`, `end` ≤ the film's end. Shots do not overlap; gaps are allowed. |
| `cues` | list | Every cue, each `{"id", "shot", "time", "what"}`. `id` is a non-empty string, unique among cues. `shot` names a shot in `shots`; `time` lies inside that shot (its ends included). `what` says what happens, in a few words. `sounds` is optional, `true` or `false`: whether this event is heard. May be empty. |

Unknown fields are ignored, so a build may add its own (for example a cue's word or sound level).

## Ids stay the same between builds

A shot or cue keeps its `id` when the film is built again. The compare matches shots and cues by id, so a renamed id reads as one removed and one added. Give a new id only to a new shot or a new cue.

## Example

```json
{
  "version": 1,
  "end": 12.4,
  "shots": [
    {"id": "01", "start": 0, "end": 4.2},
    {"id": "02", "start": 4.2, "end": 9.0},
    {"id": "03", "start": 9.0, "end": 12.4}
  ],
  "cues": [
    {"id": "02-click-copy", "shot": "02", "time": 5.36, "what": "the hand clicks Copy on the word 'copy'"},
    {"id": "02-sent", "shot": "02", "time": 6.8, "what": "the message is sent"},
    {"id": "03-turn-1", "shot": "03", "time": 10.1, "what": "a slide turns"}
  ]
}
```
