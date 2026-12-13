"""Prefer one group of existing keys, without excluding any authorized fallback."""
import os
import re
from zoneinfo import ZoneInfo

_WITA = ZoneInfo("Asia/Makassar")
_KEY_NAME = re.compile(r"GEMINI_API_KEY(?:_(\d+))?\Z")
_JOB_LANE = None


def short_window(now):
    """Regular and catch-up Short rendering windows in WITA."""
    wita = now.astimezone(_WITA)
    minute = 60 * wita.hour + wita.minute
    return 403 <= minute < 600 or 1183 <= minute < 1380


def job_lane(kind, *, preview=False, short_pending=False):
    if preview or kind in ("research", "reserve") or (kind == "long" and short_pending):
        return "secondary"
    return "urgent"


def configure_job(kind, *, preview=False, short_pending=False):
    # Freeze ordering for the process so TTS's key-index based cooldown records
    # stay attached to the same keys even when the clock crosses a slot boundary.
    global _JOB_LANE
    _JOB_LANE = job_lane(kind, preview=preview, short_pending=short_pending)
    return _JOB_LANE


def ordered_keys(env=None, *, lane=None):
    env = os.environ if env is None else env
    lane = lane or _JOB_LANE or env.get("ROSA_GEMINI_LANE", "urgent")
    items = []
    for name, value in env.items():
        match = _KEY_NAME.fullmatch(name)
        if match and value.strip():
            items.append((int(match[1] or 0), name, value.strip()))
    ordered = list(dict.fromkeys(value for _, _, value in sorted(items)))
    if lane == "secondary" and len(ordered) > 1:
        return ordered[1:] + ordered[:1]
    return ordered
