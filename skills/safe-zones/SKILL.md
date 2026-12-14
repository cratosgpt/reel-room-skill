---
name: safe-zones
description: >-
  Shows where Instagram, TikTok or YouTube Shorts will cover your video with buttons, captions and the username, by drawing those areas over frames of your video so you can see what gets hidden. Use when the user asks if text, captions or their face will be covered, or about safe zones or margins for Reels, TikTok or Shorts.
argument-hint: "[video] [--platform instagram|tiktok|shorts]"
---

# safe-zones

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. `RR safe-zones <video> --platform instagram [--every 2]` writes a sheet of frames with the covered areas in red.
2. Look at the sheet. Name every moment where text, a caption, a logo or the face sits in red, with its time.
3. The areas are approximate: the apps move their buttons between versions and devices. Say so if something is borderline.
