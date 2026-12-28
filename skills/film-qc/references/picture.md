# The checks on the picture

What `scripts/picturecheck.py` measures, where its thresholds come from, and what it leaves to the reviewer. Every check says FOUND, CLEAN or NOT CHECKED. NOT CHECKED means that something is missing, never that the picture is good.

## How the thresholds were measured

On few frames, all of one film with a white character: 9 its owner had approved, 2 rejected as burnt, and 10 rejected because the character's skin was tinted. The masks were ellipses set by hand around the character. The test patch was put through five exports made for the purpose. Take every threshold as a starting value.

| Check | Built-in threshold | Approved, or a right export | Rejected, or a wrong export |
|---|---|---|---|
| Subject's colour against its sheet | shift of at most 3 | 0.0 in all 9 | 4.4 to 9.4 in all 10 tinted frames |
| Clipped white on the subject | none | 0.7 to 13.2 % | 25.6 and 26.0 % as rendered, 11.5 to 13.0 % once compressed |
| Crushed black on the subject | none | 0 % | no frame was rejected for it |
| Subject against its ground | none | 3.9 to 24.1 L* apart | no frame was rejected for it |
| Test patch after the export | difference of at most 2 | 0.6 and 1.3 at the worst colour, two exports | 10.5 to 12.7 at the worst colour, three exports |

The colour measure was adjusted once, after its first results were seen: a tinted frame had slipped through. The threshold of 3 was therefore not tested on frames it had never seen. An earlier set of masks on the same frames gave 3.7 to 7.6 for the tinted ones, so the mask moves the number, and 3 is not far below the lowest.

## Burnt light has no built-in threshold

The burnt stills came straight from the renderer, the approved film frames from a compressed video. Put through H.264, the same burnt stills fell to 11.5 to 13.0 % clipped white, below an approved film frame at 13.2 %. A threshold would have told a render from a video, not burnt from good. A share of the whole frame is no better: most of the white was a panel that is meant to be white.

So `frame` measures the share and does not judge it, unless the film sets its own limit. To set one, measure a frame the owner approved, from the same kind of file (a render for renders, a video frame for video frames) and with a mask, and pass that share as `--white-max`. The same holds for `--black-max` and `--contrast-min`.

## Colour of the subject

Each pixel is brought to the lightness of the sheet's colour, as if more or less of the same light fell on it; the shift is its distance from the sheet in a* and b* of CIE L\*a\*b\*, and the number is the median over the mask. Light and shadow alone do not count, a coloured light does. Where the picture plan tints the subject on purpose, the finding is expected.

The mask is a picture of the frame's shape, white on the one surface that has the colour and black elsewhere. Small features of another colour, such as eyes, may stay in it.

## Picture plan

A change counts as having a reason when more text follows a comma, colon, semicolon, dash or bracket, or a word such as "because", "so", "for" or "to" (in Vietnamese "vì", "do", "để", "nên", "khi"). The script reads the form, not the sense:

- "From warm to cold" passes as if it had a reason, because "to" also begins real ones: "Dusk, to show doubt".
- No reason is asked of a cell that begins with "Same", "None", "Nothing", "No change", "Unchanged" or "First" (in Vietnamese "như", "không", "cảnh đầu"), nor of "Opening", "Opening scene" and "Opening shot". "Same … but …" and "Opening shadows" are changes and need one.

Whether a reason is good is for the reviewer.

## When a check says NOT CHECKED

| Command | Check | When |
|---|---|---|
| `frame` | clipped white, crushed black | no `--white-max` or `--black-max`; the share is still printed |
| | subject colour | no `--mask` or no `--colour`; the sheet's colour, or nearly all of the subject, is too dark to tell its colour |
| | subject on ground | no `--mask`; no `--contrast-min` (the step is still printed); hardly any ground is seen around the subject |
| | contact, light side | always: no script reads them, the reviewer looks (`pictureStands` in the rubric) |
| `file` | one colour system | the primaries, transfer or matrix tag is missing (that is FOUND under "colour tags"), or the primaries are not in the script's list |
| | limited range | the range tag is missing, or the file is RGB |
| `patch --compare` | every colour | a video's primaries are not `bt709`, or its transfer is neither `bt709` nor `iec61966-2-1`, such as BT.2020 with PQ; or its matrix is `gbr` though its pixels are not RGB. The script cannot decode it, so nothing is compared |
| | a colour within the threshold | the primaries, transfer, matrix or range tag of a video is missing; the line names it. An RGB video (`gbr`) needs no range tag |
| `plan` | picture plan | `SPEC.md` has no `### Picture plan` table under `## Look`; nothing else is then checked |
| | scenes | no `--scenes` |
| | changes | the table has no column "Changed …" |

In `patch --compare`, a missing tag is read as BT.709, limited range. A colour beyond the threshold is then still FOUND, but one within it is not CLEAN, because a player may assume another colour system. A matrix the script cannot decode exits 2. A still (PNG, JPEG, WebP, BMP) is compared as it is; its tags are not read.

A missing file exits 2 in every command, like any file that cannot be read or is not a regular file, such as a named pipe.
