#!/usr/bin/env python3
"""Rotating long-form title shapes so the three channels don't look mass-produced.

Only used for YouTube long-form titles and thumbnail text. Shorts are untouched.
Titles stay honest: we rephrase the real topic, we do not invent claims.
"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable

# Shape labels used to avoid the same template three times in a row.
SEVEN_RE = re.compile(r"^\s*7\b")
QUESTION_RE = re.compile(r"[?？]\s*$")
KENAPA_RE = re.compile(r"^\s*(Kenapa|Mengapa|Why)\b", re.I)
BUKAN_RE = re.compile(r"^\s*(Bukan|Ini bukan|Not a)\b", re.I)
DARI_RE = re.compile(r"^\s*Dari\b", re.I)
KETIKA_RE = re.compile(r"^\s*(Ketika|When)\b", re.I)
YANG_RE = re.compile(r"^\s*Yang\b", re.I)
HAL_RE = re.compile(r"^\s*(Hal|Fakta)\b", re.I)
TERNYATA_RE = re.compile(r"\bTernyata\b", re.I)
RAHASIA_RE = re.compile(r"^\s*Rahasia\b", re.I)
PIPE_RE = re.compile(r"\s\|\s")
GARA_RE = re.compile(r"^\s*Gara[-\s]?Gara\b", re.I)
UNBOX_RE = re.compile(r"^\s*UNBOXING\b", re.I)
BANG_RE = re.compile(r"[?!]{2,}\s*$|!\s*$")
NYANYI_RE = re.compile(r"^\s*(Nyanyi Bareng|Sing Along)\b", re.I)
KUMPULAN_RE = re.compile(r"^\s*(Kumpulan|Kids Songs for|Nursery rhymes for)\b", re.I)


def classify_shape(title: str) -> str:
    text = (title or "").strip()
    if not text:
        return "empty"
    if TERNYATA_RE.search(text):
        return "ternyata"
    if SEVEN_RE.search(text):
        return "seven"
    if KENAPA_RE.search(text):
        return "kenapa"
    if BUKAN_RE.search(text):
        return "bukan"
    if DARI_RE.search(text):
        return "dari"
    if KETIKA_RE.search(text):
        return "ketika"
    if NYANYI_RE.search(text):
        return "nyanyi"
    if KUMPULAN_RE.search(text):
        return "kumpulan"
    if GARA_RE.search(text):
        return "gara"
    if UNBOX_RE.search(text):
        return "unboxing"
    if RAHASIA_RE.search(text):
        return "rahasia"
    if YANG_RE.search(text):
        return "yang"
    if HAL_RE.search(text):
        return "hal"
    if PIPE_RE.search(text):
        return "pipe"
    if QUESTION_RE.search(text):
        return "question"
    if BANG_RE.search(text):
        return "bang"
    return "plain"


def _as_variants(variants: Iterable[dict | str]) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for row in variants or []:
        if isinstance(row, str):
            title = row.strip()
            rec = {"title": title, "thumb": "", "shape": classify_shape(title)}
        elif isinstance(row, dict):
            title = str(row.get("title") or "").strip()
            rec = {
                "title": title,
                "thumb": str(row.get("thumb") or "").strip(),
                "shape": str(row.get("shape") or classify_shape(title)),
            }
        else:
            continue
        if not title or title in seen:
            continue
        seen.add(title)
        rec["title"] = title[:100]
        rec["thumb"] = (rec["thumb"] or _default_thumb(title))[:48]
        out.append(rec)
    return out


def _default_thumb(title: str) -> str:
    text = re.sub(r"\s+", " ", title).strip(" .")
    text = re.sub(r"\s*[|—–-]\s*Kids Family\s*$", "", text, flags=re.I)
    if len(text) <= 36:
        return text.upper()
    cut = text[:36].rsplit(" ", 1)[0] if " " in text[:36] else text[:36]
    return cut.upper()


def would_repeat(shape: str, recent_shapes: list[str]) -> bool:
    """True when picking `shape` would make the same template 3 times in a row."""
    if not shape:
        return False
    streak = 0
    for item in recent_shapes:
        if item == shape:
            streak += 1
        else:
            break
    return streak >= 2


def choose_variant(
    variants: Iterable[dict | str],
    recent_titles: list[str] | None = None,
    seed: str = "",
) -> dict:
    options = _as_variants(variants)
    if not options:
        raise ValueError("no title variants to choose from")
    recent_shapes = [classify_shape(t) for t in (recent_titles or []) if t]
    usable = [v for v in options if not would_repeat(v["shape"], recent_shapes)]
    if not usable:
        usable = options
    # Prefer a different shape than the immediately previous title.
    if recent_shapes:
        prefer = [v for v in usable if v["shape"] != recent_shapes[0]]
        if prefer:
            usable = prefer
    if len(usable) == 1:
        return dict(usable[0])
    digest = hashlib.sha256((seed or "|".join(v["title"] for v in usable)).encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(usable)
    return dict(usable[idx])


def choose_title(
    variants: Iterable[dict | str],
    recent_titles: list[str] | None = None,
    seed: str = "",
) -> str:
    return choose_variant(variants, recent_titles, seed)["title"][:100]


def choose_layout(seed: str, n: int = 3) -> int:
    if n <= 1:
        return 0
    digest = hashlib.sha256((seed or "layout").encode("utf-8")).hexdigest()
    return int(digest[8:16], 16) % n


def recent_from_records(records: list[dict], key: str = "title", limit: int = 6) -> list[str]:
    out: list[str] = []
    for rec in reversed(list(records or [])):
        if not isinstance(rec, dict):
            continue
        title = str(rec.get(key) or "").strip()
        if title:
            out.append(title)
        if len(out) >= limit:
            break
    return out


# --- light rewrite used by Pararel Story when the model still repeats a shape ---

def rewrite_drama_title(title: str, avoid_shape: str | None) -> str:
    text = re.sub(r"\s+", " ", (title or "").strip())
    if not text:
        return text
    original_shape = classify_shape(text)
    if avoid_shape and original_shape != avoid_shape and not would_repeat(original_shape, [avoid_shape, avoid_shape]):
        return text[:70]

    candidates: list[str] = []
    # "X, Ternyata Y" -> "Y setelah X"
    m = re.split(r",\s*ternyata\s+", text, maxsplit=1, flags=re.I)
    if len(m) == 2:
        left, right = m[0].strip(" ,"), m[1].strip(" !?")
        candidates.append(f"{right} setelah {left}".strip(" ."))
        candidates.append(f"{left}: {right}")
    if text.endswith("?!") or text.endswith("!?"):
        candidates.append(text[:-2].strip() + ".")
        if "!" in text[:-2]:
            a, b = text[:-2].split("!", 1)
            candidates.append(f"{b.strip().rstrip('.')} — {a.strip()}")
    if GARA_RE.search(text):
        rest = GARA_RE.sub("", text).strip(" ,!")
        candidates.append(f"Karena {rest}")
        candidates.append(rest)
    if UNBOX_RE.search(text):
        rest = UNBOX_RE.sub("", text).strip(" ,!")
        candidates.append(rest.title() if rest.isupper() else rest)
    if "!" in text and not text.endswith("?!"):
        parts = [p.strip() for p in text.split("!") if p.strip()]
        if len(parts) >= 2:
            candidates.append(f"{parts[1]}: {parts[0]}")
    # Last resort: drop terminal bangs so the shape leaves "bang"/"question".
    candidates.append(text.rstrip("?! ").rstrip() + ".")

    for cand in candidates:
        cand = re.sub(r"\s+", " ", cand).strip()
        if not cand or cand == text:
            continue
        cand = cand[:70]
        if avoid_shape and classify_shape(cand) == avoid_shape:
            continue
        if would_repeat(classify_shape(cand), [avoid_shape, avoid_shape] if avoid_shape else []):
            continue
        return cand
    return text[:70]


def diversify_drama_title(title: str, recent_titles: list[str]) -> str:
    text = (title or "").strip()[:70]
    shapes = [classify_shape(t) for t in recent_titles if t]
    if not would_repeat(classify_shape(text), shapes):
        return text
    avoid = shapes[0] if shapes else classify_shape(text)
    return rewrite_drama_title(text, avoid)[:70]
