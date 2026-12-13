"""Exercise the shared Shorts/long production picker with real MP3 decoding."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import post_one
import rosa_music


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class RosaMusicPolicy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.bank = self.base / "music" / "rosa-original"
        self.bank.mkdir(parents=True)
        self.real = Path(__file__).resolve().parent / "music" / "rosa-original"
        base_patch = patch.object(post_one, "BASE", self.base)
        base_patch.start()
        self.addCleanup(base_patch.stop)

    def add_track(self, i, destination=None):
        name = rosa_music.FILES[i]
        path = destination or self.bank / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.real / name, path)
        return path

    def test_originals_keep_moods_and_avoid_a_recent_short_or_full(self):
        for i in range(1, 11):
            self.assertTrue(post_one._usable_music(self.add_track(i)))
        self.assertEqual(post_one.pick_music("space", "bulan-mimas").name, rosa_music.FILES[7])
        self.assertEqual(post_one.pick_music("sains", "turbin-angin").name, rosa_music.FILES[8])
        (self.base / "posted.json").write_text(json.dumps([{
            "timestamp": "2026-12-13T09:00:00+08:00", "music": rosa_music.FILES[7],
        }]))
        self.assertNotEqual(post_one.pick_music("space", "bulan-mimas").name, rosa_music.FILES[7])
        (self.base / "yt_long_posted.json").write_text(json.dumps({"videos": [{
            "timestamp": "2026-12-13T10:00:00+08:00", "music": rosa_music.FILES[8],
        }]}))
        self.assertNotEqual(post_one.pick_music("sains", "turbin-angin").name, rosa_music.FILES[8])

    def test_damaged_mood_falls_back_only_to_other_reviewed_originals(self):
        safe = self.add_track(3)
        (self.bank / rosa_music.FILES[7]).write_bytes(b"broken mp3" * 2000)
        legacy = self.add_track(1, self.base / "music" / "mystery" / "ambient-anxiety.mp3")
        self.assertTrue(post_one._usable_music(legacy))
        self.assertEqual(post_one.pick_music("space", "orbit"), safe)

    def test_legacy_unknown_and_symlink_cannot_leak_on_any_theme(self):
        unsafe = self.add_track(1, self.base / "music" / "mystery" / "ambient-anxiety.mp3")
        self.add_track(1, self.base / "music" / "space" / "plausible-title.mp3")
        self.add_track(1, self.base / "music" / "ocean" / "bavarian-seascape.mp3")
        self.add_track(1, self.base / "music" / "horror" / "random-dread.mp3")
        self.add_track(1, self.bank / "unreviewed.mp3")
        (self.bank / rosa_music.FILES[6]).symlink_to(unsafe)
        for theme in ("mystery", "sains", "records", "space", "ocean", "nature", "horror", "music/mystery"):
            with self.subTest(theme=theme), self.assertRaises(post_one.PostError):
                post_one.pick_music(theme)

    def test_a_symlinked_bank_is_refused(self):
        expected = self.add_track(1)
        elsewhere = self.base / "external"
        self.bank.rename(elsewhere)
        self.bank.symlink_to(elsewhere, target_is_directory=True)
        self.assertTrue(expected.is_file())
        with self.assertRaises(post_one.PostError):
            post_one.pick_music("sains")


if __name__ == "__main__":
    unittest.main()
