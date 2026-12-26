# Project profile

A JSON file, passed with `--profile` to every `film-qc` script except `buildcompare.py` and `framecritic.py report`, holds everything specific to one studio or project. The plugin carries no project values of its own. `profile.example.json` beside this file is a neutral example. Unknown fields are ignored, so a profile may carry a `source` note.

| Field | Type | Meaning |
|---|---|---|
| `grid` | object | One entry per aspect, keyed `"9:16"`, `"16:9"`, … The sheet picks the entry whose `size` ratio is closest to the input's. |
| `grid.<aspect>.size` | [w, h] | Frame size in pixels the boxes are written for. Boxes are scaled to the input's width. |
| `grid.<aspect>.safe` | [x0, y0, x1, y1] | Safe zone: every story subject and key content stays inside; text stays inside it or inside `caption`. Outside both, the frame shows only scenery (compose so nothing important lands there; do not paint it empty). Drawn lime. Breaking it is P0. |
| `grid.<aspect>.caption` | [x0, y0, x1, y1] | Caption band. Drawn yellow. A caption outside it is P0. |
| `grid.<aspect>.warn` | [x0, y0, x1, y1] | Optional stricter band. Drawn magenta. Content outside it but inside `safe` is P2 only. |
| `shot_sizes` | [string] | Shot-size words, longest first ("extreme close-up" before "close"). The earliest word in the shot-size column names the shot's size. |
| `same_camera_phrases` | [string] | Phrases that mark a shot as continuing the previous camera ("same camera"). Such a shot needs no size word and does not trigger `A3`. |
| `banned_camera_terms` | [string] | Camera terms the project bans; found as whole words, case-insensitive, in the shot-size column or Notes. P0 `BANNED`. |
| `negations` | [string] | Words that cancel a banned term when one of them is among the three words before it ("never rotate"). |
| `placeholder_markers` | [string] | Text that marks a stand-in in Notes (for example a local word for "temporary" followed by a colon). P1 `placeholder`. |
| `new_marker` | string | Marker for an item not yet approved in the Assets column, for example `**new**`. A bold marker also matches with a colon inside (`**new:**`). |
| `asset_prefixes` | [string] | Asset type prefixes. A backticked `prefix-name[.variant][-vNN]` in the Assets column is an asset token. |
| `hook_window_s` | number | The first shot should not run longer than this (P2 `J38`). |
| `asl_band_s` | [min, max] | Average shot length band, seconds (film-level P2 `F28`). |
| `equal_duration_run` | integer | This many consecutive shots of the same length (±0.05 s) give a P2 `F28`. |
| `duration_tolerance_s` | number | Allowed difference between a clip's length and its shot's seconds (P1 `duration`). |
| `freeze_s` | number | A picture that stands still longer than this is P1 `freeze`. |
| `black_yavg` | number | First frame with mean luma (8-bit, limited range, black = 16) at or below this is black: P0 `J39`. |
| `sheet_step_s` | number | Seconds between frames on the contact sheet. |
| `axis_columns` | [string] | Shot-list columns that declare the axis, for example screen direction or isometric azimuth. When a listed column's value (trimmed, case-insensitive) changes between consecutive shots, the second shot gets P1 `crossesAxis` (rules `B5`–`B8`). If the shot list has none of these columns, one P2 note says the axis was not checked. |
| `axis_break_markers` | [string] | Text in a shot's Notes that declares a deliberate axis break. A change next to a shot carrying one is not reported. |
| `structure` | object | Optional. Which part of the film each shot belongs to and who narrates it, for P1 `oneOpening` and P1 `narratorBridge`. Without the block, or when the shot list lacks a column it names, each of the two rules gives one P2 note that it was not checked. The two column names must equal the header (trimmed, case-insensitive); a longer header such as `Part notes` does not match. A field that is missing or of the wrong type stops the lint with exit 2 and names the field. |
| `structure.part_column` | string | Shot-list column naming the part of the film (`opening: direct hook`, `story`, `bridge`). Consecutive shots with the same text (trimmed, case-insensitive) are one part. |
| `structure.opening_words` | [string] | Words that mark a part as an opening, matched as whole words, case-insensitive. A second opening part anywhere in the film, even right after the first with different text, is P1 `oneOpening`. Shots whose part cell is empty or a dash are named in one P2 `oneOpening` note. |
| `structure.bridge_words` | [string] | Words that mark a part as a bridge. When the narrator changes between two narrated shots, the last shot of the old narrator, the first of the new one, or a shot between them must be a bridge part, or the new narrator's first shot gets P1 `narratorBridge`. |
| `structure.narrator_column` | string | Shot-list column naming who speaks the narration over the shot. An empty cell or a dash means the shot has no narration and is skipped; when no shot names a narrator, one P2 note says `narratorBridge` was not checked. |
| `script` | object | Optional. Where the narration lives, for P1 `lineOverrun` (rule `F29`). Without it, or when the file or its columns are missing, one P2 note says line overrun was not checked. |
| `script.file` | string | Script file inside the film folder, for example `SCRIPT.md`. Its first table whose first column is `id_column` is read. |
| `script.id_column` | string | Script column holding the row id. A script row `02` covers the shots `02`, `02a`, `02b`, … |
| `script.narration_column` | string | Script column holding the spoken line. Syllables are counted as whitespace-separated words that contain a letter, after removing backticks and punctuation, which fits languages written one syllable per word. |
| `script.syllables_per_s` | number | The voice's measured speaking rate, pauses included. Needed seconds = syllables ÷ this rate. |
| `script.slack_s` | number | A line may need this many seconds more than its shots last before it is reported. A script row with no matching shot is also P1 `lineOverrun`. |
| `terms` | object | Optional. Where the film pairs each invented name with its standard term, for P1 `terms`. Without the block nothing is checked or said. The check needs the `script` block; when that block, a file or a column is missing, one P2 note says terms were not checked. |
| `terms.file` | string | File inside the film folder, for example `TERMS.md`. Its first table is read, one row per invented name. |
| `terms.name_column` | string | Column holding the invented name. |
| `terms.term_column` | string | Column holding the standard term. The narration of the named script row must hold it as whole words; case is ignored, and composed and decomposed letters match alike. |
| `terms.row_column` | string | Column holding the id of the script row that introduces the term, as written in `script.id_column`. An empty term or row cell, a row id the script does not have, and a narration without the term are each P1 `terms`. |
| `delivery` | object | Read only by `scripts/delivery.py`, which stops with exit 2 and names the field when the block or any field below except `manual` is missing or of the wrong type. The other scripts accept a profile without it. |
| `delivery.video_codec` | string | Video codec name as `ffprobe` reports it, for example `h264`. |
| `delivery.video_profile` | string | Codec profile as `ffprobe` reports it, for example `High`. |
| `delivery.pix_fmt` | string | Pixel format, for example `yuv420p`. |
| `delivery.frame_sizes` | [[w, h]] | Allowed frame sizes in pixels; the film must match one exactly. |
| `delivery.audio_codec` | string | Sound codec name as `ffprobe` reports it, for example `aac`. |
| `delivery.sample_rate` | integer | Sound sample rate in Hz. |
| `delivery.channels` | integer | Number of sound channels. |
| `delivery.max_s` | number | Longest allowed length, seconds. |
| `delivery.target_tolerance` | number | Allowed difference from `--target`, as a fraction of it (0.05 is ±5%). Used only when `--target` is given. |
| `delivery.loudness_lufs` | number | Integrated loudness target, LUFS (EBU R128 via ffmpeg `ebur128`). |
| `delivery.loudness_tolerance_lu` | number | Allowed difference from `loudness_lufs`, LU. |
| `delivery.true_peak_max_dbtp` | number | Highest allowed true peak, dBTP. |
| `delivery.manual` | [string] | Optional. Checks that need a person; printed as MANUAL lines and never counted as passed. |
| `direction` | object | Optional. Read by `creative-direction`, not by `film-qc`. Without it, the studio is assumed to have `code-2d` and `screen-capture` only, and the proposal says so. |
| `direction.capabilities` | [string] | What this studio can make, from `code-2d`, `code-3d`, `character-rig`, `generated-images`, `screen-capture`, `live-footage`, `physical-animation` (real clay, paper or objects filmed frame by frame). A style whose `needs` nothing supplies is removed from the shortlist. |
| `direction.banned` | [object] | Looks, formats, techniques, music, effects or manners the brand never uses. Each item is `{"type": "look\|format\|technique\|music\|effects\|manner", "id": catalogue id, "reason": text}`. |
| `direction.overlay` | string | Optional. Path to the project's catalogue overlay, relative to the profile file. Checked with `scripts/catalogue.py validate --overlay FILE`. It may hold `fit` (`{style id: {"level": "high\|medium\|low", "reason": text}}`, brand fit that only breaks ties), `styles` and `sounds` (house entries in the shipped shape, with ids that do not repeat a shipped one), `sound_rules` (a list of texts) and `names` (`{id: name in the project's language}`). Other top-level keys are ignored, so the project can keep its own data there. |

## Known limits

- A heading line inside a fenced code block is still read as a section heading, so a `## Look` inside a code fence can start a false section.
- Digits count as zero syllables in `lineOverrun`, so a number written as digits makes a spoken line look shorter than it is.
- A negation reaches across commas: in "No dialogue, rotate the camera" the "no" still negates "rotate". Only `.`, `!`, `?`, `;` and `:` followed by a space end its reach.
