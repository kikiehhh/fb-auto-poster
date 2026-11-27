#!/usr/bin/env python3
"""Guard: Rahasia Dunia narration is never time-stretched to fit a duration cap."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import episode


def _tone(dest: Path, seconds: float, freq: int = 220) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100:duration={seconds:.3f}",
            "-c:a", "pcm_s16le", "-ac", "2", str(dest),
        ],
        check=True,
    )


class NarrationPaceTests(unittest.TestCase):
    def test_speeds_are_natural(self) -> None:
        self.assertAlmostEqual(episode.VOICE_SPEED, 1.0)
        self.assertAlmostEqual(episode.OUTRO_SPEED, 1.0)
        self.assertGreaterEqual(episode.MAX_TOTAL, 90.0)

    def test_fit_voice_budget_does_not_speed(self) -> None:
        work = Path(tempfile.mkdtemp(prefix="pace-"))
        try:
            src = work / "vo.wav"
            dest = work / "fitted.mp3"
            _tone(src, 20.0)
            # Convert to mp3 so ffprobe + copy still work as the helper expects a media file.
            mp3 = work / "vo.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(src), "-c:a", "libmp3lame", "-q:a", "3", str(mp3),
                ],
                check=True,
            )
            out, srt = episode.fit_voice_budget(mp3, dest, "", budget=8.0)
            self.assertEqual(out, dest)
            src_dur = episode.ffprobe_duration(mp3)
            dst_dur = episode.ffprobe_duration(dest)
            self.assertAlmostEqual(src_dur, dst_dur, delta=0.15)
            self.assertGreater(dst_dur, 19.0)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_trim_part_keeps_punchline_and_ending(self) -> None:
        work = Path(tempfile.mkdtemp(prefix="pace-"))
        try:
            src = work / "fact.wav"
            dest = work / "trim.wav"
            _tone(src, 16.0)
            timeline = [
                {"start": 0.0, "end": 3.0, "text": "Kalimat pembuka.", "kind": "speech"},
                {"start": 3.2, "end": 7.0, "text": "Penjelasan panjang di tengah.", "kind": "speech"},
                {"start": 7.2, "end": 11.0, "text": "Punchline yang harus tetap ada.", "kind": "punchline"},
                {"start": 11.2, "end": 16.0, "text": "Pertanyaan penutup?", "kind": "speech"},
                {"start": 16.3, "end": 20.0, "text": "Subscribe sekarang.", "kind": "cta"},
            ]
            cues = [
                (0.0, 3.0, "A"), (3.2, 7.0, "B"), (7.2, 11.0, "C"),
                (11.2, 16.0, "D"), (16.3, 20.0, "E"),
            ]
            out, new_dur, tl, cu, delta = episode.trim_part_to_budget(
                src, dest, 0.0, 16.0, ("speech", "punchline"), 12.2, timeline, cues,
            )
            self.assertLess(new_dur, 13.0)
            self.assertGreater(new_dur, 10.0)
            self.assertLess(delta, 0)
            texts = [e.get("text") for e in tl]
            self.assertIn("Kalimat pembuka.", texts)
            self.assertIn("Punchline yang harus tetap ada.", texts)
            self.assertIn("Pertanyaan penutup?", texts)
            self.assertNotIn("Penjelasan panjang di tengah.", texts)
            self.assertIn("Subscribe sekarang.", texts)
            cta = next(e for e in tl if e.get("kind") == "cta")
            self.assertAlmostEqual(float(cta["start"]), 16.3 + delta, delta=0.08)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_hook_and_body_share_the_same_prosody(self) -> None:
        samples = [
            "Tahukah kamu, puncak tertinggi di tata surya bukan Everest?",
            "Di Mars berdiri Olympus Mons, gunung berapi perisai.",
            "Lerengnya landai, tetapi alasnya begitu luas.",
        ]
        kinds = ("hook", "speech", "cta", "outro")
        for text in samples:
            for index in (0, 1, 2):
                rates = [
                    episode.phrase_prosody({"text": text, "kind": kind}, index, [])
                    for kind in kinds
                ]
                self.assertEqual(len(set(rates)), 1, (text, index, rates))
        self.assertEqual(episode.VOICE_SPEED, 1.0)

    def test_sentence_gaps_stay_tight_and_uniform(self) -> None:
        self.assertLessEqual(episode.PERIOD_GAP, 0.30)
        self.assertLessEqual(episode.COMMA_GAP, 0.30)
        self.assertLessEqual(episode.PUNCH_PRE_GAP, 0.30)
        self.assertLessEqual(episode.OUTRO_PERIOD_GAP, 0.30)
        self.assertLessEqual(episode.OUTRO_GAP, 0.30)
        nxt = {"text": "Lanjut.", "kind": "speech"}
        period = {"text": "Kalimat selesai.", "kind": "speech"}
        hook = {"text": "Jangan skip.", "kind": "hook"}
        cta = {"text": "Kalau kamu penasaran.", "kind": "cta"}
        gap = episode._gap_after(period, nxt)
        self.assertLessEqual(gap, 0.30)
        self.assertGreaterEqual(gap, 0.15)
        self.assertEqual(episode._gap_after(hook, nxt), gap)
        self.assertEqual(episode._gap_after(cta, nxt), gap)
        comma = {"text": "seperti ini,", "kind": "speech"}
        self.assertLessEqual(episode._gap_after(comma, nxt), 0.30)

    def test_units_stay_on_sentences_not_commas(self) -> None:
        units = episode.parse_script_units(
            "Tahukah kamu, puncak tertinggi di tata surya bukan Everest? "
            "Di Mars berdiri Olympus Mons, gunung berapi perisai."
        )
        texts = [u["text"] for u in units]
        self.assertEqual(len(texts), 2)
        self.assertTrue(texts[0].endswith("?"))
        self.assertIn("bukan Everest", texts[0])
        self.assertIn("Olympus Mons", texts[1])

    def test_prosody_follows_content_not_hook_kind(self) -> None:
        q = "Tahukah kamu, puncak tertinggi di tata surya bukan Everest?"
        p = "Gunung tertinggi yang kita kenal, justru tumbuh di dunia yang sekarang sunyi."
        e = "Mars tidak punya lempeng tektonik seperti Bumi."
        self.assertEqual(episode.phrase_role({"text": q, "kind": "hook"}), "question")
        self.assertEqual(episode.phrase_role({"text": q, "kind": "speech"}), "question")
        self.assertEqual(
            episode.phrase_prosody({"text": q, "kind": "hook"}, 0, []),
            episode.phrase_prosody({"text": q, "kind": "speech"}, 0, []),
        )
        self.assertEqual(episode.phrase_role({"text": p, "kind": "punchline"}), "punchline")
        self.assertEqual(episode.phrase_role({"text": e, "kind": "speech"}), "explain")
        # Edge fallback: questions slightly brighter than calm explanations.
        q_rate, q_pitch = episode.phrase_prosody({"text": q, "kind": "speech"}, 0, [])
        e_rate, e_pitch = episode.phrase_prosody({"text": e, "kind": "speech"}, 1, [])
        def hz(s):
            return int(str(s).replace("Hz", "").replace("hz", "").replace("+", "").strip() or 0)
        self.assertGreater(hz(q_pitch), hz(e_pitch))

    def test_spoken_polish_keeps_numbers(self) -> None:
        src = "Jika tingginya sekitar dua puluh dua kilometer, tetapi itu hampir tiga kali Everest."
        out = episode.to_spoken_indonesian(src, use_llm=False)
        self.assertIn("Kalau", out)
        self.assertIn("tapi", out)
        self.assertIn("dua puluh dua", out)
        self.assertTrue(episode._spoken_is_faithful(src, out))
        self.assertFalse(episode._spoken_is_faithful(src, "Tingginya lima kilometer."))



if __name__ == "__main__":
    unittest.main()
