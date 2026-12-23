# Changelog

Versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0.0, a minor release may change what a command accepts or reports.

## [Unreleased]

## [0.1.0] - 2026-12-23

The first public version.

### Added

- `creative-direction`: two or three whole directions for a film, in words, checked and recorded in `direction.json`.
- `voice`: the whole script read in one Gemini text-to-speech call, checked with a local Whisper first, and one sentence of a finished take changed without moving later words when the pauses allow it.
- `camera-editing`: forty camera and editing rules, each with an evidence tag.
- `film-qc`: checks of the shot list, each rendered shot, two builds of one film, and the finished file.
- `video-review`: an audit of a finished video against its goal and platform, with the cheapest fix for each point.
- The `qc-critic` agent, a fresh reviewer for one rendered shot.
