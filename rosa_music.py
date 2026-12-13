"""Lightweight, repeat-aware music selection for Rosa shorts and long-form."""
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path

FILES = {
    1: "rosa-bed-01-bengkel-kecil.mp3",
    2: "rosa-bed-02-kaca-pembesar.mp3",
    3: "rosa-bed-03-embun-daun.mp3",
    4: "rosa-bed-04-jejak-hutan.mp3",
    5: "rosa-bed-05-bawah-permukaan.mp3",
    6: "rosa-bed-06-bayang-di-arsip.mp3",
    7: "rosa-bed-07-orbit-jauh.mp3",
    8: "rosa-bed-08-arus-digital.mp3",
    9: "rosa-bed-09-halaman-lama.mp3",
    10: "rosa-bed-10-ide-menyala.mp3",
}
THEME = {
    "nature": (3, 4, 2, 10),
    "ocean": (5, 3, 4, 7),
    "space": (7, 2, 5, 8),
    "mystery": (6, 9, 2, 4),
    "tubuh": (2, 1, 10, 3),
    "sains": (1, 8, 2, 10),
    "history": (9, 6, 3, 2),
    "technology": (8, 2, 1, 7),
}
HINTS = {
    7: r"\b(orbit|antariksa|bulan|tata surya|planet|jupiter|saturnus|mimas|komet)\b",
    8: r"\b(turbin|teknologi|listrik|digital|satelit|robot|barcode|komputer|sinyal)\b",
    9: r"\b(sejarah|arsip|prasasti|manuskrip|rosetta|naskah|borobudur|pompeii)\b",
    4: r"\b(satwa|hewan|burung|kucing|anjing|kelelawar|serangga|monark)\b",
    5: r"\b(laut|samudra|penyu|karang|palung|pasang|ombak)\b",
}
# These approved originals are non-horror. In particular #6 is light
# investigative music, not a horror bed. Never search legacy or unknown files.
SAFE_FALLBACK_ORDER = (1, 2, 3, 10, 8, 7, 4, 9, 5, 6)
DONT_REPEAT = 4


def _music_log(path):
    """Return pairs sorted by parsed timestamp later; missing logs are benign."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    raw = payload.get("videos", []) if isinstance(payload, dict) else payload
    if not isinstance(raw, list):
        return []
    out = []
    for row in raw:
        if not isinstance(row, dict) or not isinstance(row.get("music"), str):
            continue
        ts = row.get("timestamp") or row.get("date_wita")
        if not isinstance(ts, str):
            continue
        try:
            when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            out.append((when.timestamp(), Path(row["music"]).name))
        except (ValueError, TypeError, OSError):
            continue
    return out


def candidate_ids(theme, context=""):
    ids = THEME.get(str(theme).lower(), (1, 2, 3, 10))
    hint = re.sub(r"[^a-z0-9]+", " ", str(context).lower())
    preferred = next((i for i, pattern in HINTS.items() if re.search(pattern, hint)), None)
    if preferred is not None:
        ids = (preferred, *(i for i in ids if i != preferred))
    return ids, preferred


def pick(base, theme, usable, context="", seed=None):
    base = Path(base)
    choices, preferred = candidate_ids(theme, context)
    folder = base / "music" / "rosa-original"
    music_root = folder.parent
    if music_root.is_symlink() or folder.is_symlink():
        return None
    def usable_from(ids):
        paths = [folder / FILES[i] for i in ids]
        return [p for p in paths if not p.is_symlink() and p.is_file() and usable(p)]

    usable_paths = usable_from(choices)
    if not usable_paths:
        usable_paths = usable_from(i for i in SAFE_FALLBACK_ORDER if i not in choices)
    if not usable_paths:
        return None
    last = {}
    history = sorted(_music_log(base / "posted.json") + _music_log(base / "yt_long_posted.json"), reverse=True)
    for i, (_, name) in enumerate(history):
        last.setdefault(name, i)
    pool = [p for p in usable_paths if last.get(p.name, len(history) + DONT_REPEAT) >= DONT_REPEAT]
    if not pool:
        # Remain in the right mood, but use the least recently published track
        # if the category is exhausted or only one decoded track is available.
        return max(usable_paths, key=lambda p: last.get(p.name, len(history) + DONT_REPEAT))
    favored = next((p for p in pool if preferred and p.name == FILES[preferred]), None)
    if favored:
        return favored
    seed = str(seed or os.getenv("GITHUB_RUN_ID") or datetime.now().date().isoformat())
    return min(pool, key=lambda p: hashlib.sha256(f"{seed}:{context}:{p.name}".encode()).digest())
