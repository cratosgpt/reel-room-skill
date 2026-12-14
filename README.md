# Reel Room

Claude Code edits your videos. Hand it a raw take, get back a finished reel. 13 skills, free, MIT, everything runs on your own computer.

`/reel take.mp4` does the whole edit in one go:
1. **Transcribes** every word with its timing (Whisper, locally).
2. **Cuts your retakes**: the lines you started again or said twice. Only the last, clean attempt is kept.
3. **Cuts every pause**, keeping just enough breath that it still sounds natural.
4. **Cleans and levels your voice** to the loudness Instagram, TikTok and YouTube expect.
5. **Burns in captions**, one line at a time, each word lighting up as you say it.
6. **Exports** at 1080x1920.
7. **Checks it like an editor**: how fast your hook lands, whether anything sits under the app's buttons, and the sharpest frames for a cover.

Every step is also its own skill, for when you only need one thing.

| skill | what it does |
| --- | --- |
| `/reel` | Raw take in, finished reel out. All of the below, in order, with checks. |
| `/transcribe` | Word-by-word transcript with timings, plus .srt subtitles. |
| `/bad-takes` | Finds false starts, repeated lines and stutters, and keeps your last take. You approve the cuts. |
| `/cut-pauses` | Jump-cuts every pause, measured on the real audio so no word gets clipped. |
| `/loudness` | Removes rumble and hiss, evens out your voice, sets -14 LUFS. |
| `/captions` | Word-by-word captions in three styles: pill, bold, yellow. |
| `/music-bed` | Music under your voice that ducks when you talk and fades out at the end. |
| `/sound-fx` | Your sound effects on the exact words, each levelled against your voice. Warns about repeats. |
| `/b-roll` | Cuts to your clips and screenshots when you mention them, full screen or as a card above you. |
| `/hook-check` | Audits your first 3 seconds and rewrites your opening line. |
| `/safe-zones` | Shows what Instagram, TikTok or Shorts will cover with buttons and captions. |
| `/cover` | Picks the sharpest frames, adds your title, previews the profile-grid crop. |
| `/script-voice` | Learns how you talk from your past videos and writes your next script in your voice. |

**It never touches your original.** Every step writes a new file next to it.

## Install

Paste this into Claude Code:

```
https://github.com/cratosgpt/reel-room-skill

Install this skill pack, then run the reel skill's doctor check.
```

Or as a plugin:

```
/plugin marketplace add cratosgpt/reel-room-skill
/plugin install reel-room@reel-room
```

Or copy the skills yourself (copy them all: every skill uses the engine in `skills/reel/`):

```bash
git clone https://github.com/cratosgpt/reel-room-skill.git
cp -r reel-room-skill/skills/* ~/.claude/skills/
```

### What it needs
- **ffmpeg**: `brew install ffmpeg` (Mac), `sudo apt install ffmpeg` (Linux), or [ffmpeg.org](https://ffmpeg.org/download.html).
- **Whisper** for transcripts: `brew install whisper-cpp` (recommended), or `pip install openai-whisper`. With whisper.cpp, the first run asks to download the `base.en` model (142 MB) once.
- **Pillow** for captions, covers and safe-zone sheets: `pip install pillow`.
- Python 3.9+.

`python3 skills/reel/reelroom.py doctor` checks all of it and tells you what's missing.

## Use it

```
/reel ~/Desktop/take.mp4
/reel ~/Desktop/take.mp4 --style bold --no-bad-takes
/captions final.mp4 --style yellow
/bad-takes ~/Desktop/rambling-take.mov
/hook-check my-reel.mp4
/script-voice ~/Videos/best-reels/ a video about my new app
```

Or just say it: "edit this video into a reel", "cut the pauses out of this", "add captions", "is my hook any good?"

## Good to know
- Transcripts come from Whisper, which mishears names and numbers sometimes. Claude reads the transcript and fixes those before burning captions in, but give the captions a look.
- The retake finder proposes, you decide: a repeat you meant (a callback, a list) can be skipped.
- Safe zones are approximate. The apps move their buttons between versions and devices.
- Music and sound effects are yours to bring. Reel Room doesn't ship or download any.

## How it works

One engine, `skills/reel/reelroom.py`, does the work with ffmpeg: silence detection on the actual audio, cuts with tiny fades so joins don't click, two-pass EBU R128 loudness, side-chain ducking for music, captions drawn with Pillow and overlaid in a single pass. Every cut also moves your word timings, so captions stay in sync through every edit. Claude runs the steps, reads the results, looks at the check images, and tells you what it would fix.

## Files

```
skills/reel/reelroom.py   the engine every skill runs (ffmpeg, Whisper, Pillow; otherwise standard library)
skills/<name>/SKILL.md    what Claude does for each of the 13 skills
tests/                    16 tests: timeline maths, the retake finder, and real ffmpeg runs on generated video
```

Tests: `python3 -m unittest discover -s tests` (the media tests need ffmpeg and Pillow).

MIT licensed. By [@cratosgpt](https://github.com/cratosgpt).
