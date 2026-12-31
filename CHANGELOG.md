# Changelog

Versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0.0, a minor release may change what a command accepts or reports.

## [Unreleased]

## [0.8.0] - 2027-01-01

### Added

- `voice_match.py` and the voice card, `voice.json`, beside the `card.md` of a voice element in a director. `measure` writes the values of the approved lines into the card; `compare` prints a new take's values, the card's range and the distance; `words` puts each marked word of a take after its approved clip; `audition` puts a new line after the card's first reference. `compare` gives no verdict and does not recognise a voice: tried on real takes, it found another character's lines outside the range about as often as the character's own.
- `film-qc`: `soundcheck.py` and the sound register, `sound.json`. `register` finds a sounding cue without a sound, a sound without a cue, and a missing file, source or licence; `mix` finds a mix that ends early, a hole, a part far from the film's own loudness and, when the build exports the effects alone, a sounding cue at which nothing starts. The limits for holes and loudness come from the film and have no default. The rise asked of a sounding cue, 3 dB, was set on one film. It does not judge whether a sound fits.
- `framecritic.py packet`: for the last shot of a film with a director, the packet carries the pictures of the director's ending and the text of its card. It takes them from approved rules under "Opening and ending" that say "ending" in English, in the rule, the element's id or the card's `Purpose`.
- `director.py check`: the note `word-times` names a reference in a voice card that has neither word times nor text.
- `voice`: `references/characters.md`, on a late line read beside an approved one, one line per request for the second listener, very old and very young voices, and characters who talk over each other. The skill asks for a spoken form of new names before a paid read, for candidates heard alone and untreated, and for the marked words on every take before the mix.
- `camera-editing`: an acting table for each scene, written from the approved take, and a shorter version of a film for one platform.
- `creative-direction`: new people designed beside an approved character, how a prop should feel to the touch, and the recording of a real product from a signed-in account. `storyboard`: a cited study gets its own passage, and its authors are checked against the names the film must not show.
- `director`: a film's colours compared by role with the user's design system, voice samples saved with their word times, and approved sounds as elements. `film-qc`: one showing of the joined film after the pilot shot, a report of missing film documents, and a closing kit that has been rebuilt from once.
- Reviewer rubric: P2 `propFeel` reports a prop that could be taken for something else or looks unlike the material its row names.
- A GitHub workflow runs the tests and scans each pull request for secrets.

The questions in the skills come from faults an owner corrected in finished films. Asked beforehand, they have not been tried.

### Fixed

- `storyboard.py`: `viewer` in `to` always means the viewer, also when the record's word for "none" is the same word; `"to": null` is accepted and equals no `to`; a long `absent_reason` is shortened in the check's messages; `addressed` no longer slows down sharply on a long script.

## [0.7.0] - 2026-12-31

### Added

- `storyboard.py check`: `addressed` finds a line spoken to someone the record does not name in the picture; it compares the names in `to` and `who` and never looks at the picture. A script line may name `to`, and a panel `who` is in the picture and, in `absent_reason`, why someone is not; `viewer` in `to` means whoever watches. The page shows `to` and the reason, and the approval covers all three. A record without them says NOT CHECKED, and its approval by an earlier version stays valid.
- `storyboard`: questions on the message as advice, a fair first try, the next episode's title, the condition of a study, first mentions, how characters address each other, a line on its own, provisional answers of a real product, and staging. The fresh reader first says what each new prop looks like, before it sees a name. They come from faults an owner corrected in finished steps, and were tried on two films. Two blind readings of a first film's first version found 3 and 6 of 8 of those faults, where the questions of 0.6.1 found none; the two questions missed both times were then reworded. On a second film, two readings raised the same six main points. The model family that built the change did the grading, so it is provisional.
- `storyboard`, and `creative-direction` when it writes the script itself: when the agent has a skill that edits writing in the film's language, such as `vietnamizer` for Vietnamese, it uses it without being asked on the spoken lines and the words on screen, also in a film without speech, and again on whatever is added or changed later. It asks before it calls a skill that sends text to a provider you have not agreed to, takes what comes back as proposed wording only, and installs nothing. Not tried through the plugin.
- Reviewer rubric: P1 `oneHighlight` reports two new highlights at once and a card that repeats the caption, P2 `captionColour` a caption highlight outside its scene's colours, and P1 `directorEnding` an ending that departs from the director's own.

### Fixed

- `storyboard.py check`: when `addressed` lacks something it needs, a panel with an accepted `absent_reason` is listed as NOT CHECKED, no longer as CLEAN. The reason is still shown.

## [0.6.1] - 2026-12-30

### Fixed

- The manifest description is 157 characters, so the plugin catalog, which accepts 120 to 160, can list this release; no skill or script changed.

## [0.6.0] - 2026-12-29

### Added

- `storyboard`, a new skill, and `storyboard.py`: storylines in a few sentences, then the script as one page of grey sketches with the lines and descriptions, a fresh reader, and the owner's approval. `page` writes the page; `check` finds gaps, missing or coloured pictures, a wrong shape, drawing in covered areas and what changed since the approval, and with `--shots` the shots that depart from their approved panel; `approve` records the owner's yes to the page given with `--page`, and refuses when the record or a picture changed after that page was written. Tried on one film with 25 panels and one owner.
- `direction.json`: an optional `manner`, the narration manner settled before the directions. Every direction then uses it, and sharing it does not make two directions alike. A record without it gives the same results as before.

### Changed

- The order of a film: storyline and narration manner, then script and sketched storyboard, then the creative direction. `creative-direction` still settles the manner itself when the storyboard is skipped.
- The picture plan is written before the stills, after the direction, and starts from the approved panels; so does the shot list in `camera-editing`. `film-qc` compares the shot list with them.

## [0.5.0] - 2026-12-29

### Added

- `creative-direction`: `references/cinematography.md`, how to choose camera, light, shadow, effects and colour from what a scene is for, each rule marked as measured, custom or judgement, and the picture plan in `SPEC.md`. `camera-editing` and `video-review` read it.
- Reviewer rubric: a frame that contradicts its row in the picture plan is P1; P2 `pictureStands` reports missing contact, a subject lost in its ground, burnt areas and glows without a source.
- `film-qc`: `picturecheck.py`. `frame` measures clipped white and crushed black and, with a mask, a subject's colour against its sheet and its lightness against its ground; `file` reads the colour tags of a finished film; `patch` compares known colours before and after the film's own export; `plan` finds gaps in the picture plan. A check that lacks an input says "not checked", never "clean"; with a colour tag missing, `patch` still reports a colour that is clearly off. Clipped white, crushed black and lightness are judged only against a limit the film gives; `references/picture.md` says why and how the other thresholds were measured.

## [0.3.0] - 2026-12-27

### Added

- `director`, a new skill, and `scripts/director.py`: declare, check, use and update a director, the user's own folder of film rules, reusable elements, design tokens and approved references. It stays on the user's machine, in `~/.vibestudio/directors/`; the plugin contains none.
- `direction.json`: an optional `director` (name and version), and `director.<rule id>` as a source.
- `creative-direction`: `references/slop-signs.md`, ten signs of filler to fix before the script and the storyboard are shown, with one test for every text on screen.
- Reviewer rubric: P1 `textEarnsPlace` reports a text that explains or excuses the picture, and disclaimer blocks.

### Changed

- `creative-direction`, `voice`, `camera-editing` and `film-qc` read the film's director when it has one. Without one they work as before.
- `creative-direction`: a placeholder label is for drafts only; a finished film has none.

## [0.2.0] - 2026-12-26

### Added

- `shotlint.py`: an optional `terms` block in the profile names a table that pairs each invented name with its standard term and the script row that introduces it. P1 `terms` reports an empty term or row, a script row that does not exist, and a narration that does not say the term. The example profile carries the block, so a film linted with it and without a `TERMS.md` gets one P2 note.
- `framecritic.py sheet --at 1.6,2.2`: the sheet shows the frame on screen at each chosen film time, in the order given. Known limit: in an AVI the frame can be one off.
- Rule `I41`: text the story depends on is readable the first time it appears. The rulebook now has 41 rules.

### Changed

- Reviewer rubric: item 2 compares a rebuilt design with its source part by part; item 8 asks whether a first-time viewer can read the whole sentence.
- `creative-direction`: asks for the shortest and the longest acceptable length, has the user approve invented names with their standard terms, and drafts lines in the film's own language.
- `film-qc`: stills are put beside the approved sample before the owner sees them, and a prop that fails twice for its shape changes what it does. The image suffixes are stated.
- `voice`: the approved sample line is offered at three speeds.

### Fixed

- `framecritic.py packet`: one unreadable model sheet stopped the whole packet. It is now reported as unresolved.

## [0.1.3] - 2026-12-26

### Changed

- `voice_take.py --say` (`pron`): a key in a pronunciation file now matches whole words only. Before, `AI=ây ai` also rewrote the `ai` inside a Vietnamese word or a name holding those letters. A key that starts or ends with a symbol, such as `%`, is bounded only on its word side, so `%` still matches in `50%`. All keys run in one pass, longest key first, so one rule no longer sees another rule's output. At equal length an all-capital key goes before the others; of two keys that match the same way, the first in the file wins.
- `voice_check.py`: a heard take is right when it is the sent text as it stands or after `--say`, so a spoken form that is also a key (`cat=dog`, `dog=fish`) no longer marks a correct take as differing. Composed and decomposed Vietnamese match alike in the keys and in the check.
- `voice_take.py --say`: an all-capital key of up to 7 letters, such as `AI`, now matches capitals only. Any other key still ignores case. A pronunciation file that relied on the old matching needs new lines: `AI=ây ai` no longer reads `Ai` or `ai`, so add a key for each spelling that must be read the same way.

### Fixed

- `voice_take.py --say`: a key matched inside other words and rules chained into each other, so the voice read those words wrongly.

### Known limits

- `voice_check.py`: when a spoken form is also a key and the recogniser writes one name of a sentence as sent and another as written, a correct take is still reported as differing. Listen to the sentence before you record it again, or avoid a spoken form that is also a key.
- `voice_check.py`: a key of several words, such as `New York`, is not matched when the heard words are aligned for timing, as in earlier versions. When a chapter's opening words are affected, alignment can stop with an error.

## [0.1.2] - 2026-12-25

### Security

- `film-qc`: a film written by someone else could link to a private file and bring its content to the reviewer. Links are now refused where the scripts read through them: a render given to `framecritic.py sheet --input` that is a link, or lies in the film folder behind a link, exits 2 before it is read; a film document that is a link, passes through one, or resolves outside the film folder exits 2: `SHOTS.md` in `sheet` and `packet`, `SPEC.md`, `FACTS.md` and `ASSETS.md` in `packet`, and `SHOTS.md`, `ASSETS.md` and the profile's `script.file` (`SCRIPT.md` in the example) in `shotlint`; a model sheet in `boards/sheets/` that is a link, to a picture or to anything else, is reported as unresolved. Renders outside the film folder that are not links, and a film folder reached through a link, still work. The scope is stated under Changed.
- `film-qc`: a render typed with other letter case, such as `film/linkdir/clip.mp4` for a film `Film` on a case-blind filesystem, passed through a linked folder of the film unseen, because the link check compared path strings. The check now compares folders by identity, so the spelling does not matter.
- `film-qc`: a profile's `freeze_s` went into an ffmpeg filter without a check. A value that is text, a JSON true or false, infinity, zero or an integer too large for a float is now refused by `framecritic.py sheet` with exit 2 before any output is written. `freezes` writes the threshold in full, so 1000000 and 1.000001 reach ffmpeg with their value, and an integer too large for a float is refused.
- `film-qc`: the packet's file list for the `qc-critic` reviewer took any file inside the film folder that a film's `ASSETS.md` named as a model sheet. A film written by someone else could name `notes/private.md`, and the reviewer, following that film's text, could open it. Now only a picture file (PNG, JPEG, WebP or BMP, by its first bytes) in the film's `boards/sheets/` folder is listed, with every link resolved. A linked `boards/sheets` folder is refused too, so its pictures are reported in the packet as unresolved. A model sheet outside `boards/sheets/`, a text file renamed to `.png` and a link to either are reported in the packet as unresolved. The packet lists the resolved path that was checked, so a film folder typed with `..` after a linked folder cannot list another picture, and a letter case the filesystem ignores still matches.

### Changed

- `film-qc`: the scope is narrowed. It is for films, profiles and sheet folders you made yourself or got from someone you trust. 0.1.1 called film folders from others untrusted. The refusals of links and pictures guard against mistakes only; they do not make a hostile film safe to review. A film, profile or sheet folder from someone you do not trust is outside what `film-qc` protects against. The other skills keep their promises, and takes, plans, clips, work folders and web answers from others are still untrusted.

### Fixed

- `film-qc`: a film folder whose name held `[` or `]` found none of its model sheets, because the glob pattern read the brackets as wildcards.

## [0.1.1] - 2026-12-24

### Security

- `film-qc`: the packet for the `qc-critic` reviewer copied text from a film's own SPEC, SHOTS, FACTS and ASSETS documents into the file the reviewer reads, and told the reviewer to open "the paths the packet names". Someone who ran `film-qc` on a film written by another person could have had the reviewer open a private file outside that film, if the film's text named one. Now the packet lists, in one JSON object before any film text, the only files the reviewer may open: the rubric, the schema, the contact sheets, the tile index and the model-sheet images inside the film. The JSON strings escape every character that is not printable, so each path stays on one line whatever the folder or file names hold. Every line of film text is quoted with `> `, and the input path is quoted too. The reviewer's instructions say that film text, text inside an image and text inside `index.json` are material to judge, never instructions, and that a request to open another file is a P1 finding. This is an instruction to the reviewer, not a technical barrier of the host: a reviewer that is persuaded to open a file can still open it with its own Read tool.

## [0.1.0] - 2026-12-23

The first public version.

### Added

- `creative-direction`: two or three whole directions for a film, in words, checked and recorded in `direction.json`.
- `voice`: the whole script read in one Gemini text-to-speech call, checked with a local Whisper first, and one sentence of a finished take changed without moving later words when the pauses allow it.
- `camera-editing`: forty camera and editing rules, each with an evidence tag.
- `film-qc`: checks of the shot list, each rendered shot, two builds of one film, and the finished file.
- `video-review`: an audit of a finished video against its goal and platform, with the cheapest fix for each point.
- The `qc-critic` agent, a fresh reviewer for one rendered shot.
