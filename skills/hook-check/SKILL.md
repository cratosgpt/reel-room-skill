---
name: hook-check
description: >-
  Audits the first three seconds of a reel, where viewers decide to stay or scroll: when the first word lands, how many words you get out, when the picture first changes, and a strip of frames to look at. Then rewrites the opening line. Use when the user asks if their hook is good, why people scroll away, or wants a stronger opening.
argument-hint: "[video]"
---

# hook-check

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Transcribe if there's no words.json. `RR hook <video> --words <words.json>`.
2. Look at the frame strip it writes (`frames`), and read the numbers:
   - `first_word_at` above about 0.4 s means dead air at the start: cut it (`cut-pauses` does).
   - `picture_changes_in_window` empty means the picture never changes in the first 3 s.
   - The `opening_line`: does it say what's in it for the viewer, with something concrete (a number, a name, a result)?
3. Give a short verdict (what works, what to fix) and 3 rewritten opening lines in the user's own voice, each under about 12 words. Don't invent facts the video doesn't support.
