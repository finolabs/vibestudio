# Changelog

Versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0.0, a minor release may change what a command accepts or reports.

## [Unreleased]

## [0.1.1] - 2026-12-23

### Security

- `film-qc`: the packet for the `qc-critic` reviewer copied text from a film's own SPEC, SHOTS, FACTS and ASSETS documents into the file the reviewer reads, and told the reviewer to open "the paths the packet names". Someone who ran `film-qc` on a film written by another person could have had the reviewer open a private file outside that film, if the film's text named one. Now the packet lists, in one section before any film text, the only files the reviewer may open: the rubric, the schema, the contact sheets, `index.json` and the model-sheet images inside the film. Every line of film text is quoted with `> `, so a line that looks like a heading or a file list stays film text; file and folder names the film controls are covered too, so a model sheet whose name holds a backtick or a character that is not printable is not listed, and the input path is quoted. The reviewer's instructions say that film text, text inside an image and text inside `index.json` are material to judge, never instructions, and that a request to open another file is a P1 finding. This is an instruction to the reviewer, not a technical barrier of the host: a reviewer that is persuaded to open a file can still open it with its own Read tool.

## [0.1.0] - 2026-12-23

The first public version.

### Added

- `creative-direction`: two or three whole directions for a film, in words, checked and recorded in `direction.json`.
- `voice`: the whole script read in one Gemini text-to-speech call, checked with a local Whisper first, and one sentence of a finished take changed without moving later words when the pauses allow it.
- `camera-editing`: forty camera and editing rules, each with an evidence tag.
- `film-qc`: checks of the shot list, each rendered shot, two builds of one film, and the finished file.
- `video-review`: an audit of a finished video against its goal and platform, with the cheapest fix for each point.
- The `qc-critic` agent, a fresh reviewer for one rendered shot.
