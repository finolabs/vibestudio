# Drawing the panels

Read this before the first panel is drawn. The advice comes from one film (25 panels, all drawn by one image agent) and an earlier trial of four of its scenes. What was not tried is marked.

## What a panel looks like

- One panel for each shot, in the shape of the film's master cut.
- Grey lines on white, simple figures, the setting in a few strokes. No colour, no finished shading, no finished character: a sketch that looks finished draws comments on the drawing instead of the story.
- The framing itself shows the shot size and the angle. An arrow shows a move of the camera or of a character.
- Keep clear of the areas in `frame.covered`.
- **Words** are set by the page, in `marks`: lines, labels, signs. Only a date, a short sign that belongs to the scene, or words that carry a mechanism are drawn in the picture. Ask for a date as one line with a slash, or an image model may draw a fraction.
- **A line that explains how something works** has its real steps drawn, words included. List the steps from a primary source first, and what the picture simplifies. Empty boxes were not understood.
- **A character without a face** shows its feeling as something visible: brighter, faster, larger. "Proud" cannot be drawn.

## Who draws

The coordinating agent writes the descriptions, accepts each panel, joins the page and sends the owner only the finished page.

- **Image agents** draw. Ask the user which ones they have and want to use; do not choose one for them.
- **Ask before the film's text leaves.** Before the first request, tell the user which provider would get what (the panels' descriptions, the words drawn in them, the reference pictures) and wait for a yes. A new provider needs a new yes.
- **No image agent**, no quota or no yes: a coding agent draws simple shapes. It makes one small set of parts (figure, face, window, card, room, road, arrow), copies them into an SVG for each panel, and exports each to PNG with a browser or a converter it has. Look at the PNG, not at the SVG. This way has not been tried on a film.

## One model panel first

1. Choose the panel that holds the main character and the main prop. Have it drawn and accept it before any other. In the film tried it took two tries.
2. Pass it as the reference picture with every later request.
3. Then one scene goes to one agent, in one run, so that a change of hand falls on a change of scene. Scenes may run at the same time; four at once worked. Several different image agents on one film have not been tried.

**What each request says**, from the fields of `storyboard.json`: the shape of the frame, the setting, who and what stands where (from `space` and `plan`), size, angle, move and action; how many of each small thing there are, and where; what must not be there; no colour, no finished shading, no text but the words you name.

**References leak.** A reference that showed a machine put the machine into scenes without one, and a small detail of the model panel appeared twice in others. Pass a reference that holds only what the panel needs, and name what must stay out.

## Accept each panel

Look at each picture by itself and check:

- the right characters and props, everyone in `who`, and the right number of each;
- each in its place in the plan from above, and a hand without a face coming in by the edge that `space` names;
- the size, the angle and the action of its fields;
- no colour, no stray text, nothing that leaked from the reference;
- for a mechanism: does the picture show it working, step by step?
- the film's shape. A picture in another shape is drawn again or gets white paper added, never stretched.

`storyboard.py check` measures the shape, colour and covered areas; it does not see the rest.

**Repair** from the failed panel: pass it as the reference, name the one fault, and say to keep the rest. After two failed repairs give it to another agent, or draw it with simple shapes. In the film tried, 30 pictures were drawn for 25 panels.

## The fresh reader

An agent in a fresh context, of another model family when the user has one. It is told that it is the person who approves the film, and nothing about known faults. The rule about a new provider holds for it too. When it cannot open the page, give it pictures of the whole page.

Ask it, in this order:

1. For each new prop, before it sees the page or any name or label: what is this at first glance, and could it be taken for something sad or rude? Give it the panel's picture file, where the page's `marks` are not drawn, and point to the place in the picture, not to a name.
2. Retell each scene: what happens, and why?
3. Is the story natural? Name anything a character does without a reason.
4. For each line that explains how something works: does the picture show it working?
5. List at most five changes, the heaviest first.

A panel or a prop it misreads is redrawn. In the film tried, question 3 found both panels that the owner then had changed; question 1 has not been tried. The reader does not replace the questions in step 3 of the skill, and it cannot say whether an explanation will work once it moves: the moving version gets its own fresh reader.
