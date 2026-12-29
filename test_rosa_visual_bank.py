import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import episode
import post_one
import rosa_visual_bank as bank

class VisualBankTests(unittest.TestCase):
    def setUp(self):
        post_one._PIXABAY_CACHE.clear()
        self.log = patch.object(post_one, "log")
        self.log.start()
        self.addCleanup(self.log.stop)

    def test_eight_curated_sources_and_no_unrelated_match(self):
        self.assertEqual(len(bank.CURATED), 8)
        self.assertEqual(len({row[0] for row in bank.CURATED}), 8)
        self.assertEqual(bank.curated_candidates(["apple fruit", "driver"], set()), [])
        self.assertEqual([row[0] for row in bank.curated_candidates(["jellyfish"], set())], [110877])
        self.assertEqual(bank.curated_candidates(["jellyfish"], {110877}), [])

    def test_api_lookup_exact_id_and_cache(self):
        data = {"id": 110877, "duration": 20, "tags": "jellyfish, ocean", "videos": {"medium": {"url": "https://cdn.pixabay.com/video/test.mp4"}}}
        with patch.object(post_one, "curl_json", return_value={"hits":[dict(data, id=5), data]}) as api:
            self.assertEqual(post_one.curated_stock_hits("test", ["jellyfish"], set()), [data])
            self.assertEqual(post_one.curated_stock_hits("test", ["jellyfish"], set()), [data])
            self.assertEqual(api.call_count, 1)
            self.assertEqual(parse_qs(urlsplit(api.call_args.args[0][0]).query)["id"], ["110877"])
            self.assertEqual(post_one.curated_stock_hits("test", ["jellyfish"], {110877}), [])

    def test_curation_failure_falls_back(self):
        with patch.object(post_one, "curl_json", side_effect=post_one.PostError("unavailable")):
            self.assertEqual(post_one.curated_stock_hits("test", ["river"], set()), [])

    def test_fresh_clip_pool_covers_15_shots(self):
        shots = [{"kind":"clip","start":i*4,"duration":4} for i in range(15)]
        plan = bank.plan_slices(shots, [9]*16)
        self.assertEqual([row["source"] for row in plan], list(range(15)))
        self.assertEqual(sum(row["duration"] for row in plan), 60)

    def test_reused_source_ranges_never_overlap(self):
        shots = [{"kind":"clip","start":i*4,"duration":4} for i in range(15)]
        plan = bank.plan_slices(shots, [16]*6)
        self.assertEqual(sum(row["duration"] for row in plan), 60)
        self.assertEqual([row["source"] for row in plan[:6]], list(range(6)))
        for i in range(6):
            slices = [(r["offset"],r["offset"]+r["duration"]) for r in plan if r["source"]==i]
            self.assertTrue(all(a[1] < b[0] for a,b in zip(slices,slices[1:])))
            self.assertTrue(all(b <= 16 for _,b in slices))

    def test_black_not_consume_footage_or_duration(self):
        shots = [{"kind":"black","start":0,"duration":3}, {"kind":"logo","start":3,"duration":2}]
        plan = bank.plan_slices(shots, [9])
        self.assertIsNone(plan[0]["source"])
        self.assertEqual(plan[1]["source"], 0)
        self.assertEqual(plan[1]["start"], 3)

    def test_insufficient_footage_holds_not_loops(self):
        with self.assertRaisesRegex(ValueError, "Insufficient unused"):
            bank.plan_slices([{"kind":"clip","start":0,"duration":9}], [3,3])

    def test_short_splits_preserve_time(self):
        shots = [{"kind":"clip","start":10,"duration":6}]
        plan = bank.plan_slices(shots, [4.5,4.5])
        self.assertEqual(len(plan),2)
        self.assertAlmostEqual(sum(r["duration"] for r in plan),6)
        self.assertAlmostEqual(plan[1]["start"],10+plan[0]["duration"])

    def test_record_all_actual_visual_ids_once(self):
        self.assertEqual(bank.unique_clip_ids([{"id":1},{"id":2},{"id":1}],[{"id":2},{"id":3}]), [1,2,3])

    def test_dedupe_provider_results(self):
        hit = {"id":1,"duration":10,"videos":{"medium":{"url":"https://cdn.pixabay.com/video/test.mp4"}}}
        self.assertEqual(post_one.filter_hits([hit,hit], set(), 8,60), [hit])
        self.assertEqual(post_one.filter_hits([hit], {1}, 8,60), [])

    def test_visual_only_download_mapping(self):
        from pathlib import Path
        with patch.object(post_one.subprocess, "run") as run, patch.object(Path, "is_file", return_value=True), patch.object(Path, "stat") as stat, patch.object(post_one,"has_audio_stream",return_value=False):
            stat.return_value.st_size=2000
            run.return_value.returncode=0
            post_one.download_visual_only("https://cdn.pixabay.com/video/test.mp4",Path("test.mp4"))
            cmd=run.call_args.args[0]
            self.assertIn("-an",cmd)
            self.assertIn("0:v:0",cmd)
            self.assertNotIn("0:a:0",cmd)
        with self.assertRaises(post_one.PostError):
            post_one.download_visual_only("file:///etc/passwd",Path("test.mp4"))

if __name__ == "__main__":
    unittest.main()
