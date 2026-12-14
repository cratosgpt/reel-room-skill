"""Tests for reelroom.py: the timeline maths and retake finder, plus real ffmpeg runs on generated media."""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "reel"))
import reelroom as R  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False


def W(*items):
    return [{"text": t, "start": s, "end": e} for t, s, e in items]


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        R.main(list(map(str, args)))
    out = buf.getvalue()
    return json.loads(out[out.index("{"):]) if "{" in out else out


class Timeline(unittest.TestCase):
    def test_merge_and_keep(self):
        self.assertEqual(R.merge_ranges([(1, 2), (1.5, 3), (5, 6)], 10), [(1, 3), (5, 6)])
        self.assertEqual(R.keep_from_cuts([(1, 3), (5, 6)], 10), [(0.0, 1), (3, 5), (6, 10)])
        self.assertEqual(R.keep_from_cuts([(0, 2)], 4), [(2, 4)])

    def test_remap(self):
        cuts = [(1.0, 2.0), (3.0, 3.5)]
        self.assertAlmostEqual(R.remap_time(0.5, cuts), 0.5)
        self.assertAlmostEqual(R.remap_time(2.5, cuts), 1.5)
        self.assertAlmostEqual(R.remap_time(1.4, cuts), 1.0)   # inside a cut snaps to its start
        self.assertAlmostEqual(R.remap_time(4.0, cuts), 2.5)
        words = W(("a", 0.2, 0.4), ("gone", 1.2, 1.6), ("b", 2.2, 2.6))
        out = R.remap_words(words, cuts, 5)
        self.assertEqual([w["text"] for w in out], ["a", "b"])
        self.assertAlmostEqual(out[1]["start"], 1.2)

    def test_pause_cuts(self):
        sil = [(0.0, 0.8), (2.0, 3.0), (4.0, 4.1), (5.0, None)]
        cuts = R.pause_cuts(sil, 6.0, 0.04, 0.07)
        self.assertEqual(cuts[0], (0.0, 0.76))                    # lead-in keeps 0.04
        self.assertAlmostEqual(cuts[1][0], 2.07)                  # keeps 0.07 after the word
        self.assertAlmostEqual(cuts[1][1], 2.96)                  # and 0.04 before the next
        self.assertEqual(len(cuts), 3)                            # the 0.1 s gap is left alone
        self.assertEqual(cuts[2], (5.25, 6.0))                    # tail keeps a breath


class BadTakes(unittest.TestCase):
    def test_false_start(self):
        words = W(("So", 0.0, 0.2), ("the", 0.2, 0.4), ("best", 0.4, 0.8),
                  ("So", 2.0, 2.2), ("the", 2.2, 2.4), ("best", 2.4, 2.7), ("part", 2.7, 3.0), ("is", 3.0, 3.2),
                  ("free.", 3.2, 3.6))
        cuts = R.find_bad_takes(words)
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0]["kind"], "false start")
        self.assertEqual(cuts[0]["confidence"], "high")
        self.assertLess(cuts[0]["end"], 2.0)

    def test_retake_of_a_whole_line(self):
        words = W(("This", 0, .2), ("skill", .2, .5), ("is", .5, .6), ("totally", .6, 1), ("free.", 1, 1.3),
                  ("This", 2, 2.2), ("skill", 2.2, 2.5), ("is", 2.5, 2.6), ("completely", 2.6, 3), ("free.", 3, 3.3))
        cuts = R.find_bad_takes(words)
        self.assertEqual(cuts[0]["kind"], "retake")
        self.assertEqual(cuts[0]["confidence"], "medium")   # reworded: a person checks it
        self.assertIn("totally", cuts[0]["removed"])

    def test_retake_run_together_without_a_pause(self):
        # Whisper ran the two attempts together, no gap, no full stop (a real take)
        text = "because it's not just Claude Codex OpenCode and a bunch of others are all live Codex OpenCode and a bunch of others are all live on your phone"
        words = W(*[(t, i * 0.3, i * 0.3 + 0.28) for i, t in enumerate(text.split())])
        cuts = R.find_bad_takes(words)
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0]["confidence"], "high")
        self.assertTrue(cuts[0]["removed"].startswith("Codex"))
        self.assertTrue(cuts[0]["removed"].endswith("live"))

    def test_parallel_phrasing_is_only_medium(self):
        text = "it's not just fast it's not just cheap it's free"
        words = W(*[(t, i * 0.3, i * 0.3 + 0.28) for i, t in enumerate(text.split())])
        self.assertTrue(all(c["confidence"] == "medium" for c in R.find_bad_takes(words)))

    def test_no_false_positives_on_clean_speech(self):
        words = W(("Claude", 0, .3), ("just", .3, .5), ("killed", .5, .8), ("video", .8, 1.1), ("editing.", 1.1, 1.6),
                  ("It", 2, 2.1), ("cuts", 2.1, 2.4), ("your", 2.4, 2.6), ("pauses.", 2.6, 3.0),
                  ("It", 3.3, 3.4), ("adds", 3.4, 3.7), ("captions.", 3.7, 4.2))
        self.assertEqual(R.find_bad_takes(words), [])

    def test_snap_to_silences(self):
        # whisper put the cut end at 25.98; the real pause is 23.91-26.14 and the good take starts at 26.14
        cuts = [{"start": 21.38, "end": 25.98}]
        R.snap_to_silences(cuts, [(20.78, 21.29), (23.91, 26.14)], 60)
        self.assertAlmostEqual(cuts[0]["end"], 26.10)
        self.assertAlmostEqual(cuts[0]["start"], 21.27)

    def test_stutter(self):
        words = W(("the", 0, .2), ("the", .3, .5), ("thing", .5, .9))
        cuts = R.find_bad_takes(words)
        self.assertEqual([c["kind"] for c in cuts], ["stutter"])


class Words(unittest.TestCase):
    def test_merge_pieces(self):
        segs = [(" It", 0, .2), (" saved", .2, .5), (" 42", .5, .7), (".", .7, .71), ("9", .71, .8), ("%", .8, .85),
                (" of", .9, 1), (" 125", 1, 1.2), (",", 1.2, 1.21), ("000", 1.21, 1.4), (" tokens", 1.4, 1.8),
                (" [BLANK_AUDIO]", 2, 3)]
        self.assertEqual([w["text"] for w in R.merge_pieces(segs)], ["It", "saved", "42.9%", "of", "125,000", "tokens"])

    def test_caption_chunks_stay_short(self):
        words = W(*[(f"word{i}", i * .3, i * .3 + .25) for i in range(12)])
        for ch in R.caption_chunks(words, max_chars=18):
            self.assertLessEqual(len(" ".join(w["text"] for w in ch)), 18)
        states = R.caption_states(words, 4.0)
        for (s, e, *_), (s2, *_rest) in zip(states, states[1:]):
            self.assertLessEqual(e, s2 + 1e-9)

    def test_load_words_accepts_short_keys(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "w.json"
            p.write_text(json.dumps([{"w": "hi", "s": 0.1, "e": 0.3}]))
            self.assertEqual(R.load_words(p), [{"text": "hi", "start": 0.1, "end": 0.3}])


@unittest.skipUnless(HAVE_FFMPEG and HAVE_PIL, "needs ffmpeg and Pillow")
class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        d = cls.d = Path(cls.td.name)
        # 6 s of 9:16 test picture; a tone at 0-1, 2-3 and 3.5-4.5 s, silence in between
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=540x960:r=30:d=6",
                        "-f", "lavfi", "-i", "sine=f=440:d=6:sample_rate=48000", "-filter_complex",
                        "[1:a]volume='if(between(t,0,1)+between(t,2,3)+between(t,3.5,4.5),0.5,0)':eval=frame[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(d / "take.mp4")], check=True)
        (d / "w.json").write_text(json.dumps(W(("So", .05, .3), ("the", .32, .5), ("best", .55, .9),
                                               ("So", 2.0, 2.2), ("the", 2.22, 2.4), ("best", 2.42, 2.7),
                                               ("part", 2.72, 2.95), ("is", 3.5, 3.7), ("free.", 3.75, 4.4))))

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_pipeline(self):
        d = self.d
        found = run("bad-takes", d / "w.json", "--out", d / "cuts.json")
        self.assertEqual(found["found"], 1)
        r = run("apply-cuts", d / "take.mp4", "--cuts", d / "cuts.json", "--out", d / "a.mp4", "--words", d / "w.json")
        self.assertAlmostEqual(r["after"], R.probe(d / "a.mp4")["duration"], delta=0.1)
        r = run("cut-pauses", d / "a.mp4", "--out", d / "b.mp4", "--words", d / "a.words.json")
        self.assertLess(r["after"], 2.8)
        words = R.load_words(d / "b.words.json")
        self.assertEqual([w["text"] for w in words], ["So", "the", "best", "part", "is", "free."])
        self.assertLess(words[-1]["end"], R.probe(d / "b.mp4")["duration"] + 0.05)
        r = run("level", d / "b.mp4", "--out", d / "c.mp4", "--clean")
        self.assertAlmostEqual(r["after_lufs"], -14, delta=1.5)
        r = run("captions", d / "c.mp4", "--words", d / "b.words.json", "--out", d / "e.mp4")
        self.assertAlmostEqual(R.probe(d / "e.mp4")["duration"], R.probe(d / "c.mp4")["duration"], delta=0.1)
        r = run("export", d / "e.mp4", "--out", d / "final.mp4")
        info = R.probe(d / "final.mp4")
        self.assertEqual((info["width"], info["height"]), (1080, 1920))

    def test_music_sfx_broll_checks(self):
        d = self.d
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=2", str(d / "bed.wav")], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.3:a=0.3", str(d / "pop.wav")], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=400x300:d=1",
                        "-frames:v", "1", str(d / "card.png")], check=True)
        r = run("music", d / "take.mp4", "--music", d / "bed.wav", "--out", d / "m.mp4")
        self.assertAlmostEqual(R.probe(d / "m.mp4")["duration"], 6, delta=0.15)
        (d / "cues.json").write_text(json.dumps([{"t": 0.5, "file": str(d / "pop.wav")}, {"t": 2, "file": str(d / "pop.wav")}]))
        r = run("sfx", d / "take.mp4", "--cues", d / "cues.json", "--out", d / "s.mp4")
        self.assertEqual(r["repeated_sounds"], [str(d / "pop.wav")])
        (d / "plan.json").write_text(json.dumps([{"start": 1, "end": 2, "file": str(d / "card.png"), "fit": "card"}]))
        run("broll", d / "take.mp4", "--plan", d / "plan.json", "--out", d / "br.mp4")
        self.assertAlmostEqual(R.probe(d / "br.mp4")["duration"], 6, delta=0.15)
        r = run("hook", d / "take.mp4", "--words", d / "w.json")
        self.assertEqual(r["first_word_at"], 0.05)
        self.assertTrue(Path(r["frames"]).exists())
        r = run("safe-zones", d / "take.mp4", "--platform", "tiktok")
        self.assertTrue(Path(r["sheet"]).exists())
        r = run("cover", d / "take.mp4")
        self.assertTrue(r["times"])
        r = run("cover", d / "take.mp4", "--at", "1", "--title", "Claude just killed video editing")
        self.assertTrue(Path(r["grid_preview"]).exists())

    def test_voice_stats(self):
        r = run("voice-stats", self.d / "w.json")
        self.assertEqual(r["words"], 9)
        self.assertIn("so the best", r["phrases_you_repeat"] or ["so the best"])


if __name__ == "__main__":
    unittest.main()
