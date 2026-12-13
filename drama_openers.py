"""Bayu's opening line must change every episode (owner t859u: 'jangan selalu bilang penonton... rekor baru').

Used by drama_auto_writer: the prompt lists the last openers + a rotating suggested style, and validate() rejects a
script whose first Bayu line repeats the stale 'Halo guys / penonton / rekor baru' formula or is too close to a
recent opener (the writer then retries)."""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

EPS = Path(__file__).resolve().parent / "drama_auto" / "episodes"
STALE_RX = re.compile(r"(penonton.{0,40}rekor|rekor.{0,12}baru|balik lagi (sama|bareng) bayu|halo,? guys,? balik lagi)", re.I)
STYLES = [
    "langsung di tengah aksi (Bayu sudah lari/ngos-ngosan/kepleset saat kamera nyala)",
    "berbisik ke kamera karena sedang mengendap",
    "pertanyaan aneh ke penonton ('Kalian pernah nggak sih...?')",
    "salah sapa: Bayu ngira kamera mati, ternyata sudah live",
    "pamer benda/ide baru dengan heboh (bukan angka penonton)",
    "Bayu ngomong ke orang lain dulu, baru sadar sedang direkam",
    "laporan cuaca/lokasi ala reporter TV yang lebay",
    "curhat singkat yang langsung dipotong kejadian lucu",
]


def first_bayu_line(ep):
    for sc in ep.get("scenes") or []:
        for l in sc.get("lines") or []:
            if l.get("who") == "bayu":
                return l.get("text") or ""
    return ""


def recent_openers(n=4, before=None, eps_dir=EPS):
    files = sorted(Path(eps_dir).glob("ep*.json"))
    out = []
    for f in files:
        if before and f.stem >= before:
            continue
        try:
            t = first_bayu_line(json.loads(f.read_text(encoding="utf-8")))
        except Exception:  # noqa
            continue
        if t:
            out.append(t)
    return out[-n:]


def problems(text, recent):
    """[] if the opener is fresh."""
    if not text:
        return []
    p = []
    if STALE_RX.search(text):
        p.append(f"pembuka Bayu basi ('penonton... rekor baru' / 'halo guys balik lagi'): {text[:60]!r}")
    for r in recent:
        if difflib.SequenceMatcher(None, text.lower(), r.lower()).ratio() > 0.6:
            p.append(f"pembuka Bayu terlalu mirip episode sebelumnya: {text[:50]!r} ~ {r[:50]!r}")
            break
    return p


def prompt_rule(ep_num, recent=None):
    recent = recent_openers(4, before=f"ep{int(ep_num):02d}") if recent is None else recent
    style = STYLES[int(ep_num) % len(STYLES)]
    shown = " | ".join(repr(r[:70]) for r in recent) or "-"
    return ("PEMBUKA BAYU (WAJIB BEDA TIAP EPISODE): kalimat pertama Bayu jangan pakai rumus 'Halo guys, balik lagi', "
            "'penonton...' atau 'rekor baru'. Pembuka 4 episode terakhir (JANGAN mirip): " + shown +
            f". Gaya pembuka yang disarankan untuk episode ini: {style}. Hook dalam 3 detik pertama.")
