# The director folder

A director is one folder on the user's machine: `~/.vibestudio/directors/<name>/`. `--home DIR` or the variable `VIBESTUDIO_HOME` replaces `~/.vibestudio`. The name is lower-case letters, digits and hyphens, at most 40 characters. The folder may itself be a link to a place the user keeps; links inside it must stay inside it.

| Part | Needed | Holds |
|---|---|---|
| `director.md` | Yes | Name, version and the rules |
| `elements/<id>/` | No | One recurring thing that runs or plays, with its `card.md` |
| `tokens.json` | No | Values with a role: colours, type, sizes, light, lens, timing |
| `references/` | No | Approved stills, clips and sound samples |
| `starter/` | No | The smallest scene that already looks right, about 5 s |
| `checks/` | No | Scripts that guard the elements |
| `profile.json` | No | Measurements in the project profile's format, passed to the scripts with `--profile` |

No key, token or password goes into the folder. No value is kept twice: a rule names the design token or the element that holds it.

## `director.md`

```markdown
# Director: example

Version: 1
Made from: the film "Example", its decisions and the owner's corrections

## Telling

| Id | Rule | Strength | Status | Uses | Source |
|---|---|---|---|---|---|
| T1 | Every caption is a whole sentence | fixed | approved | - | owner, 2026-01-02 |

## Design

| Id | Rule | Strength | Status | Uses | Source |
|---|---|---|---|---|---|
| D1 | The ground is one pale colour; colour belongs to the objects | fixed | approved | token:color.ground, reference:desk.jpg | owner, 2026-01-02 |
| D2 | The guide is the paper boat | fixed | approved | element:boat | owner, 2026-01-03 |
```

The six sections, with these headings: `Telling`, `Design`, `Camera`, `Sound`, `Opening and ending`, `Work`. A section with nothing to say keeps its heading and its empty table.

- **Strength.** `fixed`: a film may not break it. `default`: a film may, with the reason in its decisions. `example`: what one film did, never a limit.
- **Status.** `approved`: the owner said so. `observed`: seen in a film, not confirmed. `open`: waits for a decision. Only an `approved` rule can be `fixed`.
- **Uses.** What carries the rule: `element:<id>`, `token:<group>.<name>`, `reference:<file>`, or `-`. Several are separated by commas.
- **Source.** Who or what says it, and the date.

A rule under `Opening and ending` says in English which of the two it is about: "opening" or "ending" stands in the rule, in the id of its element or in the `Purpose` of the element's card. The review packet of a film's last shot carries the pictures of the approved ending rules, and finds them by that word.

Rules stand only in these tables. A note about a rule belongs in its row or on an element's card.

`new` writes `Version: 1` and `Made from: nothing yet`; replace the second when you write the first rule. `Version` is a whole number from 1. It goes up by one each time the owner approves a change.

## `tokens.json`

Groups, then names. Each has a `value` and the `role` it plays.

```json
{"color": {"ground": {"value": "#f4f0ff", "role": "the ground of every scene"}},
 "timing": {"word": {"value": 0.17, "role": "seconds a word stays readable"}}}
```

## `elements/<id>/card.md`

One card for each element, with these headings:

- `Purpose`: what it is for, and when not to use it.
- `Inputs`: what the film gives it: files, texts, times.
- `Allowed`: what may change, with its range.
- `How to use`: the steps, starting from the file to copy.
- `Never`: what is forbidden.
- `Right and wrong`: pictures or sounds side by side, as Markdown links, so that `check` can find a missing one; a file name in backticks is not checked. `None yet` until there are some.

A voice element may also hold `voice.json`, its voice card: see [voice-card.md](voice-card.md).

A sound element holds the approved sound file, and its card says under `Purpose` what the sound stands for, and under `How to use` its source and licence. A film that uses it copies these into its own `sound.json`.

## What `check` reports

`director.py check NAME` exits 0 when there is no problem, 1 when there is one, 2 when the folder or the command cannot be read. Notes never change the exit code.

| Rule | Kind | Reported when |
|---|---|---|
| `shape` | problem | The title does not name the folder, or `Version` or `Made from` is missing |
| `section` | problem | One of the six headings, or its table, is missing |
| `rule` | problem | A rule has no id, text or source, an id is used twice, or its strength or status is not one of the words above; or something in `director.md` is not a row of a rules table, so that no rule is lost |
| `unapproved` | problem | A `fixed` rule is not `approved` |
| `missing` | problem | `Uses` or a card names an element, token or file that is not there |
| `card` | problem | An element has no `card.md`, or the card lacks a heading |
| `tokens` | problem | `tokens.json` is not the shape above |
| `outside` | problem | A path or a link leads out of the folder |
| `described-only` | note | A `fixed` rule under `Design`, `Camera`, `Sound` or `Opening and ending` names nothing in `Uses`, or an element's folder holds only its card |
| `empty` | note | A section has no rule |
| `open` | note | A rule waits for a decision |
| `unused` | note | No rule names this element |
| `pictures` | note | A card has no right and wrong yet |
| `word-times` | note | A reference in an element's `voice.json` has neither word times (`words.json` in its take folder) nor `text`, or that `voice.json` cannot be read |
| `runs` | note | The files in the folder that are programs, by name |

A program is known by its file ending or its execute permission. The script reads and lists; it never runs anything it finds.
