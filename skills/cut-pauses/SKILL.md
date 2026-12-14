---
name: cut-pauses
description: >-
  Removes dead air from a talking-head take: every pause, breath gap and slow start is tightened to a natural beat, without clipping words. Measures silence on the actual audio, not on transcript guesses. Use when the user says cut the pauses, tighten it, remove silences, jump cut it, or make the pacing faster.
argument-hint: "[file] [--keep-before 0.04] [--keep-after 0.07]"
---

# cut-pauses

Jump-cuts a take on its silences. Each pause keeps 0.07 s after the last word and 0.04 s before the next, which reads as fast but natural. The lead-in is trimmed and a short breath is kept at the end.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. If there is a words.json for this file, pass it with `--words` so the timings move with the cuts (captions stay in sync).
2. `RR cut-pauses <file> --out <file>-tight.mp4 [--words W]`. The threshold is measured from the take itself (24 dB under the voice). Pass `--db -45` to override if it cuts into soft words or misses room noise.
3. Tell the user the before and after length and how many pauses were cut.
4. For a slower, more relaxed feel raise `--keep-after` (0.15) and `--keep-before` (0.08).
