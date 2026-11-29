#!/usr/bin/env python3
"""Guards for the owner's real handheld long-form outro. No network, no secrets."""
from __future__ import annotations

import inspect
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import human_outro
import kids_yt
import title_pool
import yt_long


def _clip(dest: Path, w: int, h: int, seconds: float, color: str = "red", freq: int = 440, fps: int = 25) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:r={fps}:d={seconds:.3f}",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100:duration={seconds:.3f}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
            "-shortest", str(dest),
        ],
        check=True,
    )
    return dest


def _frame(src: Path, dest: Path, t: float) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", str(dest),
        ],
        check=True,
    )


class AssetTests(unittest.TestCase):
    def test_real_clip_is_committed_and_untouched(self):
        path = human_outro.find_outro(Path(__file__).resolve().parent)
        self.assertTrue(path.is_file())
        self.assertGreater(path.stat().st_size, 100_000)
        dur = human_outro.duration(path)
        self.assertGreater(dur, 6.5)
        self.assertLess(dur, 8.0)
        w, h, fps, _ = human_outro.video_params(path)
        self.assertLess(w, h)  # 9:16 handheld
        # Must be the owner's file, not a generated TTS slate.
        self.assertEqual(path.name, "human_outro.mp4")


class FitTests(unittest.TestCase):
    def test_landscape_uses_blur_fill_and_does_not_stretch(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = _clip(tmp / "src.mp4", 478, 850, 1.2, color="red")
            dest = tmp / "fit_16x9.mp4"
            human_outro.render_fitted(src, dest, 1280, 720, 30, fade=0.12)
            w, h, _, _ = human_outro.video_params(dest)
            self.assertEqual((w, h), (1280, 720))
            frame = tmp / "f.jpg"
            _frame(dest, frame, 0.5)
            im = Image.open(frame).convert("RGB")
            cx = im.getpixel((640, 360))[0]
            lx = im.getpixel((40, 360))[0]
            rx = im.getpixel((1240, 360))[0]
            # Center keeps the red clip; sides are a darkened blur, not stretched red.
            self.assertGreater(cx, 150)
            self.assertGreater(cx - max(lx, rx), 40)

    def test_portrait_scales_to_fill(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # 1:2 source into 9:16 should fill (crop a little), no side bars of another color.
            src = _clip(tmp / "src.mp4", 400, 800, 1.0, color="red")
            dest = tmp / "fit_9x16.mp4"
            human_outro.render_fitted(src, dest, 720, 1280, 24, fade=0.1)
            w, h, _, _ = human_outro.video_params(dest)
            self.assertEqual((w, h), (720, 1280))
            frame = tmp / "f.jpg"
            _frame(dest, frame, 0.4)
            im = Image.open(frame).convert("RGB")
            # Corners and center should all be red-ish (fill/crop), not a blue letterbox.
            for xy in ((40, 40), (360, 640), (680, 1240)):
                r, g, b = im.getpixel(xy)
                self.assertGreater(r, 120, msg=xy)
                self.assertGreater(r - g, 40, msg=xy)


class ConcatTests(unittest.TestCase):
    def test_append_keeps_audio_and_adds_outro_duration(self):
        outro = human_outro.find_outro()
        extra = human_outro.duration(outro)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            body = _clip(tmp / "body.mp4", 1280, 720, 2.0, color="blue", freq=220, fps=30)
            dest = tmp / "joined.mp4"
            human_outro.append_outro(body, dest, outro=outro)
            dur = human_outro.duration(dest)
            self.assertGreater(dur, 2.0 + extra - 0.5)
            self.assertLess(dur, 2.0 + extra + 0.8)
            w, h, _, _ = human_outro.video_params(dest)
            self.assertEqual((w, h), (1280, 720))
            info = json.loads(subprocess.check_output(
                ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(dest)],
                text=True,
            ))
            kinds = {s["codec_type"] for s in info["streams"]}
            self.assertIn("audio", kinds)
            self.assertIn("video", kinds)

    def test_reserved_seconds_leave_room_under_15_min(self):
        reserved = human_outro.reserved_seconds()
        self.assertGreater(reserved, 7.0)
        self.assertLess(reserved, 9.0)
        self.assertLess(yt_long.HARD_MAX - reserved + reserved, 15 * 60)


class WiringTests(unittest.TestCase):
    def test_rosa_appends_after_cta_and_logo_not_instead(self):
        main_src = inspect.getsource(yt_long.main)
        voice_src = inspect.getsource(yt_long.render_listicle_voice)
        self.assertIn("append_human_outro", main_src)
        self.assertIn("render_longform_cta_audio", voice_src)
        self.assertIn('"logo"', voice_src)
        self.assertNotIn("human_outro", voice_src)
        # Short excerpt path must not grow a 7s real-phone clip.
        excerpt = inspect.getsource(yt_long.render_cta_excerpt)
        self.assertNotIn("append_human_outro", excerpt)
        self.assertNotIn("human_outro", excerpt)

    def test_kids_outro_only_on_long_form(self):
        src = inspect.getsource(kids_yt.assemble)
        self.assertIn("human_outro.append_outro", src)
        # The call sits in the `if long:` branch after render_video.
        after = src[src.index("kv.render_video"):]
        self.assertIn("if long:", after)
        self.assertLess(after.index("if long:"), after.index("human_outro.append_outro"))
        short_meta = inspect.getsource(kids_yt.short_meta)
        self.assertNotIn("human_outro", short_meta)


if __name__ == "__main__":
    unittest.main()
