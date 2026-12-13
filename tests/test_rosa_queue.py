import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import rosa_queue as queue


def artifact(kind, run_id, item, *, attempt=1, artifact_id=None, **extra):
    data = {
        "id": artifact_id or run_id,
        "name": f"rosa-ready-{kind}-{run_id}-{attempt}-{item}",
        "expired": False,
        "size_in_bytes": 5,
        "created_at": "2026-12-13T01:02:03Z",
        "workflow_run": {"id": run_id},
    }
    return data | extra


class InventoryTest(unittest.TestCase):
    def test_keeps_oldest_unique_and_excludes_ineligible(self):
        rows = [
            artifact("short", 20, "proper-topic"),
            artifact("short", 10, "proper-topic"),
            artifact("long", 25, "wrong-kind"),
            artifact("short", 30, "published-legacy"),
            artifact("short", 31, "consumed-name"),
            artifact("short", 35, "expired", expired=True),
            artifact("short", 40, "empty", size_in_bytes=0),
            artifact("short", 45, "wrong-run", workflow_run={"id": 99}),
            artifact("short", 50, "bad/name"),
            artifact("short", 60, "second_topic-2"),
        ]
        posted = [{"fact_id": "published-legacy"}, {"queue_id": rows[4]["name"]}]
        ready = queue._ready_entries("short", rows, posted)
        self.assertEqual([row["id"] for row in ready], [10, 60])
        self.assertEqual(queue.reserved(ready), {"proper-topic", "second_topic-2"})

    def test_long_topics_and_paginated_inventory(self):
        old = artifact("long", 1, "already-used")
        new = artifact("long", 2, "unused")
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}, clear=True):
            with patch.object(queue, "_gh", return_value=json.dumps([
                {"artifacts": [old]}, {"artifacts": [new]}
            ])) as gh:
                self.assertEqual(queue.queued("long", [{"topic_id": "already-used"}]), [new])
                gh.assert_called_once()
                self.assertIn("--paginate", gh.call_args.args)

    def test_api_error_does_not_start_refill_from_false_zero(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}, clear=True):
            with patch.object(queue, "_gh", side_effect=subprocess.CalledProcessError(1, "gh")):
                with self.assertRaises(subprocess.CalledProcessError):
                    queue.queued("short", [])

    @unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL")
    def test_stage_and_restore_without_github_or_publishing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = {"GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
                   "GITHUB_OUTPUT": str(base / "output"),
                   "YT_CLIENT_SECRET": "synthetic-test-key-not-for-production"}
            cwd = Path.cwd()
            try:
                os.chdir(base)
                video = base / "example.mp4"
                video.write_bytes(b"synthetic video fixture")
                metadata = {"fact_id": "subject-a", "hook": "test"}
                with patch.dict(os.environ, env, clear=False):
                    queue.stage("short", video, metadata)
                    self.assertIn("rosa-ready-short-42-1-subject-a", (base / "output").read_text())
                    payload = base / ".rosa-ready/short/reserve.enc"
                    self.assertNotIn(video.read_bytes(), payload.read_bytes())
                    target = base / "download"
                    target.mkdir()

                    def copy_payload(*_args):
                        shutil.copyfile(payload, target / "reserve.enc")

                    with patch.object(queue, "_gh", side_effect=copy_payload):
                        self.assertEqual(queue.load(artifact("short", 42, "subject-a"), target), metadata)
                        self.assertEqual((target / "video.mp4").read_bytes(), video.read_bytes())
                        with self.assertRaisesRegex(ValueError, "topic does not match"):
                            queue.load(artifact("short", 42, "wrong-subject"), target)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
