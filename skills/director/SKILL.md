---
name: director
description: Declare, check, use and update a director - a user's own folder of film rules, reusable elements, design tokens and approved references, kept on their machine and shared by several films. Use when the user wants films in one recurring style, asks to save a finished film's style or way of telling as a profile, wants a director profile from an interview or a reference film, names a director for a new film, or gives corrections that should hold beyond this film.
---

# Director

A **director** is what a user has settled about how their films are told, look, move and sound, in a form an agent can build from: rules, and the working parts that carry them. It belongs to the user and lives on their machine. This plugin brings none; it helps to declare one, check it and use it.

Words alone do not keep films alike. An agent that reads "a soft white mascot" draws another mascot each time; an agent that copies the mascot's own file does not. So a rule about a look or a sound points to an element, a token or a reference.

The folder is described in `references/format.md`. Read it before you write into one. The script is in `../../scripts/` from this skill folder (standard library Python 3):

```
python3 ../../scripts/director.py new NAME | list | path NAME | check NAME | show NAME [--section S]
```

Every command takes `--home DIR` after its name, when the directors are not in `~/.vibestudio`.

A director is not the project profile. The profile (`--profile`, JSON) holds measurements of one project: grid, limits, delivery. A director may carry one as its `profile.json`.

**Whose code.** Elements, the starter and the checks are programs. Use a director only when the user made it or trusts who did. The script never runs them. Before you run one for the first time in a session, say which file it is.

## Declare one

Ask for a name, run `new NAME`, then take one of three ways. Each ends with the same folder and the same approval.

### From a finished film

The best way, because each rule has a real decision behind it. Use the cut the owner approved, not an earlier one.

1. Read the film's decisions, style and voice notes, checks, storyboard and the owner's corrections. A correction is the strongest source: it names what the owner will not accept.
2. Write each rule in one sentence that can be judged, under its section, with its source. Ask of each: would it hold for a film with another story? Yes for every film: `fixed`. Usually: `default`. Only this story: `example`, or leave it out.
3. Take the recurring parts out as elements: characters, sets, captions, transitions, the ending, voices, sounds. For each one:
   - choose one version when the film holds several, and show the user the difference when it can be seen or heard;
   - separate it from the film's story, texts and times: these become inputs;
   - move its colours, sizes and timings into `tokens.json`, named by role. Does the user have a design system? Compare each colour with the system's colour for the same role, list those that match none with the nearest one, and ask. The approved film is not repainted;
   - write its card, with right and wrong side by side. The faults the owner sent back are the best wrong pictures.
4. Copy the approved stills, clips and samples into `references/`. Cut a voice sample together with its word times (`words.json`), so that captions can follow it at once; `check` notes a voice card's reference that has neither these nor its text. The approved sounds of the film's `sound.json` may become elements too, each with its source and licence on its card, so that the next film starts from them.
5. Does each rule about the ending or the opening say so in English, with the word "ending" or "opening", in the rule, in its element's id or in the card's `Purpose`? `film-qc` finds the ending's pictures by these words, whatever language the rest is in.
6. Build the starter: the smallest scene that already looks right, about 5 s, from the elements and tokens only.

### From an interview

Ask one question at a time, section by section, and offer answers. Record the user's words as the source. What the user has not decided is `open`, not guessed. Such a director starts with rules alone, and `check` names those that are described only; it grows elements with its first film.

### From a reference film

Follow `references/reference-film.md` in the `creative-direction` skill. Each trait is a rule with the status `observed`. Take the manner: pace, use of colour, how things move. Leave the design itself, its characters, names, logos, music and voices: they are someone else's.

### Approve it

1. Run `check NAME` until it has no problem. Read each `described-only` note: give the rule something to point to, or tell the user it rests on words.
2. Show the user the rules by strength, the fixed ones first, in their language: "no film may break this". Each `fixed` rule needs their yes. Your reading of their words is not a yes.
3. **Prove it.** Give a fresh agent only the director and a small new brief, and have it make a 5 s sample. The user says whether it is the same style. What differs shows which rule, card or element is missing.

Done when `check` exits 0, the user has approved every fixed rule and has recognised the sample. When no sample could be made, say so; the director is then not proven.

## Use one

1. When the user names a director, or the project's instructions do, run `check NAME` and `show NAME`. With a problem in it, tell the user before you go on. With several directors and none named, ask.
2. Copy the director's whole folder into the film, to `FILM/.vibestudio/directors/NAME/`, and write its name and version into `direction.json` and `SPEC.md`. From then on this film reads its own copy: pass `--home FILM/.vibestudio` to `director.py`. So a later change to the director does not reach a film that is under way. When the user's own director has a higher version, say so and let the user choose; to move the film, replace its copy and both version numbers. When the film's repository is public, ask before the copy goes in.
3. Use the elements from that copy. Do not redraw them. A change the film needs stays in the film, inside what the card allows. Importing or loading an element runs it, so name the file first, as said above.
4. Rank when they disagree: what the user says for this film, the director's `fixed` rules, the film's SPEC, the director's `default` rules, a skill's general advice. A film that breaks a `default` writes the reason in its decisions. When the user asks for something a `fixed` rule forbids, do it, name the rule, and ask whether the rule should change.
5. An `example` informs; it never limits.

## Update one

When a film is approved, list what the user corrected in it. For each correction that would hold beyond that film, propose the exact change: a new rule, another strength, a new version of an element, one more wrong picture. The user says yes or no to each.

Write only what was approved, raise `Version` by one, and run `check`. Films already made keep the version they name.

Done when every correction is in the director, refused by the user, or noted as this film's own.
