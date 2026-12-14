---
name: captions
description: >-
  Burns one-line, word-by-word captions into a vertical video: each word lights up as it's spoken. Styles: pill (dark box, dim words turn white), bold (white with black outline) and yellow (the spoken word turns yellow). Kept clear of the app's buttons. Use when the user asks for captions, subtitles burned in, animated or karaoke captions, or TikTok/Reels-style text.
argument-hint: "[file] [--style pill|bold|yellow] [--y 0.68]"
---

# captions

One line at a time, a few words per line, each word lit as you say it. Rendered with Pillow and overlaid with ffmpeg, so it works with any ffmpeg build.

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. You need words.json for this exact cut. If the video was cut after transcribing, use the words file the cut wrote, or transcribe the final cut again.
2. Fix any misheard words in words.json first (names and numbers especially). Captions show exactly what's in it.
3. `RR captions <file> --words <words.json> --out <file>-captions.mp4 --style pill`.
   - `--y` is the line's centre as a fraction of the height (0.68 default, inside the safe area). Move it if it covers a face, a product or on-screen text.
   - `--max-chars 18` keeps lines short. `--font /path/Bold.ttf` for their brand font. `--size` in pixels.
4. Grab a frame to check (`ffmpeg -ss 2 -i out.mp4 -frames:v 1 check.png`) and look at it before handing over. If `covered_by` in the result is not empty, move the line.
