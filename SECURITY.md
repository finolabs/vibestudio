# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Report a vulnerability

Use GitHub's **Report a vulnerability** button on this repository's Security tab to open a private advisory. Include the version, your operating system, the steps, and what an attacker gains. Do not open a public issue for a vulnerability that has no fix yet, and never include a real key or a film you cannot share.

## Scope

The plugin treats film folders, takes, plans, clips, work folders and web answers that come from someone else as untrusted. These are in scope:

- a file from such a folder that makes a script read, overwrite or send something outside it;
- a key or a script that reaches a place the [privacy notes](PRIVACY.md) do not name;
- a paid call made without the paid flag, or past the cap in an audition plan.

`film-qc` sends what it reads to a model, so use it on films whose author you trust. The scripts refuse links in the film folder that they would read through, and list for the reviewer only pictures in `boards/sheets/`, but this does not make a hostile film safe to review.

Out of scope: an attacker who already runs programs as you, and faults in Gemini, `ffmpeg`, Whisper or the host agent, which belong to their own projects; and what the `qc-critic` reviewer is shown or persuaded to open when `film-qc` runs on a film whose author you do not trust. A script that reads, overwrites or sends something outside the film folder stays in scope.
