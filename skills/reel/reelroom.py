#!/usr/bin/env python3
"""Reel Room: the editing engine behind the Reel Room Claude Code skills.

Every skill in the pack calls this one file. It needs ffmpeg + ffprobe, Python 3.9+, whisper.cpp
(`whisper-cli`) or the openai-whisper package for transcripts, and Pillow for captions, covers and
safe-zone sheets. Everything else is the standard library.

    python3 reelroom.py doctor
    python3 reelroom.py fetch-model [--name base.en]
    python3 reelroom.py probe IN
    python3 reelroom.py transcribe IN [--out words.json] [--model-file F] [--name base.en]
    python3 reelroom.py bad-takes WORDS [--out cuts.json]
    python3 reelroom.py apply-cuts IN --cuts cuts.json --out OUT [--words W]
    python3 reelroom.py cut-pauses IN --out OUT [--words W] [--keep-before 0.04] [--keep-after 0.07] [--db auto]
    python3 reelroom.py level IN --out OUT [--lufs -14] [--tp -1.0] [--clean]
    python3 reelroom.py captions IN --words W --out OUT [--style pill|bold|yellow] [--y 0.68] [--max-chars 18]
    python3 reelroom.py music IN --music BED --out OUT [--bed-db -16] [--duck 0.6]
    python3 reelroom.py sfx IN --cues cues.json --out OUT
    python3 reelroom.py broll IN --plan plan.json --out OUT
    python3 reelroom.py hook IN [--words W] [--seconds 3]
    python3 reelroom.py safe-zones IN [--platform instagram|tiktok|shorts] [--every 2] [--out sheet.png]
    python3 reelroom.py cover IN [--title T --at SECONDS] [--out cover.jpg]
    python3 reelroom.py export IN --out OUT
    python3 reelroom.py voice-stats FILE [FILE ...]
    python3 reelroom.py auto IN [--out-dir DIR] [--style pill] [--lufs -14] [--no-bad-takes] [--no-captions]

Word files are JSON lists of {"text", "start", "end"} in seconds. Every command that changes the
timeline (bad takes, pauses) also writes the words moved onto the new timeline, so captions stay in sync.
"""
import argparse
import array
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

W, H = 1080, 1920
CACHE = Path(os.environ.get("REELROOM_CACHE", Path.home() / ".cache" / "reelroom"))
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"
MODEL_SIZES = {"tiny.en": "75 MB", "base.en": "142 MB", "small.en": "466 MB", "medium.en": "1.5 GB"}
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
# Areas covered by each app's buttons and text, as fractions of a 9:16 frame (x0, y0, x1, y1).
# Approximate: the apps move them between versions and devices. Keep text out of them.
UI_ZONES = {
    "instagram": [("top bar", 0, 0, 1, 0.08), ("caption + audio", 0, 0.8125, 1, 1),
                  ("buttons", 0.912, 0.45, 1, 0.8125), ("left edge", 0, 0.08, 0.088, 0.8125)],
    "tiktok": [("top bar", 0, 0, 1, 0.075), ("caption + audio", 0, 0.78, 1, 1),
               ("buttons", 0.88, 0.42, 1, 0.78), ("left edge", 0, 0.075, 0.06, 0.78)],
    "shorts": [("top bar", 0, 0, 1, 0.07), ("caption + channel", 0, 0.80, 1, 1),
               ("buttons", 0.88, 0.5, 1, 0.80), ("left edge", 0, 0.07, 0.05, 0.80)],
}
FILLERS = ("um", "uh", "like", "basically", "literally", "honestly", "actually", "you know", "kind of", "sort of")


# ------------------------------------------------------------------------------------------ helpers
def die(msg, code=1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def run(cmd, capture=False):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        tail = "\n".join((r.stderr or "").strip().splitlines()[-12:])
        die(f"{Path(cmd[0]).name} failed:\n{tail}")
    return (r.stdout + r.stderr) if capture else r


def ff(*args):
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)])


def ff_log(*args):
    """Run ffmpeg for its analysis output (stderr)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        die("ffmpeg failed:\n" + "\n".join(r.stderr.strip().splitlines()[-8:]))
    return r.stderr


def probe(path):
    if not Path(path).exists():
        die(f"no such file: {path}")
    out = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
              capture=True)
    data = json.loads(out[out.index("{"):])
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    info = {"duration": float(data["format"].get("duration", 0)), "has_audio": a is not None}
    if v:
        num, den = (v.get("avg_frame_rate") or "30/1").split("/")
        fps = float(num) / float(den) if float(den) else 30.0
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            rot = int(sd.get("rotation", 0) or 0)
        w, h = int(v["width"]), int(v["height"])
        if abs(rot) in (90, 270):
            w, h = h, w
        info.update(width=w, height=h, fps=round(fps, 3))
    return info


def load_words(path):
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict):
        data = data.get("words", [])
    out = []
    for w in data:
        text = w.get("text", w.get("w", w.get("word", "")))
        start = w.get("start", w.get("s"))
        end = w.get("end", w.get("e"))
        if str(text).strip() and start is not None and end is not None:
            out.append({"text": str(text).strip(), "start": float(start), "end": float(end)})
    return out


def save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2))


def norm(word):
    return re.sub(r"[^a-z0-9']", "", word.lower())


def font(size, path=None):
    from PIL import ImageFont
    for p in ([path] if path else []) + FONT_CANDIDATES:
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def need_pillow():
    try:
        import PIL  # noqa: F401
    except ImportError:
        die("this step needs Pillow: pip install pillow")


def enc_args(crf=18):
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]


def pcm(path, rate=16000, start=None, dur=None):
    """Mono 16-bit samples of a file's audio, as an array('h')."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", str(dur)]
    cmd += ["-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        die(f"could not read audio from {path}")
    a = array.array("h")
    a.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def window_db(samples, rate=16000, win=0.4):
    """dBFS RMS of consecutive windows."""
    n = max(1, int(rate * win))
    out = []
    for i in range(0, max(1, len(samples) - n + 1), n):
        chunk = samples[i:i + n]
        if not chunk:
            break
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32768
        out.append(20 * math.log10(rms) if rms > 0 else -120.0)
    return out


def loudest_db(path):
    """Level of the loudest 400 ms of a sound: how loud an effect actually hits."""
    w = window_db(pcm(path, 8000), 8000, 0.4) or [-120.0]
    return max(w)


def speech_db(path):
    """Typical level of the voice: the median of the louder half of 400 ms windows."""
    w = sorted(window_db(pcm(path, 8000), 8000, 0.4))
    top = w[len(w) // 2:] or [-120.0]
    return top[len(top) // 2]


# ------------------------------------------------------------------------------------------ doctor / model
def find_model(name="base.en", explicit=None):
    for p in (explicit, os.environ.get("REELROOM_WHISPER_MODEL"), CACHE / f"ggml-{name}.bin"):
        if p and Path(p).exists():
            return Path(p)
    return None


def cmd_doctor(a):
    rows = []

    def ok(name, good, note=""):
        rows.append((name, good, note))
    ok("ffmpeg", bool(shutil.which("ffmpeg")), "install: brew install ffmpeg / apt install ffmpeg")
    ok("ffprobe", bool(shutil.which("ffprobe")), "comes with ffmpeg")
    wc = shutil.which("whisper-cli")
    try:
        import whisper  # noqa: F401
        py_whisper = True
    except ImportError:
        py_whisper = False
    ok("whisper", bool(wc) or py_whisper,
       "whisper-cli (brew install whisper-cpp)" if wc else ("openai-whisper" if py_whisper else
                                                             "install: brew install whisper-cpp, or pip install openai-whisper"))
    if wc:
        m = find_model()
        ok("whisper model", bool(m), str(m) if m else "run: reelroom.py fetch-model (base.en, 142 MB)")
    try:
        import PIL  # noqa: F401
        ok("Pillow", True)
    except ImportError:
        ok("Pillow", False, "pip install pillow (captions, covers, safe zones)")
    f = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
    ok("bold font", bool(f), f or "pass --font /path/to/Bold.ttf to captions and cover")
    for name, good, note in rows:
        print(f"{'ok ' if good else 'MISSING'}  {name:<14} {note}")
    if not all(g for n, g, _ in rows if n in ("ffmpeg", "ffprobe")):
        sys.exit(1)


def cmd_fetch_model(a):
    name = a.name
    if name not in MODEL_SIZES:
        die(f"unknown model {name}: one of {', '.join(MODEL_SIZES)}")
    dest = CACHE / f"ggml-{name}.bin"
    if dest.exists():
        print(f"already have {dest}")
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    print(f"downloading whisper model {name} ({MODEL_SIZES[name]}) from huggingface.co/ggerganov/whisper.cpp")
    with urllib.request.urlopen(MODEL_URL.format(name=name)) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0))
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                print(f"\r{got * 100 // total}%", end="", flush=True)
    tmp.replace(dest)
    print(f"\nsaved {dest}")


def cmd_probe(a):
    print(json.dumps(probe(a.input), indent=2))


# ------------------------------------------------------------------------------------------ transcribe
def merge_pieces(segs):
    """whisper.cpp splits numbers and punctuation into pieces ("42" "." "9" "%"): glue them back on."""
    out = []
    for text, s, e in segs:
        raw = text
        t = text.strip()
        if not t or t.startswith("[") or t.startswith("("):
            continue
        glue = out and (not raw.startswith(" ") or re.fullmatch(r"[.,!?;:%'’)\-]+\w*", t)
                        or (re.fullmatch(r"\d+", t) and re.search(r"[\d][.,]$", out[-1]["text"])))
        if glue:
            out[-1]["text"] += t
            out[-1]["end"] = e
        else:
            out.append({"text": t, "start": s, "end": e})
    return out


def transcribe_cpp(src, model):
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        ff("-i", src, "-vn", "-ac", 1, "-ar", 16000, "-c:a", "pcm_s16le", wav)
        base = Path(td) / "out"
        run(["whisper-cli", "-m", str(model), "-f", str(wav), "-ml", "1", "-sow", "-oj", "-of", str(base), "-np"])
        data = json.loads((base.with_suffix(".json")).read_text())
    segs = [(seg["text"], seg["offsets"]["from"] / 1000, seg["offsets"]["to"] / 1000) for seg in data["transcription"]]
    return merge_pieces(segs)


def transcribe_py(src, name):
    import whisper
    model = whisper.load_model(name)
    res = model.transcribe(str(src), word_timestamps=True)
    segs = [(w["word"], w["start"], w["end"]) for seg in res["segments"] for w in seg.get("words", [])]
    return merge_pieces(segs)


def transcribe(src, name="base.en", model_file=None):
    if shutil.which("whisper-cli"):
        m = find_model(name, model_file)
        if not m:
            die(f"no whisper model yet: run `reelroom.py fetch-model --name {name}` ({MODEL_SIZES.get(name, '?')}), "
                "or pass --model-file")
        return transcribe_cpp(src, m)
    try:
        import whisper  # noqa: F401
    except ImportError:
        die("no transcriber: brew install whisper-cpp, or pip install openai-whisper")
    return transcribe_py(src, name.replace(".en", "") if "/" in name else name)


def write_srt(words, path, per=6):
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    lines = []
    for i in range(0, len(words), per):
        chunk = words[i:i + per]
        lines += [str(i // per + 1), f"{ts(chunk[0]['start'])} --> {ts(chunk[-1]['end'])}",
                  " ".join(w["text"] for w in chunk), ""]
    Path(path).write_text("\n".join(lines))


def cmd_transcribe(a):
    words = transcribe(a.input, a.name, a.model_file)
    out = Path(a.out or Path(a.input).with_suffix(".words.json"))
    save_json(out, words)
    write_srt(words, out.with_suffix("").with_suffix(".srt"))
    out.with_suffix("").with_suffix(".txt").write_text(" ".join(w["text"] for w in words) + "\n")
    print(json.dumps({"words": len(words), "file": str(out), "srt": str(out.with_suffix("").with_suffix(".srt")),
                      "text": " ".join(w["text"] for w in words)[:600]}, indent=2))


# ------------------------------------------------------------------------------------------ timeline cuts
def merge_ranges(ranges, dur):
    rs = sorted((max(0.0, s), min(dur, e)) for s, e in ranges if e - s > 0.001)
    out = []
    for s, e in rs:
        if out and s <= out[-1][1] + 0.001:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        elif e > s:
            out.append((s, e))
    return out


def keep_from_cuts(cuts, dur):
    keep, t = [], 0.0
    for s, e in merge_ranges(cuts, dur):
        if s > t + 0.001:
            keep.append((t, s))
        t = e
    if dur > t + 0.001:
        keep.append((t, dur))
    return keep


def remap_time(t, cuts):
    """Move a time onto the timeline with `cuts` removed. Times inside a cut snap to its start."""
    shift = 0.0
    for s, e in cuts:
        if t >= e:
            shift += e - s
        elif t > s:
            return s - shift
        else:
            break
    return t - shift


def remap_words(words, cuts, dur):
    cuts = merge_ranges(cuts, dur)
    out = []
    for w in words:
        mid = (w["start"] + w["end"]) / 2
        if any(s <= mid < e for s, e in cuts):
            continue  # the word itself was cut
        s, e = remap_time(w["start"], cuts), remap_time(w["end"], cuts)
        out.append({**w, "start": round(s, 3), "end": round(max(e, s + 0.02), 3)})
    return out


def render_keep(src, keep, out, info=None):
    """Concatenate the kept ranges, with 4 ms audio fades at every join so cuts don't click."""
    info = info or probe(src)
    if not keep:
        die("nothing left to keep")
    parts, labels = [], []
    for i, (s, e) in enumerate(keep):
        parts.append(f"[0:v]trim=start={s:.4f}:end={e:.4f},setpts=PTS-STARTPTS[v{i}]")
        if info["has_audio"]:
            fade = min(0.004, (e - s) / 3)
            parts.append(f"[0:a]atrim=start={s:.4f}:end={e:.4f},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:d={fade:.4f},afade=t=out:st={max(0, e - s - fade):.4f}:d={fade:.4f}[a{i}]")
            labels.append(f"[v{i}][a{i}]")
        else:
            labels.append(f"[v{i}]")
    n = len(keep)
    if info["has_audio"]:
        parts.append("".join(labels) + f"concat=n={n}:v=1:a=1[v][a]")
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        parts.append("".join(labels) + f"concat=n={n}:v=1:a=0[v]")
        maps = ["-map", "[v]"]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(";\n".join(parts))
        script = f.name
    try:
        ff("-i", src, "-filter_complex_script", script, *maps, *enc_args(), out)
    finally:
        os.unlink(script)


def finish_cut(a, cuts, kind):
    info = probe(a.input)
    cuts = merge_ranges(cuts, info["duration"])
    keep = keep_from_cuts(cuts, info["duration"])
    render_keep(a.input, keep, a.out, info)
    removed = sum(e - s for s, e in cuts)
    res = {"out": a.out, "cuts": len(cuts), "removed_seconds": round(removed, 2),
           "before": round(info["duration"], 2), "after": round(info["duration"] - removed, 2)}
    if a.words:
        wout = Path(a.out).with_suffix(".words.json")
        save_json(wout, remap_words(load_words(a.words), cuts, info["duration"]))
        res["words"] = str(wout)
    save_json(Path(a.out).with_suffix(f".{kind}.json"), {"cuts": [[round(s, 3), round(e, 3)] for s, e in cuts]})
    print(json.dumps(res, indent=2))


# ------------------------------------------------------------------------------------------ pauses
def detect_silences(src, db, min_len):
    log = ff_log("-i", src, "-vn", "-af", f"highpass=f=80,silencedetect=noise={db}dB:d={min_len}", "-f", "null", "-")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends + [None] * (len(starts) - len(ends))))


def auto_threshold(src):
    """Silence threshold from the take itself: 24 dB under the voice, kept between -60 and -32 dBFS."""
    return round(min(-32.0, max(-60.0, speech_db(src) - 24)), 1)


def pause_cuts(silences, dur, keep_before, keep_after, tail=0.25):
    cuts = []
    for s, e in silences:
        e = dur if e is None else e
        if s <= 0.02:            # lead-in: keep only keep_before
            cuts.append((0.0, max(0.0, e - keep_before)))
        elif e >= dur - 0.02:    # tail: keep a short breath after the last word
            cuts.append((s + tail, dur))
        elif e - s > keep_before + keep_after:
            cuts.append((s + keep_after, e - keep_before))
    return [(s, e) for s, e in cuts if e - s > 0.02]


def cmd_cut_pauses(a):
    info = probe(a.input)
    if not info["has_audio"]:
        die("this video has no audio to find pauses in")
    db = auto_threshold(a.input) if a.db == "auto" else float(a.db)
    sil = detect_silences(a.input, db, a.keep_before + a.keep_after + 0.04)
    cuts = pause_cuts(sil, info["duration"], a.keep_before, a.keep_after)
    print(f"silence threshold {db} dBFS, {len(cuts)} pauses to tighten", file=sys.stderr)
    finish_cut(a, cuts, "pauses")


# ------------------------------------------------------------------------------------------ bad takes
def find_bad_takes(words, window=25):
    """Retakes: a run of words you say again within the next few seconds. Keeps the last attempt.

    Works on the words alone, not on pauses or punctuation, because Whisper often runs two attempts
    together. For each word, look ahead for the same word starting the same run again:
      k = how many words in a row match, d = how many words the first attempt had.
    A false start ("So the best | So the best part") has k == d. A reworded retake ("this skill is
    totally free | this skill is completely free") has the attempts mostly alike. Parallel phrasing
    you meant ("it's not just X, it's not just Y") looks like a reworded retake, so those are only
    ever medium confidence: a person checks them.
    """
    toks = [norm(w["text"]) for w in words]
    cuts, i = [], 0
    while i < len(words):
        found = None
        for j in range(i + 1, min(i + window + 1, len(words))):
            if not toks[i] or toks[j] != toks[i] or words[j]["start"] - words[i]["start"] > 20:
                continue
            k = 0
            while j + k < len(toks) and i + k < j and toks[i + k] == toks[j + k]:
                k += 1
            d = j - i
            if k < 2:
                continue
            ratio = difflib.SequenceMatcher(None, toks[i:j], toks[j:j + d]).ratio()
            if k == d or k >= 4 or ratio >= 0.7:
                high = k == d or k >= 5 or (k >= 4 and k / d >= 0.6)
                found = (j, k, d, high)
                break
        if found:
            j, k, d, high = found
            cuts.append({"start": round(max(0.0, words[i]["start"] - 0.02), 3),
                         "end": round(words[j]["start"] - 0.02, 3),
                         "removed": " ".join(w["text"] for w in words[i:j]),
                         "kept": " ".join(w["text"] for w in words[j:j + max(d, k) + 2]),
                         "kind": "false start" if k == d else "retake",
                         "confidence": "high" if high else "medium"})
            i = j
            continue
        i += 1
    # stutters: the same word twice in a row ("the the")
    for i in range(1, len(words)):
        if toks[i] and toks[i] == toks[i - 1] and words[i]["start"] - words[i - 1]["end"] < 0.5 \
                and not any(c["start"] <= words[i]["start"] < c["end"] + 0.03 for c in cuts):
            cuts.append({"start": round(words[i - 1]["start"] - 0.02, 3), "end": round(words[i]["start"] - 0.02, 3),
                         "removed": words[i - 1]["text"], "kept": words[i]["text"], "kind": "stutter",
                         "confidence": "medium"})
    return sorted(cuts, key=lambda c: c["start"])


def snap_to_silences(cuts, silences, dur):
    """Whisper's word times drift around retakes. Move each cut edge onto the real pause next to it:
    the start to where the first attempt's speech begins, the end to where the kept attempt begins."""
    ends = [(s, dur if e is None else e) for s, e in silences]
    for c in cuts:
        for s, e in ends:
            if s - 0.05 <= c["end"] <= e + 0.4 or e - 0.6 <= c["end"] <= e + 0.4:
                c["end"] = round(max(c["start"] + 0.05, e - 0.04), 3)
                c["snapped"] = True
                break
        for s, e in ends:
            if e - 0.6 <= c["start"] <= e + 0.3:
                c["start"] = round(max(0.0, e - 0.02), 3)
                break
    return cuts


def cmd_bad_takes(a):
    words = load_words(a.words)
    cuts = find_bad_takes(words)
    if a.media:
        info = probe(a.media)
        if info["has_audio"]:
            sil = detect_silences(a.media, auto_threshold(a.media), 0.12)
            cuts = snap_to_silences(cuts, sil, info["duration"])
    out = a.out or str(Path(a.words).with_suffix("").with_suffix(".cuts.json"))
    save_json(out, {"cuts": cuts})
    print(json.dumps({"file": out, "found": len(cuts), "cuts": cuts}, indent=2))


def cmd_apply_cuts(a):
    data = json.loads(Path(a.cuts).read_text())
    items = data.get("cuts", data) if isinstance(data, dict) else data
    cuts = []
    for c in items:
        if isinstance(c, dict):
            if c.get("skip"):
                continue
            cuts.append((float(c["start"]), float(c["end"])))
        else:
            cuts.append((float(c[0]), float(c[1])))
    finish_cut(a, cuts, "applied")


# ------------------------------------------------------------------------------------------ level
def measure_loudness(src, af_pre=""):
    chain = (af_pre + "," if af_pre else "") + "loudnorm=print_format=json"
    log = ff_log("-i", src, "-vn", "-af", chain, "-f", "null", "-")
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def cmd_level(a):
    """Gain to the target, a true-peak limiter on top, then one corrective pass.

    loudnorm's own linear mode gives up on speech with sharp peaks (it can't raise the level without
    breaking the peak limit), and its dynamic mode pumps. Gain plus a limiter hits the target and
    keeps the voice natural.
    """
    info = probe(a.input)
    if not info["has_audio"]:
        die("no audio to level")
    pre = "highpass=f=70,afftdn=nf=-28,acompressor=threshold=-21dB:ratio=2.5:attack=8:release=160:makeup=2" if a.clean else ""
    before = float(measure_loudness(a.input)["input_i"])
    measured = float(measure_loudness(a.input, pre)["input_i"])
    limit = 10 ** ((a.tp - 0.5) / 20)
    gain = a.lufs - measured
    for _ in range(3):
        chain = (pre + "," if pre else "") + f"volume={gain:.2f}dB,alimiter=limit={limit:.4f}:level=false,aresample=48000"
        ff("-i", a.input, "-af", chain, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", a.out)
        after = measure_loudness(a.out)
        miss = a.lufs - float(after["input_i"])
        if abs(miss) <= 0.5:
            break
        gain += miss
    print(json.dumps({"out": a.out, "before_lufs": before, "after_lufs": float(after["input_i"]),
                      "true_peak": float(after["input_tp"]), "cleaned": a.clean}, indent=2))


# ------------------------------------------------------------------------------------------ captions
def caption_chunks(words, max_chars=18, max_words=4, gap=0.6):
    chunks, cur = [], []
    for w in words:
        text = " ".join(x["text"] for x in cur + [w])
        if cur and (len(text) > max_chars or len(cur) >= max_words or w["start"] - cur[-1]["end"] > gap):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["text"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def caption_states(words, dur, **kw):
    """(start, end, chunk, index of the word being said) for every change on screen."""
    chunks = caption_chunks(words, **kw)
    states = []
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else dur
        stop = min(nxt, ch[-1]["end"] + 0.5)
        for k, w in enumerate(ch):
            s = w["start"]
            e = ch[k + 1]["start"] if k + 1 < len(ch) else stop
            if e > s:
                states.append((s, e, ch, k))
    return states


def clean_word(t, upper):
    t = re.sub(r'^["“]+|[.,!?;:"”]+$', "", t)
    return t.upper() if upper else t


def draw_caption(chunk, k, style, width, size, font_path=None):
    """One caption line as an RGBA image. Words already said are bright, the rest dim."""
    from PIL import Image, ImageDraw
    upper = style in ("pill", "bold", "yellow")
    f = font(size, font_path)
    words = [clean_word(w["text"], upper) for w in chunk]
    space = f.getlength(" ")
    widths = [f.getlength(w) for w in words]
    line_w = sum(widths) + space * (len(words) - 1)
    stroke = max(2, size // 9) if style != "pill" else 0
    pad_x, pad_y = (int(size * 0.55), int(size * 0.32)) if style == "pill" else (stroke + 4, stroke + 4)
    asc, desc = f.getmetrics()
    img_h = asc + desc + 2 * pad_y
    img = Image.new("RGBA", (width, img_h + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (width - line_w) / 2
    if style == "pill":
        box = [x0 - pad_x, 0, x0 + line_w + pad_x, img_h]
        d.rectangle([box[0] + 6, box[1] + 6, box[2] + 6, box[3] + 6], fill=(0, 0, 0, 120))  # hard shadow
        d.rounded_rectangle(box, radius=int(size * 0.22), fill=(22, 22, 22, 255))
    x = x0
    for i, (w, ww) in enumerate(zip(words, widths)):
        said = i <= k
        if style == "pill":
            fill = (255, 255, 255, 255) if said else (120, 120, 120, 255)
        elif style == "yellow":
            fill = (255, 214, 10, 255) if i == k else ((255, 255, 255, 255) if said else (255, 255, 255, 150))
        else:
            fill = (255, 255, 255, 255) if said else (255, 255, 255, 130)
        d.text((x, pad_y), w, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        x += ww + space
    return img


def cmd_captions(a):
    need_pillow()
    from PIL import Image
    info = probe(a.input)
    words = load_words(a.words)
    if not words:
        die("no words in the word file")
    vw, vh = info["width"], info["height"]
    size = a.size or int(vw * (0.044 if a.style == "pill" else 0.058))
    states = caption_states(words, info["duration"], max_chars=a.max_chars)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        probe_img = draw_caption(states[0][2], 0, a.style, vw, size, a.font)
        band_h = probe_img.height
        Image.new("RGBA", (vw, band_h), (0, 0, 0, 0)).save(td / "blank.png")
        lines, t = [], 0.0
        for n, (s, e, ch, k) in enumerate(states):
            if s > t + 0.001:
                lines += ["file 'blank.png'", f"duration {s - t:.4f}"]
            img = draw_caption(ch, k, a.style, vw, size, a.font)
            canvas = Image.new("RGBA", (vw, band_h), (0, 0, 0, 0))
            canvas.paste(img, (0, 0), img)
            canvas.save(td / f"s{n:04d}.png")
            lines += [f"file 's{n:04d}.png'", f"duration {e - s:.4f}"]
            t = e
        if info["duration"] > t:
            lines += ["file 'blank.png'", f"duration {info['duration'] - t:.4f}"]
        lines.append("file 'blank.png'")  # concat demuxer: the last duration needs a following entry
        (td / "list.txt").write_text("\n".join(lines) + "\n")
        y = int(vh * a.y - band_h / 2)
        fps = info.get("fps", 30) or 30
        ff("-i", a.input, "-f", "concat", "-safe", "0", "-i", td / "list.txt",
           "-filter_complex", f"[1:v]fps={fps},format=rgba[c];[0:v][c]overlay=0:{y}:eof_action=pass:format=auto[v]",
           "-map", "[v]", "-map", "0:a?", *enc_args(), "-t", f"{info['duration']:.3f}", a.out)
    safe = UI_ZONES["instagram"]
    warn = [z[0] for z in safe if (y / vh) < z[4] and ((y + band_h) / vh) > z[2] and z[3] - z[1] > 0.5]
    print(json.dumps({"out": a.out, "lines": len(caption_chunks(words, max_chars=a.max_chars)), "style": a.style,
                      "y": a.y, "font_size": size, "covered_by": warn}, indent=2))


# ------------------------------------------------------------------------------------------ music / sfx
def cmd_music(a):
    info = probe(a.input)
    if not info["has_audio"]:
        die("no voice track to put music under")
    voice = speech_db(a.input)
    bed = speech_db(a.music)
    gain = voice + a.bed_db - bed
    dur = info["duration"]
    fade = min(1.5, dur / 4)
    fc = (f"[1:a]aloop=loop=-1:size=2147483647,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,volume={gain:.2f}dB,"
          f"afade=t=in:d=0.3,afade=t=out:st={dur - fade:.3f}:d={fade:.3f}[m];"
          f"[0:a]asplit=2[v1][v2];"
          f"[m][v1]sidechaincompress=threshold={a.duck}:ratio=6:attack=15:release=350:makeup=1[md];"
          f"[v2][md]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]")
    ff("-i", a.input, "-stream_loop", "-1", "-i", a.music, "-filter_complex", fc, "-map", "0:v?", "-map", "[a]",
       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{dur:.3f}", a.out)
    print(json.dumps({"out": a.out, "voice_db": round(voice, 1), "music_db_before": round(bed, 1),
                      "music_gain_db": round(gain, 1), "bed_under_voice_db": a.bed_db}, indent=2))


def cmd_sfx(a):
    info = probe(a.input)
    cues = json.loads(Path(a.cues).read_text())
    cues = cues.get("cues", cues) if isinstance(cues, dict) else cues
    if not cues:
        die("no cues")
    voice = speech_db(a.input) if info["has_audio"] else -20.0
    files = [str(Path(c["file"]).expanduser()) for c in cues]
    for f in files:
        if not Path(f).exists():
            die(f"no such sound: {f}")
    repeats = sorted({f for f in files if files.count(f) > 1})
    levels = {f: loudest_db(f) for f in set(files)}
    inputs, parts, labels = ["-i", a.input], [], []
    for i, c in enumerate(cues):
        f = files[i]
        rel = float(c.get("db", -18))
        gain = voice + rel - levels[f]
        ms = int(round(float(c["t"]) * 1000))
        inputs += ["-i", f]
        parts.append(f"[{i + 1}:a]aformat=channel_layouts=stereo,aresample=48000,volume={gain:.2f}dB,"
                     f"adelay={ms}|{ms}[s{i}]")
        labels.append(f"[s{i}]")
    base = "[0:a]aformat=channel_layouts=stereo,aresample=48000[v0];" if info["has_audio"] else \
        f"anullsrc=r=48000:cl=stereo,atrim=0:{info['duration']:.3f}[v0];"
    fc = base + ";".join(parts) + ";[v0]" + "".join(labels) + \
        f"amix=inputs={len(cues) + 1}:normalize=0:duration=first,alimiter=limit=0.95[a]"
    ff(*inputs, "-filter_complex", fc, "-map", "0:v?", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
       "-movflags", "+faststart", a.out)
    print(json.dumps({"out": a.out, "cues": len(cues), "voice_db": round(voice, 1),
                      "repeated_sounds": repeats}, indent=2))


# ------------------------------------------------------------------------------------------ b-roll
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".bmp", ".gif"}


def cmd_broll(a):
    info = probe(a.input)
    plan = json.loads(Path(a.plan).read_text())
    plan = plan.get("shots", plan) if isinstance(plan, dict) else plan
    vw, vh = info["width"], info["height"]
    inputs, parts, last = ["-i", a.input], [], "[0:v]"
    for i, shot in enumerate(plan):
        f = str(Path(shot["file"]).expanduser())
        if not Path(f).exists():
            die(f"no such file: {f}")
        s, e = float(shot["start"]), float(shot["end"])
        d = e - s
        if Path(f).suffix.lower() in IMAGE_EXT:
            inputs += ["-loop", "1", "-t", f"{d:.3f}", "-i", f]
        else:
            inputs += ["-ss", str(shot.get("from", 0)), "-t", f"{d:.3f}", "-i", f]
        if shot.get("fit", "cover") == "card":
            cw = int(vw * 0.86) // 2 * 2
            scale = f"scale={cw}:{int(vh * 0.42)}:force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2"
            pos = f"(W-w)/2:{int(vh * 0.1)}"
        else:
            scale = f"scale={vw}:{vh}:force_original_aspect_ratio=increase,crop={vw}:{vh}"
            pos = "0:0"
        parts.append(f"[{i + 1}:v]{scale},setsar=1,format=yuva420p,setpts=PTS-STARTPTS+{s:.3f}/TB[b{i}]")
        parts.append(f"{last}[b{i}]overlay={pos}:enable='between(t,{s:.3f},{e:.3f})':eof_action=pass[o{i}]")
        last = f"[o{i}]"
    fc = ";".join(parts)
    ff(*inputs, "-filter_complex", fc, "-map", last, "-map", "0:a?", *enc_args(), "-t", f"{info['duration']:.3f}", a.out)
    print(json.dumps({"out": a.out, "shots": len(plan)}, indent=2))


# ------------------------------------------------------------------------------------------ hook / safe zones / cover
def scene_changes(src, seconds):
    log = ff_log("-t", str(seconds), "-i", src, "-vf", "scale=270:-2,scdet=threshold=8", "-an", "-f", "null", "-")
    return [round(float(x), 2) for x in re.findall(r"lavfi\.scd\.time: ([\d.]+)", log)]


def cmd_hook(a):
    info = probe(a.input)
    sec = a.seconds
    res = {"duration": round(info["duration"], 2)}
    if a.words:
        words = load_words(a.words)
        first = words[0]["start"] if words else None
        early = [w for w in words if w["start"] < sec]
        res.update(first_word_at=first, words_in_window=len(early),
                   words_per_second=round(len(early) / sec, 2),
                   opening_line=" ".join(w["text"] for w in early),
                   overall_wps=round(len(words) / info["duration"], 2) if info["duration"] else None)
    else:
        sil = detect_silences(a.input, auto_threshold(a.input), 0.1) if info["has_audio"] else []
        res["first_sound_at"] = round(sil[0][1], 2) if sil and sil[0][0] <= 0.02 and sil[0][1] else 0.0
    res["picture_changes_in_window"] = scene_changes(a.input, sec)
    strip = Path(a.out or Path(a.input).with_suffix(".hook.png"))
    n = int(sec * 2) + 1
    ff("-t", f"{sec + 0.01:.2f}", "-i", a.input, "-vf", f"fps=2,scale=240:-2,tile={n}x1:padding=6:color=white",
       "-frames:v", 1, strip)
    res["frames"] = str(strip)
    print(json.dumps(res, indent=2))


def frames_at(src, times, width):
    from PIL import Image
    out = []
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(times):
            p = Path(td) / f"f{i}.png"
            ff("-ss", f"{t:.3f}", "-i", src, "-frames:v", 1, "-vf", f"scale={width}:-2", p)
            if p.exists():
                out.append((t, Image.open(p).convert("RGB")))
    return out


def sheet(images, cols, labels, pad=8):
    from PIL import Image, ImageDraw
    w, h = images[0].size
    rows = math.ceil(len(images) / cols)
    S = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + pad + 30) + pad), "white")
    d = ImageDraw.Draw(S)
    f = font(20)
    for i, (img, lab) in enumerate(zip(images, labels)):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + pad + 30)
        S.paste(img, (x, y))
        d.text((x, y + h + 4), lab, fill="black", font=f)
    return S


def cmd_safe_zones(a):
    need_pillow()
    from PIL import Image, ImageDraw
    info = probe(a.input)
    times = [t + 0.05 for t in frange(0, info["duration"], a.every)][:24]
    shots = frames_at(a.input, times, 300)
    zones = UI_ZONES[a.platform]
    marked = []
    for t, img in shots:
        over = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        w, h = img.size
        for name, x0, y0, x1, y1 in zones:
            d.rectangle([x0 * w, y0 * h, x1 * w, y1 * h], fill=(255, 40, 40, 70), outline=(255, 40, 40, 200))
        marked.append(Image.alpha_composite(img.convert("RGBA"), over).convert("RGB"))
    out = Path(a.out or Path(a.input).with_suffix(f".{a.platform}-safe.png"))
    sheet(marked, 6, [f"{t:.1f}s" for t, _ in shots]).save(out)
    print(json.dumps({"sheet": str(out), "frames": len(shots), "platform": a.platform,
                      "red_areas": [z[0] for z in zones],
                      "note": "approximate app UI; nothing important (text, faces, logos) should sit in red"}, indent=2))


def frange(start, stop, step):
    t = start
    while t < stop:
        yield t
        t += step


def sharpness(img):
    from PIL import ImageFilter, ImageStat
    return ImageStat.Stat(img.convert("L").filter(ImageFilter.FIND_EDGES)).var[0]


def cmd_cover(a):
    need_pillow()
    from PIL import Image, ImageDraw
    info = probe(a.input)
    if a.at is None:
        times = list(frange(0.3, max(0.31, info["duration"] - 0.2), 0.5))[:120]
        shots = frames_at(a.input, times, 240)
        ranked = sorted(shots, key=lambda s: -sharpness(s[1]))
        picks = []
        for t, img in ranked:
            if all(abs(t - p[0]) >= 1.0 for p in picks):
                picks.append((t, img))
            if len(picks) == 8:
                break
        picks.sort(key=lambda p: p[0])
        out = Path(a.out or Path(a.input).with_suffix(".covers.png"))
        sheet([p[1] for p in picks], 4, [f"{i + 1}: {t:.1f}s" for i, (t, _) in enumerate(picks)]).save(out)
        print(json.dumps({"candidates": str(out), "times": [round(p[0], 2) for p in picks],
                          "next": "pick one: cover --at SECONDS --title \"...\""}, indent=2))
        return
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "frame.png"
        ff("-ss", f"{a.at:.3f}", "-i", a.input, "-frames:v", 1, "-vf",
           f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", p)
        img = Image.open(p).convert("RGB")
    if a.title:
        d = ImageDraw.Draw(img)
        size = 96
        f = font(size, a.font)
        lines = wrap(a.title.upper(), f, W * 0.8)
        while len(lines) > 3 and size > 56:
            size -= 8
            f = font(size, a.font)
            lines = wrap(a.title.upper(), f, W * 0.8)
        y = int(H * 0.20)   # inside the 3:4 grid crop and clear of the top bar
        for ln in lines:
            lw = f.getlength(ln)
            d.text(((W - lw) / 2, y), ln, font=f, fill="white", stroke_width=max(4, size // 12), stroke_fill="black")
            y += int(size * 1.12)
    out = Path(a.out or Path(a.input).with_suffix(".cover.jpg"))
    img.save(out, quality=94)
    grid = img.crop((0, (H - 1440) // 2, W, (H + 1440) // 2))
    gp = out.with_name(out.stem + ".grid-preview.jpg")
    grid.save(gp, quality=90)
    print(json.dumps({"cover": str(out), "grid_preview": str(gp), "at": a.at}, indent=2))


def wrap(text, f, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------------------------------ export
def cmd_export(a):
    info = probe(a.input)
    fps = min(60, info.get("fps", 30) or 30)
    for std in (23.976, 24, 25, 29.97, 30, 50, 59.94, 60):  # phones record 29.945 and the like
        if abs(fps - std) < 0.1:
            fps = 30 if std == 29.97 else (60 if std == 59.94 else std)
            break
    vf = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={fps}"
    ff("-i", a.input, "-vf", vf, "-map", "0:v", "-map", "0:a?", "-c:v", "libx264", "-profile:v", "high",
       "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", a.out)
    notes = []
    if abs(info["width"] / info["height"] - 9 / 16) > 0.01:
        notes.append(f"source is {info['width']}x{info['height']}, not 9:16: padded with black bars")
    print(json.dumps({"out": a.out, "size": f"{W}x{H}", "fps": fps, "notes": notes}, indent=2))


# ------------------------------------------------------------------------------------------ voice
def text_of(path):
    p = Path(path)
    if p.suffix == ".json":
        words = load_words(p)
        return " ".join(w["text"] for w in words), (words[-1]["end"] - words[0]["start"]) if words else 0
    t = p.read_text()
    if p.suffix == ".srt":
        t = "\n".join(ln for ln in t.splitlines() if ln.strip() and not ln.strip().isdigit() and "-->" not in ln)
    return re.sub(r"\s+", " ", t).strip(), 0


def cmd_voice_stats(a):
    per, all_words, total_secs, total_words = [], [], 0.0, 0
    for f in a.files:
        text, secs = text_of(f)
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        words = text.split()
        total_words += len(words)
        total_secs += secs
        all_words.append([norm(w) for w in words])
        per.append({"file": f, "words": len(words), "seconds": round(secs, 1) or None,
                    "opening": sents[0] if sents else "", "closing": sents[-1] if sents else ""})
    flat = " ".join(" ".join(w) for w in all_words)
    sents_all = [s for f in a.files for s in re.split(r"(?<=[.!?])\s+", text_of(f)[0]) if s.strip()]
    grams = {}
    for ws in all_words:
        seen = set()
        for i in range(len(ws) - 2):
            g = " ".join(ws[i:i + 3])
            if g not in seen:
                grams[g] = grams.get(g, 0) + 1
                seen.add(g)
    common = sorted(((c, g) for g, c in grams.items() if c > 1), reverse=True)[:15]
    toks = flat.split()
    res = {
        "files": len(a.files), "words": total_words,
        "words_per_minute": round(total_words / total_secs * 60) if total_secs else None,
        "avg_sentence_words": round(total_words / max(1, len(sents_all)), 1),
        "questions": sum(1 for s in sents_all if s.endswith("?")),
        "you_vs_i": f"{toks.count('you') + toks.count('your')}:{toks.count('i') + toks.count('my')}",
        "fillers": {f: len(re.findall(rf"\b{f}\b", flat)) for f in FILLERS if re.search(rf"\b{f}\b", flat)},
        "phrases_you_repeat": [g for _, g in common],
        "per_file": per,
    }
    print(json.dumps(res, indent=2))


# ------------------------------------------------------------------------------------------ auto
def sub(cmd, **kw):
    """Run another command of this tool in-process."""
    argv = [cmd]
    for k, v in kw.items():
        if k == "input":
            argv.insert(1, str(v))
        elif v is True:
            argv.append("--" + k.replace("_", "-"))
        elif v not in (None, False):
            argv += ["--" + k.replace("_", "-"), str(v)]
    main(argv)


def cmd_auto(a):
    src = Path(a.input).resolve()
    out = Path(a.out_dir or src.with_name(src.stem + ".reelroom"))
    out.mkdir(parents=True, exist_ok=True)
    steps = []
    words = out / "1-take.words.json"
    print("== transcribe", file=sys.stderr)
    save_json(words, transcribe(src, a.name, a.model_file))
    cur, cur_words = src, words
    if not a.no_bad_takes:
        print("== bad takes", file=sys.stderr)
        found = [c for c in find_bad_takes(load_words(words)) if c["confidence"] == "high"]
        if found:
            found = snap_to_silences(found, detect_silences(src, auto_threshold(src), 0.12), probe(src)["duration"])
        save_json(out / "2-bad-takes.json", {"cuts": found})
        if found:
            sub("apply-cuts", input=cur, cuts=out / "2-bad-takes.json", out=out / "2-takes.mp4", words=cur_words)
            cur, cur_words = out / "2-takes.mp4", out / "2-takes.words.json"
        steps.append({"bad_takes_removed": len(found)})
    print("== pauses", file=sys.stderr)
    sub("cut-pauses", input=cur, out=out / "3-tight.mp4", words=cur_words)
    cur, cur_words = out / "3-tight.mp4", out / "3-tight.words.json"
    print("== loudness", file=sys.stderr)
    sub("level", input=cur, out=out / "4-level.mp4", lufs=a.lufs, clean=True)
    cur = out / "4-level.mp4"
    if not a.no_captions:
        print("== captions", file=sys.stderr)
        sub("captions", input=cur, words=cur_words, out=out / "5-captions.mp4", style=a.style)
        cur = out / "5-captions.mp4"
    print("== export", file=sys.stderr)
    final = out / f"{src.stem}-reel.mp4"
    sub("export", input=cur, out=final)
    sub("safe-zones", input=final, out=out / "check-safe-zones.png")
    sub("cover", input=final, out=out / "check-covers.png")
    sub("hook", input=final, words=cur_words, out=out / "check-hook.png")
    before, after = probe(src)["duration"], probe(final)["duration"]
    rep = {"final": str(final), "words": str(cur_words), "before_seconds": round(before, 2),
           "after_seconds": round(after, 2), "steps": steps, "checks": [str(out / "check-safe-zones.png"),
                                                                       str(out / "check-covers.png"),
                                                                       str(out / "check-hook.png")]}
    save_json(out / "report.json", rep)
    print("== done", file=sys.stderr)
    print(json.dumps(rep, indent=2))


# ------------------------------------------------------------------------------------------ cli
def main(argv=None):
    ap = argparse.ArgumentParser(prog="reelroom.py", description=__doc__.splitlines()[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("doctor")
    p = sp.add_parser("fetch-model")
    p.add_argument("--name", default="base.en")
    p = sp.add_parser("probe")
    p.add_argument("input")
    p = sp.add_parser("transcribe")
    p.add_argument("input")
    p.add_argument("--out")
    p.add_argument("--name", default="base.en")
    p.add_argument("--model-file")
    p = sp.add_parser("bad-takes")
    p.add_argument("words")
    p.add_argument("--media", help="the video the words came from: snaps cuts to its real pauses")
    p.add_argument("--out")
    p = sp.add_parser("apply-cuts")
    p.add_argument("input")
    p.add_argument("--cuts", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--words")
    p = sp.add_parser("cut-pauses")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    p.add_argument("--words")
    p.add_argument("--keep-before", type=float, default=0.04)
    p.add_argument("--keep-after", type=float, default=0.07)
    p.add_argument("--db", default="auto")
    p = sp.add_parser("level")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--tp", type=float, default=-1.0)
    p.add_argument("--clean", action="store_true")
    p = sp.add_parser("captions")
    p.add_argument("input")
    p.add_argument("--words", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--style", choices=("pill", "bold", "yellow"), default="pill")
    p.add_argument("--y", type=float, default=0.68)
    p.add_argument("--max-chars", type=int, default=18)
    p.add_argument("--size", type=int)
    p.add_argument("--font")
    p = sp.add_parser("music")
    p.add_argument("input")
    p.add_argument("--music", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--bed-db", type=float, default=-16.0)
    p.add_argument("--duck", type=float, default=0.05)
    p = sp.add_parser("sfx")
    p.add_argument("input")
    p.add_argument("--cues", required=True)
    p.add_argument("--out", required=True)
    p = sp.add_parser("broll")
    p.add_argument("input")
    p.add_argument("--plan", required=True)
    p.add_argument("--out", required=True)
    p = sp.add_parser("hook")
    p.add_argument("input")
    p.add_argument("--words")
    p.add_argument("--seconds", type=float, default=3.0)
    p.add_argument("--out")
    p = sp.add_parser("safe-zones")
    p.add_argument("input")
    p.add_argument("--platform", choices=tuple(UI_ZONES), default="instagram")
    p.add_argument("--every", type=float, default=2.0)
    p.add_argument("--out")
    p = sp.add_parser("cover")
    p.add_argument("input")
    p.add_argument("--at", type=float)
    p.add_argument("--title")
    p.add_argument("--font")
    p.add_argument("--out")
    p = sp.add_parser("export")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    p = sp.add_parser("voice-stats")
    p.add_argument("files", nargs="+")
    p = sp.add_parser("auto")
    p.add_argument("input")
    p.add_argument("--out-dir")
    p.add_argument("--style", choices=("pill", "bold", "yellow"), default="pill")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--name", default="base.en")
    p.add_argument("--model-file")
    p.add_argument("--no-bad-takes", action="store_true")
    p.add_argument("--no-captions", action="store_true")
    a = ap.parse_args(argv)
    {"doctor": cmd_doctor, "fetch-model": cmd_fetch_model, "probe": cmd_probe, "transcribe": cmd_transcribe,
     "bad-takes": cmd_bad_takes, "apply-cuts": cmd_apply_cuts, "cut-pauses": cmd_cut_pauses, "level": cmd_level,
     "captions": cmd_captions, "music": cmd_music, "sfx": cmd_sfx, "broll": cmd_broll, "hook": cmd_hook,
     "safe-zones": cmd_safe_zones, "cover": cmd_cover, "export": cmd_export, "voice-stats": cmd_voice_stats,
     "auto": cmd_auto}[a.cmd](a)


if __name__ == "__main__":
    main()
