# The direction record

`direction.json` in the film's folder holds the whole creative direction. `direction.py` reads it and nothing else about the film, so a fact that is not in the record does not exist for the checks. Paths in it start at the film's folder and stay inside it; only the `path` of something the user has and `inherits` may point elsewhere, because no check opens them.

Write the ids, the fixed words and the key names as shown. Write every free text in the language the user reads: these texts are what the user approves.

## Shape

The example is shortened: a real record has two or three directions, or a `single_reason`.

```json
{
  "brief": {
    "goal": {"answer": "set up the app today", "source": "user"},
    "audience": {"answer": "owners of small shops, at the counter", "source": "content: page 1, line 3"},
    "feeling": {"answer": "relief", "source": "assumed"},
    "publish": {"answer": [{"platform": "website", "aspect": "16:9", "length_s": 90, "sound_off": false, "master": true}], "source": "user"},
    "have": {"answer": [{"kind": "captures", "path": "assets/screens", "supplies": ["screen-capture"]}], "source": "user"}
  },
  "must_show": [
    {"id": "m1", "item": "scanning a shelf", "kind": "ui", "carried_by": ["picture"], "screen": {"capture": "assets/screens/scan.png", "use": "redraw"}},
    {"id": "m2", "item": "the count takes ten minutes", "kind": "data", "carried_by": ["text", "narration"]}
  ],
  "speakers": [{"id": "narrator", "role": "guides the viewer"}],
  "turns": [
    {"id": "t1", "feeling": "worried", "where": "opening", "speaking": ["narrator"]},
    {"id": "t2", "feeling": "focused", "where": "the three steps", "speaking": ["narrator"]},
    {"id": "t3", "feeling": "relieved", "where": "last line", "speaking": ["narrator"]}
  ],
  "references": [],
  "local_looks": [],
  "script": null,
  "single_reason": null,
  "recommended": "a",
  "directions": [{
    "id": "a",
    "idea": "one sentence: what the film feels like and why that serves the goal",
    "follows": null, "mixed_from": [], "inherits": null,
    "look": "saas-ui-motion", "format": null, "techniques": ["match-cut"],
    "palette": "role by role: ground, text, accent, what the accent marks",
    "motion": "how things move and what the camera does",
    "pace": "quick",
    "manner": "friend-giving-advice", "music": "light-acoustic", "effects": "soft-interface",
    "turns": {
      "t1": {"colour": "…", "music_on": false, "acting": {"narrator": "…"}},
      "t2": {"colour": "…", "music_on": true, "acting": {"narrator": "…"}},
      "t3": {"colour": "…", "music_on": true, "acting": {"narrator": "…"}}
    },
    "cast": [{"speaker": "narrator", "age": "…", "temperament": "…", "change": "…", "not_like": "…", "accent": null, "accent_source": null}],
    "reasons": [{"text": "…", "source": "brief.goal"}, {"text": "…", "source": "must_show.m1"}],
    "contrasts": [],
    "trade_off": "what this direction gives up",
    "cost": {"effort": "medium", "paid_usd": 0, "tools": ["…"]},
    "shown": {"stills": [], "still_check": null, "motion_clip": null, "sample": null}
  }],
  "kept": [],
  "chosen": null
}
```

## Sources

| Source | Where it may stand | Meaning |
|---|---|---|
| `user` | brief, accent | The user said it |
| `content: <place>` | brief, accent | The content says it at that page, line or file |
| `profile` | brief, accent | The project profile says it |
| `assumed` | brief only | The user answered "you decide" |
| `director.<rule id>` | brief, accent, reasons | That rule of the film's director says it; only in a record with `director` |
| `brief.<field>`, `must_show.<id>`, `turns.<id>`, `speakers.<id>`, `references.<id>` | reasons, reference items, accent | A place in this record |

## Fields

- **`director`**: optional: the director the film follows, `{"name": "…", "version": 1}`, with the name of its folder and the `Version` of its `director.md`. The checks do not look for the folder.
- **`manner`** of the record itself: optional: the narration manner settled before the directions, with the storyline (the `storyboard` skill): a catalogue id or `none`, as in `"manner": "storyteller"`. Every direction, a mix too, then has the same `manner`. Without the field, or with `null`, each direction proposes its own.
- **`must_show.kind`**: `ui`, `data`, `people`, `place`, `object`, `process`, `idea`, `real-footage`. **`carried_by`**: one or more of `picture`, `text`, `narration`. A `ui` item has a `screen`: `{"capture": "<file>", "use": "as-is"}`, `{"capture": "<file>", "use": "redraw"}` or `{"placeholder": true}`.
- **`have`**: what the user already has. `supplies` lists the capabilities it adds: `code-2d`, `code-3d`, `character-rig`, `generated-images`, `screen-capture`, `live-footage`, `physical-animation`. Photographs of real people and places count as `live-footage`; say in `kind` that they are photos, and then leave out formats that need moving film. Nothing at all is `[]` with its source.
- **`speakers`**: the narrator has the id `narrator`. Every other id is a character.
- **`turns`**: three to eight. `speaking` lists who speaks in the turn; the list may be empty.
- **`directions`**: one to three proposals, plus any mixes. One proposal alone needs `single_reason`. `recommended` names one of them.
- **`pace`**: `calm`, `medium`, `quick`.
- **`manner`**, **`effects`** of a direction: a catalogue id or `none`. With `manner: none` the narrator has no acting and no cast entry in that direction.
- **`music`**: a catalogue id, `none`, or the user's own track: `{"file": "…", "vocals": false}`.
- **`cast`**: one entry for each speaker who speaks in some turn. `accent: null` means "not decided yet"; an accent needs an `accent_source`, and `assumed` is not one.
- **`contrasts`**: a clash the film wants: `{"rule": "<rule id>", "turn": "t1", "reason": "…"}`; `turn` is `null` for a rule that is not about one turn.
- **`mixed_from`**: the ids of the directions a mix was made from. **`inherits`**: the earlier film's record, for a series.
- **`local_looks`**: looks of this film only, in the full shape of a catalogue look, plus `"local": true`. A direction names one by its id.
- **`kept`**: the one or two directions the user kept. **`chosen`**: `{"direction": "a", "date": "YYYY-MM-DD"}`.
- **`shown.still_check`**: the fresh reader's result, `{"stills": [{"file": "…", "sha256": "…"}], "open": []}`.

## References

A film the user wants to follow or to avoid: `{"id": "r1", "use": "follow", "file": "refs/film.mp4", "not_followed": null, "items": [...]}`. `use: avoid` needs no items.

A film to follow has one item for each `what`: `cuts`, `type`, `colour`, `enter-leave`, `easing`, `transitions`, `sound`, `different`. Each item is `{"what": "…", "found": "…", "mark": "take", "reason": "…", "source": "brief.goal"}`, with `mark` one of `take`, `leave`, `change`. `sound` alone may be `{"what": "sound", "mark": "not-read"}`.

With exactly one film to follow, one direction has `"follows": "r1"`, or `not_followed` says why none does.

## Rules of `check`

| Rule id | What it finds | May be a deliberate contrast |
|---|---|---|
| `music-vocals` | Music with vocals is on in a turn where someone speaks | Yes, per turn |
| `effects-material` | The effects palette shares no material word with the look | Yes |
| `narration-length` | The script needs more seconds than the film has, at the profile's speaking rate; a note says when it could not be checked | Yes |
| `sound-off` | A cut watched without sound has a must-show item that only the narration carries | Yes |
| `brief` | A question without an answer and a source | No |
| `cells` | A turn without its colour, its music, or the acting of someone who speaks in it | No |
| `cast` | A speaker without a cast entry, an entry without age or temperament, an accent without a source | No |
| `reasons` | No reason, a reason that points to nothing in the record, no trade-off | No |
| `parts` | An unknown id, more than one format or three techniques, a banned part, a part whose needs nothing supplies, a manner other than the record's own `manner`, a look rated `poor` for an item its picture must carry | No |
| `alternatives` | Two proposals with the same look, or with the same manner, music and pace. With a `manner` in the record, sharing it does not count, and only music and pace are compared. After the user keeps some: kept directions with the same look or with different manners. With a `director` in the record, a shared look, or a shared manner, music and pace, is only a note: the director may settle them | No |
| `reference` | A film to follow with an item missing or unmarked, or one such film that nothing follows and no reason why | No |
| `shape` | The record is not in the form above | No |
| `screens`, `shown`, `still-check` | Stage `show` only: a `ui` item without a capture file or placeholder; a missing still, sample or motion clip; stills unchecked, changed or with an open fault | No |
