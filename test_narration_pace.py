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
        # Shorts slow slightly via per-take tempo, not a global squeeze.
        self.assertGreaterEqual(episode.SHORTS_SPEAKING_TEMPO, 0.85)
        self.assertLessEqual(episode.SHORTS_SPEAKING_TEMPO, 0.95)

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
        hook = {"text": "Tahukah kamu.", "kind": "hook"}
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

    def test_clause_split_skips_short_lists(self) -> None:
        # Owner example: "aku, anak, kecil" must stay one flowing phrase.
        units = episode.parse_script_units("Aku, anak, kecil.")
        self.assertEqual(len(units), 1)
        self.assertEqual(episode.prepare_tts_text(units[0]["text"]), "Aku anak kecil.")
        # Real clause / afterthought commas may become short takes.
        units = episode.parse_script_units(
            "Di Mars berdiri Olympus Mons, gunung berapi perisai yang tingginya "
            "sekitar dua puluh dua kilometer, hampir tiga kali Everest."
        )
        texts = [u["text"] for u in units]
        self.assertEqual(len(texts), 3)
        self.assertTrue(texts[0].startswith("Di Mars"))
        self.assertTrue(texts[1].lower().startswith("gunung berapi"))
        self.assertTrue(texts[2].lower().startswith("hampir"))
        # Punchlines stay one thought even with a mid comma.
        units = episode.parse_script_units(
            "[[Gunung tertinggi yang kita kenal, justru tumbuh di dunia yang sekarang sunyi.]]"
        )
        self.assertEqual(len(units), 1)
        self.assertEqual(units[0]["kind"], "punchline")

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
        # Gemini delivery style is identical for every take (no actor drift).
        self.assertEqual(
            episode.delivery_style([{"text": q, "kind": "hook"}]),
            episode.delivery_style([{"text": e, "kind": "speech"}]),
        )
        self.assertEqual(
            episode.delivery_style([{"text": p, "kind": "punchline"}]),
            episode.delivery_style([{"text": q, "kind": "speech"}]),
        )
        # pace='shorts' (Rosa default, ZxeGzTVE4Bo) asks for a slightly slower read.
        shorts = episode.delivery_style([{"text": e, "kind": "speech"}], pace="shorts")
        normal = episode.delivery_style([{"text": e, "kind": "speech"}], pace="normal")
        self.assertEqual(normal, episode.NARRATION_STYLE)
        self.assertIn("twelve percent slower", shorts)
        self.assertNotIn("twelve percent slower", normal)
        self.assertIn("Do not add pauses", shorts)
        self.assertTrue(shorts.startswith(episode.NARRATION_STYLE))
        self.assertEqual(episode.ROSA_PACE, "shorts")
        self.assertEqual(
            episode.delivery_style([{"text": e, "kind": "speech"}], pace=episode.ROSA_PACE),
            shorts,
        )

    def test_spoken_polish_keeps_numbers(self) -> None:
        src = "Jika tingginya sekitar dua puluh dua kilometer, tetapi itu hampir tiga kali Everest."
        out = episode.to_spoken_indonesian(src, use_llm=False)
        self.assertIn("Kalau", out)
        self.assertIn("tapi", out)
        self.assertIn("dua puluh dua", out)
        self.assertTrue(episode._spoken_is_faithful(src, out))
        self.assertFalse(episode._spoken_is_faithful(src, "Tingginya lima kilometer."))

    def test_prepare_tts_text_drops_mid_phrase_commas(self) -> None:
        self.assertEqual(
            episode.prepare_tts_text("Aku, anak, kecil."),
            "Aku anak kecil.",
        )
        self.assertEqual(
            episode.prepare_tts_text(
                "Tahukah kamu, puncak tertinggi di tata surya bukan Everest?"
            ),
            "Tahukah kamu puncak tertinggi di tata surya bukan Everest?",
        )
        # Decimal commas stay; clause commas go. Newlines collapse.
        self.assertEqual(
            episode.prepare_tts_text("Suhunya 1,5 derajat, tapi dingin.\nLanjut."),
            "Suhunya 1,5 derajat tapi dingin. Lanjut.",
        )
        self.assertIn("?", episode.prepare_tts_text("Kalau di Bumi, kira-kira berapa lama?"))

    def test_plan_internal_gaps_keeps_only_sentence_breaks(self) -> None:
        # A single sentence: every mid pause is intra-phrase and must shrink.
        edits = episode.plan_internal_gap_edits(
            [(1.0, 1.36), (2.0, 2.20)], duration=4.0, sentence_breaks=0,
        )
        self.assertTrue(edits)
        self.assertTrue(all(new <= 0.08 + 1e-9 for _, _, new in edits))
        # Two sentences: the longest pause may remain (capped), the comma-pause shrinks.
        edits = episode.plan_internal_gap_edits(
            [(1.0, 1.30), (3.0, 3.55)], duration=6.0, sentence_breaks=1,
        )
        by_start = {round(st, 2): new for st, _, new in edits}
        self.assertAlmostEqual(by_start[1.0], 0.08, places=2)
        self.assertAlmostEqual(by_start[3.0], 0.26, places=2)

    def test_tighten_removes_mid_phrase_silence(self) -> None:
        import tempfile, subprocess
        from pathlib import Path
        work = Path(tempfile.mkdtemp(prefix="gap_"))
        src = work / "in.wav"
        # 0.6s tone, 0.35s silence, 0.6s tone — a mid-phrase TTS pause.
        subprocess.check_call([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=180:sample_rate=44100:duration=0.6",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-f", "lavfi", "-i", "sine=frequency=180:sample_rate=44100:duration=0.6",
            "-filter_complex",
            "[1]atrim=0:0.35,aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=mono[s];"
            "[0][s][2]concat=n=3:v=0:a=1[a]",
            "-map", "[a]", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "1",
            str(src),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        dest = work / "out.wav"
        runs = episode.detect_low_energy_silences(src)
        self.assertTrue(any((en - st) >= 0.25 for st, en in runs), runs)
        episode.tighten_internal_gaps(src, dest, max_gap=0.26, min_keep=0.03, sentence_breaks=0)
        in_d = episode.ffprobe_duration(src)
        out_d = episode.ffprobe_duration(dest)
        self.assertGreater(in_d, 1.4)
        self.assertLess(out_d, in_d - 0.15)
        import shutil
        shutil.rmtree(work, ignore_errors=True)

    def test_trim_take_edges_drops_leading_and_trailing_silence(self) -> None:
        import tempfile, subprocess, shutil
        from pathlib import Path
        work = Path(tempfile.mkdtemp(prefix="edge_"))
        src = work / "in.wav"
        dest = work / "out.wav"
        # 0.40s silence, 0.60s tone, 0.40s silence — Gemini padding around a take.
        subprocess.check_call([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-f", "lavfi", "-i", "sine=frequency=180:sample_rate=44100:duration=0.6",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-filter_complex",
            "[0]atrim=0:0.40,aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=mono[a];"
            "[1]aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=mono[b];"
            "[2]atrim=0:0.40,aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=mono[c];"
            "[a][b][c]concat=n=3:v=0:a=1[out]",
            "-map", "[out]", "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "1",
            str(src),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        head, tail = episode.trim_take_edges(src, dest)
        self.assertGreater(head, 0.25)
        self.assertGreater(tail, 0.25)
        in_d = episode.ffprobe_duration(src)
        out_d = episode.ffprobe_duration(dest)
        self.assertGreater(in_d, 1.3)
        self.assertLess(out_d, 0.85)
        self.assertGreater(out_d, 0.55)
        shutil.rmtree(work, ignore_errors=True)

    def test_normalize_take_loudness_levels_a_quiet_clip(self) -> None:
        import tempfile, subprocess, shutil, array, math
        from pathlib import Path
        work = Path(tempfile.mkdtemp(prefix="loud_"))
        src = work / "in.wav"
        dest = work / "out.wav"
        subprocess.check_call([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=180:sample_rate=44100:duration=0.8",
            "-af", "volume=-20dB",
            "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "1",
            str(src),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        episode.normalize_take_loudness(src, dest)
        self.assertTrue(dest.is_file() and dest.stat().st_size > 1000)

        def rms(path: Path) -> float:
            raw = subprocess.check_output([
                "ffmpeg", "-i", str(path), "-ac", "1", "-ar", "16000",
                "-f", "s16le", "pipe:1",
            ], stderr=subprocess.DEVNULL)
            samples = array.array("h")
            samples.frombytes(raw)
            acc = sum((s / 32768.0) ** 2 for s in samples) / max(1, len(samples))
            return math.sqrt(acc)

        self.assertGreater(rms(dest), rms(src) * 1.5)
        shutil.rmtree(work, ignore_errors=True)

    def test_tts_refuses_edge_fallback_by_default(self) -> None:
        import os, tempfile
        from pathlib import Path
        from unittest.mock import patch
        episode.reset_narration_engine()
        os.environ.pop("ROSA_ALLOW_EDGE_TTS", None)
        work = Path(tempfile.mkdtemp(prefix="tts_fb_"))
        mp3 = work / "a.mp3"
        srt = work / "a.srt"
        with patch.object(episode, "_gemini_tts_to", side_effect=RuntimeError("HTTP 429")):
            with self.assertRaises(RuntimeError) as ctx:
                episode._tts_to("Halo dunia.", "id-ID-ArdiNeural", mp3, srt)
        self.assertIn("delaying episode", str(ctx.exception))
        self.assertIsNone(episode.NARRATION_ENGINE)
        episode.reset_narration_engine()
        episode.NARRATION_ENGINE = "gemini"
        with patch.object(episode, "_gemini_tts_to", side_effect=RuntimeError("HTTP 429")):
            with patch.dict(os.environ, {"ROSA_ALLOW_EDGE_TTS": "1"}):
                with self.assertRaises(RuntimeError) as ctx:
                    episode._tts_to("Halo dunia.", "id-ID-ArdiNeural", mp3, srt)
        self.assertIn("delaying episode", str(ctx.exception))
        episode.reset_narration_engine()


class CanonicalRosaVoiceTests(unittest.TestCase):
    """Lock the ZxeGzTVE4Bo Short voice so later edits cannot silently drift."""

    def test_gemini_charon_and_model(self) -> None:
        self.assertEqual(episode.GEMINI_TTS_VOICE, "Charon")
        self.assertEqual(episode.GEMINI_TTS_MODELS[0], "gemini-3.8-flash-lite-tts")
        self.assertAlmostEqual(episode.SHORTS_SPEAKING_TEMPO, 0.92)
        self.assertEqual(episode.ROSA_PACE, "shorts")
        self.assertAlmostEqual(episode.VOICE_SPEED, 1.0)
        self.assertAlmostEqual(episode.OUTRO_SPEED, 1.0)

    def test_style_prompt_matches_the_posted_short(self) -> None:
        style = episode.delivery_style([{"text": "Fakta.", "kind": "speech"}], pace="shorts")
        self.assertIn("same warm Indonesian male narrator in every line", style)
        self.assertIn("twelve percent slower", style)
        self.assertIn("do not pause between words or at commas", style.lower())

    def test_gemini_fx_matches_the_posted_short(self) -> None:
        self.assertIn("highpass=f=70", episode.GEMINI_FX)
        self.assertIn("lowpass=f=12000", episode.GEMINI_FX)
        self.assertIn("acompressor=threshold=-22dB:ratio=2.2:attack=15:release=180:makeup=1.5", episode.GEMINI_FX)
        self.assertIn("aecho=0.92:0.88:35:0.07", episode.GEMINI_FX)
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11", episode.GEMINI_FX)

    def test_edge_fallback_stays_close_to_charon(self) -> None:
        # v1 Ardi -13%/-10Hz with FACT_FX, the logged Edge params on ZxeGzTVE4Bo.
        self.assertEqual(episode.NARRATOR_CANDIDATE, "v1")
        self.assertEqual(episode.NARRATOR_VOICE, "id-ID-ArdiNeural")
        self.assertEqual(episode.TTS_RATE, "-13%")
        self.assertEqual(episode.TTS_PITCH, "-10Hz")
        self.assertEqual(episode.VOICE_CANDIDATES["v1"]["voice"], "id-ID-ArdiNeural")
        self.assertEqual(episode.FALLBACK_VOICE, "id-ID-GadisNeural")
        self.assertIn("highpass=f=80", episode.FACT_FX)
        self.assertIn("aecho=0.9:0.85:40:0.08", episode.FACT_FX)


if __name__ == "__main__":
    unittest.main()
