---
name: transcribe
description: >-
  Word-by-word transcript of any video or audio file, on this computer, with timings for every word. Writes words.json (for the other Reel Room skills), an .srt subtitle file and plain text. Use when the user wants a transcript, subtitles, an SRT, or the words of a video, or before cutting, captioning or checking a hook.
argument-hint: "[file] [--name base.en|small.en]"
---

# transcribe

Turns speech into words with exact start and end times, using Whisper locally. Nothing is uploaded.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. `RR transcribe <file> [--name small.en]` (default `base.en`; `small.en` is slower and more accurate for accents or noisy rooms).
2. It writes `<file>.words.json`, `<file>.srt` and `<file>.txt` next to the input and prints the text.
3. Read the text back for obvious mishearings (names, numbers, product words). Fix them in words.json by editing only the `text` of the wrong word, never the times, and tell the user what you fixed.
4. Give the user the paths and the text.
