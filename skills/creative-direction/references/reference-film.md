# Reading a film to follow

Frames seconds apart show how a film looks, not how it moves. So read it in two passes.

1. **Measure and overview.**
   `python3 ../../scripts/reference.py overview --film FILE --out OUT`
   It writes `cuts.json` (the cuts, the number of shots and the average shot length) and contact sheets. Look at the sheets and pick the three to five passages where something moves in a way you would want to copy or avoid.
2. **Consecutive frames** of each passage, at most two seconds each.
   `python3 ../../scripts/reference.py frames --film FILE --start S --end S --out OUT`
   Look at them in order. Note what starts first, what overshoots, how long each change takes, and what stays still.

`OUT` is a folder outside the film's own assets. The detected cuts are an estimate: flashes count as cuts and dissolves may be missed. Check the number against the overview before you quote it.

Then fill the list in the record, one item for each `what`:

| `what` | Find |
|---|---|
| `cuts` | Where it cuts and why there; the average shot length |
| `type` | Size, weight, how much at once, where it stands |
| `colour` | The roles, not only the hues: ground, text, accent, what changes when |
| `enter-leave` | How things come in and go out |
| `easing` | Where movement is fast and where it settles; overshoot or none |
| `transitions` | What carries the eye from one shot to the next |
| `sound` | You cannot hear it. Use the user's own words about the sound, or `not-read` |
| `different` | What this film does that others of its kind do not |

Mark each `take`, `leave` or `change`, with a reason from this film's own goal. A film copied whole pulls yours away from its content, so expect some of each.

When the studio cannot make the film's look, write why in `not_followed`, tell the user, and go on with `no-fit.md`.
