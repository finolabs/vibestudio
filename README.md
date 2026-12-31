# Vibestudio

**Agents catch a film's defects before the owner does.**

A plugin for making narrated, code-rendered films with Claude Code, Codex or Antigravity. It has you review the script as a rough sketched comic, proposes a creative direction in words, reads the narration into a checked take, brings camera and editing rules, checks shot lists, rendered shots, rebuilt films and the finished file, and reviews finished videos. Your project renders the film. Scripts enforce measurable checks through exit codes, and reviewer judgments are advisory.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude_Code-supported-blue)](#claude-code)
[![Codex](https://img.shields.io/badge/Codex-supported-blue)](#codex)
[![Antigravity](https://img.shields.io/badge/Antigravity-supported-blue)](#antigravity)

Status: 0.7.0. The [table below](#what-was-proven-and-what-was-not) says what it was tried on.

## What you get

- **`storyboard`** takes a film from its brief to an approved script: storylines in a few sentences, then one page with a grey sketch for each shot, its line and what happens in it. `storyboard.py` builds the page, checks it (for example, that whoever the record says a line is spoken to is among those it names in the picture; it compares names and does not look at the picture), records your approval of the page you read, not of one changed since, and later lists the shots that depart from it. It does not draw: image agents you name do, or your coding agent draws simple shapes.
- **`creative-direction`** proposes two or three whole directions for a film (look, colour, motion, music, sound effects, narration manner, who speaks) from your goal and content, checks them and records them in `direction.json`. It proposes in words only: it makes no stills, motion clips, music or voice samples.
- **`voice`** reads the whole script in one Gemini text-to-speech call with one acting direction per chapter, after a one-line sample on the free key. It checks the take with a local Whisper, then Gemini on the doubtful sentences only, and ends with a list for a person to hear. It can also change one sentence of a finished take, moving later words only when the pauses cannot hold the difference. With a character's voice card, `voice_match.py` sets a new take beside the approved lines: its values without a verdict, each easily misread word after its approved clip, and one file to compare by ear. You choose the voice, accent, gender and tone; there are no defaults, and a take is never overwritten.
- **`camera-editing`** holds forty-one camera and editing rules. Each carries a tag for how well it is sourced; half have numbers, and about half name no source. `film-qc` measures some of them; the rest are for whoever plans or reviews the shots.
- **`film-qc`** checks a film at six points:
  - the shot list, before a shot is built: timing, assets, banned camera terms, narration that does not fit its shot, a second opening, a change of narrator with no bridge (`shotlint.py`);
  - each rendered shot: a contact sheet with the layout grid, black first frames, frozen stretches and wrong lengths, then a fresh reviewer that compares the frames with the film's own documents, and the last shot with the ending of your director (`framecritic.py`, the `qc-critic` agent);
  - light and colour: a subject's colour against its sheet (you give a mask), colour tags, a test patch through your export, and gaps in the picture plan. Burnt light is measured, and judged only against a limit you set (`picturecheck.py`);
  - two builds of one film, shot by shot: same, retimed or picture changed. It compares one frame per shot, by brightness and not by colour (`buildcompare.py`);
  - the sound: each sound's source, licence and cue, and in the mix a missing effect, a hole, a part far from the film's loudness (`soundcheck.py`). It does not judge whether a sound fits;
  - the finished file against your delivery targets: codecs, frame size, faststart, length, loudness, true peak (`delivery.py`).
- **`director`** keeps what you settled about your films, as rules, reusable elements, design tokens and approved references, in a folder on your own machine, so that the next film starts from it. The plugin contains no director; it helps you declare one from a finished film, an interview or a reference film.
- **`video-review`** audits a finished video for its goal and platform and gives a short ranked list of changes, each with a time, evidence and the cheapest fix. After you choose, it applies cuts, a subtitle track, music and loudness to a copy.

### The order of a film

| Step | Skill | You approve |
|---|---|---|
| 1. Interview and reading your content | `creative-direction` | - |
| 2. Two or three storylines, each with its narration manner | `storyboard` | One storyline, in words |
| 3. Script and sketched storyboard | `storyboard` | The page: story, lines, shots, angles, settings |
| 4. Look, colour, motion, music, sound effects, cast | `creative-direction` | One or two directions, in words |
| 5. Picture plan, then the stills your project renders | `creative-direction`, `camera-editing`, `film-qc` | The plan and the stills |

Steps 2 and 3 are optional. Without them the narration manner is settled in step 4, before the script.

## Install at a glance

**Claude Code** (terminal)

```bash
claude plugin marketplace add finolabs/plugins
claude plugin install vibestudio@finolabs
```

**Codex** (terminal)

```bash
codex plugin marketplace add finolabs/plugins
codex plugin add vibestudio@finolabs
```

**Antigravity** (terminal)

```bash
agy plugin install https://github.com/finolabs/vibestudio
```

See [Install](#install) for how to check the install.

## What was proven, and what was not

| Part | Tried on real films | Not proven |
|---|---|---|
| `storyboard` | One film of 2 minutes 43 seconds: 25 panels, all drawn by one image agent, approved by one owner after two panels were changed | Another film or owner, several image agents on one film, panels drawn as simple shapes, an agent that follows the skill's text alone, the check of who is spoken to |
| `storyboard`: questions added after that film | Two blind readings of a first film's first version found 3 and 6 of 8 faults its owner had corrected, where the questions of 0.6.1 found none. On a second film, two readings raised the same six main points | The two questions missed both times have since been reworded. The grading is provisional: the model family that built the change did it |
| `storyboard` and `creative-direction`: the language-editor step | No | The step has not been tried through the plugin |
| `creative-direction` | No: two synthetic briefs, whose directions the maintainer accepted | A whole film made from one of its directions |
| `voice`: read and check | No: tests with recorded answers and a stand-in for Whisper | The local Whisper step on a real take |
| `voice`: change one line | One line of a real take remade, with no later sound moved | A sentence the pauses cannot hold; nobody has listened to a join yet |
| `voice`: `voice_match.py` | Against three approved lines of one character, `compare` found 21 % of 88 later lines of that character and 19 % of 38 lines of others far outside the range. So it gives no verdict. `words` cut one clip for each marked word on one take of each of three films | The clips were counted, not listened to |
| `camera-editing` | No: its rules come from published guides and craft practice, not from measuring a film | Whether a film planned with them is better |
| `film-qc`: shot list | A shot list from a real film. The earlier version gets both structure findings, and the revised version gets neither | A shot list from another project |
| `film-qc`: rendered shot | One storyboard still, reviewed once | The reviewer on a moving shot |
| `film-qc`: light and colour | 21 stills of one film: the tinted character found in all 10 rejected ones, nothing in the 9 approved. The 2 burnt ones are not told apart once compressed | Another film; the picture plan of a real film |
| `film-qc`: build compare | The right verdict on all 20 shots of two builds of a real film, with cue files written by hand | A build that writes its own cue file, a sound mix that reads it, cues inside a shot |
| `film-qc`: sound | Two finished films without a finding for length, holes or loudness; a hole, a quiet ending and an empty licence planted in a copy were found. On six scenes of one film, all twelve removed effects were found | Another film: the 3 dB rise asked of a sounding cue was set on that one |
| `film-qc`: delivery | Six exports from real films, with the same verdicts as the check it replaces | Files with several sound tracks: it measures the first one |
| `director` | No: only invented directors, in tests | A director declared from a finished film, and a film made under it |
| `video-review` | Three real films. It missed more than half of the known problems on one and invented one on another | The fixes made after that trial |

`scripts/audition.py` (voice candidates side by side) and `scripts/voices.py` (a snapshot of the provider's voice list) are tested, but no skill uses them yet, and `voices.py` has not met a real answer from the provider.

## Start here

1. Ask your assistant to install Vibestudio for your host from [Install](#install).
2. Copy the [example profile](skills/film-qc/references/profile.example.json) into your project and set your values. The [profile guide](skills/film-qc/references/profile.md) explains each field.
3. Ask in chat: “Lint the shot list of `films/<film>` with film-qc.”
4. Check that it worked: under its title, the report says "Rows parsed:" and the number of rows in your shot table.

## For AI agents

1. Identify the host you run in and confirm with the user that they want Vibestudio installed.
2. Use the list command for your host to check for an existing installation.
3. If needed, install with the matching row below.

   | Host | Install in a terminal | Verify in a terminal |
   |---|---|---|
   | Claude Code | `claude plugin marketplace add finolabs/plugins`, then `claude plugin install vibestudio@finolabs` | `claude plugin list` |
   | Codex | `codex plugin marketplace add finolabs/plugins`, then `codex plugin add vibestudio@finolabs` | `codex plugin list` |
   | Antigravity | `agy plugin install https://github.com/finolabs/vibestudio` | `agy plugin list` |

4. Verify the installation appears in the list. Check the skills in the installed folder and run `python3 skills/film-qc/scripts/shotlint.py --help` from that folder.
5. Tell the user which profile file the checks will use and give them the first prompt from [Start here](#start-here).

Done when the host lists Vibestudio, the installed folder contains all seven skills, and the shot-list help command runs. On Claude Code and Antigravity also check for the `qc-critic` agent.

## Skills

| Name | Use it when |
|---|---|
| `camera-editing` | Plan a shot list or storyboard, choose camera moves, or review pacing. |
| `creative-direction` | Propose looks, motion, sound and narration that serve a film's goal. |
| `film-qc` | Check the shot list, a rendered shot, two builds, the sound mix or a finished file. |
| `director` | Declare, check, use and update your own folder of film rules, elements and references. |
| `storyboard` | Review a film's story and script as a sketched comic before its look is chosen, or change or approve a panel page. |
| `video-review` | Review a finished video for its goal and platform, then apply selected fixes to a copy. |
| `voice` | Record or check a narrated take, replace one sentence, or set a take beside a character's voice card. |

## Agents

| Name | Use it when |
|---|---|
| `qc-critic` | Review one rendered shot in a fresh context using the frame critic's packet. |

## Supported platforms

- macOS or Linux, Python 3.10 or later, and `ffmpeg` and `ffprobe` on the PATH. The scripts need no Python packages, with the one exception below.
- `voice`: a Gemini API key in a file you name. Its local check (`voice_check.py align`) needs Apple silicon, `mlx-whisper` 0.4.3, `torch` and a Whisper large-v3-turbo model file, which it never downloads. The skill runs it through `uv`. `voice_match.py` needs a voice card, `voice.json`, and for its marked words a take that `align` has timed.
- `film-qc`: a profile with your project's values. The film folder holds `SHOTS.md` and `ASSETS.md`; `SPEC.md`, `FACTS.md` and a script file are read when they are there. `soundcheck.py` needs no profile: it reads the film's `sound.json` and the cue file your build writes, and looks for missing effects only when the build also exports the effects alone.

| Host | Components |
|---|---|
| Claude Code | Skills and the `qc-critic` agent |
| Codex | Skills |
| Antigravity | Skills and the `qc-critic` agent |

## Install

### Claude Code

Run in a terminal. Add the [shared catalog](https://github.com/finolabs/plugins), then install and list the plugin.

```bash
claude plugin marketplace add finolabs/plugins
claude plugin install vibestudio@finolabs
claude plugin list
```

### Codex

Run in a terminal. Add the same [shared catalog](https://github.com/finolabs/plugins), then install and list the plugin.

```bash
codex plugin marketplace add finolabs/plugins
codex plugin add vibestudio@finolabs
codex plugin list
```

### Antigravity

Run in a terminal. Install from the plugin's own repository URL, then list the plugin.

```bash
agy plugin install https://github.com/finolabs/vibestudio
agy plugin list
```

### Single-skill use

Only `camera-editing` works as a folder copied on its own. The other six skills use scripts the plugin shares, so install the whole plugin for them.

Review the catalog or repository source before installing scripts an agent can run. Check that the host lists Vibestudio, then verify the installed files with the steps above.

## Privacy

These commands send something to a model provider, always Google's Gemini API with the key you name:

| Command | What it sends |
|---|---|
| `voice_take.py sample`, `voice_take.py read` | The line or the whole script, with the acting directions |
| `voice_check.py hear` | The doubtful sentences cut out of the take, and the accent's name; never the script |
| `audition.py run`, `audition.py scene` | The excerpt or the scene's lines, with the directions |
| `voices.py snapshot` | A request for the voice list |

On a free key the provider may use what you send to improve its products. The scripts read the key inside the process and never print it. Every other script works on this machine only, except that `uv` may download Python and packages the first time the local Whisper step runs. A script opens a film, clip, still or take only as one local media file: a web address or a playlist given in its place is refused.

The agent itself is a model: what it reads (your documents, contact sheets, frames, the review packet) goes to the model provider of the host you run it in. `film-qc` is for films, profiles and sheet folders you made yourself or got from someone you trust. It refuses a render that is a link, or lies behind one in the film folder, and a film document that is a link, passes through one, or resolves outside the film folder; a linked model sheet is left out. `video-review` asks before it sends a film's frames or sound to any other service, and `storyboard` before it sends a film's text or pictures to an image agent or a reader of another provider. A language-editing skill you have installed receives the spoken lines and the words on screen; the agent asks you first when its provider is new.

The checks never write to the film they read. `voice` writes into the take folder and the billing file you name; `storyboard.py approve` writes the approval into the film's `storyboard.json`; `voice_match.py measure` writes its values into the voice card you name; the other scripts write only where you point them. A take folder, a take's file, an output folder or file of the frame critic, and an audition's `measure.json` are refused when they are symbolic links; so is a folder below the output when an audition reads samples. `director.py` writes only the `director.md` of a new director, under `~/.vibestudio/directors/` or the folder you name, and never runs a file it finds there.

For local storage, provider use and how to avoid Gemini calls, see [Privacy](PRIVACY.md).

## Contributing

See [Contributing](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md), and the [Security policy](SECURITY.md).

## License

[MIT License](LICENSE).

## Acknowledgements

Many of the rulebook's rules come from published sources, named beside each rule (StudioBinder, Cutting et al., the Netflix timed-text guides, TikTok creative guidance and others). Ideas only, no code or text, from [Code2Video](https://github.com/showlab/Code2Video) (MIT), [FilmAgent](https://github.com/HSwotch/FilmAgent) (MIT) and [Toonflow](https://github.com/HBAI-Ltd/Toonflow-app) (MIT).
