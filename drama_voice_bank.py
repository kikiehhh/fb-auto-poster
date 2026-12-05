#!/usr/bin/env python3
"""Voice bank: never throw away a generated TTS line, reuse it when the same character says the same thing.

Bank key (new, documented in the manifest): sha1(cid | voice | normalized text | style)[:20].
The audio files themselves keep their legacy names (line_<sha1(g1|cid|text)[:16]>.wav) so nothing existing breaks.

Reuse order used by drama_auto_produce.voices_stage (before any Gemini call):
  1. working cache (drama_cache/gemini)       - existing behaviour
  2. this episode's archive (audio/<epid>/)    - existing behaviour
  3. ANY other episode archive in audio/*/ whose manifest entry has the same character + voice + normalized
     text + style (this module)               - NEW, works in CI because audio/ is committed to drama-yt
  4. optional extra dir DRAMA_VOICE_BANK_DIR (box copy of the Drive bank)

CLI:  python drama_voice_bank.py build [--extra DIR ...]   rewrite drama_assets/v3/voice_bank_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUDIO = ROOT / "drama_assets" / "v3" / "audio"
MANIFEST = ROOT / "drama_assets" / "v3" / "voice_bank_manifest.json"


def norm_text(t):
    return re.sub(r"\s+", " ", (t or "").strip().lower())


def norm_style(d):
    return re.sub(r"\s+", " ", (d or "").strip().lower())


def bank_key(cid, voice, text, style):
    return hashlib.sha1(f"vb1|{cid}|{voice}|{norm_text(text)}|{norm_style(style)}".encode()).hexdigest()[:20]


def legacy_name(cid, text):
    return "line_" + hashlib.sha1(f"g1|{cid}|{text}".encode()).hexdigest()[:16] + ".wav"


def duration(p):
    try:
        with wave.open(str(p)) as w:
            return round(w.getnframes() / w.getframerate(), 2)
    except Exception:
        return None


def load_manifest(path=MANIFEST):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return {"entries": {}}


def find(cid, voice, text, style, audio=AUDIO, manifest=None, exclude_ep=None):
    """Path of a stored take for (cid, voice, text, style) from another episode / the extra bank dir, or None."""
    try:
        m = manifest if manifest is not None else load_manifest()
        e = m.get("entries", {}).get(bank_key(cid, voice, text, style))
        name = legacy_name(cid, text)
        if e:
            for loc in e.get("files", []):
                p = Path(audio) / loc if not str(loc).startswith("/") else Path(loc)
                if p.name == name and p.exists() and (exclude_ep is None or p.parent.name != exclude_ep):
                    return p
        extra = os.environ.get("DRAMA_VOICE_BANK_DIR")
        if extra:
            for p in Path(extra).rglob(name):
                return p
    except Exception:
        return None
    return None


def restore(cid, voice, text, style, dest_path, **kw):
    """Copy a banked take to dest_path (the working-cache path). True if reused."""
    p = find(cid, voice, text, style, **kw)
    if not p:
        return False
    Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, dest_path)
    return True


def build(eps_dir=None, roster=None, audio=AUDIO, extra=(), out=MANIFEST):
    eps_dir = Path(eps_dir or ROOT / "drama_auto" / "episodes")
    voices = {}
    try:
        for c in json.loads(Path(roster or ROOT / "drama_auto" / "roster.json").read_text())["cast"]:
            voices[c["id"]] = c.get("voice")
    except Exception:
        pass
    # line name -> metadata from episode scripts
    meta = {}
    for ef in sorted(eps_dir.glob("*.json")):
        try:
            ep = json.loads(ef.read_text())
        except Exception:
            continue
        for si, sc in enumerate(ep.get("scenes", []), 1):
            for l in sc.get("lines", []):
                n = legacy_name(l["who"], l["text"])
                meta.setdefault(n, []).append(dict(cid=l["who"], text=l["text"], style=l.get("dir", ""),
                                                   episode=ef.stem, scene=si, emotion=l.get("emo", "")))
    entries = {}
    roots = [Path(audio)] + [Path(x) for x in extra]
    for r in roots:
        for p in sorted(r.rglob("line_*.wav")):
            ms = meta.get(p.name)
            if not ms:
                continue
            m = ms[0]
            v = voices.get(m["cid"]) or ""
            k = bank_key(m["cid"], v, m["text"], m["style"])
            loc = str(p.relative_to(audio)) if r == Path(audio) else str(p)
            e = entries.setdefault(k, dict(character=m["cid"], voice=v, text=m["text"], style=m["style"],
                                           emotion=m["emotion"], uses=sorted({f"{x['episode']}#s{x['scene']}" for x in ms}),
                                           duration=duration(p), legacy_file=p.name, files=[]))
            if loc not in e["files"]:
                e["files"].append(loc)
    Path(out).write_text(json.dumps({"version": 1, "key": "sha1('vb1|cid|voice|normtext|style')[:20]",
                                     "entries": entries}, ensure_ascii=False, indent=1, sort_keys=True))
    return entries


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        ex = [a for a in sys.argv[3:]] if len(sys.argv) > 2 and sys.argv[2] == "--extra" else []
        print("entries:", len(build(extra=ex)))
    else:
        print(__doc__)
