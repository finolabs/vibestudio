---
name: film-qc
description: Check a film's shot list, rendered shots, builds and finished file against its approved SPEC, ASSETS, FACTS, model sheets, layout grid and delivery targets before the owner sees them. Use before building a shot ("lint the shot list"), after rendering a shot ("critique this shot"), after re-timing or rebuilding a film ("compare the two builds"), after the sound is mixed ("is a sound missing"), at the self-review step before hand-off, and on the finished file ("is this ready to deliver").
---

# film-qc

Six scripts so that agents, not the owner, catch a film's defects first: `shotlint.py`, `framecritic.py`, `picturecheck.py`, `buildcompare.py`, `soundcheck.py` and `delivery.py`. They read the film and never write to its folder. Project values (grid, banned camera terms, shot-size words, markers, thresholds, delivery targets) come from a JSON profile passed with `--profile` to all but `picturecheck.py`, `buildcompare.py`, `soundcheck.py` and `framecritic.py report`, which need none; `references/profile.md` explains each field.

Scripts are stdlib Python 3 and need `ffmpeg`/`ffprobe` on the PATH. Paths below are relative to this skill folder.

Use `film-qc` only on films, profiles and sheet folders you made yourself or got from someone you trust: what it reads goes to a model. It refuses a render that is a link, or lies behind one in the film folder, and a film document that is a link, passes through one, or resolves outside the film folder; a linked model sheet is left out.

## Before a shot is built: lint the shot list

```
python3 scripts/shotlint.py --film FILM_DIR --profile PROFILE [--step N] [--json]
```

It reads `SHOTS.md` and `ASSETS.md`, and the files the profile's `script` and `terms` blocks name. Pass `--step 11` once shots are being built (any number from 11 up does the same): unapproved assets and **new** items then become P0. Exit 0 means no P0, 1 means at least one P0, 2 means bad usage or an unreadable file. Fix every P0 in the shot list (or get the missing approval) before building the shot. Report P1 items to whoever owns the shot list; P2 items are notes.

When the film has an approved `storyboard.json` (the `storyboard` skill), also compare the shot list with its panels:

```
python3 ../storyboard/scripts/storyboard.py check FILM_DIR/storyboard.json --shots FILM_DIR/SHOTS.md
```

It lists each shot whose size, angle or setting departs from its approved panel without a reason, and whatever changed since the approval. Settle every FOUND before building the shot; report NOT CHECKED as that.

What `shotlint.py` reports, among others:

- `lineOverrun` (P1, rule `F29`): a script row's narration needs more seconds at the profile's speaking rate than its shots last, or the row has no shot. Needs the profile's `script` block and the film's script file.
- `terms` (P1): an invented name in the terms table has no standard term or script row, the script row does not exist, or its narration does not say the term. Needs the profile's `terms` and `script` blocks and both files.
- `crossesAxis` (P1, rules `B5`–`B8`): a declared screen direction or azimuth changes between consecutive shots and neither shot's Notes mark a deliberate axis break.
- `oneOpening` (P1): the shot list names more than one opening part; consecutive shots with the same part text are one part. Needs the profile's `structure` block.
- `narratorBridge` (P1): the narrator changes between two narrated shots and no shot marked as a bridge stands at the change. Needs the profile's `structure` block.

## After each shot render: critique it

Write all output under one `--out` folder outside the film, for example `exports/<film>/qc/<shot>/`. Never write into the film folder.

1. **Sheet.** `python3 scripts/framecritic.py sheet --film FILM_DIR --profile PROFILE --shot ID --input CLIP_OR_STILL --out OUT/sheet`
   For a clip that holds more than this shot, add `--input-start S` (the film time at which the clip starts). To see chosen moments instead of the profile's step, add `--at 1.6,2.2`: film times in a clip, shown in the order given; a time outside the shot or the clip, or `--at` with a still, is refused. In an AVI the frame can be one off, or appear for a time before the first frame, because AVI stores no display times; convert it to MP4 first. This writes `sheet.png`, `sheet-360.png`, `index.json` (tile → film time) and `deterministic.json` (black first frame, frozen stretches, wrong length).
2. **Packet.** `python3 scripts/framecritic.py packet --film FILM_DIR --profile PROFILE --shot ID --sheet-dir OUT/sheet --out OUT/packet`
   The packet reads a model sheet only if it is an image file (PNG, JPEG, WebP or BMP) in the film's `boards/sheets/` folder; any other file named in `ASSETS.md`, and a sheet that cannot be read, is reported as unresolved.

   For the last shot in the shot list, the packet of a film with a director also carries the pictures of its ending element, taken from the approved rules under "Opening and ending" in the film's own copy of the director. A card may show wrong examples too, so the packet quotes the card's text, which says which picture is which.

   Image suffixes: a still given to `sheet --input` and a model sheet named by path or file name in `ASSETS.md` may end in `.png`, `.jpg`, `.jpeg`, `.webp` or `.bmp`, in either case of letters. A model sheet named by its short name (`01`, `01-hero`) is found only as a `.png` file. The contact sheets `sheet` writes are PNG.
3. **Reviewer.** Run the reviewer in a fresh context, never in the context that made the shot. On Claude Code, call the `qc-critic` agent with the absolute path of `OUT/packet/packet.md` and the round number. Elsewhere, start a fresh subagent and give it the instructions in `references/qc-critic.md` plus the packet path. Save its reply, unchanged, as `OUT/findings-rN.json`.
4. **Report.** `python3 scripts/framecritic.py report --packet-dir OUT/packet --findings OUT/findings-rN.json --out OUT`
   Exit 2 means the reviewer's JSON broke the schema; the reasons are printed. Send them back to the reviewer once and ask for a corrected reply. Exit 1 means there is a P0.

## Light, colour and the picture plan

```
python3 scripts/picturecheck.py plan FILM_DIR/SPEC.md [--scenes s1,s2]
python3 scripts/picturecheck.py frame STILL... [--white-max PCT] [--black-max PCT]
python3 scripts/picturecheck.py frame STILL --mask MASK [--colour '#RRGGBB'] [--contrast-min L] [--white-max PCT] [--black-max PCT]
python3 scripts/picturecheck.py patch --write PATCH.png [--size WxH]
python3 scripts/picturecheck.py patch --compare EXPORTED [--at SECONDS]
python3 scripts/picturecheck.py file FILM
```

Each check says FOUND, CLEAN or NOT CHECKED. NOT CHECKED means that an input or a limit is missing: report it as that, never as passed. Exit 0 means nothing was found, 1 at least one FOUND, 2 bad usage or an unreadable file. Read `references/picture.md` before you set a limit or doubt a number: it says how few frames the thresholds were measured on, and when each check is NOT CHECKED.

- `plan`, before the stills are shown: a scene without a row (needs `--scenes`), an empty cell, a change without a reason.
- `frame`, on a still: the share of clipped white and crushed black. With `--mask`, a picture of the same shape with the subject white on black, both are measured on the subject, and so are its colour against its sheet (needs `--colour`) and its lightness against the ground around it. Only the colour has a built-in threshold. Burnt light is measured, not judged, unless you give the film's own limit, taken from an approved frame of the same kind of file.
- `patch`, once for each way of exporting: write the patch, put it through the film's own export, compare. It finds colours that the export moved, such as pixels that do not match their colour tags. A video is CLEAN only with all its colour tags (an RGB video needs no range tag), and only for BT.709 primaries with a BT.709 or sRGB transfer; otherwise a colour is NOT CHECKED, or FOUND when a tag is missing and the colour is off.
- `file`, on the finished file: colour tags that are missing or contradict each other, and a range that is not limited.

Contact shadow and light direction are always NOT CHECKED; the reviewer looks at them.

## After a rebuild: compare the two builds

The film's build writes its shot and cue times to one cue file (`references/cues.md`), and the sound mix reads its times from there. When a film is built again (a narration line replaced, a shot fixed), check the new cue file and compare the builds before anyone watches the whole film again:

```
python3 scripts/buildcompare.py check CUES.json
python3 scripts/buildcompare.py compare --old OLD.mp4 --old-cues A.json --new NEW.mp4 --new-cues B.json [--json]
```

For every shot in both builds, `compare` prints its shift and one verdict: `same` (its length and its cues relative to its start moved by one frame or less, and the frame at its middle matches), `retimed` (its length or named cues moved inside it by more than one frame), or `picture changed` (same timing, different frame). The old middle frame is matched against the new frame at the same place in the shot; when the shift is not a whole number of frames, against the two new frames on either side, which may differ from it as much as they differ from each other. Only frames wholly inside the new shot are used, so a two-frame shot with a fractional shift may be called `picture changed` though it did not change. Frames are compared both pixel by pixel and as block averages, so a small sharp change and a brightness change spread over the whole frame are both seen. Only brightness is compared: a colour change that keeps the brightness is not seen. Shots in only one build are `added` or `removed`. Exit 0 means every shot is `same`, 1 means at least one is not, 2 means bad usage or an unreadable or invalid file.

It proves one frame per shot, at the shot's middle, and the timing the cue files declare. It does not see the motion between frames, the sound, a change of colour alone, or a cue file that does not match its own film. A person still watches every shot that is not `same`, listens to the mix where cues moved, and checks the joins between shots.

## The sound: register and mix

The film's sounds stand in `sound.json`, each with its source, licence and cues, and the build marks a cue that is heard with `"sounds": true`. Read `references/sound.md` before you write the register.

```
python3 scripts/soundcheck.py register FILM_DIR --cues CUES.json [--final]
python3 scripts/soundcheck.py mix FILM_DIR MIX --cues CUES.json [--effects STEM]
```

- `register`, whenever a sound or a sounding cue is added, and before the mix: a cue without a sound, a sound without a cue, a missing file, source or licence. With `--final`, before delivery, a sound that is not approved is FOUND too.
- `mix`, after every mix: a sound that ends before the picture, a hole, a part far from the film's own loudness, a sounding cue at which nothing starts.
- Does the build export the effects alone, as a stem on the film's own times? Only with `--effects` is a removed effect looked for; it asks for a rise of 3 dB at the cue, a limit set on one film.
- `limits` have no defaults. Without `hole_s` and `part_lu` in the register, holes and parts are NOT CHECKED; take the values from a mix the owner approved.

Exit 0 means nothing FOUND, 1 at least one, 2 bad usage or an unreadable file. It does not hear whether a sound fits, or whether a voice is understood: a person listens to the whole mix.

## A film with a director

When the film has a director (the `director` skill), each element that is seen is a model sheet too: copy its reference picture into the film's `boards/sheets/` and name it in `ASSETS.md`, so that the reviewer compares the frame with it. When its card has no picture yet, say so in the report. A voice or a sound is compared with its reference by ear, and the user is the judge. Run the checks the element's card names, after saying which file you run. A shot that redraws an element instead of using it is P0 `model-sheet`.

## The loop

- A P0 blocks hand-off to the owner. Fix the shot, render it again, and repeat steps 1–4 with the next round number.
- At most two fix rounds per shot. After the second, hand the clip over with its latest `REVIEW-<shot>.md`; the remaining findings travel with the clip and the owner decides.
- P1 findings are fixed when cheap, otherwise listed in the hand-off. P2 findings are advice.
- Once the owner has approved the pilot shot, build and check the rest without asking, and show it once, on the joined film, unless they want to see more. Whatever only the owner can give, such as an account or a recording, is asked for early.
- With the pilot, look for the film's documents: `BRIEF.md`, `SPEC.md`, `FACTS.md`, `DECISIONS.md`, `ASSETS.md`. Report a missing one now, while the reasons are still known.
- The reviewer judges; it does not edit. Whoever made the shot applies fixes.
- Before the owner sees stills, put them beside the approved sample for light, colour and lens, and beside their approved panels when there are any, and say what the stills decide and what they do not.
- When a prop fails twice for its shape, change what it does, not its shape again.
- When the film is whole, read every text on screen once against `references/slop-signs.md` in the `creative-direction` skill.

## Before delivery: check the finished file

The last step, on the file the owner will receive:

```
python3 scripts/delivery.py FILM --profile PROFILE [--target SECONDS]
```

It prints one PASS or FAIL line per check, with what it found and what the profile asks: video codec, profile and pixel format; frame size; sound codec, sample rate and channels; faststart (the `moov` box before `mdat`); length (under the maximum, and within the tolerance of `--target` when given); integrated loudness; true peak. Every target comes from the profile's `delivery` block. The block's `manual` checks follow as MANUAL lines: someone has to look or listen, and they never count as passed. Exit 0 means every check passed, 1 means at least one FAIL, 2 means bad usage, a missing or wrong `delivery` field, or an unreadable file. A FAIL blocks delivery: fix the film's build and run the check again. Report the MANUAL lines to whoever does them. It does not read the colour tags; run `picturecheck.py file` on the same file for those.

## After approval: close the film

Can someone change this film a year from now? Put what the final was made from into one kit: the sources, the takes and sounds it uses, its final segments and the film's documents, without drafts or keys. Then prove it: unpack the kit in an empty folder, rebuild the film from it alone, and compare the result with the approved film (`buildcompare.py compare`). Done when the rebuild matches; a list of files does not show what is missing.

## References

- `references/rubric.md`: the reviewer's checklist and the P0/P1/P2 grammar.
- `references/findings.schema.json`: the reviewer's reply format (`report` enforces it).
- `references/profile.md` and `references/profile.example.json`: the profile fields.
- `references/picture.md`: what `picturecheck.py` measures, its thresholds and their limits.
- `references/cues.md`: the cue file a build writes and the sound mix, `buildcompare.py` and `soundcheck.py` read.
- `references/sound.md`: the sound register, and what `soundcheck.py` measures.
- Rule ids such as `A1`, `A3`, `F28`, `J38`, `J39` refer to the camera and editing rulebook in the `camera-editing` skill.
