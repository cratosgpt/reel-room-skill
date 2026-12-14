---
name: music-bed
description: >-
  Puts a music track under a talking video at the right level and ducks it automatically whenever you speak, then fades it out at the end. Use when the user wants background music, a beat under their voice, or says the music is drowning them out.
argument-hint: "[video] [music file] [--bed-db -16]"
---

# music-bed

Loops the music to the length of the video, sets it a fixed distance under the voice (16 dB by default), pushes it down further while you talk (side-chain ducking) and fades it out.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Use only music the user owns or has a licence to use. If they don't have a track, say so; don't download one without asking.
2. `RR music <video> --music <track> --out <video>-music.mp4 [--bed-db -16]`. Quieter: `--bed-db -20`. More ducking: `--duck 0.02`.
3. Run `loudness` afterwards if the final level matters.
