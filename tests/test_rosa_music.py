import json
from pathlib import Path
import tempfile
import unittest

import rosa_music


class MusicChoice(unittest.TestCase):
    def setUp(self):
        self.space = tempfile.TemporaryDirectory()
        self.addCleanup(self.space.cleanup)
        self.root = Path(self.space.name)
        self.folder = self.root / "music" / "rosa-original"
        self.folder.mkdir(parents=True)

    def write_tracks(self, *ids):
        for i in ids:
            (self.folder / rosa_music.FILES[i]).touch()

    def post(self, ids, name="posted.json"):
        lines = [{"music": rosa_music.FILES[i], "timestamp": f"2026-12-13T{hour:02d}:00:00+08:00"}
                 for i, hour in ids]
        obj = lines if name == "posted.json" else {"videos": lines}
        (self.root / name).write_text(json.dumps(obj))

    def test_text_cues_prefer_specific_moods(self):
        self.write_tracks(1, 2, 5, 8, 9)
        for context, i in [("turbin-angin", 8), ("arsip batu rosetta", 9), ("penyu-hijau", 5)]:
            self.assertEqual(rosa_music.pick(self.root, "sains", lambda _: True, context).name, rosa_music.FILES[i])

    def test_respects_both_release_logs(self):
        self.write_tracks(1, 2, 8, 10)
        self.post([(8, 15), (1, 13)])
        self.post([(2, 14)], "yt_long_posted.json")
        chosen = rosa_music.pick(self.root, "sains", lambda _: True, "turbin", seed="fixed")
        self.assertEqual(chosen.name, rosa_music.FILES[10])

    def test_uses_oldest_relevant_only_if_all_recent(self):
        self.write_tracks(8, 2)
        self.post([(8, 15), (2, 13)])
        self.assertEqual(rosa_music.pick(self.root, "sains", lambda _: True).name, rosa_music.FILES[2])

    def test_damaged_or_missing_assets_leave_existing_fallback_available(self):
        self.write_tracks(7)
        self.assertIsNone(rosa_music.pick(self.root, "space", lambda _: False))

    def test_seed_can_vary_across_multiple_unpublished_renders(self):
        self.write_tracks(7, 2, 5, 8)
        tracks = {rosa_music.pick(self.root, "space", lambda _: True, seed=str(i)).name for i in range(15)}
        self.assertGreaterEqual(len(tracks), 3)


if __name__ == "__main__":
    unittest.main()
