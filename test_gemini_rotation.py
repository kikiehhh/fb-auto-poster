"""Offline quota tests. No live requests."""
import base64
import io
import json
import os
from urllib.error import HTTPError
from unittest.mock import patch
import episode
import hook_gen


def test_voice_rotation(tmp_path):
    events = []
    def send(req, **kwargs):
        events.append(req.full_url.split("key=")[1])
        if len(events) <= 3:
            raise HTTPError("", 429, "", {}, io.BytesIO(b"HTTP retry in 3s"))
        audio = {"type": "audio", "data": base64.b64encode(bytes(3000)).decode()}
        return io.BytesIO(json.dumps({"status":"completed", "steps":[{"content":[audio]}]}).encode())
    env = {"GEMINI_API_KEY":"first", "GEMINI_API_KEY_1":"second", "GEMINI_API_KEY_12":"last"}
    with patch.dict(os.environ, env, clear=True), patch.object(episode, "GEMINI_TTS_MODELS", ["test"]), \
            patch.object(episode, "NARRATION_MODEL", None), patch.object(episode, "_GEMINI_KEY_INDEX", 0), \
            patch.object(episode, "_GEMINI_EXHAUSTED", set()), patch("time.sleep", events.append), \
            patch("urllib.request.urlopen", send):
        episode._gemini_tts_to("test", tmp_path / "test.wav", "")
        assert events == ["first", "second", "last", 8, "first"]
        assert episode._is_daily_quota_error("RequestsPerDay")


def test_hook_last_key():
    env = {"GEMINI_API_KEY":"first", "GEMINI_API_KEY_1":"second", "GEMINI_API_KEY_12":"last"}
    response = {"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}
    with patch.dict(os.environ, env, clear=True), patch.object(hook_gen, "_http_json",
            side_effect=[RuntimeError("429"), RuntimeError("429"), response]) as send:
        assert hook_gen._gemini_complete("test") == "ok"
        assert [c.args[0].split("key=")[1] for c in send.call_args_list] == list(env.values())
