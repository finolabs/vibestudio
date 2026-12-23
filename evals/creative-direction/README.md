# Evaluation briefs for `creative-direction`

Each folder is one synthetic film: `brief.md` and `assets/` are what the user brings, `answers.md` is what a simulated user knows. Copy `brief.md` and any supplied `assets/` into an empty film folder, open a fresh session with the plugin installed, and say what `brief.md` says under "First message". Answer each question from `answers.md` only. When the sheet has no answer, say "you decide". The session never sees `answers.md`.

A run passes when every proposal passes `direction.py check --stage words`, the directions differ meaningfully, and a fresh reader can match them to their goals without seeing the goals in advance.
Check each reason against the brief. Five briefs are planned and two exist so far. In a blind comparison with runs that did not use the skill, the skill should win at least four of the five.
