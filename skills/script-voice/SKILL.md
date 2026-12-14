---
name: script-voice
description: >-
  Learns how you talk from your past videos or scripts, then writes your next script in your voice: your pace, your phrases, your openings, the right length. Use when the user wants a script, a hook or a voiceover written in their style, or says 'write it like I would say it'.
argument-hint: "[past videos or transcripts] [topic]"
---

# script-voice

## The tool

Every Reel Room skill runs the same engine, `reelroom.py`, in the `reel` skill's folder. Take the "Base directory for this skill" line Claude Code printed above this skill and run:

```bash
python3 "<base directory>/../reel/reelroom.py" <command>
```

Below, `RR` means exactly that. If a command says something is missing, run `RR doctor` and tell the user the one-line install it prints. Ask before downloading a Whisper model (`RR fetch-model`, 142 MB for base.en).

Never overwrite the user's original file. Write outputs next to it with a clear suffix (`take-tight.mp4`), or into the folder they name.

## Steps
1. Gather 3 or more of the user's past videos (their best ones, if they say which), or transcripts and scripts.
2. Transcribe the videos: `RR transcribe <each>`.
3. `RR voice-stats <words.json or .txt or .srt files...>` gives words per minute, sentence length, how they open and close, the phrases they repeat, fillers, and "you" versus "I".
4. Read the transcripts themselves too. Write a short voice profile into `voice.md` next to them: how they open, how they move from point to point, words they use and never use, how they end, their call to action.
5. Write the new script:
   - Length: target seconds × words per minute ÷ 60.
   - Their kind of opening, their transitions, their sentence length, their CTA.
   - Joined, flowing sentences the way they speak. No list of fragments, no words they never use.
   - Only facts that are true and that you can back up. Mark anything that needs checking.
6. Give the script with its word count and estimated length.
