---
name: loudness
description: >-
  Cleans up and levels the voice so a video sounds right on every phone: removes rumble and hiss, evens out loud and quiet words, and sets the loudness platforms expect (-14 LUFS by default). Use when the user says the audio is too quiet, too loud, uneven, noisy, or asks to master, normalise or fix the sound.
argument-hint: "[file] [--lufs -14] [--clean]"
---

# loudness

Two-pass loudness normalisation (EBU R128) with an optional voice clean-up chain: a high-pass for rumble, light FFT denoise and gentle compression.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. `RR level <file> --out <file>-level.mp4 --clean` for a talking head. Leave out `--clean` for music or anything already mixed.
2. `--lufs -14` suits Instagram, TikTok and YouTube. Use what the user asks for if they name a number.
3. Report the loudness before and after and the true peak.
