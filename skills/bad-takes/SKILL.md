---
name: bad-takes
description: >-
  Finds the flubbed lines in a take, the false starts, repeated sentences and stutters, and keeps only your last, clean attempt at each line. Use when the user filmed several attempts in one recording, says 'remove my mistakes', 'cut the retakes', 'keep the good takes', or 'I messed up and said it again'.
argument-hint: "[file]"
---

# bad-takes

When you film, you restart lines. This skill finds every line you said again and cuts the earlier attempts, so only the final take of each line is left.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Get a transcript: `RR transcribe <file>` if there's no words.json yet.
2. `RR bad-takes <words.json> --media <file>` lists every retake it found: what will be removed, what is kept, the kind (false start, retake, stutter) and its confidence. It writes `<name>.cuts.json`.
3. **Check them before cutting.** Read each `removed` against `kept`. A real retake says the same thing again. If a repeat was on purpose (a callback, a list, emphasis), add `"skip": true` to that cut in the JSON. Show the user the list in one short table.
4. `RR apply-cuts <file> --cuts <cuts.json> --out <file>-clean.mp4 --words <words.json>` removes them and writes the moved words next to the output.
5. Follow with `cut-pauses` if they also want the pauses tightened.
