---
name: cover
description: >-
  Picks the sharpest frames of a video as cover candidates, then makes the cover with your title, sized for 9:16 and checked for the profile grid crop. Use when the user wants a cover, thumbnail or poster frame for a reel, TikTok or Short.
argument-hint: "[video] [title]"
---

# cover

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. `RR cover <video>` writes a sheet of up to 8 numbered candidates (sharpest frames, at least 1 s apart). Look at it and recommend one: eyes open, expressive, nothing blurred.
2. Once the user picks (or you do, if they said to), `RR cover <video> --at <seconds> --title "..."`.
3. It writes the cover and a grid preview (the 3:4 crop the profile grid shows). Check the title is inside the preview.
4. Keep titles short: 2 to 6 words.
