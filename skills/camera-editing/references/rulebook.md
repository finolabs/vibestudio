# Camera and editing rulebook

Forty-one rules for short, code-rendered, narrated explainer films (9:16 first, 1–3 minutes). Rule ids are fixed: the `film-qc` checks cite them, so never renumber.

Each rule gives:

- **Rule**: what to do, in one line.
- **Numbers**: the figures that make it measurable, or "none".
- **Evidence**: [V] primary source fetched, [S] secondary source, [U] unverified, [L] a local skill file, or synthesis (reasoned from several rules, no single source). The source follows when there is one; about half of the rules name none, and their evidence line shows it.
- **Checked by**: `shotlint` (reads the shot list and timeline), `framecritic` (reads rendered frames), `human` (the Director and the owner), or two of them. It names who suits the check; `SKILL.md` lists the rules a script measures today.

Project values (grid, caption limits, banned camera terms) come from the project's profile. Where the profile and a rule here disagree, the profile wins.

## Severity

- **P0**: breaks the project's spec, its banned list, its facts or its approved grid. Blocks hand-off until fixed.
- **P1**: breaks a rule here that has a measurable number, and the rule is [V], [S] or [L].
- **P2**: advice, taste, or any [U] rule, even one with a number. Reported; never blocks. One exception: `I41` is P1, because text cut off or covered can be checked in the frame itself.

## A. Shot sizes

**A1. Size the shot by what the viewer must read.**
- Rule: pick the widest size at which the thing the narration talks about is still legible; go closer when a detail must be read.
- Numbers: none.
- Evidence: [V] StudioBinder, camera shot sizes.
- Checked by: `human`

**A2. Establish, then medium, then close.**
- Rule: entering a new place or world, open wide, then medium, then close; after a long run of close shots, re-establish with a wide one.
- Numbers: none.
- Evidence: [V] StudioBinder; [S] Mascelli, master scene technique.
- Checked by: `human`

**A3. Change size or angle between consecutive shots of the same subject.**
- Rule: two shots in a row of the same subject differ by at least 30° of angle or one full size step; otherwise mark them as one continuous camera.
- Numbers: ≥ 30° or one size step.
- Evidence: [U] (the 30° figure is unsourced).
- Checked by: `shotlint`

**A4. Run the Five C's as a checklist.**
- Rule: before locking a shot list, check camera angles, continuity, cutting, close-ups and composition.
- Numbers: none.
- Evidence: [S] Mascelli, *The Five C's of Cinematography*.
- Checked by: `human`

## B. The axis

**B5. Keep the camera on one side of the line.**
- Rule: hold the 180° line between subjects; cross it only through a neutral shot on the line, a move across the line inside a shot, a cutaway, or a deliberate, declared break.
- Numbers: 180°.
- Evidence: [V] https://www.studiobinder.com/blog/what-is-the-180-degree-rule/
- Checked by: `human`

**B6. Keep screen direction for moving things.**
- Rule: something moving left to right keeps moving left to right across cuts unless the shot shows it turn.
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded; B5 has the axis source
- Checked by: `shotlint`, `human`

**B7. Match eyelines.**
- Rule: a character looking at something places that thing on the side it looks toward in the next shot (a character looking at a screen has the screen on that side).
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded; B5 has the axis source
- Checked by: `human`

**B8. In isometric scenes, the azimuth is the line.**
- Rule: keep the isometric azimuth fixed; never flip or rotate it between cuts; progress travels in one direction for the whole film.
- Numbers: none.
- Evidence: [U] synthesis from B5 and B6.
- Checked by: `shotlint`

## C. Camera moves

**C9. Every move has a motive.**
- Rule: a move must reveal, follow, emphasise or carry a change of world; a static frame is the default whenever the viewer is reading.
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded
- Checked by: `shotlint` (motive field present), `human` (whether the move helps)

**C10. Push in to emphasise, pull out to reveal or to end.**
- Rule: use a push-in for emphasis and a pull-out for a reveal or an ending; a zoom scales the frame with no parallax, a dolly translates with parallax, so choose the one you mean.
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded
- Checked by: `human`

**C11. Layer parallax at fixed ratios.**
- Rule: background moves slower and foreground faster than the midground; leave text-heavy frames flat.
- Numbers: background 0.2–0.5×, foreground 1.2–1.5× the midground speed.
- Evidence: [U]
- Checked by: `human`

**C12. Vary the move between consecutive scenes.**
- Rule: two scenes in a row never use the same camera move.
- Numbers: none.
- Evidence: [L] a third-party scene-direction skill, unsourced.
- Checked by: `shotlint`

**C13. Ease every move and settle before text.**
- Rule: every move eases in and out; on a moving frame, hold still before text appears.
- Numbers: hold ≥ 0.5 s before text.
- Evidence: [U]
- Checked by: `human`

## D. Layout

**D14. One focal point per frame.**
- Rule: each frame has one focal point, with a clear silhouette and the strongest contrast in the frame.
- Numbers: none.
- Evidence: [U]
- Checked by: `framecritic` (single saliency region, approximate), `human` (silhouette reads)

**D15. Hand the eye from shot to shot.**
- Rule: place the next shot's focal point near where the current shot's focal point ends (eye-trace).
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded
- Checked by: `human`

**D16. Hand layout over as four layers.**
- Rule: a shot's layout gives the animator a background, an overlay, an underlay and the key poses.
- Numbers: none.
- Evidence: [S] https://learn.toonboom.com/modules/animation-workflow/topic/job-descriptions
- Checked by: `human`

## E. Cutting

**E17. Cut by Murch's order of priority.**
- Rule: when the criteria conflict, sacrifice from the bottom of the list: emotion, story, rhythm, eye-trace, the 2D plane, 3D space. For small screens, give eye-trace more weight than its rank.
- Numbers: emotion 51%, story 23%, rhythm 10%, eye-trace 7%, 2D plane 5%, 3D space 4%.
- Evidence: [S] https://cloud.wikis.utexas.edu/wiki/spaces/rtf318/pages/80022510/Murch+s+Rule+of+Six ; https://www.studiobinder.com/blog/walter-murch-rule-of-six/ ; counterpoint on eye-trace: https://nofilmschool.com/2018/08/editing-eye-trace-mind-rule-six-incorrect
- Checked by: `human`

**E18. Cut on the blink.**
- Rule: cut when a thought completes, in the line or in the character.
- Numbers: none.
- Evidence: [U]
- Checked by: `human`

**E19. Cut on action.**
- Rule: cut in the middle of a movement or transformation so the motion carries the eye across the cut.
- Numbers: none.
- Evidence: [S] https://courses.cs.washington.edu/courses/cse458/19au/content/projects/project7/resources/cinematography_2019.pdf
- Checked by: `human`

**E20. Hold a shape across a match cut.**
- Rule: a match cut keeps the same shape, position and size on both sides of the cut.
- Numbers: none.
- Evidence: [L] HyperFrames `story.md`.
- Checked by: `human`

**E21. Use a cutaway to reset the axis or hide a time jump.**
- Rule: cut away to a detail or reaction when you need to cross the line or skip time.
- Numbers: none.
- Evidence: [U] common craft practice, no source recorded; B5 has the axis source
- Checked by: `human`

**E22. Overlap sound at scene changes (J and L cuts).**
- Rule: let the next scene's sound start early (J) or the last scene's sound run late (L) to smooth a scene change.
- Numbers: offset about 0.5 s.
- Evidence: [L] a third-party editing skill, unsourced.
- Checked by: `shotlint`

**E23. Spend smash cuts sparingly.**
- Rule: a smash cut is a punctuation mark; use it only where the contrast is the point.
- Numbers: at most 1–2 per film.
- Evidence: [U]
- Checked by: `shotlint` (count), `human` (earned)

**E24. Jump cuts only on purpose.**
- Rule: a jump cut is a declared stylistic choice, never the by-product of a trim.
- Numbers: none.
- Evidence: [U]
- Checked by: `human`

**E25. Cut dead air, keep breaths.**
- Rule: trim silences with nothing happening; keep short breaths between ideas.
- Numbers: dead air > 1.5 s → trim to about 0.5 s; keep breaths of 0.3–0.8 s.
- Evidence: [L] unsourced.
- Checked by: `framecritic`

## F. Pacing and text

**F26. Know the reference shot lengths.**
- Rule: treat the historical trend as context for pace: average shot length (ASL) has fallen steadily in feature films.
- Numbers: Hollywood ASL about 10 s in the 1930s–40s, under 4 s after 2000; observed range 26.2 s to 2.2 s.
- Evidence: [V] Cutting et al., https://pmc.ncbi.nlm.nih.gov/articles/PMC3485803
- Checked by: `human`

**F27. Shorter shots carry more motion.**
- Rule: when you shorten shots, expect and plan more motion in them; a still frame earns more time.
- Numbers: correlation between shot length and motion r = −0.46.
- Evidence: [V] Cutting et al., https://pmc.ncbi.nlm.nih.gov/articles/PMC3485803
- Checked by: `human`

**F28. Pace a narrated explainer by the idea.**
- Rule: change the shot about once per sentence or idea; vary durations.
- Numbers: ASL 2.5–5 s; montage shots 1–3 s; never the same duration three times in a row.
- Evidence: [U] (from a third-party skill file, unsourced).
- Checked by: `shotlint`

**F29. Size the script from the voice rate.**
- Rule: derive the word count from the voice's measured speaking rate and the target runtime, not the other way round.
- Numbers: word count ≈ runtime × the voice's words per second.
- Evidence: [U]
- Checked by: `shotlint`

**F30. Hold text long enough to read.**
- Rule: keep reading speed within subtitle limits; hold animated text that competes with motion longer.
- Numbers: ≤ 20 characters per second for adults, ≤ 17 for children; ≤ 42 characters per line, ≤ 2 lines (Netflix); hold ≥ characters ÷ 17 + 0.5 s (synthesis; 50 characters → about 3.4 s). The project's profile may set a stricter rate for its language. TikTok's "5–10 words per second" describes flash-text style, not reading text.
- Evidence: [V] https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide ; [V] https://ads.tiktok.com/help/article/creative-best-practices?lang=en ; hold formula: synthesis.
- Checked by: `shotlint`

**F31. Time captions to the cuts.**
- Rule: give each caption event a minimum duration, keep small gaps, and align caption in- and out-times with shot changes.
- Numbers: event ≥ 20 frames; 2-frame gap between events (close gaps of 3–11 frames to 2); snap the in-time to a shot change within 0.5 s; end 2 frames before a cut or ≥ 0.5 s after it.
- Evidence: [V] https://partnerhelp.netflixstudios.com/hc/en-us/articles/360051554394-Timed-Text-Style-Guide-Subtitle-Timing-Guidelines
- Checked by: `shotlint` (timing), `human` (phrasing and break points)

## G. Continuity

**G32. Keep assets constant across cuts.**
- Rule: an asset's colour, scale, position, state and on-screen data stay the same across a cut unless the change is the beat; carry the idea on one object.
- Numbers: none.
- Evidence: [L] HyperFrames `story.md`; [S] Mascelli, continuity.
- Checked by: `framecritic`

**G33. Enter a new world through an object already on screen.**
- Rule: move into a new place or topic through something the viewer can already see.
- Numbers: none.
- Evidence: [L] HyperFrames `story.md`.
- Checked by: `human`

## H. Transitions

**H34. Hard cut by default.**
- Rule: use a hard cut unless the world, time or topic changes; then use a designed transition; a dissolve means time passing.
- Numbers: 1–2 transition styles per film.
- Evidence: [U]; TikTok encourages transitions [V] https://ads.tiktok.com/help/article/creative-best-practices?lang=en
- Checked by: `shotlint` (count and styles), `human` (fit)

## I. The vertical frame

The project's approved layout grid, read from its profile, is the rule for every frame. The research figures below are a stricter vertical band: anything outside it but inside the project grid is a **P2 warning only**, and the band never overrides the project grid. Content outside the project grid is P0.

Worked example of a profile grid, for 1080×1920 with the picture drawn full-bleed: the step card and caption at the top (about y 170–500, over a scrim only as tall as the text), every story subject framed inside x 60–960, y 480–1400, and the bottom 480 px and the right button column (x 960–1080 below y 700) holding only scenery, never a story subject or text. "Keep a zone clear" means compose so nothing important lands there, not paint it empty; for 1920×1080: broadcast margins, caption bottom 110 px above the frame's bottom edge.

**I35. Keep key content inside the safe zone.**
- Rule: text and key content sit inside the project's approved grid; the platform interface covers the edges.
- Numbers (research, 1080×1920): YouTube Shorts (attributed to Google) top 288, bottom 672, left 48, right 192 px; Meta top 14%, bottom 35%, sides 6%; TikTok bottom 20–25% plus the right icon column. Stricter band from these: key content x 65–888, y 288–1248 (synthesis), P2 warning only.
- Evidence: [S] https://www.socialync.io/tools/safe-zones/youtube-shorts ; [S] https://coinis.com/how-to/design-facebook-reels-ad ; [S] TikTok, no URL; band: synthesis.
- Checked by: `framecritic`

**I36. Weight the frame to the centre.**
- Rule: put the focal point in the central column, upper-middle of the frame.
- Numbers: none.
- Evidence: [S] / synthesis.
- Checked by: `framecritic`, `human`

**I37. Limit on-screen text.**
- Rule: on-screen text and captions stay within the line limits.
- Numbers: ≤ 2 lines, ≤ 42 characters per line (or the profile's limits).
- Evidence: [V] https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
- Checked by: `framecritic`

**I41. Make text the story depends on readable the first time it appears.**
- Rule: all of the text is inside the frame, nothing covers it, and its letters are at least the smallest size the project sets in its SPEC, from the moment the viewer needs it; hold it as `F30` says.
- Numbers: none; the smallest size is the project's.
- Evidence: [U], one film.
- Checked by: the reviewer (`framecritic`)

## J. The hook

**J38. State the proposition at once.**
- Rule: say what the film offers in the first 3 s and land the hook within 6 s; give each item on a mobile screen time to register.
- Numbers: proposition ≤ 3 s, hook ≤ 6 s (TikTok); Meta counts a view at 3 s; about 1.7 s per item on mobile.
- Evidence: [V] https://ads.tiktok.com/help/article/creative-best-practices?lang=en ; [S] Meta 3-second view; [S] https://www.brandwatch.com/blog/facebook-video-ads-best-practices/
- Checked by: `shotlint`

**J39. Frame 0 already shows the film.**
- Rule: the first frame is never black or a logo alone; keep the hook short.
- Numbers: hook about 8% of the runtime.
- Evidence: [L] HyperFrames `story.md`.
- Checked by: `framecritic` (frame 0), `shotlint` (hook length)

**J40. The hook works with the sound off.**
- Rule: on-screen text restates the hook from frame 0.
- Numbers: text visible in the first 1–2 s.
- Evidence: [S]
- Checked by: `framecritic`, `human`
