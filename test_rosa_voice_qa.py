import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import episode
import hook_gen
import post_one
import rosa_voice_qa as qa


class Words(unittest.TestCase):
    def test_words_names_numbers_negation_and_truncation(self):
        self.assertTrue(qa.same_words("Palung Mariana sekitar 11 km.", "Palung Mariana sekitar sebelas kilometer"))
        self.assertTrue(qa.same_words("10.935 meter, 1,5 km", "sepuluh ribu sembilan ratus tiga puluh lima meter satu koma lima kilometer"))
        for bad in ("Puncaknya di bawah permukaan", "Palung Marina tidak sedalam Everest",
                    "Palung Mariana sedalam Everest", "Palung Mariana tidak sedalam [tidak jelas]"):
            self.assertFalse(qa.same_words("Palung Mariana tidak sedalam Everest.", bad))

    def test_transcription_request_is_blind(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "take.wav"
            audio.write_bytes(b"x" * 1600)
            def receive(req, **kwargs):
                self.assertIn("inline_data", req.data.decode())
                self.assertNotIn("JANGAN_BERIKAN_NASKAH", req.data.decode())
                self.assertNotIn("fake-key", req.full_url)
                return io.BytesIO(json.dumps({"candidates":[{
                    "finishReason":"STOP", "content":{"parts":[{"text":"kata lain"}]}
                }]}).encode())
            with patch.object(qa.urllib.request, "urlopen", side_effect=receive):
                self.assertFalse(qa.verify(audio, "JANGAN_BERIKAN_NASKAH", ["fake-key"]))

    def test_mariana_hook_is_hypothetical_even_when_model_available(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hook_gen, "llm_hook_text") as model:
            hook = hook_gen.generate_hook({"id":"ocean-palung-mariana"}, history_path=Path(tmp)/"hooks.json", record=False)
            model.assert_not_called()
            self.assertTrue(hook["spoken"].startswith("Kalau Everest diletakkan"))
            self.assertIn("TINGGI EVEREST", hook["screen"])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class ProductionNarration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        synth = patch.dict(os.environ, {"ROSA_ALLOW_EDGE_TTS":"1", "ROSA_TTS_GROUP_CHARS":"1200",
                                      "ROSA_TTS_CACHE":str(self.base/"cache"),
                                      "ROSA_GEMINI_TTS_MODEL":"wrong-model"})
        synth.start()
        self.addCleanup(synth.stop)
        self.fixture = self.base / "audio.wav"
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=1.1","-y",str(self.fixture)],check=True)
        self.addCleanup(episode.reset_narration_engine)

    def fake_tts(self, text, dest, style, voice):
        self.assertEqual(voice, "Charon")
        episode.NARRATION_MODEL = episode.ROSA_SHORT_TTS_MODEL
        shutil.copyfile(self.fixture, dest)

    def test_actual_phrase_path_no_grouping_exact_captions_and_same_voice(self):
        text = "Tidak ada matahari. Palung Mariana sangat dalam."
        def valid(wav, expected, keys):
            self.assertGreater(wav.stat().st_size, 1000)
            return True
        with patch.object(episode, "_gemini_tts_to", side_effect=self.fake_tts) as tts, \
             patch.object(qa, "verify", side_effect=valid) as asr:
            episode.reset_narration_engine()
            with episode.strict_rosa_short_voice():
                wav, srt, dur, timeline = episode.render_script_with_pauses(text, "id-ID-ArdiNeural", self.base, "take")
                self.assertEqual([x["text"] for x in timeline], ["Tidak ada matahari.", "Palung Mariana sangat dalam."])
                self.assertIn("palung", qa.tokens(srt))
                self.assertIn("mariana", qa.tokens(srt))
                self.assertTrue(wav.is_file())
                self.assertGreater(dur, 2)
            self.assertEqual(tts.call_count, 2)
            self.assertEqual(asr.call_count, 2)

    def test_actual_assemble_holds_wrong_word_before_visual_work(self):
        flags = []
        def wrong(wav, expected, keys):
            flags.append(expected)
            return False
        with patch.object(episode, "_gemini_tts_to", side_effect=self.fake_tts), \
             patch.object(qa, "verify", side_effect=wrong), \
             patch.object(hook_gen, "generate_hook", return_value={"spoken":"Ini hook yang disetujui."}), \
             patch.object(episode, "to_spoken_indonesian") as rewriter:
            with self.assertRaisesRegex(post_one.PostError, "Rosa ASR word mismatch"):
                post_one.assemble_episode("ocean", [], {"script":"Kalimat ini tidak diparafrase."}, self.base, self.base/"out.mp4")
            rewriter.assert_not_called()
            self.assertTrue(flags)
            self.assertFalse((self.base/"out.mp4").exists())

    def test_edge_cannot_rescue_failed_tts_even_if_opted_in(self):
        episode.reset_narration_engine()
        with patch.object(episode, "_gemini_tts_to", side_effect=RuntimeError("offline")), \
             patch.object(episode, "_edge_tts_to") as edge:
            with self.assertRaisesRegex(RuntimeError, "Charon only"):
                with episode.strict_rosa_short_voice():
                    episode._tts_to("satu kalimat", "id-ID-ArdiNeural", self.base/"out.mp3", self.base/"out.srt")
            edge.assert_not_called()

    def test_only_real_reference_model_is_queried_before_hold(self):
        episode.reset_narration_engine()
        requests = []
        def http(req, **kwargs):
            requests.append(json.loads(req.data))
            raise OSError("offline")
        with patch.object(episode, "_gemini_api_keys", return_value=["dummy"]), \
             patch.object(episode.urllib.request, "urlopen", side_effect=http), \
             patch.object(episode, "_tts_quota_wait_budget", return_value=0):
            with self.assertRaises(RuntimeError):
                with episode.strict_rosa_short_voice():
                    episode._gemini_tts_to("Baca ini.", self.base/"out.wav", "natural")
        self.assertTrue(requests)
        self.assertEqual({r["model"] for r in requests}, {episode.ROSA_SHORT_TTS_MODEL})
        self.assertEqual({r["generation_config"]["speech_config"][0]["voice"] for r in requests}, {"Charon"})


if __name__ == "__main__":
    unittest.main()
