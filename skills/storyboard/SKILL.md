---
name: storyboard
description: Review a film's story and script with its owner as a rough comic - storylines in a few sentences, then the script with one grey sketch per shot on a single page, a fresh reader, and the recorded approval. Use when a film has a brief but no approved script, when someone asks for a storyline, a script to review, a sketched storyboard or a comic of the script, to change a panel of one, or to record its approval. Look, colour, music and cast belong to creative-direction; finished stills are a later step.
---

# Storyboard

The owner judges the story, the lines, the shots and the settings from one page, before anyone works on the look. The page holds rough pictures, the lines, and every description needed to picture the scene.

Tried on one film: 2 minutes 43 seconds, 25 panels, one owner, who approved the page after two panels were changed. An earlier trial drew four scenes of the same film, and the owner found that page easier to review than text. Nothing here has been tried on another film.

The script is `scripts/storyboard.py` in this skill folder (standard library Python 3; `ffmpeg` on the PATH). Read `references/format.md` before you write its record, `storyboard.json`, in the film's folder.

## When not to use it

- The owner asks only for a look, a sound or a direction: `creative-direction`.
- The film has no story or script to judge, such as one scene of moving text, or the owner prefers to review text. Say that the step is skipped and go on.
- The script and its shots are already approved. Do not reopen them to have a page.

## 1. Start from the brief

The goal, the audience, the feeling, where it is published and what the user has come from sections 1 and 2 of `creative-direction`, in `direction.json`. When they are not there, do those two sections first and stop before its section 3. When the film has a director (the `director` skill), its approved rules hold here too.

For a series, get the list of **what every episode must carry** from the director or the project's instructions, for example: each standard term is said when the picture shows it, and the source of the main claim is named where the viewer notices it. When there is no list, ask once and write it where the next episode will find it.

## 2. Storylines

Propose two or three storylines in words, a few sentences each. For each one give:

- **the message**: one whole sentence that someone who has not seen the film understands;
- **the need**: what the character needs, what stops it, and what happens if it fails. A teaching film puts its lesson in the way of that need;
- **the narration manner**: an id from the manners in `../../data/sounds.json`, told to the owner in plain words. A manner the director or the user has settled is the same for all.

When a storyline rests on a study, say what exactly was tested and whether that is what the viewer uses.

Say which one you recommend and why. The owner chooses in words. Then write the manner into `manner` of `direction.json`, so that every direction uses it later, and one row each for the storyline and the manner into `DECISIONS.md`.

## 3. Script

Write the lines in the chosen manner and in the film's own language, and read them aloud; never translate a draft. Fix the signs in `../creative-direction/references/slop-signs.md`. Then answer these questions in writing for yourself, and change the script where an answer is weak:

1. **The need.** What does the character need, what stops it, what if it fails? Why does it need each answer now?
2. **The ordinary way out.** What would an ordinary person do first here, and why does it not work?
3. **The change of mind.** What does the character see, hear or remember that makes it change its mind?
4. **The cause.** What in each scene makes the next one happen? A line that carries the cause is not the one to cut for length.
5. **The facts.** Do the story's facts fit each other: dates, places, who knows what, who holds what? Read them side by side; no single line shows such a hole, and the trial's fresh reader missed one.
6. **The series.** Is everything on the list of step 1 there?

Ask all six again after every rewrite, not only the one that caused it.

## 4. Panels and page

1. Divide the script into scenes and shots, one panel for each shot. The `camera-editing` rulebook helps with sizes, angles and the vertical frame. Fill `storyboard.json`; take `frame.size` from the film's master cut, and `frame.covered` from what the platform covers.
2. Have the panels drawn and accept them one by one: `references/panels.md`.
3. Check, and fix everything FOUND. NOT CHECKED means that something is missing, never that it passed.

   ```
   python3 scripts/storyboard.py check FILM_DIR/storyboard.json
   ```

   Drawing in a covered area is redrawn, or explained in `covered_reason`; the word for "none" explains nothing.
4. Write the page, open it, and look at every panel beside its text:

   ```
   python3 scripts/storyboard.py page FILM_DIR/storyboard.json --out PAGE.html
   ```

## 5. A fresh reader, then the owner

Give the page to an agent in a fresh context that has not seen the script, and ask what `references/panels.md` lists under "The fresh reader". Settle what it finds before the owner sees the page, or tell the owner why you left it.

Send the owner the page, with what you need decided. Say what a yes settles and what it does not; both stand at the top of the page and in `references/format.md` under "The approval". Pacing, voice, colour, the finished look of light and effects, and the design of the characters stay open and get their own approval. A moving explanation is judged again when it moves.

**A note on one panel** changes that panel, its lines and its descriptions, and nothing else. When a line changes, ask the six questions of step 3 again; if another panel must follow, name it to the owner before you change it. Then `check` and `page` again, and show what changed. A note that changes the story goes back to step 2 or 3.

## 6. Approve

Only after the owner has said yes to this page, with the owner's own words:

```
python3 scripts/storyboard.py approve FILM_DIR/storyboard.json --page PAGE.html --by NAME --words "…"
```

`PAGE.html` is the page the owner read. When a line, a description or a picture changed after it was written, `approve` refuses: write the page again and show it. Never write a new page only to get past this. It also refuses while anything is FOUND. From then on the record stays as approved, the seconds included: real timing goes into the shot list. A later change to a line, a scene or a panel needs the owner's yes and a new `approve`.

Copy the approved lines, unchanged and with the same ids, into the film's script file: `voice`, `direction.py` and `shotlint.py` read the narration there, not in `storyboard.json`.

Done when `check` says CLEAN for `approval`. Tell the owner what comes next: the look, in `creative-direction` from its section 3; then the picture plan and stills. The shot list starts from these panels (`camera-editing`).
