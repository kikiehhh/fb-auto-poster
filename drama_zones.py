"""Walkable ground and car-seat slots (BT-49 / t847u).

Water and sky are never walkable. Characters stand only on a dock, bank, sand,
grass or floor. Fishing is done from the dock or bank; the line lands in the water.
Car interiors have named seats: the driver is always in the front seat at the wheel,
passengers go in the front passenger seat or the rear bench.

Plate coordinates: 1920x1080, y down, feet of a standing character at y=FLOOR (1000).
Pure geometry, no I/O, no dependency on the set drawers (avoids circular imports).
"""
from __future__ import annotations

FLOOR = 1000.0
PPU = 6.4
MIN_GAP = 330.0
# how close a foot can sit to a walkable-rect edge (half a body + margin)
EDGE = 80.0

# rect = (x0, y0, x1, y1). A point is inside if x0 <= x <= x1 and y0 <= y <= y1.
# "ground" = walkable. "water" = fishing target, not walkable.
# Cabin sets use "seats" instead of ground (see SEATS).

ZONES = {
    # Danau Diamond: wooden dock in the foreground; open water behind it and to the right.
    # Dock poly (60,880)-(1150,880)-(1190,1080)-(-20,1080) -> at y=1000, x ≈ 12..1174.
    "danau_diamond": {
        "ground": [(40, 880, 1170, 1080)],
        "water": [(0, 600, 1920, 878), (1170, 878, 1920, 1080)],
    },
    # Concrete path / stools on the left, pond on the right (lip at x=1080).
    "pemancingan": {
        "ground": [(0, 640, 1070, 1080)],
        "water": [(1080, 660, 1920, 1080)],
    },
    # Grassy left bank; river occupies the bottom-right.
    # River left edge at y=1000 ≈ x=1120.
    "sungai_mancing": {
        "ground": [(0, 640, 1080, 1080)],
        "water": [(1100, 560, 1920, 1080)],
    },
    # Concrete embankment on the left; reservoir to the right / above.
    "waduk": {
        "ground": [(0, 760, 1120, 1080)],
        "water": [(0, 500, 1920, 758), (1120, 758, 1920, 1080)],
    },
    # Sand in the foreground (y>=760); the sea is higher up the plate.
    "pantai": {
        "ground": [(0, 760, 1920, 1080)],
        "water": [(0, 520, 1920, 758)],
    },
    # Pararel 'sungai': bank under the characters (y>=900); river is mid-plate.
    "sungai": {
        "ground": [(0, 900, 1920, 1080), (300, 560, 1620, 620)],  # bank + bridge deck
        "water": [(0, 700, 1920, 898)],
    },
}

# Default outdoor ground strip (typical _ground / _grass starting ~860).
DEFAULT_GROUND = [(0, 820, 1920, 1080)]

# Named seats for every cabin. row='front' is at the wheel / front passenger;
# row='rear' is the back bench (closer to a rear camera, larger).
# Indonesia: left-hand traffic, but this MPV is staged driver-on-the-LEFT of the frame
# (wheel is drawn at x=620 in mobil_depan).
SEATS = {
    "mobil_depan": {
        "driver": dict(x=620.0, y=1010.0, pose="sit", act="nyetir", scale=1.0, row="front", view=None),
        "front":  dict(x=1300.0, y=1010.0, pose="sit", act=None, scale=1.0, row="front", view=None),
    },
    "mobil_belakang": {
        # Camera is on the rear bench looking forward: front occupants are farther
        # (higher on the plate, smaller) so they sit in the FRONT seats, not the back.
        "driver": dict(x=700.0, y=860.0, pose="drive", act=None, scale=0.72, row="front", view="back"),
        "front":  dict(x=1220.0, y=860.0, pose="sit", act=None, scale=0.72, row="front", view="back"),
        "rear_l": dict(x=400.0, y=1040.0, pose="sit", act=None, scale=1.05, row="rear", view="back"),
        "rear_r": dict(x=1520.0, y=1040.0, pose="sit", act=None, scale=1.05, row="rear", view="back"),
    },
    "mobil_dashboard": {},  # POV of the dash: no seated bodies
}


def _in_rect(x, y, r):
    x0, y0, x1, y1 = r
    return x0 <= x <= x1 and y0 <= y <= y1


def zone(bg):
    return ZONES.get(bg) or {}


def is_cabin(bg):
    return bg in SEATS


def is_water(bg, x, y):
    for r in zone(bg).get("water") or ():
        if _in_rect(x, y, r):
            return True
    return False


def is_walkable(bg, x, y=FLOOR):
    """True iff a character's feet at (x, y) stand on dock / bank / sand / floor / a seat, never on water or sky."""
    if is_cabin(bg):
        for s in (SEATS.get(bg) or {}).values():
            if abs(x - s["x"]) <= 120 and abs(y - s["y"]) <= 80:
                return True
        return False
    z = zone(bg)
    ground = z.get("ground") or DEFAULT_GROUND
    if any(_in_rect(x, y, r) for r in ground):
        return not is_water(bg, x, y)
    return False


def walkable_spans(bg, y=FLOOR, margin=EDGE):
    """Inclusive [lo, hi] x-spans that are walkable at foot y, shrunk by `margin`."""
    if is_cabin(bg):
        # each seat is its own tiny span
        return [(s["x"], s["x"]) for s in (SEATS.get(bg) or {}).values()]
    z = zone(bg)
    ground = z.get("ground") or DEFAULT_GROUND
    spans = []
    for x0, y0, x1, y1 in ground:
        if y0 <= y <= y1:
            a, b = x0 + margin, x1 - margin
            if b > a:
                spans.append((a, b))
    # subtract water at this y
    out = []
    for a, b in spans:
        cuts = [a]
        for x0, y0, x1, y1 in z.get("water") or ():
            if y0 <= y <= y1 and x0 < b and x1 > a:
                cuts.extend((x0, x1))
        cuts.append(b)
        cuts = sorted(cuts)
        for i in range(0, len(cuts) - 1):
            lo, hi = cuts[i], cuts[i + 1]
            mid = (lo + hi) / 2
            if hi - lo >= 40 and is_walkable(bg, mid, y):
                # also shrink away from water edges
                if is_water(bg, lo, y):
                    lo = lo + margin
                if is_water(bg, hi, y):
                    hi = hi - margin
                if hi > lo:
                    out.append((lo, hi))
    return out or [(margin, 1920 - margin)]


def clamp_x(bg, x, y=FLOOR):
    """Nearest walkable x at this y (the original x if already walkable)."""
    if is_walkable(bg, x, y):
        return float(x)
    best, bd = x, 1e9
    for lo, hi in walkable_spans(bg, y, margin=EDGE):
        v = min(max(x, lo), hi)
        d = abs(v - x)
        if d < bd:
            best, bd = v, d
    return float(best)


def pack_xs(bg, xs, y=FLOOR, min_gap=MIN_GAP):
    """Snap a list of x positions onto walkable ground, keep order, keep a gap."""
    xs = [float(x) for x in xs]
    if not xs:
        return xs
    spans = walkable_spans(bg, y)
    if not spans:
        return xs
    # prefer the widest span
    lo, hi = max(spans, key=lambda s: s[1] - s[0])
    n = len(xs)
    need = (n - 1) * min_gap
    if hi - lo < need:
        min_gap = max(220.0, (hi - lo) / max(1, n - 1))
        need = (n - 1) * min_gap
    # keep relative order
    order = sorted(range(n), key=lambda i: xs[i])
    start = min(max((lo + hi - need) / 2, lo), hi - need)
    placed = [0.0] * n
    # try to stay close to the original x, then resolve collisions inside the span
    raw = [min(max(xs[i], lo), hi) for i in range(n)]
    cur = start
    for k, i in enumerate(order):
        v = raw[i]
        if k == 0:
            v = min(max(v, lo), hi - need)
        else:
            v = max(v, cur + min_gap)
            v = min(v, hi - (n - 1 - k) * min_gap)
        placed[i] = v
        cur = v
    return placed


def face_water(bg, x, y=FLOOR):
    """+1 = cast / face to the right (screen-right), -1 = to the left, toward the water."""
    # Probe a few steps each side: the side that hits water first wins.
    for dist in (80, 160, 280, 420, 700):
        r = is_water(bg, x + dist, y - 200) or is_water(bg, x + dist, y)
        l = is_water(bg, x - dist, y - 200) or is_water(bg, x - dist, y)
        if r and not l:
            return 1
        if l and not r:
            return -1
    # open water is often "ahead" (higher on the plate = smaller y), default face right
    return 1 if x < 1200 else -1


def entry_x(bg, target_x, y=FLOOR):
    """Off-screen start for a walk-on that does not cross water."""
    # Walk from the side whose path to target stays on ground.
    for start in (-220.0, 2140.0):
        ok = True
        for k in range(1, 12):
            u = k / 12
            xx = start + (target_x - start) * u
            if 0 <= xx <= 1920 and not is_walkable(bg, xx, y):
                ok = False
                break
        if ok:
            return start
    # fallback: the side of the widest walkable span
    spans = walkable_spans(bg, y)
    lo, hi = max(spans, key=lambda s: s[1] - s[0]) if spans else (200, 1700)
    return -220.0 if abs(target_x - lo) <= abs(target_x - hi) else 2140.0


def landing_world(bg, x, y=FLOOR, side=1):
    """A point in the water in front of the angler (world px), or None."""
    z = zone(bg)
    water = z.get("water") or ()
    if not water:
        return None
    # Prefer "ahead" into the lake (smaller y, mid-ground) on the fishing side.
    cands = []
    for dx, dy in ((side * 240, -260), (side * 360, -220), (side * 180, -300),
                   (side * 280, -80), (side * 400, 0), (side * 200, -180)):
        wx, wy = x + dx, y + dy
        if is_water(bg, wx, wy):
            cands.append((wx, wy))
    if cands:
        return cands[0]
    # any water rect, pick a point inset toward the character
    x0, y0, x1, y1 = water[0]
    wx = min(max(x + side * 200, x0 + 40), x1 - 40)
    wy = min(max(y - 240, y0 + 30), y1 - 30)
    return (wx, wy)


def landing_local(bg, x, y=FLOOR, side=1, scale=1.0):
    """Bobber landing in rig units (origin at the feet, y up = negative)."""
    w = landing_world(bg, x, y, side)
    if not w:
        return (side * 16.0, -6.0)
    k = PPU * max(0.35, float(scale) or 1.0)
    return ((w[0] - x) / k, (w[1] - y) / k)


def assign_seats(bg, driver, others):
    """Map character ids to seat dicts. Driver is always the front seat at the wheel."""
    seats = SEATS.get(bg) or {}
    out = {}
    if not seats:
        return out
    if driver and "driver" in seats:
        out[driver] = dict(seats["driver"], role="driver")
    # fill remaining: front passenger first, then rear_l, rear_r (never the driver seat)
    order = [k for k in ("front", "rear_l", "rear_r") if k in seats]
    rest = [c for c in others if c and c != driver]
    for c, k in zip(rest, order):
        out[c] = dict(seats[k], role=k)
    return out


def apply_seat(actor, seat):
    """Write seat fields onto an actor dict used by build_module / compile_episode."""
    actor["x"] = float(seat["x"])
    actor["y"] = float(seat["y"])
    actor["pose"] = seat.get("pose") or "sit"
    if seat.get("scale"):
        actor["scale"] = float(seat["scale"])
    if seat.get("view"):
        actor["view"] = seat["view"]
        actor["look"] = "auto"
        actor["turn"] = "auto"
    if seat.get("act"):
        actor["act"] = seat["act"]
    elif seat.get("row") == "front" and seat.get("pose") == "drive":
        actor.pop("act", None)
    return actor


def check_footing(bg, cid, x, y=FLOOR, pose=None, act=None, scale=None):
    """A short problem string if this placement is illegal, else None."""
    if cid in ("kunti", "suster_ngesot", "hantu_dokter") or cid == "ghost":
        return None
    if x < -60 or x > 1980:     # entering / leaving: the feet are outside the frame
        return None
    if bg == "angkot_dalam":    # fixed bench seats, checked by drama_satpam.check_angkot_seats
        return None
    if is_cabin(bg):
        seats = SEATS.get(bg) or {}
        if not seats:
            return None
        # match nearest seat
        near = min(seats.items(), key=lambda kv: abs(kv[1]["x"] - x) + abs(kv[1]["y"] - y))
        role, s = near
        if abs(s["x"] - x) > 140 or abs(s["y"] - y) > 100:
            return f"{cid} is not in a seat in {bg} (at x={x:.0f},y={y:.0f})"
        if act == "nyetir" or pose == "drive":
            if role != "driver" or s.get("row") != "front":
                return f"{cid} is driving from the {role} seat in {bg} (driver must be in the front seat at the wheel)"
        return None
    if is_water(bg, x, y):
        return f"{cid} is standing on the water in {bg} (x={x:.0f},y={y:.0f})"
    if bg in {"tangga", "gedung_tangga"} and 0 <= x <= 1920:
        from drama_sets_komplek import foot_y

        tread = foot_y(bg, x, FLOOR)
        step = foot_y(bg, x, FLOOR, walking=True)
        if min(tread, step) - 1 <= y <= max(tread, step) + 1:
            return None
        return f"{cid} is off the stair tread in {bg} (x={x:.0f},y={y:.0f})"
    if not is_walkable(bg, x, y):
        kind = "the sky" if y < 700 else "unwalkable ground"
        return f"{cid} is standing on {kind} in {bg} (x={x:.0f},y={y:.0f})"
    return None
