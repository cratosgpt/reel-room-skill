---
name: reel
description: >-
  Edits a raw talking-head recording into a finished vertical reel in one go:
  transcribes it, removes the flubbed retakes, cuts every pause, cleans and
  levels the voice, burns in word-by-word captions, exports at 1080x1920 for
  Instagram, TikTok and Shorts, then checks the hook, the safe zones and the cover.
  Runs on this computer with ffmpeg and Whisper. Use when the user says "edit
  this video", "make this a reel", "edit my take", "turn this recording into a
  short", or hands over a raw clip to edit.
argument-hint: "<raw video> [--style pill|bold|yellow] [--lufs -14] [--no-bad-takes] [--no-captions]"
---

# reel

Raw take in, finished reel out. This is the whole Reel Room pack in one pass. Each step is also its own skill (`transcribe`, `bad-takes`, `cut-pauses`, `loudness`, `captions`, `hook-check`, `safe-zones`, `cover`) when the user only wants one.

What the user typed after `/reel`: `$ARGUMENTS`

## The tool

```bash
python3 "<base directory>/reelroom.py" <command>
```

`<base directory>` is the "Base directory for this skill" line Claude Code printed above. Below, `RR` means exactly that.

## Step 1: check the machine

`RR doctor`. If ffmpeg, Whisper or Pillow is missing, give the user the one-line install it prints and stop. If only the Whisper model is missing, ask before `RR fetch-model` (142 MB download, once).

## Step 2: edit

Two ways. Pick by what the user asked.

**Fast (default):** one command does everything and keeps only high-confidence retake cuts:

```bash
RR auto <raw video> [--style pill] [--lufs -14] [--no-bad-takes] [--no-captions]
```

It writes every stage into `<name>.reelroom/` next to the video (`1-take.words.json`, `3-tight.mp4`, ... `<name>-reel.mp4`) and a `report.json`. It never touches the original.

**Careful (when the user wants control, or the fast pass got something wrong):** run the stages yourself so you can check each:
1. `RR transcribe <raw>` and fix misheard names and numbers in the words file.
2. `RR bad-takes <words> --media <raw>`, read every proposed cut, mark false positives `"skip": true`, then `RR apply-cuts <raw> --cuts <cuts> --out <dir>/2-takes.mp4 --words <words>`.
3. `RR cut-pauses <dir>/2-takes.mp4 --out <dir>/3-tight.mp4 --words <dir>/2-takes.words.json`
4. `RR level <dir>/3-tight.mp4 --out <dir>/4-level.mp4 --clean`
5. `RR captions <dir>/4-level.mp4 --words <dir>/3-tight.words.json --out <dir>/5-captions.mp4 --style pill`
6. `RR export <dir>/5-captions.mp4 --out <dir>/<name>-reel.mp4`

## Step 3: check it like an editor would

Look at what the checks wrote before you hand anything over:
- `check-hook.png` and the hook numbers: dead air at the start, the opening line, the first picture change. If it's weak, give 3 sharper opening lines (`hook-check` skill).
- `check-safe-zones.png`: anything important under the app's buttons or caption area.
- `check-covers.png`: recommend a cover frame and offer to make it with a title (`cover` skill).
- Grab 2 or 3 frames of the final reel and look at the captions: right words, nothing covered, readable.
- Read the final transcript once: any cut that broke a sentence or left a retake behind.

## Step 4: hand it over

Tell the user, briefly:
- the final file, its length before and after (seconds saved), and how many retakes and pauses were cut;
- anything you fixed or would change (hook, a covered caption, a mis-cut);
- what's next if they want it: `music-bed`, `sound-fx`, `b-roll`, `cover`.

## Rules
- Never overwrite or delete the user's original recording.
- Captions show exactly what's in the words file: fix misheard words before burning them in.
- Don't add music or sound effects the user doesn't own or didn't ask for.
- Say plainly what you didn't check (for example, if you didn't listen to the audio, say the levels were measured, not heard).
