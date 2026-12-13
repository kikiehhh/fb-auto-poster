"""Mas Suzuki's permanent trait (owner t859u): every time he drives passengers he blasts a RANDOM track at FULL volume,
so the passengers can barely hear each other (they shout, mishear; subtitles carry the words).

apply(ep) - used by build_module/satpam for every future episode: an angkot scene with Suzuki driving and no DJ cue
gets a random original track (drama_music_rs.SUZUKI_POOL, all synthesized by us / CC0-safe) at gain 1.15 + 'now
playing' label, a different track than the episode's previous Suzuki cue, and every passenger line gets the
'BERTERIAK karena musik' delivery. Deterministic per episode id (re-renders pick the same tracks)."""
from __future__ import annotations

import random

SHOUT = "BERTERIAK keras karena musik angkot Mas Suzuki full volume"
GAIN = 1.15


def _pool():
    try:
        import drama_music_rs as MR
        return list(MR.SUZUKI_POOL), dict(MR.SUZUKI_LABELS)
    except Exception:  # noqa
        p = ["dj_funkot_ugal", "dj_kazoo_kocak", "dj_cicit_bebek", "dj_koplo_mabuk", "dj_drop_dulu"]
        return p, {k: k.replace("_", " ").upper() for k in p}


def _cues(sc):
    out = []
    for x in list(sc.get("steps") or []) + list(sc.get("intro") or []):
        out.append(x)
    for l in sc.get("lines") or []:
        out += list(l.get("before") or []) + list(l.get("after") or [])
    return [x for x in out if x.get("do") == "music" and str(x.get("track") or "").startswith("dj_")]


def apply(ep):
    fixes = []
    pool, labels = _pool()
    rnd = random.Random(str(ep.get("id") or ep.get("title") or "ep"))
    last = None
    for si, sc in enumerate(ep.get("scenes") or []):
        if sc.get("set") != "angkot_dalam" or "suzuki" not in (sc.get("cast") or []):
            continue
        cues = _cues(sc)
        if cues:
            last = cues[-1].get("track")
        else:
            lines = sc.get("lines") or []
            if not lines:
                continue
            choices = [t for t in pool if t != last] or pool
            tr = rnd.choice(choices)
            last = tr
            cue = dict(do="music", track=tr, label=labels.get(tr, "")[:48], gain=GAIN, mode="loop", dur=0.0, wait=False, offset=0.0)
            lines[0].setdefault("before", []).insert(0, cue)
            fixes.append(f"(suzuki) scene {si}: random full-volume track {tr}")
        for l in sc.get("lines") or []:
            d = l.get("dir") or ""
            if "BERTERIAK" not in d and "bisik" not in d:
                l["dir"] = (SHOUT + (", " + d if d else ""))[:160]
    return fixes
