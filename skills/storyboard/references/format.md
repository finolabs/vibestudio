# The storyboard record

`storyboard.json` lies in the film's folder and holds the whole sketched storyboard: the script's lines, the scenes, the panels and, once the owner has said yes, the approval. `scripts/storyboard.py` turns it into the page the owner reads, checks it and records the approval. It never draws, and calls no model and no network.

```bash
python3 storyboard.py page storyboard.json --out storyboard.html
python3 storyboard.py check storyboard.json [--shots SHOTS.md]
python3 storyboard.py approve storyboard.json --page storyboard.html --by "Ada" --words "Yes, film it like this."
```

## Example

```json
{
  "title": "The lost lamp",
  "language": "en",
  "none": "none",
  "frame": {
    "size": [1080, 1920],
    "covered": [
      {"name": "platform buttons", "box": [960, 700, 1080, 1440]},
      {"name": "platform text", "box": [0, 1440, 1080, 1920]}
    ]
  },
  "notes": ["The last line is a stand-in until the lamp maker has answered."],
  "script": [
    {"id": "1", "speaker": "Ada", "line": "Who took my lamp?", "to": "Ben"},
    {"id": "2", "speaker": "Ben", "line": "Not me.", "to": "Ada"}
  ],
  "scenes": [
    {
      "id": "1",
      "title": "The empty hook",
      "context": "The film opens; the lamp has just gone",
      "place": "Lamp stall",
      "light": "Early morning, low sun from the left",
      "space": "Stall in the middle, Ada behind it, camera in front",
      "plan": [
        {"kind": "object", "at": [50, 30], "size": [40, 12], "label": "Stall"},
        {"kind": "character", "at": [50, 16], "label": "Ada"},
        {"kind": "camera", "at": [50, 52], "turn": 0, "label": "Camera"},
        {"kind": "path", "points": [[70, 30], [92, 18]], "label": "To the road"}
      ],
      "panels": [
        {
          "id": "1a",
          "seconds": [0, 4],
          "picture": "panels/1a.png",
          "lines": ["1", "2"],
          "who": ["Ada"],
          "absent_reason": "Ben is only heard, from behind the stall",
          "action": "Ada reaches for the hook and stops, puzzled",
          "size": "medium",
          "angle": "eye level",
          "move": "still",
          "effects": "none",
          "change": "hard cut",
          "text": "A sign: LAMPS",
          "marks": [{"at": [8, 30], "text": "LAMPS"}],
          "sound": "a hook creaks"
        }
      ]
    }
  ]
}
```

## Fields

Texts are in the owner's language, in short phrases. A field with nothing in it says the record's word for "none", so that the owner can tell a decision from a gap. An empty text, `-`, `?`, `…`, `tbd`, `todo` and `n/a` count as gaps.

| Field | What it holds |
|---|---|
| `title` | The film's title |
| `language` | The language of the page, as a tag such as `en` or `pt-BR` |
| `none` | The word that marks a field left empty on purpose; `none` when absent |
| `labels` | The page's own words in the owner's language, see "Labels"; English where one is absent |
| `frame.size` | Width and height of the film's master cut, copied from the film's spec |
| `frame.covered` | Optional. Areas to keep clear, each a `name` and a `box` [x0, y0, x1, y1] in pixels of `frame.size`: what the platform covers, and the room kept for captions |
| `notes` | Optional. Sentences for the top of the page, such as what is still open, and how the characters address each other: one sentence for each speaker and listener, with what the speaker calls the other and what it calls itself |
| `script[]` | The lines in order: `id`, `speaker`, `line`, and optional `to`, see "Who is spoken to" |
| `scenes[]` | `id`, `title`, `context` (what has just happened, why this scene follows), `place`, `light` (time and light in words), `space` (who and what stands where, and the camera), `plan`, `panels` |
| `plan` | The same space drawn from above, see "Plan from above"; or the word for "none" |

Each panel is one shot:

| Field | What it holds |
|---|---|
| `id` | Its name, unique in the film; the shot list refers to it |
| `seconds` | [start, end] in the film, estimated |
| `picture` | A PNG, JPEG, BMP or WebP inside the film's folder, as a relative path without links. A panel drawn as SVG is rendered to PNG first |
| `lines` | The ids of the script lines spoken in it |
| `who` | Optional. A list of the names of those in the picture; `[]` says that nobody is |
| `absent_reason` | Optional. Why someone a line is spoken to is not in the picture. The page shows it to the owner. The word for "none" is no reason |
| `silent` | `true` when nobody speaks; then `lines` is empty |
| `action` | Action and feeling |
| `size`, `angle`, `move` | The camera, a few words each; a camera that does not move is "still". Keep `size` and `angle` to the bare term; the shot list is compared with them |
| `effects`, `change` | Effects; the change to the next panel |
| `text`, `marks` | Text on screen in words. `marks` is optional and places text on the picture: `at` is the left and top edge in percent of the picture, `small: true` is for a source line |
| `sound` | Sound |
| `covered_reason` | Optional. Why drawing in a covered area may stay. The page shows it to the owner. The word for "none" is no reason |

### Who is spoken to

`to` is one name or a list, written as in `speaker` and `who`; letter case does not matter. `viewer` always means whoever watches the film, in every language and also when the record's word for "none" is `Viewer`: such a line needs nobody in the picture, and the page shows the label `viewer` instead. No character may be called `viewer` in `who`. A character who speaks to itself is named in `to` like any other. `"to": null` is the same as no `to`.

### Plan from above

The plan is 100 wide and 60 high, seen from above. Each item has a `kind` and may have a `label` and a `side` for it (`left`, `right`, `above`, `below`).

| `kind` | Drawn as | Needs |
|---|---|---|
| `character` | grey dot | `at` |
| `object` | box, or a circle with `round: true` | `at` (its middle), optional `size` |
| `room` | outline, round with `round: true` | `at` (its middle), `size` |
| `camera` | camera; `turn` 0 looks up the plan, 90 looks right | `at` |
| `path` | dashed line | `points`, two or more |

### Labels

`labels` may hold: `settles`, `settles_text`, `open`, `open_text` (what the approval settles and what it does not), `context`, `place`, `light`, `space`, `plan`, `action`, `camera`, `effects`, `change`, `text`, `sound`, `silent`, `viewer` (a line spoken to whoever watches), `absent` (shown before an `absent_reason`), `covered`, `gap` (shown for a field nobody has filled), `panel`. Any other name is refused, so that a misspelt one is noticed.

## The page

One HTML file with the pictures inside it, so it can be sent as it is. It carries a fingerprint of the record and the pictures it shows, which `approve` compares. Nothing on it loads from the network, and text from the record is shown as text. `page` stops when a picture is missing. It does not overwrite a file it did not write unless `--force` is given, and never the record or a panel.

## The checks

One line each: FOUND, CLEAN or NOT CHECKED. What a check lacks makes it NOT CHECKED, never CLEAN; so does having nothing to look at, such as a script without lines. Exit: 0 nothing found, 1 at least one FOUND, 2 usage, unreadable or invalid input. A number too large to be written back, such as `1e9999`, is invalid.

| Check | Found |
|---|---|
| `lines` | a script line no panel speaks; a panel that names a line the script does not have |
| `silence` | a panel without a line that is not marked silent, or marked silent with a line |
| `addressed` | a line spoken to someone who is not in `who` of a panel that speaks it, without an `absent_reason` that says why; a name in `to` that speaks no line and is in no panel's `who`, probably misspelt |
| `fields` | a field that is empty and does not say "none"; a scene without a panel |
| `pictures` | a picture that is missing or cannot be read |
| `shape` | a picture more than 1 % off the film's shape |
| `colour` | a picture with colour |
| `covered areas` | drawing, or the start of a mark, in an area of `frame.covered`, without a `covered_reason` that says why |
| `approval` | a line, scene or panel changed, added, removed or moved since the approval |
| `shots` | with `--shots`, a shot that departs from its approved panel and gives no reason |

### Addressed

NOT CHECKED when no line has `to`, as in a record written before version 0.7.0; when only some lines have it, for the others; and when a panel that speaks such a line has no `who`, or a gap in it. When every panel that speaks the line gives an `absent_reason`, a name found nowhere else is NOT CHECKED instead of FOUND: it may be someone the film never shows, so read its spelling. A panel whose `absent_reason` is accepted has a line of its own with that reason: CLEAN, or NOT CHECKED when anything the check needs is missing anywhere in the record. A reason longer than 200 characters is shortened in that line; the page shows it whole. The check compares names only. It does not see whom the picture shows, nor a name that is called inside a line but is not in `to`. It has been run on invented records only, not on a film.

### Colour

A pixel has colour when its highest and lowest channel are more than 16 of 255 apart; a picture has colour when more than 0.01 % of its pixels do. It is measured at 540 pixels wide at most, on white where the picture is transparent.

### Covered areas

A pixel is drawing when it is at least 100 of 255 lighter or darker than the picture's median, which is its paper. An area holds drawing when that is more than 1 % of it. The script cannot tell a foot from the line of a floor: scenery drawn in strong lines is found too. If it may stay, say why in `covered_reason`. An area smaller than one pixel of the picture as measured (540 pixels wide at most) is NOT CHECKED. Faint lines, flat light grey and a small figure in a large area can pass, so look at the panels as well.

### What the thresholds were measured on

On few pictures: the 25 panels of one film, all drawn by one image model in grey pencil on white and approved by the film's owner, and copies of three of them coloured or compressed for the purpose. Take every threshold as a starting value.

| Measure | The approved panels | Copies made for the purpose |
|---|---|---|
| Colour: channels more than 16 apart | none; the largest gap in any pixel was 9 | found: a red square 12 pixels wide (0.012 % of the picture), a thin blue line (0.23 %), a pale yellow wash (3.2 to 3.5 %), brown pencil lines (5.8 to 9.2 %), cream and warmer paper. Not found: ivory paper such as #F4F1EA, and grey panels saved as strongly compressed JPEG |
| Drawing at the bottom, y 1440 to 1920 | found in all 25: feet, wheels and floors, 1.8 to 11.4 %, and 45 % under a dark floor | none |
| Drawing in the caption room, y 166 to 480 | found in 5: 1.8 to 5.7 %; the other 20 had less than 0.5 % | none |
| Drawing under the buttons, x 960 to 1080, y 700 to 1440 | found in 21: 1.2 to 11.7 %; the other 4 had less than 0.5 % | none |

The limit of 1 % was set after these numbers were seen, in the gap they leave. It has not been tested on another film or another hand.

### Shots

The shot list is the table of `SHOTS.md` whose first column is `Shot`. A shot belongs to the panel named in its `Panel` column or, without that column, to the panel with the shot's own name. Several shots may share a panel.

- **Size** is read from the column that begins with `Shot size`; **angle** from the one that begins with `Angle` or `Camera angle`, or from the size column when its header names the angle. The first size, or angle, named in the cell counts. Write the words of the approved panel, in its language.
- **Setting** is read from the column that begins with `Setting` and must hold the scene's `place`. Keep `place` short.
- A departure has a reason when the `Notes` cell says `departs: ` and why; the word for "none" is no reason. A shot without an approved panel needs one too.

A column that is not there makes that part NOT CHECKED, and so does a size, angle or place that says "none", and a panel that changed after the approval. A panel that no shot uses is not reported.

## The approval

Run `approve` only after the owner has said yes to the page, with the owner's own words. `--page` names the page the owner read, as `page` wrote it. When the record or a picture is no longer what that page shows, `approve` refuses with exit 2: write the page again and show it. Anything in the record counts, the title, notes and labels included; only an earlier approval does not. It also refuses while `check` finds anything. It writes into the record the name, the date, the words and a fingerprint of every script line, scene and panel, pictures included. A new approval replaces the old one. The title of the film, notes and labels are not part of that fingerprint: `check` does not report a later change to them.

The approval settles the story, the lines, the division into scenes and shots, the sizes and angles, and the settings. It does not settle pacing, voice, colour, the finished look of light and effects, or the design of the characters.
