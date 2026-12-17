"""Check a finished Rosa pilot Short locally without uploading or changing state."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def inspect(path: Path) -> dict:
    if not path.is_file() or path.suffix.lower() != ".mp4":
        raise ValueError("A local MP4 file is required")
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        timeout=15,
    )
    meta = json.loads(raw)
    videos = [s for s in meta["streams"] if s["codec_type"] == "video"]
    audio = [s for s in meta["streams"] if s["codec_type"] == "audio"]
    duration = float(meta["format"]["duration"])
    if len(videos) != 1 or not audio or not 30 <= duration <= 45:
        raise ValueError("Expected one video, audio, and duration of 30–45 seconds")
    w, h = videos[0]["width"], videos[0]["height"]
    if h <= w or abs(w / h - 9 / 16) > 0.01:
        raise ValueError("Expected 9:16 vertical frame")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(path),
         "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
        check=True, timeout=180,
    )
    with path.open("rb") as handle:
        sha = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"technical_pass": True, "sha256": sha, "duration": duration,
            "width": w, "height": h, "human_review_required": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mp4", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.mp4.resolve()), ensure_ascii=False))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as err:
        print(f"Pilot failed technical checks: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
