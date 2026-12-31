# Voices that have to stay in character

Read this when a character of the film has a voice card, when a line is added after its voice was approved, when a character is very old or very young, or when characters speak at the same time. The advice comes from a few films by one owner; it has not been tried elsewhere.

## The voice card

`voice.json`, beside the `card.md` of a voice element in a director, holds the lines the owner approved, the words that are easily said wrong, and what the character calls itself and the viewer. Its fields are in `../../director/references/voice-card.md`. `voice_match.py` reads it:

| When | Command | What you get |
|---|---|---|
| The card's references changed | `voice_match.py measure voice.json` | The approved lines' values, written into the card. `compare` stops until this is done |
| A take is aligned | `voice_match.py compare voice.json TAKE [--chapter K] [--mood M]` | Where each line lies: pitch, brightness and pace beside the card's range, and how far outside |
| Every take is aligned, before the mix | `voice_match.py words voice.json TAKE --out DIR` | One file for each marked word: the approved clip, a silence, the word of this take |
| The owner is to judge a new line | `voice_match.py audition voice.json TAKE --chapter K --out FILE.wav` | The card's first reference, a silence, the new line, at one loudness |

`align` comes first because the other commands find lines and words by the times it writes. `compare` exits 0 when it could measure and 2 when it could not. It gives no verdict and does not recognise a voice: on real takes, another character's lines lay outside the range about as often as the character's own. Use it to choose what to listen to first. The numbers beside a marked word say nothing about right or wrong either.

Put the reference that sounds most like the character first in the card, since `audition` plays that one.

## A late line, read beside an approved one

A line read by itself can come back in another voice. So let the model say an approved line in the same call:

1. Make a new take folder. Its `script-read.md` has two rows, each a chapter of its own: an approved line of the same character and mood, then the late line. Its `directions.json` is the one of the approved take. A voice card does not promise that the take holds that file: without it, take `voice`, `model` and `base` from the card and ask the owner for the accent, gender and tone, which are never guessed. Either way both chapters need an entry under `chapters`, or `voice_take.py read` refuses the take. The late line's direction says what it feels and which word it stresses, and nothing about the colour of the voice (deep, bright, warm).
2. `voice_take.py read` on the free key, then `voice_check.py align`.
3. Listen first to the approved line. Does it still sound like the character? If not, the late line will not either: read again into another folder.
4. Put the late line into a folder of its own, because `voice_splice.py` takes every line of the folder it is given. Cut it in the pause before it and after it, with times from `words.json`:

   ```
   mkdir LINE && ffmpeg -n -ss START -to END -i LATE/full.mp3 LINE/full.mp3
   ```

   Give `LINE` a `script-read.md` with that one row and a copy of `directions.json`, and run `align` on it.
5. `words` and `audition` with the card, then `voice_splice.py --new LINE`.

## One line per request for the second listener

A listener that was given several clips in one request returned the right sentences under the wrong lines. `voice_check.py hear` sends all doubtful sentences of a take in one request. So a line read again is heard as a take of its own, such as `LINE` above. When an answer for a whole take fits another sentence on the list better than its own, do not use it: cut that sentence into its own folder in the same way and hear it alone, or give it to the person.

## A very old or very young voice

- Does the direction say what the age does to the voice: the breath, a tremble, the pace, how clearly the consonants come? A number of years alone was read as middle age.
- Does any word take that back, such as "but full of energy"? Leave it out.
- When the owner listens, ask first: "How old is this voice?" Accent and feeling come after.

## Characters who talk over each other

- Would these people wait for each other here? In a crowd, a quarrel or a rush they may not.
- Mark the overlap beside the line in the film's script or shot list: with which line, and from which word. Keep it out of `script-read.md`, whose lines are read as they stand.
- The mix gets one lane for each character, so that one voice can be moved or turned down alone.
- Which voice leads? It must stay understood from beginning to end; a person who does not know the script listens for that.
