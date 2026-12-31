# The voice card

`elements/<id>/voice.json`, beside the `card.md` of a voice element, holds what makes a character sound like the same character in a later line: how the voice is read, the lines the owner approved, and the words that are easily said wrong. One voice per file.

`../../../scripts/voice_match.py` reads it. The approved lines come from this file only; no command takes another one.

## Example

An invented lighthouse keeper:

```json
{
  "provider": "Example Speech",
  "model": "example-tts-2",
  "voice": "VoiceA",
  "base": "An old keeper, unhurried, dry humour",
  "processing": "a light room reverb, added in the mix",
  "calls_self": "I",
  "calls_viewer": "traveller",
  "version": 2,
  "approved": "owner, 2026-01-02",
  "references": [
    {"file": "calm-take", "mood": "calm", "chapter": "01"},
    {"file": "calm-2.mp3", "mood": "calm", "text": "The lamp is lit at dusk."},
    {"file": "storm-take", "mood": "alarmed"}
  ],
  "marked": [
    {"word": "Oa", "sounds": "OH-ah, two syllables", "clip": "clips/oa.wav", "confused_with": "wa"}
  ]
}
```

## Fields

| Field | Holds |
|---|---|
| `provider`, `model`, `voice`, `base` | What a read is made with; `base` is the direction for every line |
| `processing` | What is done to the sound after the read, as text. Measuring is on the audio before processing, so the references are unprocessed too |
| `calls_self`, `calls_viewer` | How the character names itself and the viewer |
| `version`, `approved` | A whole number that goes up with each approved change, and who approved it, when |
| `references` | The approved lines. `file` is an audio file or a take folder (`full.mp3` with `words.json`). `mood` groups lines that are compared together. `chapter` picks one chapter of a take; without it every chapter counts. `text` is what is said, for a file without word times |
| `marked` | Words to listen for. `word` as the script writes it, case included; `sounds` how it is said; `clip` an audio file with the right reading; `confused_with` the wrong one |
| `measured` | Written by `measure`; do not edit it |

Paths are relative to the card and stay inside its folder. A field not listed here is kept as it is. A command asks only for the fields it uses: `measure`, `compare` and `audition` need `references` with `file`; `words` needs `marked` with `word` and `clip`.

## Commands

```
voice_match.py measure voice.json
voice_match.py compare voice.json TAKE [--chapter K ...] [--mood M] [--json OUT]
voice_match.py words voice.json TAKE --out DIR
voice_match.py audition voice.json TAKE --chapter K --out FILE.wav
```

- `measure` writes, for each approved line and as a range per mood: the median pitch, the brightness (the centre of the voiced sound's power spectrum, 100 to 8000 Hz), words a second when the words are known, and the loudness. Run it again when a reference changes; `compare` stops until then.
- `compare` shows the same values of each new line beside the card's range. It says DIFFERENT when the pitch lies more than 25 % outside the range, or the brightness more than 35 %. These limits are provisional: they come from one character and a few lines. Without `--mood` the range is that of all approved lines, which is wider. Exit 0 no difference, 1 a difference, 2 cannot read.
- `words` writes one WAV for each place a marked word stands in the take: the reference clip, a silence, the word. The first two formants are printed beside it, without a verdict.
- `audition` writes the card's first reference, a silence and the new line, at one loudness.

A difference is a reason to listen, not a refusal. No difference is not an approval: pitch and brightness do not recognise a person, and another voice of about the same pitch passes. The more a character's approved lines vary, the wider the range and the less it can tell, so keep a mood to a few lines that sound alike. The owner's ear decides.
