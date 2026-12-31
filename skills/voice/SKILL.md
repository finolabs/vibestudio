---
name: voice
description: Read a film's narration into a checked take - one acting direction per chapter, the whole script in one Gemini TTS call, samples on the free key, a paid whole-film read only by flag, one billing row per answered call - then check it with local Whisper first, Gemini only on the doubtful sentences, and a person last. Use when narrating a film, auditioning a reading style on one line, re-reading a take, checking a take's wording and word times, changing one sentence of a finished take, or setting a take beside a character's voice card.
---

# Voice

You turn an approved narration script into a take: `full.mp3` with every word timed, and a short list of sentences a person must listen to. The casting (voice, accent, gender, tone, the direction per chapter) is the user's choice for this film; you never pick one for them.

Scripts are in `../../scripts/` from this skill folder: `voice_take.py` reads, `voice_check.py` checks, `voice_splice.py` changes one sentence in a finished take, `voice_match.py` sets a take beside a character's voice card, `whisper_mlx.py` is the local listener. Prices for the billing estimate are in `../../data/gemini-prices.json`, with their source and date; when they are older than six months, say so.

**Keys.** The user names a key file and the variables in it (`--free-key`, `--paid-key`). The scripts read the value inside the process and never print it. You never open the key file, print it, or put a key on a command line.

## A take folder

One folder per take, never reused. Before reading, it holds:

- `script-read.md`: rows `| NN | chapter | spoken line |`, exactly the words to be read. Several rows may share a chapter.
- `directions.json`:

  ```json
  {"voice": "<provider voice>", "model": "<TTS model>", "accent": "...", "gender": "...", "tone": "...",
   "base": "optional extra direction for the whole film",
   "chapters": {"01": "the emotion of this chapter", "02": "..."}}
  ```

  A direction follows the chapter's emotion; never "even" or "moderate" for a whole story.

After reading and checking it holds `full.mp3`, `usage.json`, `heard.json`, `chapters.json`, `words.json`, `doubts.json` and `second.json`.

## 1. Cast

Ask the user for the voice, accent, gender and tone, and the direction per chapter, if the film's voice notes (its voice board) do not already settle them. Offer choices from what you read; "you decide" is still the user's answer and goes on the voice board as assumed. There is no default for any of them.

When the film has a director (the `director` skill), its approved voice elements are settled: use the provider voice, model, direction, pace and pronunciation file their cards give, and cast only the speakers they do not cover. A paid read still needs its own yes. An element with a `voice.json` has a voice card, which holds its approved lines and the words easily said wrong: read `references/characters.md`, and run `voice_match.py measure voice.json` whenever its references change.

Is a character very old or very young? Direct what that age does to the voice (breath, tremble, pace, consonants), with no word that cancels it. May characters talk over each other in a scene? `references/characters.md` covers both.

## 2. Sample on the free key

Read one line that shows the chapter's emotional extreme, on the free key:

```
python3 ../../scripts/voice_take.py sample OUT --directions DIR/directions.json --chapter K \
  --text "one line" --key-file F --free-key NAME --billing BILLING.md [--say pron.txt]
```

`OUT` must be a new folder; it becomes a one-line take you can check like any other. The user listens and approves a style before any paid read.

In an audition, does the user hear each candidate alone and untreated? A telephone, a room or another character's lines hide a voice; make those only from the voice that was chosen. For an old or very young character ask first: "How old is this voice?"

Then offer the approved line at three speeds and let the user choose by ear. Make three copies of `directions.json` that differ only in the pace written in `base` (or `tone`), for example slower, as approved and faster, and run `sample` once with each, each into its own new folder. Put the chosen wording in the take's `directions.json`; a `--tone` given to `read` replaces `tone`.

## 3. Read the whole film

Before a paid read, list every name and foreign word that no approved take has said yet. Does each have a spoken form in the `--say` file, and has the user heard it in a sample?

```
python3 ../../scripts/voice_take.py read TAKE --key-file F --free-key NAME --billing BILLING.md \
  [--paid --paid-key PAIDNAME] [--say pron.txt] [--voice V --accent A --gender G --tone T]
```

The whole script goes in one call, because the voice drifts between calls. `--paid` only after the user approved a sample of this style and agreed to pay for this film. `--say` is a pronunciation file, one `written=said` per line, applied to what is sent and to both sides of the check: a key matches whole words only (a key that starts or ends with a symbol, such as `%`, is bounded only on its word side), all keys run in one pass, longest key first (at equal length an all-capital key goes first), and an all-capital key of up to 7 letters (such as `AI`) matches capitals only, while other keys ignore case. The check accepts a take heard as sent or as written, and composed and decomposed Vietnamese match alike.

## 4. Check

Step one, local, nothing leaves the machine (Apple silicon; needs `mlx-whisper` and `torch` and the model file, see `whisper_mlx.py`):

```
uv run --python 3.12 --with mlx-whisper==0.4.3 --with torch python ../../scripts/voice_check.py align TAKE \
  --language TAG [--say pron.txt] [--accent-sounds accent.json]
```

Read its output: `WRONG CHAPTER BOUNDARY` means `chapters.json` needs a hand fix and a second run (`heard.json` and `chapters.json` are kept between runs).

With a voice card, now that the words have times, and on every take, re-reads and splices included, before it goes into the mix:

```
python3 ../../scripts/voice_match.py words voice.json TAKE --out DIR
python3 ../../scripts/voice_match.py compare voice.json TAKE [--chapter K] [--mood M]
```

`words` puts each marked word after its approved clip, for the user to hear; a transcript does not show such a fault. `compare` tells where each line lies beside the approved ones, without a verdict, and does not recognise a voice. Without a card, name the words that matter and their times, and the user listens to those.

Step two, only on the sentences Whisper doubted, cut out and without the script:

```
python3 ../../scripts/voice_check.py hear TAKE --key-file F --free-key NAME --model M [--model M2] \
  --billing BILLING.md [--say pron.txt] [--accent-sounds accent.json]
```

Give the second listener one line per request: with several it has put right sentences under wrong lines. `hear` sends all doubtful sentences of a take together, so follow `references/characters.md`, "One line per request". Exit 3 means the free key stayed refused: run later. `--paid --paid-key PAIDNAME` only when the user says the check cannot wait.

`accent.json` lists the sounds the cast accent says alike, copied from the voice board for this voice: `[["written", "heard as"], ...]`. A difference that is only those is dropped, in both steps.

Step three is a person. Show the user the sentences both listeners heard differently, with the time, the script and what each heard. You cannot hear: never call a sentence fine or wrong yourself.

Done when the person has listened to every sentence on the list, and each is accepted or read again into a new take.

## 5. Change one line late

A late wording change re-reads one sentence, not the film: a whole read costs money and the voice drifts between calls. Have the new sentence read together with an approved line of the same character in one call, with a direction for its feeling and stress and not for the colour of the voice, and put it into a folder of its own (`references/characters.md`, "A late line"). Check it (step 4), then splice it into a new folder:

```
python3 ../../scripts/voice_splice.py TAKE OUT --chapter K --old "the sentence as in the script" --new LINE
```

The new sentence first starts sooner in the pause before it, then ends later in the pause after it, keeping at least 0.3 s of pause on each side (or the original pause when that was shorter); then every other word keeps its time and the take its length. Only when the pauses cannot hold it does every later word move, all by one amount. The command prints the shift per part of the film and says "no later word moved" when that is so; `splice.json` keeps the same list. When anything moved, every time copied by hand from the take (picture, sound cues) must move with it.

Then run `words` on OUT, and the user listens to both joins and the new sentence; you cannot hear. `voice_match.py audition voice.json TAKE --chapter K --out FILE.wav` plays the card's first reference and then the new line. The owner's ear decides.

## What is enforced and what is advisory

Enforced by the scripts (tested):
- No default voice, model, accent, gender or tone: a missing one stops the read with a message naming it.
- Every chapter in the script has a direction, or nothing is sent.
- The whole script in one call; a sample is one line.
- The free key unless `--paid`; samples refuse `--paid`; the check tries the paid key only with `--paid`, after the free key is refused.
- Every answered call writes its usage to `usage.json` and one row to the billing file. A call without an answer (a timeout, a lost connection, a reply that cannot be read) records nothing, though it may have been charged: tell the user to check the provider's own usage page before sending it again.
- A take is never overwritten; one made on the paid key is named as such.
- The check sends only doubtful sentences, cut out, never the script; accent sounds are dropped before the list.
- A splice writes only a new folder; `--old` must match exactly one run of words in the chapter; the minimum pauses hold; words before the sentence never move and later words move only together, by the smallest amount; the result's word order, words and length are checked before anything is written.

Advisory (your job, not checked):
- The user approves a sample of the style before a paid read, and agrees to pay for this film.
- Directions follow each chapter's emotion.
- A person listens to the final list; the agent never judges the sound.
- A person listens to every splice's joins; the tool's gain match and fades are measured, not heard.
- Marked words are heard on every take before the mix; no number of `voice_match.py` approves or refuses one.
- The billing estimate is not the bill; the provider's bill is.

## What you never do

- Choose a voice, accent, gender or tone for the user.
- Read the key file, print a key, or pass a key on the command line.
- Re-read into an existing take folder or delete a take.
- Send the script with the audio to the second listener.
