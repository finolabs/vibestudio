# Camera, light and colour with a reason

Read this before the picture plan and the stills, and again when a picture looks right but says nothing. Each rule carries a tag: **[M]** measured in a study, **[C]** craft custom, **[J]** this plugin's own judgement. Every number here is a starting value, to be replaced by what the user has approved.

## Decide in this order

1. **Purpose.** What does the viewer understand or feel at the end of this scene that they did not before? One line. Without it, choose nothing below.
2. **Whose place.** Is the viewer beside the character, facing them, or looking on from outside?
3. **What must be read**, and in what order: a face, a word, an object.
4. **Camera**: height, distance, then lens. With an approved sketched storyboard (the `storyboard` skill), shot size, angle and setting come from the scene's panels; choose the distance and lens that give them.
5. **Light**: from where, how soft, how strong against the shadow, and what in the scene could cause it.
6. **Colour**: what stays, what changes, what the accent means.
7. **Go round once more.** Light or colour may ask for another angle. [C]

Then look at one small picture for each scene, side by side, as one strip: the change over the story must be visible there. Look at the strip in grey as well: what must be read should still stand out. [C]

## Camera

- **Height.** Default to the eye height of whoever speaks. Speakers who faced the viewer were trusted more at eye level than from below. [M] A low camera is the custom for power and a high one for weakness, but the studies disagree; give either a written reason and end it when the reason ends. [M/C]
- **Distance makes perspective; the lens only crops.** Choose the distance first, then the lens that frames it. [M] A face taken from very near was trusted less than one from further away [M], so step back and narrow the view unless the bulge is the joke.
- **Close-ups** bring the viewer into a character's mind when the face shows a feeling; a neutral close-up did no more than a wide shot in the one film tested. [M] Keep the closest shot for the turn that matters.
- **One lens for each place**, unless the change marks a change in the story. [J]
- **Upright frames.** Two people side by side each get little width: place them in depth, one above the other, or in separate shots. [J] No study of framing in upright video was found, so check a still at phone size.
- In three.js, `fov` is the vertical angle. A 50 mm look is about 23° in 16:9 and 40° in 9:16; 35 mm is 32° and 54°; 85 mm is 14° and 24°. To cover a height H at distance d: `2 * atan(H / (2 * d))`, in radians there and in degrees for `fov`.

## Light

- **One main light for each place**, from above and to one side by default: people read shapes as if lit from above. [M] What must agree is the subject's shading and its own shadow. Small disagreements among things in the background are seldom noticed. [M]
- **Name what causes it**: a window, a lamp, a screen. [C]
- **Contrast follows the purpose.** Lit side against shaded side, in light and not in pixel values: about 2:1 is friendly, 3:1 to 4:1 gives form, 6:1 and more is tense. [C, numbers J]
- **Soft or hard.** A large source is soft and kind to faces; a small one is hard and shows texture. [C]
- **Contact.** Whatever stands on a ground seen in depth is darkest where it touches, or shows a reflection there. Without either, people could not tell whether a box stood on the ground. [M] A shadow that moves away from its object lifts the object into the air [M]: use that on purpose or not at all.
- **Shadows may have a colour** but stay darker than the ground. [M]
- **Nothing that carries form is pure white or pure black.** Light sources and flat white panels are free. [C]
- **A light change has a cause**: the story turns, or something visible changes it. [C]
- **Movement leads the eye far more than brightness.** [M] To point at something, let one thing move, or stand out most from what is beside it.

**A pale subject on a pale ground.** A white edge light does not separate white from pale. Use a darker ground, a shaded side, or dark features such as eyes. [C] Begin with a ground at least 10 L* below the lit side, 20 where the shape must be read at a glance [J], and judge it in grey at phone size.

## Glow, rays, flare, haze

Each has a source the viewer can see or name, and the lit surfaces around it do not glow with it. [C] A glow makes a source look a fifth to a third brighter. [M] When every shot glows, none does. [C]

## Colour

- **A colour means what the film makes it mean.** Hold one accent for one thing and leave it out until that thing appears. "Red is danger, blue is calm" is weak evidence on its own. [M]
- **Change colour when the story changes**, not from scene to scene for variety. [C]
- **Fixed colours stay fixed**: a character, a brand. Tone mapping moves them [M], so compare the subject with its sheet after any change of light, exposure or tone mapping (`picturecheck.py frame` in the `film-qc` skill measures it with a mask). Where a scene must tint it, write down which scene and how far.
- **Thin coloured lines lose their colour** in ordinary video files. [M] At 1080 wide, keep a coloured line that matters at 4 pixels or more.
- **Export with the colour system named**: convert to BT.709, limited range, and write the four colour tags. Without that a strong green moved visibly in a test. [M] `picturecheck.py file` reads the tags, and `patch` shows whether the export moved the colours.

## What holds for which film

| Film | Holds | Does not |
|---|---|---|
| 3D in code | All of it | |
| 2.5D | Height, shot size, light and shadow, colour | A new angle needs new artwork; layers only imitate distance |
| Flat graphics | Purpose, reading order, lightness, movement, colour | Lens, distance, contrast of light, contact |
| Live action | All, within what the place allows; correct each shot, match them, then give the look | |
| Generated footage | The plan, as a test of what comes back | A lens or light in the prompt is a wish: check the frames |

## The picture plan

One row for each scene, in `SPEC.md` under `## Look`, below a heading `### Picture plan`, so that the reviewer of each shot has it. Write it before the stills, from the approved panels when there are any.

| Scene | Purpose | Camera: place, height, distance, lens | Main light: from, softness, colour, cause | Contrast; subject against ground | Shadows; effects and their source | Colours; what the accent means | Changed from the last scene, and why |
|---|---|---|---|---|---|---|---|
| s3 | The viewer sees that the robot does not know | Beside the user, robot's eye height, 2.3 units, 40° | Upper left, soft, warm, the window | 2:1; ground a step darker than the lit side | Contact, soft cast; screen glow only | Grey-blue ground; amber marks the open question, not used before | Dusk, because the answer is missing |

- A flat scene fills only the scene, the purpose, what is seen first, the colours and the change; the other cells say "flat".
- "Same as s2" is a good answer. A cell that would fit any film is not.
- When the film has a director, copy the values of its approved rules and name the rule. The plan holds only what this film adds.
- Whoever builds a scene, a cover or a trailer later starts from its row, not from memory.

`picturecheck.py plan` in the `film-qc` skill reports a missing scene, an empty cell and a change without a reason. It reads the form only; whether a reason is good is for you and the user.

Done when every scene has its row, every change has its reason, and the strip shows the story without words.
