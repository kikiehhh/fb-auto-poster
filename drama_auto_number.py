"""Public YouTube 'Eps. N' numbering vs internal episode ids (ep12, short_ep12, ...).

Internal ep10 and ep11 were published and then deleted from YouTube on purpose so the
Udin & Suzuki arc (internal ep12+) can follow Eps. 9 as public Eps. 10, 11, ...
Those ids stay in published.json (and in withdrawn_episodes) so they are never re-uploaded.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

A = Path(__file__).resolve().parent / "drama_auto"

# Fallback if config / published.json is missing.
DEFAULT_WITHDRAWN = ("ep10", "ep11")


def _cfg():
    p = A / "config.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _pub():
    p = A / "published.json"
    return json.loads(p.read_text()) if p.exists() else {"videos": []}


def base_episode_id(epid: str) -> str:
    """short_ep12 -> ep12; ep03_fixed -> ep03; ep12 -> ep12."""
    epid = str(epid or "")
    if epid.startswith("short_"):
        epid = epid[len("short_"):]
    for suf in ("_fixed", "_repaired", "_replaced"):
        if epid.endswith(suf) and len(epid) > len(suf):
            return epid[:-len(suf)]
    return epid


def internal_eps_number(epid) -> int:
    m = re.search(r"(\d+)", str(epid or ""))
    return int(m.group(1)) if m else 0


def withdrawn_ids(cfg=None, pub=None) -> set[str]:
    """Internal episode ids that must never be uploaded again (ep10, ep11, ...)."""
    cfg = cfg if cfg is not None else _cfg()
    pub = pub if pub is not None else _pub()
    out = {base_episode_id(x) for x in (cfg.get("withdrawn_episodes") or DEFAULT_WITHDRAWN)}
    for v in pub.get("videos") or []:
        if v.get("withdrawn") or v.get("never_reupload"):
            out.add(base_episode_id(v.get("episode_id") or ""))
    out.discard("")
    return out


def is_withdrawn(epid, cfg=None, pub=None) -> bool:
    return base_episode_id(epid) in withdrawn_ids(cfg, pub)


def public_eps_number(epid, num=None, cfg=None, pub=None) -> int:
    """YouTube-facing Eps. N. Internal ep12+ continue after the last still-public episode (ep09 = 9).

    Withdrawn episodes with a smaller internal number are skipped, so ep12 -> 10, ep13 -> 11, ...
    ep01–ep09 (and the withdrawn ep10–ep11 themselves) keep their original numbers.
    """
    if isinstance(num, dict):
        # Caller passed cfg as the second positional argument.
        cfg = num if cfg is None else cfg
        num = None
    n = int(num) if num is not None else internal_eps_number(epid)
    if n <= 0:
        n = internal_eps_number(epid)
    # Withdrawn episodes keep the number they were originally published under (they are never re-titled).
    if is_withdrawn(epid, cfg, pub):
        return n
    before = sum(1 for w in withdrawn_ids(cfg, pub) if 0 < internal_eps_number(w) < n)
    return n - before

def next_full_episode(pub, cfg=None) -> str:
    """Return the next serial episode after the latest published full episode."""
    withdrawn = withdrawn_ids(cfg, pub)
    published = {
        base_episode_id(row["episode_id"]) for row in pub.get("videos", [])
        if not str(row.get("episode_id", "")).startswith("short_")
        and re.fullmatch(r"ep[0-9]+", base_episode_id(row.get("episode_id")))
    }
    number = max(map(internal_eps_number, published), default=0) + 1
    while f"ep{number:02d}" in withdrawn:
        number += 1
    return f"ep{number:02d}"
