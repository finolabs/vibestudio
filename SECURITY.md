# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Report a vulnerability

Use GitHub's **Report a vulnerability** button on this repository's Security tab to open a private advisory. Include the version, your operating system, the steps, and what an attacker gains. Do not open a public issue for a vulnerability that has no fix yet, and never include a real key or a film you cannot share.

## Scope

The plugin treats takes, plans, clips, work folders and web answers that come from someone else as untrusted. These are in scope:

- a file from such a folder that makes a script read, overwrite or send something outside it;
- a key or a script that reaches a place the [privacy notes](PRIVACY.md) do not name;
- a paid call made without the paid flag, or past the cap in an audition plan.

`film-qc` is for films, profiles and sheet folders you made yourself or got from someone you trust. It reads them, runs `ffmpeg` on what they name and sends what it reads to a model. It refuses some links and lists for the reviewer only pictures in `boards/sheets/`, which guards against mistakes, not against a hostile film.

Out of scope: an attacker who already runs programs as you, and faults in Gemini, `ffmpeg`, Whisper or the host agent, which belong to their own projects; and anything that needs a film, a profile or a sheet folder made by someone you do not trust to be given to `film-qc`.
