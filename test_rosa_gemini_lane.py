"""Rosa quota lanes and fallback, without live credentials or posting."""
import base64
from datetime import datetime
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import episode
import hook_gen
import post_one
import rosa_gemini_lane as lane
import yt_long


ENV = {
    "GEMINI_API_KEY_12": "later",
    "GEMINI_API_KEY": "primary",
    "GEMINI_API_KEY_1": "alternate",
    "GEMINI_API_KEY_2": "alternate",  # duplicate assigned value
    "GEMINI_API_KEY_3": " ",
    "UNRELATED_API_KEY": "not-enrolled",
}


class Lanes(unittest.TestCase):
    def setUp(self):
        scope = patch.object(lane, "_JOB_LANE", None)
        scope.start()
        self.addCleanup(scope.stop)

    def test_both_lanes_keep_all_unique_approved_keys(self):
        self.assertEqual(lane.ordered_keys(ENV, lane="urgent"), ["primary", "alternate", "later"])
        self.assertEqual(lane.ordered_keys(ENV, lane="secondary"), ["alternate", "later", "primary"])
        self.assertEqual(lane.ordered_keys({"GEMINI_API_KEY_12": "one"}, lane="secondary"), ["one"])
        self.assertEqual(lane.ordered_keys({}, lane="secondary"), [])
        self.assertEqual(lane.job_lane("research"), "secondary")
        self.assertEqual(lane.job_lane("reserve"), "secondary")

    def test_short_backfill_urgent_and_preview_secondary(self):
        for args, expected, stop in ((["--backfill"], "urgent", "mkdtemp"),
                                      (["--dry-run"], "secondary", "run_dry_run"),
                                      (["--fill-queue"], "secondary", "fill_short_queue")):
            with self.subTest(args=args):
                target = post_one.tempfile if stop == "mkdtemp" else post_one
                with patch.object(target, stop, side_effect=RuntimeError("test stops before render")):
                    with self.assertRaisesRegex(RuntimeError, "test stops"):
                        post_one.main(args)
                self.assertEqual(lane._JOB_LANE, expected)

    def test_long_yields_when_short_is_due_but_not_already_posted(self):
        for date, found, expected in (
            ("2026-12-14T05:15:00+08:00", None, "urgent"),
            ("2026-12-14T06:42:00+08:00", None, "urgent"),
            ("2026-12-14T06:43:00+08:00", None, "secondary"),
            ("2026-12-14T06:43:00+08:00", {"youtube": {"ok": True}}, "urgent"),
            ("2026-12-14T17:20:00+08:00", None, "urgent"),
            ("2026-12-14T22:13:00+08:00", None, "secondary"),
            ("2026-12-14T23:00:00+08:00", None, "urgent"),
        ):
            with self.subTest(date=date, found=bool(found)), \
                 patch.object(post_one, "now_wita", return_value=datetime.fromisoformat(date)), \
                 patch.object(post_one, "load_posted", return_value=[]), \
                 patch.object(post_one, "current_slot_youtube", return_value=found), \
                 patch.object(yt_long, "load_long_posted", side_effect=RuntimeError("test stops before render")):
                with self.assertRaisesRegex(RuntimeError, "test stops"):
                    yt_long.main([])
                self.assertEqual(lane._JOB_LANE, expected)

    def test_secondary_tts_429_can_use_the_primary_and_keeps_charon(self):
        requests = []
        def request(req, **kwargs):
            payload = json.loads(req.data)
            key = req.full_url.split("key=")[1]
            requests.append((key, payload["model"], payload["generation_config"]["speech_config"][0]["voice"]))
            if key != "primary":
                raise HTTPError("", 429, "", {}, io.BytesIO(b"RequestsPerDay"))
            audio = {"type":"audio", "data":base64.b64encode(bytes(3000)).decode()}
            return io.BytesIO(json.dumps({"status":"completed", "steps":[{"content":[audio]}]}).encode())

        with patch.dict(os.environ, ENV, clear=True), patch("urllib.request.urlopen", request), TemporaryDirectory() as tmp:
            lane.configure_job("short", preview=True)
            episode.reset_narration_engine()
            try:
                with episode.strict_rosa_short_voice():
                    episode._tts_to("uji", "Ardi", Path(tmp)/"a.mp3", Path(tmp)/"a.srt")
            finally:
                episode.reset_narration_engine()
        self.assertEqual([x[0] for x in requests], ["alternate", "later", "primary"])
        self.assertEqual({x[1:] for x in requests}, {(episode.ROSA_SHORT_TTS_MODEL, "Charon")})

    def test_secondary_hook_falls_through_to_primary_and_urgent_starts_there(self):
        response = {"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}
        with patch.dict(os.environ, ENV, clear=True):
            for kind, preview, wanted in (("research", True, ["alternate","later","primary"]),
                                          ("short", False, ["primary"])):
                lane.configure_job(kind, preview=preview)
                simulated = [RuntimeError("429")] * (len(wanted)-1) + [response]
                with patch.object(hook_gen, "_http_json", side_effect=simulated) as http:
                    self.assertEqual(hook_gen._gemini_complete("test"), "ok")
                self.assertEqual([x.args[0].split("key=")[1] for x in http.call_args_list], wanted)


if __name__ == "__main__":
    unittest.main()
