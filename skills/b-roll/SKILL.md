---
name: b-roll
description: >-
  Cuts away from the talking head to your own clips, screenshots or images at the moments you mention them, full screen or as a card above you. Use when the user wants b-roll, cutaways, screenshots or images shown while they talk about something.
argument-hint: "[video] [folder of clips]"
---

# b-roll

You read the transcript, match what's said to the user's clips and images, and the engine overlays them at those times.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Transcribe if needed. List the user's media folder.
2. Match: a word or phrase in the transcript → the file that shows it. Start the cutaway on the word, keep each one short (about 0.6 to 1.5 s), and only use files whose content clearly fits (look at images if unsure).
3. Write `plan.json`: `[{"start": 2.1, "end": 3.0, "file": "/abs/screenshot.png", "fit": "card"}]`. `fit`: `cover` fills the frame, `card` sits above the speaker so their face stays visible. For a video file, `from` picks its start time.
4. `RR broll <video> --plan plan.json --out <video>-broll.mp4`, then check a frame at each cutaway.
