"""Offline schedule regression; no platform clients, tokens or network."""
import ast
import contextlib
import io
import os
from pathlib import Path
from datetime import datetime, timedelta
import tempfile
import types
import sys
import unittest
from unittest.mock import patch
import rosa_slot

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "post_one.py").read_text()
TREE = ast.parse(SOURCE)
NAMES = {"parse_posted_time", "post_slot", "now_wita", "job_slot_time",
         "scheduled_slot_stale", "stamp_scheduled_record", "records_in_slot",
         "posts_in_slot", "current_slot_post", "current_slot_attempt",
         "successful_facebook_post", "successful_youtube_post", "current_slot_youtube",
         "successful_tiktok_post", "current_slot_tiktok",
         "successful_instagram_post", "current_slot_instagram", "_write_job_summary", "main"}


def date(s):
    return datetime.fromisoformat(s)


def namespace(base):
    env = dict(ZONE=rosa_slot.ZONE, SLOT_MORNING_START=5, SLOT_EVENING_START=16,
               SCHEDULE_ANCHOR=None, SCHEDULE_STARTED=None, BASE=base,
               datetime=datetime, timedelta=timedelta, os=os)
    node = ast.Module(body=[x for x in TREE.body if isinstance(x, ast.FunctionDef)
                            and x.name in NAMES], type_ignores=[])
    exec(compile(node, str(ROOT / "post_one.py"), "exec"), env)
    return env


class SlotTest(unittest.TestCase):
    def test_real_delayed_backup(self):
        with self.assertRaisesRegex(ValueError, "stale/ambiguous"):
            rosa_slot.scheduled_anchor("13 14 * * *", "2026-12-29T14:13:00Z",
                                       date("2026-12-30T05:10:00+08:00"))

    def test_delayed_creation_across_boundary(self):
        with self.assertRaises(ValueError):
            rosa_slot.scheduled_anchor("13 14 * * *", "2026-12-30T05:01:00+08:00",
                                       date("2026-12-30T05:10:00+08:00"))

    def test_real_morning_after_delay(self):
        anchor = rosa_slot.scheduled_anchor("43 22 * * *", "2026-12-29T22:43:00Z",
                                            date("2026-12-30T10:59:00+08:00"))
        self.assertEqual(rosa_slot.slot_key(anchor), "2026-12-30-pagi")

    def test_competing_primary_and_backup(self):
        now = date("2026-12-30T11:00:00+08:00")
        anchors = [rosa_slot.scheduled_anchor(cron, created, now) for cron, created in
                   [("43 22 * * *", "2026-12-29T22:43:00Z"),
                    ("13 1 * * *", "2026-12-30T01:13:00Z")]]
        self.assertEqual(len({rosa_slot.slot_key(a) for a in anchors}), 1)

    def test_backup_when_primary_missing(self):
        anchor = rosa_slot.scheduled_anchor("13 14 * * *", "2026-12-29T14:13:00Z",
                                            date("2026-12-30T04:59:00+08:00"))
        self.assertEqual(rosa_slot.slot_key(anchor), "2026-12-29-malam")
        self.assertEqual(namespace(Path("."))["records_in_slot"]([], rosa_slot.slot_key(anchor)), [])

    def test_boundaries(self):
        self.assertEqual(rosa_slot.slot_key(date("2026-12-30T04:59:59+08:00")), "2026-12-29-malam")
        self.assertEqual(rosa_slot.slot_key(date("2026-12-30T05:00:00+08:00")), "2026-12-30-pagi")
        self.assertEqual(rosa_slot.slot_key(date("2026-12-30T15:59:59+08:00")), "2026-12-30-pagi")
        self.assertEqual(rosa_slot.slot_key(date("2026-12-30T16:00:00+08:00")), "2026-12-30-malam")

    def test_old_rerun_next_day(self):
        with self.assertRaises(ValueError):
            rosa_slot.scheduled_anchor("43 22 * * *", "2026-12-29T22:43:00Z",
                                       date("2026-12-31T08:00:00+08:00"))

    def test_missing_or_untrusted_metadata(self):
        for cron, created in [("", ""), ("13 14 * * *", ""), ("43 22 * * *", "bad"),
                              ("43 22 * * *", "2026-12-30T07:00:00")]:
            with self.subTest(cron=cron, created=created), self.assertRaises(ValueError):
                rosa_slot.scheduled_anchor(cron, created, date("2026-12-30T11:00:00+08:00"))

    def test_legacy_receipt_duplicate(self):
        env = namespace(Path("."))
        morning = date("2026-12-30T10:59:00+08:00")
        env["SCHEDULE_ANCHOR"] = morning
        legacy = {"timestamp": "2026-12-30T05:20:00+08:00",
                  "youtube": {"ok": True, "video_id": "EXCEL"}, "facebook_error": "denied"}
        self.assertIs(env["current_slot_youtube"]([legacy]), legacy)
        self.assertIs(env["current_slot_attempt"]([legacy]), legacy)

    def test_explicit_receipt_does_not_steal_next_slot(self):
        env = namespace(Path("."))
        record = {"timestamp": "2026-12-30T05:20:00+08:00", "scheduled_slot": "2026-12-29-malam",
                  "youtube": {"ok": True, "video_id": "A"}, "tiktok": {"ok": True, "publish_id": "B"},
                  "instagram": {"ok": True, "media_id": "C"}, "reel_id": "D"}
        for kind in ("youtube", "tiktok", "instagram", "post", "attempt"):
            check = env[f"current_slot_{kind}"]
            self.assertIs(check([record], date("2026-12-30T04:59:00+08:00")), record)
            self.assertIsNone(check([record], date("2026-12-30T05:01:00+08:00")))

    def test_backfill_excluded(self):
        env = namespace(Path("."))
        record = {"timestamp": "2026-12-30T08:00:00+08:00", "backfill": True,
                  "youtube": {"ok": True, "video_id": "B"}}
        self.assertIsNone(env["current_slot_youtube"]([record], date("2026-12-30T10:59:00+08:00")))

    def test_mid_render_expiry_and_manual_unchanged(self):
        env = namespace(Path("."))
        start = date("2026-12-30T04:59:00+08:00")
        env.update(SCHEDULE_ANCHOR=start, SCHEDULE_STARTED=start,
                   now_wita=lambda: date("2026-12-30T05:01:00+08:00"))
        self.assertTrue(env["scheduled_slot_stale"]())
        record = {}
        env["stamp_scheduled_record"](record)
        self.assertEqual(record["scheduled_slot"], "2026-12-29-malam")
        env["SCHEDULE_ANCHOR"] = env["SCHEDULE_STARTED"] = None
        other = {}
        env["stamp_scheduled_record"](other)
        self.assertEqual(other, {})
        self.assertFalse(env["scheduled_slot_stale"]())

    def test_partial_result_keeps_receipt_and_reports_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = namespace(base)
            out = base / "output"
            summary = base / "summary"
            record = {"timestamp": "2026-12-30T05:20:00+08:00",
                      "youtube": {"ok": True, "video_id": "A"}, "facebook_error": "denied"}
            with patch.dict(os.environ, {"GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary)}):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    env["_write_job_summary"](record, True)
            self.assertIn("YOUTUBE_PUBLISHED_META_FAILED=1", stdout.getvalue())
            self.assertIn("youtube_published_meta_failed=1", out.read_text())
            self.assertIn("Do not retry this Short", summary.read_text())
            self.assertTrue(env["successful_youtube_post"](record))

    def test_main_stale_skips_before_workdir_or_platform_calls(self):
        env = namespace(Path("."))
        env.update(rosa_slot=rosa_slot, log=lambda *_: None,
                   parse_args=lambda _: types.SimpleNamespace(test_local=False,
                       dry_run=False, fill_queue=False, backfill=False),
                   now_wita=lambda: date("2026-12-30T05:10:00+08:00"))
        lane = types.SimpleNamespace(configure_job=lambda *a, **k: None)
        # No tempfile, token loader, render or platform clients are present.
        with patch.dict(sys.modules, {"rosa_gemini_lane": lane}), patch.dict(os.environ, {
                "GITHUB_EVENT_NAME": "schedule", "EVENT_SCHEDULE": "13 14 * * *",
                "ROSA_RUN_CREATED_AT": "2026-12-29T14:13:00Z"}):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(env["main"]([]), 0)
        self.assertIn("SLOT_SKIP_REASON=stale_or_ambiguous_schedule", out.getvalue())

    def test_workflow_keeps_crons_concurrency_and_metadata(self):
        wf = (ROOT / ".github/workflows/post.yml").read_text()
        self.assertIn("cancel-in-progress: false", wf)
        self.assertIn("group: fb-auto-poster", wf)
        for cron in rosa_slot.CRONS:
            self.assertIn(f'cron: "{cron}"', wf)
        self.assertIn("ROSA_RUN_CREATED_AT", wf)
        self.assertIn("steps.production.outputs.youtube_published_meta_failed", wf)

    def test_jan1_morning_backup_crossed_into_evening(self):
        with self.assertRaisesRegex(ValueError, "intended=2027-01-01-pagi.*created=2027-01-01-malam"):
            rosa_slot.scheduled_anchor("13 1 * * *", "2027-01-01T08:21:05Z",
                                       date("2027-01-01T16:21:38+08:00"))  # run 53112397054

    def test_jan1_evening_backup_crossed_into_next_morning(self):
        with self.assertRaisesRegex(ValueError, "intended=2027-01-01-malam.*created=2027-01-02-pagi"):
            rosa_slot.scheduled_anchor("13 14 * * *", "2027-01-01T21:17:58Z",
                                       date("2027-01-02T05:18:40+08:00"))  # run 53201082334

    def test_jan2_real_morning_primary_legacy_flamingo_receipt(self):
        # Run 53238612546 belongs to Jan 2 morning; historical receipt remains a duplicate guard.
        now = date("2027-01-02T10:55:32+08:00")
        anchor = rosa_slot.scheduled_anchor("43 22 * * *", "2027-01-02T02:54:52Z", now)
        self.assertEqual(rosa_slot.slot_key(anchor), "2027-01-02-pagi")
        env = namespace(Path("."))
        env["SCHEDULE_ANCHOR"] = anchor
        receipt = {"fact_id": "rosa-flamingo", "timestamp": "2027-01-02T05:29:17+08:00",
                   "youtube": {"ok": True, "video_id": "pbJAyKaLrKw", "privacy_status": "public"},
                   "facebook_error": "denied", "tiktok": {"ok": True, "privacy": "SELF_ONLY",
                                                          "status": "PROCESSING_UPLOAD"}}
        self.assertIs(env["current_slot_youtube"]([receipt]), receipt)
        self.assertIs(env["current_slot_attempt"]([receipt]), receipt)

    def test_january_crossed_backups_skip_before_platform_work(self):
        fixtures = [
            ("13 1 * * *", "2027-01-01T08:21:05Z", "2027-01-01T16:21:38+08:00"),
            ("13 14 * * *", "2027-01-01T21:17:58Z", "2027-01-02T05:18:40+08:00"),
        ]
        for cron, created, actual in fixtures:
            with self.subTest(cron=cron):
                env = namespace(Path("."))
                env.update(rosa_slot=rosa_slot, log=lambda *_: None,
                           parse_args=lambda _: types.SimpleNamespace(test_local=False,
                               dry_run=False, fill_queue=False, backfill=False),
                           now_wita=lambda: date(actual))
                lane = types.SimpleNamespace(configure_job=lambda *a, **k: None)
                # Platform clients, token loaders and render functions are intentionally absent.
                with patch.dict(sys.modules, {"rosa_gemini_lane": lane}), patch.dict(os.environ, {
                        "GITHUB_EVENT_NAME": "schedule", "EVENT_SCHEDULE": cron,
                        "ROSA_RUN_CREATED_AT": created}):
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(env["main"]([]), 0)
                self.assertIn("SLOT_SKIP_REASON=stale_or_ambiguous_schedule", out.getvalue())


if __name__ == "__main__":
    unittest.main()
