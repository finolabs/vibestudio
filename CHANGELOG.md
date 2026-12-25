# Changelog

Versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0.0, a minor release may change what a command accepts or reports.

## [Unreleased]

## [0.1.2] - 2026-12-25

### Security

- `film-qc`: a film written by someone else could link to a private file and bring its content to the reviewer. Links are now refused where the scripts read through them: a render given to `framecritic.py sheet --input` that is a link, or lies in the film folder behind a link, exits 2 before it is read; a film document (`SPEC.md`, `SHOTS.md`, `ASSETS.md`, `FACTS.md`, `SCRIPT.md`) that is a link to another file of the film exits 2 in `packet` and `shotlint`; a model sheet in `boards/sheets/` that is a link, to a picture or to anything else, is reported as unresolved. Renders outside the film folder that are not links, and a film folder reached through a link, still work. `film-qc` is for films whose author you trust.
- `film-qc`: the packet's file list for the `qc-critic` reviewer took any file inside the film folder that a film's `ASSETS.md` named as a model sheet. A film written by someone else could name `notes/private.md`, and the reviewer, following that film's text, could open it. Now only a picture file (PNG, JPEG, WebP or BMP, by its first bytes) in the film's `boards/sheets/` folder is listed, with every link resolved. A linked `boards/sheets` folder is refused too, so its pictures are reported in the packet as unresolved. A model sheet outside `boards/sheets/`, a text file renamed to `.png` and a link to either are reported in the packet as unresolved.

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
