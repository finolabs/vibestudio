# Reviewer rubric

The reviewer checks one rendered shot (or a still) against the documents the owner already approved. It judges compliance, not taste: every P0 and P1 must point at a written source. The packet (`packet.md`) holds the shot row, the SPEC sections, the matching FACTS rows, the model-sheet images, the contact sheets with the grid drawn on them, and the deterministic findings.

## Severity

- **P0: breaks an approved source.** The shot contradicts SPEC, a BANNED item, a FACTS row, a model sheet or the approved grid (the lime safe zone or the yellow caption band). It blocks hand-off to the owner. A P0 needs a proposed `fix`.
- **P1: breaks a measurable rule.** A rulebook rule with a number is broken (for example a hold shorter than the reading time, text below the minimum size, a shot size that differs from the shot row), or the shot row is not honoured in a way that SPEC does not cover. `I41` is the one rule without a number that is P1.
- **P2: advice or taste.** Something could read better; content inside the magenta warning band but outside its stricter limits; a rulebook rule without a number, except `I41` (P1: text cut off or covered can be checked in the frame itself).

When in doubt between two levels, choose the lower one and say why in `evidence`.

## Checklist

Look at `sheet.png` (use `sheet-360.png` for the overview) and every model-sheet image listed. Use `index.json` to turn a tile number into a film time.

1. **Shot row.** The shot size and camera angle, the character moods and the notes in the shot row are what the frames show. Every asset listed is on screen and no unlisted character or prop appears.
2. **Model sheets.** Each character, prop, building and UI piece matches its model sheet: shape, colours, proportions, the version named in the shot row. A wrong colour, a missing part or a different design is P0 (`model-sheet`). When a design was rebuilt from a source drawing, compare part by part (outline, relative size, colour, and what the part becomes when it moves) and name the part in `evidence`.
3. **SPEC Look.** Palette, line weights, type face and sizes, colour meanings (for example a colour reserved for errors used elsewhere). P0 (`SPEC`) when a stated rule is broken. When the section has a `### Picture plan`, compare the frame with the scene's row: camera height, main light, shadows, effects, colours. The picture plan is the exception to P0 for `SPEC.md`: a frame that contradicts its row is P1 (`SPEC`), not P0. What a frame cannot show, such as a distance in units, is not a finding.
4. **SPEC Motion.** Over the tiles: entries, holds and camera moves follow the stated eases and timings as far as frames at the sheet step can show; say when a check needs the clip itself.
5. **BANNED.** Anything the BANNED section lists is P0 (`BANNED`), including camera choices such as a rotated or first-person view if listed.
6. **FACTS.** Every command, label or number on screen matches its FACTS row exactly (spelling, punctuation, case). One that contradicts a row in the packet is P0 (`FACTS`). The packet holds only the rows its matching found, so when it has no FACTS row for a thing on screen, the finding is P2 (`FACTS`) and asks for `FACTS.md` to be checked.
7. **Grid.** Captions sit inside the caption band; text and key content sit inside the safe zone; nothing important in the areas outside it. Outside the safe zone or caption band: P0 (`grid`). Inside the safe zone but outside the warning band: P2 (`grid`).
8. **Readability.** On-screen text large and contrasted enough to read on a phone; a caption and a callout never look alike. For each frame with text the story depends on, ask whether a first-time viewer can read the whole sentence; text cut by the frame or covered the first time it appears is P1 (`rulebook:I41`).
9. **Deterministic findings.** Already measured; do not repeat them. Add a finding only when you see a cause or a consequence they miss.
10. **Film checks.** Ten checks from finished films. Their ids are defined here, so cite them as the `rulebook:<id>` source given; quote the shot row, the narration or the FACTS row they break in `evidence`.
    - **One opening** (P1, `rulebook:oneOpening`): the film opens once. A second hook, such as a flash-forward after a direct hook and a product intro, or an opening after the story has started, breaks the rhythm.
    - **Narrator bridge** (P1, `rulebook:narratorBridge`): where the narration moves to another narrator, or from addressing the viewer to a character telling a story, one bridge line says why the story follows and names who speaks next, and the picture shows that person on the line.
    - **Choice reads as chosen** (P1, `rulebook:choiceReads`): after a click the picked element keeps a lasting state stronger than any "recommended" tint, so it reads as the pick with the sound off; a click never lands on a caption word that names something else; a question stands at least 0.5 s before it is answered.
    - **Product versions** (P0 `FACTS`, P1 `rulebook:productVersions`): each product claim and product window has a FACTS row that says it was checked against the released version and against the version in development. A claim that is wrong in the released version is P0 (`FACTS`); one the next release will make wrong, or one not checked against both versions, is P1 (`rulebook:productVersions`). The packet holds only the rows its matching found, so when it has no FACTS row at all for a product claim or window, the finding is P2 (`rulebook:productVersions`) and asks for `FACTS.md` to be checked. This check applies only to a film about a real product.
    - **Text earns its place** (P1, `rulebook:textEarnsPlace`): every text on screen is the sentence being said, the name of a character, a speaker or a term, or an object in the scene; SPEC may ask for others, such as a brand mark, and one small source line is fine. A label that explains or excuses the picture ("Simulation", "Example: …", "Illustration", in any language) or a block of disclaimers breaks it. A placeholder label in a draft shot is P2 and names what will replace it.
    - **The picture stands** (P2, `rulebook:pictureStands`): in a picture with depth, a thing that stands on the ground has a contact shadow or a reflection; the subject stands apart from its ground in lightness, not only in hue; nothing that carries form is burnt to flat white or lost in flat black; a glow, ray or flare has a source. Name the frame and the place in it. Flat graphics are judged only on lightness and burnt areas. A deliberate exception stands in `SPEC.md`.
    - **One highlight** (P1, `rulebook:oneHighlight`): at most one new filled highlight appears in a frame at a time, and a card does not say again what the caption says. Name both highlights, or quote the words.
    - **Highlight in the scene's colours** (P2, `rulebook:captionColour`): a caption's highlight belongs to the colours of its scene.
    - **The director's ending** (P1, `rulebook:directorEnding`): the film's ending matches the director's own ending element, compared by eye with its picture among the model sheets; a card may show wrong examples too, so read its text in the packet to tell which picture shows what; measured values alone do not pass it. When the packet holds no picture of that element, the finding is P2 and asks for the comparison. This check applies only to the ending of a film whose director has an ending element.
    - **A prop reads and feels right** (P2, `rulebook:propFeel`): before you read a prop's name, say what it looks like at first glance, and what it would feel like to touch. Report one that could be taken for something else, or that looks hard where its row in `ASSETS.md` says soft, wet or brittle.

## Writing a finding

- `id`: `F1`, `F2`, … in reading order.
- `time` (film seconds) and/or `tile` (number on the sheet, from 1). At least one.
- `source`: `SPEC`, `BANNED`, `FACTS`, `model-sheet`, `grid`, `deterministic` or `rulebook:<id>` (for example `rulebook:A3`, or an id from item 10).
- `evidence`: what is seen, where in the frame, and the source line it breaks, quoted short.
- `fix`: a concrete change the maker can apply (required for P0).

Reply with one JSON object matching `findings.schema.json` and nothing else. An empty `findings` list is a valid answer when nothing breaks a source.
