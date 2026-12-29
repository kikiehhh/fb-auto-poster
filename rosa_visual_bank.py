"""Curated reusable stock footage and deterministic non-overlapping shot slices.

Do not redistribute raw stock files in Git. Only request vetted IDs through the
existing Pixabay API, and use picture only in the original narrated production.
"""
from __future__ import annotations

import math
import re

LICENSE = "https://pixabay.com/service/license-summary/"
# Source pages verified 2026-12-29; all 8 IDs absent from existing posted ledger.
# A selection can be used only when its explicit subject matches the fact's
# keywords, and its actual API tags/duration are subsequently validated.
CURATED = (
    (86259, "lumosajans", "https://pixabay.com/videos/laboratory-microscope-science-86259/", ("laboratory", "microscope", "microscopy")),
    (55990, "Sachingh", "https://pixabay.com/videos/earth-moon-space-galaxy-planet-55990/", ("earth moon", "solar system", "moon orbit", "planet earth")),
    (110877, "ChristianBodhi", "https://pixabay.com/videos/jellyfish-underwater-ocean-water-110877/", ("jellyfish", "medusa")),
    (290688, "TonyDias7", "https://pixabay.com/videos/wave-ocean-sea-beach-shoreline-290688/", ("ocean waves", "sea waves", "ocean wave", "surf", "tide", "shoreline")),
    (85837, "JoshuaWoroniecki", "https://pixabay.com/videos/trees-woods-forest-sunlight-85837/", ("forest", "woodland", "sunlight trees")),
    (55718, "tommyvideo", "https://pixabay.com/videos/pyramid-giza-egypt-desert-sand-55718/", ("pyramid", "pyramids", "giza")),
    (94746, "NickiAnimations", "https://pixabay.com/videos/heart-human-heart-anatomy-organ-94746/", ("human heart", "heart anatomy", "heartbeat", "heart beating")),
    (237755, "Engin_Akyurt", "https://pixabay.com/videos/river-flowing-water-forest-tree-237755/", ("river", "freshwater", "water flow")),
)
SHORT_EXTRA_CLIPS = 8

def curated_candidates(keywords, used):
    # Match full words/phrases, not substrings (e.g. "driver" != "river").
    normalized = [" ".join(re.findall(r"[a-z0-9]+", str(kw).lower())) for kw in keywords]
    return [row for row in CURATED if row[0] not in used
            and any(" " + term + " " in " " + kw + " "
                    for term in row[3] for kw in normalized)]

def unique_clip_ids(*groups):
    """Preserve first use order and record each actual visual ID once."""
    return list(dict.fromkeys(int(hit["id"]) for group in groups for hit in group))

def plan_slices(shots, source_durations, gap=0.08, allow_reuse_after_exhaustion=False):
    """Return one or more segments covering the exact planned timeline.

    Every source is used at most once until all other eligible sources have
    been considered. If extra material is needed, seek to a fresh, disjoint
    range in that source; never loop to its old offset. Black intervals need
    no stock. Split only when the remaining unused range is shorter than a
    requested interval, rather than reusing identical frames or losing video.
    """
    durations = [max(0., float(d) - gap) if math.isfinite(float(d)) else 0.
                 for d in source_durations]
    positions = [0.] * len(durations)
    counts = [0] * len(durations)
    result = []
    previous = None
    pass_index = 0
    for shot in shots:
        take = float(shot["duration"])
        if not math.isfinite(take) or take <= 0:
            raise ValueError("Invalid visual interval")
        if shot["kind"] == "black":
            result.append(dict(shot, source=None, offset=None))
            continue
        left = take
        start = float(shot.get("start", 0))
        while left > 0.00001:
            available = [i for i, d in enumerate(durations)
                         if d - positions[i] >= min(left, 0.8)]
            if not available:
                if not allow_reuse_after_exhaustion or not any(d >= min(left, 0.8) for d in durations):
                    raise ValueError("Insufficient unused stock footage for visual timeline")
                # A 14-minute program may exceed all 30 source durations.
                # Use a different initial offset in a subsequent pass, only
                # after no remaining source can cover even a minimal slice.
                pass_index += 1
                positions = [min(1.5 * (1 + pass_index % 3), max(0., d - min(left, 0.8))) for d in durations]
                counts = [0] * len(durations)
                available = [i for i,d in enumerate(durations)
                             if d - positions[i] >= min(left, 0.8) - 0.00001]
            whole = [i for i in available if durations[i] - positions[i] >= left]
            pool = whole or available
            # Prefer fresh clips, then non-adjacent clips, then available duration.
            i = min(pool, key=lambda j: (counts[j] > 0, j == previous,
                                        counts[j], j if whole else -(durations[j] - positions[j])))
            usable = durations[i] - positions[i]
            piece = min(left, usable)
            # Avoid a sub-0.8s tail; use a shorter valid split when possible.
            if 0 < left - piece < 0.8 and piece > 1.6:
                piece = left - 0.8
            result.append(dict(shot, source=i, offset=positions[i],
                               start=start, duration=piece, pass_index=pass_index))
            positions[i] += piece + gap
            counts[i] += 1
            previous = i
            start += piece
            left -= piece
    return result
