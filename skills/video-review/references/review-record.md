# The review record

One file, `review.json`, in the working folder (`OUT`, beside `measure.json`; the edited copy goes to `OUT/apply`), never in the film's own folder. Write it as you go: the interview first, then the recommendations, then the choices.

```json
{
  "version": 1,
  "film": {"file": "<path as the user gave it>", "sha256": "<sha256 of the file>", "length_s": 0.0},
  "answers": {
    "goal":     {"value": "…", "source": "user | <file:line> | assumed"},
    "viewer":   {"value": "…", "source": "…"},
    "sound_on": {"value": true, "source": "…"},
    "platform": {"value": "<platforms.json id>", "source": "…"},
    "known_problems": {"value": "… | none", "source": "…"},
    "numbers":  {"value": "<drop points, retention> | none", "source": "…"},
    "have":     {"value": ["subtitles", "sources", "…"], "source": "…"},
    "budget":   {"value": "…", "source": "…"}
  },
  "sent_out": [{"what": "audio | frames", "to": "<service>", "user_yes": "<the user's words>", "date": "YYYY-MM-DD"}],
  "passages": [{"start": 0.0, "end": 2.0, "why": "drop point | complaint | hook | flag", "frames": "<folder>"}],
  "recommendations": [
    {"rank": 1,
     "where": {"start": 0.0, "end": 3.0},
     "evidence": "<frame file, measured value or transcript line>",
     "problem": "<what it costs the goal>",
     "fix": "<the cheapest change that solves it>",
     "tier": 1,
     "rule": "<camera-editing rule id, platform field, or judgement>",
     "confidence": "measured | seen | inferred"}
  ],
  "chosen": [1, 3],
  "applied": [{"rank": 1, "how": "apply.json | brief:<path> | sources:<files>", "checked": "<before and after frames, film-qc run>"}]
}
```

Rules:
- `where` is a time range, or `{"frame": "<file>"}` for a still, or `{"whole": true}`.
- `evidence` names something the user can open or a number from `measure.json`. Never a feeling alone.
- At most seven recommendations before the user asks for more; `rank` starts at 1 with no gaps.
- `tier` 4 to 6 is never applied here: `applied.how` is a brief.
- `sent_out` is empty unless the user said yes for this film; quote the yes.
