---
name: camera-editing
description: Camera and editing rules, each with an evidence tag, for short narrated explainer films (9:16 first). Use when planning a shot list or storyboard, choosing a shot size, angle or camera move, cutting an animatic, building shots, or reviewing pacing or text hold time.
---

# Camera and editing

Use these rules to decide which shot comes next, how the camera moves and where the cut falls. The 41 rules live in [`references/rulebook.md`](references/rulebook.md). Each says who checks it and carries an evidence tag; half have numbers, and about half name no source.

## When to read the rulebook

Read the whole rulebook once before the first of these steps in a film, then return to the sections each step names:

| Step | Read |
|---|---|
| Storyboard and shot list | A shot sizes, B axis, C moves, D layout, G continuity, I vertical frame, J hook |
| Animatic (stills cut to the real voice) | E cutting, F pacing and text, H transitions, J hook |
| Building shots one by one | C moves (motive, easing), D layout, G continuity, I vertical frame |
| Reviewing pacing or text hold | F pacing and text, E25 dead air, I37 text limits, I41 text readable the first time |

## How to apply it

1. Take project values from the project's profile: its approved layout grid, caption limits, banned camera terms and shot-size words. The profile's grid is the rule for every frame; the rulebook's stricter vertical band is a P2 warning only. When the film has a director (the `director` skill), read its `Camera` rules too: its fixed rules come before this rulebook's advice, and where one breaks a P0 or P1 here, write the director's rule id as the reason.
2. When the film has an approved `storyboard.json` (the `storyboard` skill), the shot list starts from its panels. Name each shot's panel in a `Panel` column unless the shot has the panel's name, and begin the shot size, angle and `Setting` cells with the panel's and the scene's own words; a word the profile asks for may follow in brackets. Then run, from this skill folder:

   ```
   python3 ../storyboard/scripts/storyboard.py check FILM_DIR/storyboard.json --shots FILM_DIR/SHOTS.md
   ```

   A shot that departs from its panel says `departs: ` and why in its `Notes`; tell the owner about each one.
3. For each shot in the shot list, record what the rulebook checks: shot size, angle, the move and its motive, screen direction (and the isometric azimuth if the scene uses one), duration, on-screen text, and any transition. Where does the story's emotional music enter, grow and settle? Mark the three shots in their `Notes`. When `SPEC.md` has a picture plan, take the distance and lens from the scene's row, and the angle too when there is no approved panel; without one, write it first with `../creative-direction/references/cinematography.md`, which says how to choose them.
4. Cite rules by id (for example `A3`, `F28`) when you explain a choice or a deviation. A deliberate break of a rule is written into the shot list with its reason.
5. Grade each problem with the rulebook's severity: P0 blocks hand-off, P1 is a measurable rule broken, P2 is advice.

The step is done when every shot row carries the fields in step 3, the check in step 2 reports nothing FOUND, and every P0 and P1 you can see is fixed or written down with its reason.

## Acting, before a shot is built

Write one table for each scene, from the approved take and not from the script: how the voice says a phrase decides what the face does.

| Phrase | How the voice says it, stressed word and its time | Feeling | Face | Body |
|---|---|---|---|---|
| "It was here a minute ago." | Fast, rising; "here", 3.42 s | Alarm | Eyes wide, brows up | Leans over the empty hook |

- Does the face change where the voice changes, and on the stressed word?
- Does any expression stand twice in a row?
- Before anyone looks at the whole shot, make a strip of the character alone from the built shot. Can you tell from it what is felt, without the sound?

## A shorter version for one platform

The approved film stays as it is; the platform that needs a shorter one gets its own file.

- Which whole passages can go? Take out passages, not words, and add no new line.
- Is the sound built again from its parts on the new times? A cut through the finished mix is heard in the music.
- What does the viewer lose? Give the owner a table: each passage taken out, and what the viewer no longer learns or feels.
- Does the text of the post promise anything in that table? Check it line by line.

## Who checks what

- The `film-qc` scripts measure these rules: `A1` (a shot size is named), `A3`, `B5`–`B8` (a declared direction or azimuth), `F28`, `F29` and `J38` in the shot list, and `J39` (a black first frame) in the render. Run them rather than re-checking those numbers by eye.
- The other rules marked `shotlint` or `framecritic` in the rulebook have no script yet: check them yourself on the shot list, and `film-qc`'s reviewer can cite them on the frames.
- `human` rules (emotion and story priority, cutting on the blink, whether a break or smash cut is earned, eye-trace flow, hook quality, pacing feel) are judged by you and the owner. Flag the shots where you made such a call so they can review it.
