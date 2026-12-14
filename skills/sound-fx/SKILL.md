---
name: sound-fx
description: >-
  Places your sound effects on the exact words or moments you choose and levels each one against your voice, so a whoosh or pop never blasts and never disappears. Warns when the same sound repeats. Use when the user wants sound effects, SFX, whooshes, pops or dings added to a video.
argument-hint: "[video] [cues]"
---

# sound-fx

Effects where they help, not everywhere. Each effect is measured (its loudest 400 ms) and set a fixed number of dB under the voice, so different files sit at a consistent level.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Use the user's own sound files, or ones they have the rights to. Don't download sounds without asking.
2. With a words.json, find the moments: the word that lands a joke, a reveal, a cut. Few cues beat many; avoid using the same sound twice in a short video.
3. Write `cues.json`: `[{"t": 1.84, "file": "/abs/whoosh.wav", "db": -18}]`. `t` is seconds into the video, `db` is how far under the voice (-15 punchy, -24 subtle).
4. `RR sfx <video> --cues cues.json --out <video>-sfx.mp4`. If it lists `repeated_sounds`, tell the user.
