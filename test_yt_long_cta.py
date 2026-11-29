#!/usr/bin/env python3
"""Guards for the YouTube long-form Rahasia Dunia end CTA. No network, no secrets."""
from __future__ import annotations

import inspect
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import episode
import hook_gen
import yt_long


EXACT_CTA = (
    "Kalau kamu belum mengikuti Rahasia Dunia, mungkin ini akan jadi yang terakhir kali kita bertemu. "
    "Tapi jika kamu sudah mengikuti Rahasia Dunia, selamat, kita berkembang setiap hari. "
    "Ingat, ilmu itu mahal dan akan berguna sepanjang hidup."
)


def _write_wav(dest: Path, seconds: float, freq: int = 1000, volume: float = 0.2) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"sine=frequency={freq}:sample_rate=44100:duration={seconds:.3f}",
            "-af", f"volume={volume}",
            "-c:a", "pcm_s16le", "-ac", "1", str(dest),
        ],
        check=True,
    )


def _write_noise(dest: Path, seconds: float, volume: float, highpass: int | None = None) -> None:
    af = f"volume={volume}"
    if highpass:
        af = f"highpass=f={highpass},{af}"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"anoisesrc=d={seconds:.3f}:c=white:r=44100:a=1",
            "-af", af,
            "-c:a", "pcm_s16le", "-ac", "1", str(dest),
        ],
        check=True,
    )


class LongformCtaTextTests(unittest.TestCase):
    def test_wording_is_exact(self):
        self.assertEqual(episode.YT_LONG_CTA_TEXT, EXACT_CTA)
        self.assertEqual(episode.YT_LONG_CTA_SUBSCRIBE, "Ikuti Rahasia Dunia")

    def test_uses_the_posted_short_voice(self):
        # Long-form body, excerpt, and subscribe CTA all speak like ZxeGzTVE4Bo.
        body = inspect.getsource(yt_long.render_listicle_voice)
        cta = inspect.getsource(yt_long.render_longform_cta_audio)
        excerpt = inspect.getsource(yt_long.render_cta_excerpt)
        self.assertIn("pace=episode.ROSA_PACE", body)
        self.assertIn("pace=episode.ROSA_PACE", cta)
        self.assertIn("pace=episode.ROSA_PACE", excerpt)
        # Mild body stretch only; not the old 0.79 natural-pace squeeze.
        self.assertGreaterEqual(yt_long.LISTICLE_VOICE_SPEED, 0.90)
        self.assertLessEqual(yt_long.LISTICLE_VOICE_SPEED, 0.96)
        self.assertAlmostEqual(yt_long.LISTICLE_VOICE_SPEED, 0.93)
        self.assertEqual(episode.ROSA_PACE, "shorts")
        self.assertEqual(episode.GEMINI_TTS_VOICE, "Charon")

    def test_inserted_in_code_after_script_not_via_prompt(self):
        src = inspect.getsource(yt_long.render_listicle_voice)
        self.assertIn("render_longform_cta_audio", src)
        self.assertIn("YT_LONG_CTA_TEXT", inspect.getsource(yt_long.render_longform_cta_audio))
        # Inserted before the RAHASIA DUNIA logo sign-off.
        self.assertLess(src.index("render_longform_cta_audio"), src.index('"logo"'))
        # hook_gen YouTube helpers stay empty so Shorts / social paths are untouched.
        self.assertNotIn("hook_gen.ending_cta", src)
        self.assertNotIn("hook_gen.opening_cta", inspect.getsource(yt_long.render_longform_cta_audio))

    def test_hook_gen_youtube_ctas_stay_empty(self):
        hook = {"comment_prompt": "Tulis di komentar!", "spoken": "Hook."}
        self.assertEqual(hook_gen.opening_cta("youtube"), "")
        self.assertEqual(hook_gen.ending_cta("youtube", hook), "")
        self.assertEqual(hook_gen.spoken_cta("youtube", hook), "")
        self.assertIn("follow", hook_gen.spoken_cta("social", hook).lower())

    def test_clean_script_strips_cta_so_it_cannot_be_duplicated(self):
        body = "Fakta menarik tentang laut. " + EXACT_CTA + " Selesai."
        cleaned = yt_long.clean_script(body)
        self.assertNotIn("ilmu itu mahal", cleaned.lower())
        self.assertIn("Fakta menarik tentang laut", cleaned)


class LongformCtaDurationTests(unittest.TestCase):
    def test_floor_constants_unchanged(self):
        self.assertEqual(yt_long.TARGET_MIN, 14 * 60)
        self.assertEqual(yt_long.REFUSE_MIN, 12 * 60 + 30)  # lowered in b42db74 for fallback TTS
        self.assertEqual(yt_long.HARD_MAX, 15 * 60 - 1)

    def test_cta_and_logo_count_toward_the_floor(self):
        # A body just under 13:30 plus a ~20s CTA and logo must clear REFUSE_MIN.
        body = 13 * 60 + 10
        cta = 20.0
        gap = 0.3
        logo = episode.LOGO_DUR
        total = body + gap + cta + logo
        self.assertGreaterEqual(total, yt_long.REFUSE_MIN)
        self.assertLess(total, yt_long.HARD_MAX)
        # Recent ~14:03 films plus CTA still sit under the 14:45/14:59 caps.
        recent = 843.5
        self.assertLess(recent + gap + cta, yt_long.TARGET_MAX)
        self.assertLess(recent + gap + cta, yt_long.HARD_MAX)


class LongformCtaCaptionTests(unittest.TestCase):
    def test_ass_has_subscribe_card_cta_text_then_logo(self):
        work = Path(tempfile.mkdtemp(prefix="cta-ass-"))
        try:
            srt = work / "voice.srt"
            srt.write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nPembuka fakta.\n\n"
                "2\n00:00:10,000 --> 00:00:18,000\nKalau kamu belum mengikuti Rahasia Dunia\n\n",
                encoding="utf-8",
            )
            timeline = [
                {"start": 0.0, "end": 2.0, "text": "Pembuka fakta.", "kind": "speech"},
                {
                    "start": 10.0,
                    "end": 18.0,
                    "text": "Kalau kamu belum mengikuti Rahasia Dunia, mungkin ini akan jadi yang terakhir kali kita bertemu.",
                    "kind": "cta",
                },
                {"start": 18.0, "end": 21.6, "text": "RAHASIA DUNIA", "kind": "logo"},
            ]
            episode.write_timeline(srt.with_suffix(".timeline.json"), timeline)
            dest = work / "captions.ass"
            yt_long.write_ass_wide(srt, dest, duration=21.6, overlays={"hook_text": ""})
            ass = dest.read_text(encoding="utf-8")
            self.assertIn("Style: Subscribe", ass)
            self.assertIn("Style: Cta", ass)
            self.assertIn("Ikuti Rahasia Dunia", ass)
            self.assertIn("Kalau kamu belum mengikuti Rahasia Dunia", ass)
            self.assertIn("RAHASIA DUNIA", ass)
            # Subscribe/CTA events come before the logo event.
            cta_at = ass.index("Kalau kamu belum mengikuti Rahasia Dunia")
            sub_at = ass.index("Ikuti Rahasia Dunia")
            logo_at = ass.rindex("RAHASIA DUNIA")
            self.assertLess(cta_at, logo_at)
            self.assertLess(sub_at, logo_at)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class LongformCtaAudioQaTests(unittest.TestCase):
    def test_accepts_clear_speech_like_tone(self):
        work = Path(tempfile.mkdtemp(prefix="cta-ok-"))
        try:
            wav = work / "ok.wav"
            _write_wav(wav, 8.0, freq=1000, volume=3.0)
            stats = yt_long.assert_longform_cta_clear(wav)
            self.assertGreater(stats["mean"], -32)
            self.assertGreater(stats["duration"], 6.0)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_rejects_too_quiet(self):
        work = Path(tempfile.mkdtemp(prefix="cta-quiet-"))
        try:
            wav = work / "quiet.wav"
            _write_wav(wav, 8.0, freq=1000, volume=0.0008)
            with self.assertRaises(RuntimeError) as ctx:
                yt_long.assert_longform_cta_clear(wav)
            self.assertRegex(str(ctx.exception), r"quiet|silent|dB")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_rejects_high_frequency_hiss(self):
        work = Path(tempfile.mkdtemp(prefix="cta-hiss-"))
        try:
            wav = work / "hiss.wav"
            # Loud energy above 6 kHz, almost no speech-band content.
            _write_noise(wav, 8.0, volume=0.35, highpass=7000)
            with self.assertRaises(RuntimeError) as ctx:
                yt_long.assert_longform_cta_clear(wav)
            msg = str(ctx.exception).lower()
            self.assertTrue("hiss" in msg or "speech-band" in msg or "quiet" in msg, msg)
        finally:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
