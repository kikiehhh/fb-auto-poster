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


if __name__ == "__main__":
    unittest.main()
