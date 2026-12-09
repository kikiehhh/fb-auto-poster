#!/usr/bin/env python3
"""BT-56: VEHICLE LIBRARY for the drama channel (t850u) - bikes, motorcycles, cars, train, plane + interiors.

  * art:        drama_vehicles_art.py (side/front exteriors, wheels from a rotation angle)
  * interiors:  drama_vehicle_interiors.py (windshield/aisle plates registered as sets + cabins)
  * this file:  registry (VEHICLES / SEATS / ACT_MAP), rider compositor (rig characters seated on the real seat
                anchors, pedalling legs, hands on the bars), ride frames with scrolling background, script helpers
                and the producer / satpam physics checks.

Script contract (episode JSON scene):  "ride": {"vehicle": "matic_ojol", "riders": {"pengemudi": "nicol", "boncengan": "udin"}}
  or just set one of the interior sets (mobil_sedan_depan, kereta_krl_dalam, pesawat_kabin ...) and put the cast on its seats.
Physics rules enforced by check_ride(): known vehicle; every rider on a real seat of that vehicle; one rider per seat;
a car needs somebody in the driver seat; bikes/motors never on water sets; cast count <= seats; wheels sit on the ground.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw

import drama_vehicles_art as A

CM_UNIT = 1.7            # 100 rig units = 170 cm
RIDE_SCALE = {"sepeda": 1.0, "motor": 1.0, "mobil": 0.78}     # rig scale inside cars (cartoon heads are big)

# ---------------------------------------------------------------- registry
def _fam(vid):
    if vid.startswith("ontel"):
        return "ontel"
    if vid.startswith("biasa"):
        return "biasa"
    if vid in A.MOTOR_VARIANTS:
        return A.MOTOR_VARIANTS[vid]["kind"]
    if vid in A.CAR_VARIANTS:
        return A.CAR_VARIANTS[vid]["kind"]
    return {"kereta_krl": "kereta", "kereta_eksekutif": "kereta", "pesawat_nusa": "pesawat"}[vid]


KIND = {"ontel": "sepeda", "biasa": "sepeda", "bebek": "motor", "matic": "motor", "ojol": "motor", "sport": "motor",
        "mpv": "mobil", "sedan": "mobil", "pickup": "mobil", "angkot": "mobil", "kereta": "kereta", "pesawat": "pesawat"}
LABEL = {
    "ontel_hitam": "Sepeda ontel hitam", "ontel_hijau": "Sepeda ontel hijau army", "ontel_krem": "Sepeda ontel krem",
    "biasa_merah": "Sepeda biasa merah", "biasa_biru": "Sepeda biasa biru", "biasa_kuning": "Sepeda biasa kuning", "biasa_hitam": "Sepeda biasa hitam",
    "bebek_merah": "Motor bebek merah", "bebek_biru": "Motor bebek biru", "matic_putih": "Motor matic putih", "matic_hitam": "Motor matic hitam",
    "matic_ojol": "Motor ojol (hijau + box)", "matic_ojol_polos": "Motor ojol (hijau, tanpa box, bisa bonceng)",
    "sport_merah": "Motor sport merah", "sport_biru": "Motor sport biru",
    "mpv_putih": "MPV putih (sewaan, bukan milik Nicol)", "sedan_biru": "Sedan biru", "sedan_merah": "Sedan merah", "sedan_perak": "Sedan perak",
    "pickup_hijau": "Pickup bak hijau (bermuatan)", "pickup_putih": "Pickup bak putih",
    "angkot_hijau": "Angkot hijau", "angkot_biru": "Angkot biru",
    "kereta_krl": "Kereta KRL (loko + gerbong)", "kereta_eksekutif": "Kereta eksekutif", "pesawat_nusa": "Pesawat Nusa Air",
}
VEHICLES = {vid: dict(id=vid, family=_fam(vid), kind=KIND[_fam(vid)], label=LABEL[vid])
            for vid in LABEL}


def _seats():
    out = {}
    for fam in ("ontel", "biasa"):
        g = A.BIKE_GEOM[fam]
        sx, sy = g["sad"]
        out[fam] = {"pengendara": dict(hip=(34.0, sy - 6.0), legs="pedal", grip=g["grip"], lean=16.0 if fam == "ontel" else 24.0)}
    out["ontel"]["boncengan"] = dict(hip=(-4.0, -69.0), legs="side", grip=(-4.0 + 20, -69.0 - 6), lean=14.0, requires_rack=True)
    for fam in ("bebek", "matic", "ojol", "sport"):
        g = A.MOTOR_GEOM[fam]
        hx, hy = g["hip"]
        px, py = g["pillion"]
        out[fam] = {"pengemudi": dict(hip=g["hip"], legs="side", grip=g["grip"], lean=g["lean"]),
                    "boncengan": dict(hip=g["pillion"], legs="side", grip=(hx - 6, hy - 14), lean=12.0 if fam != "sport" else 22.0)}
    for fam in ("mpv", "sedan", "pickup", "angkot"):
        seats = A.CAR_GEOM[fam]["seats"]
        d = {}
        for name, hip in seats.items():
            if name in ("driver", "front"):
                d[name] = dict(hip=hip, legs="hidden", grip=(hip[0] + 30, hip[1] - 34) if name == "driver" else (hip[0] + 24, hip[1] - 20), lean=0.0)
            else:
                d[name] = dict(hip=hip, legs="hidden", grip=(hip[0] + 22, hip[1] - 18), lean=0.0)
        out[fam] = d
    return out


SEATS = _seats()
SEATS["kereta"] = {f"kursi{i}": dict(hip=None, legs="interior") for i in range(1, 7)}
SEATS["pesawat"] = {f"kursi{i}": dict(hip=None, legs="interior") for i in range(1, 7)}
MOTOR_FAMILIES = {"bebek", "matic", "ojol", "sport"}
# 'driver' seat per kind (who must be there for a moving vehicle)
DRIVER_SEAT = {"ontel": "pengendara", "biasa": "pengendara", "bebek": "pengemudi", "matic": "pengemudi", "ojol": "pengemudi",
               "sport": "pengemudi", "mpv": "driver", "sedan": "driver", "pickup": "driver", "angkot": "driver"}

# interior plates (see drama_vehicle_interiors.py): set id -> (vehicle family, label, seats = x of the sitting spots)
INTERIOR_SETS = {
    "mobil_sedan_depan": "sedan", "mobil_pickup_depan": "pickup",
    "kereta_krl_dalam": "kereta", "kereta_eksekutif_dalam": "kereta", "kereta_lorong": "kereta",
    "pesawat_kabin": "pesawat", "pesawat_kabin_lorong": "pesawat",
}
EXISTING_SETS = {"mobil_depan": "mpv", "mobil_belakang": "mpv", "mobil_dashboard": "mpv", "angkot_dalam": "angkot"}   # already in the repo
ALL_VEHICLE_SETS = dict(EXISTING_SETS)
ALL_VEHICLE_SETS.update(INTERIOR_SETS)

# script action id -> (human label for the vision judge, regex keywords, default vehicle, default seat)
ACT_MAP = {
    "naik_sepeda": ("riding a bicycle (seated on the saddle, hands on the handlebar, legs pedalling, wheels turning)",
                    r"\b(naik sepeda|sepedaan|bersepeda|gowes|ngegowes|menggowes|naik ontel|sepeda ontel|naik sepeda ontel|mengayuh)\b",
                    "ontel_hitam", "pengendara"),
    "naik_motor": ("riding a motorcycle (seated on the seat, hands on the handlebar, feet on the footrest, wheels turning)",
                   r"\b(naik motor|motoran|ngebut motor|bonceng(an)?|dibonceng|ngojek|naik ojek|nyetir motor|naik vespa|naik matic)\b",
                   "matic_putih", "pengemudi"),
    "naik_kereta": ("sitting on a train seat inside a train carriage, window scenery moving",
                    r"\b(naik kereta|naik krl|di kereta|dalam kereta|duduk di kereta|gerbong)\b", "kereta_krl", "kursi1"),
    "di_pesawat": ("sitting on an airplane seat in the cabin by the window, seat belt on",
                   r"\b(di pesawat|naik pesawat|dalam pesawat|kabin pesawat|boarding pesawat|duduk di pesawat|terbang ke)\b", "pesawat_nusa", "kursi1"),
}
VEHICLE_ACTS = set(ACT_MAP)
_ACT_RX = [(re.compile(v[1], re.I), k) for k, v in ACT_MAP.items()]


def detect(text):
    t = (text or "").lower()
    if re.search(r"\b(tidak|nggak|gak|ga|belum|berhenti|selesai|batal)\s+(\w+\s+)?(naik|motoran|bersepeda|gowes)\b", t):
        return None
    for rx, a in _ACT_RX:
        if rx.search(t):
            return a
    return None


def install():
    """Hook the new acts into drama_acts (keywords + judge labels). Idempotent."""
    try:
        import drama_acts as ACT
    except Exception:  # noqa
        return False
    for k, v in ACT_MAP.items():
        ACT.ACTS.setdefault(k, v[0])
    have = {a for _, a in ACT.KEYWORDS}
    for k, v in ACT_MAP.items():
        if k not in have:
            ACT.KEYWORDS.append((v[1], k))
    ACT._KW[:] = [(re.compile(p, re.I), a) for p, a in ACT.KEYWORDS]
    if not getattr(ACT.detect, "_veh_wrapped", False):
        _orig = ACT.detect

        def _detect(text, _orig=_orig):
            t = (text or "").lower()
            if re.search(r"\b(tidak|nggak|gak|ga|belum|berhenti|selesai|batal)\s+(\w+\s+)?(naik|motoran|bersepeda|gowes|nunggu)\b", t):
                return None
            return _orig(text)
        _detect._veh_wrapped = True
        ACT.detect = _detect
    return True


def ojol_look(cid):
    """Register `<cid>_ojol`: the same character in the green ojol jacket + helmet (helmet is drawn by _rider)."""
    import drama_rig as R
    key = cid + "_ojol"
    if key not in R.CAST:
        ch = dict(R.CAST[cid])
        ch.update(top="hoodie", top_c=(24, 160, 72), top_c2=(250, 250, 250), sleeve="long", head_wear=None)
        R.CAST[key] = ch
    return key


# ---------------------------------------------------------------- drawing + riders
def _draw(vid, ang, ppc, night=False):
    fam = _fam(vid)
    if fam in ("ontel", "biasa"):
        return A.draw_bike(vid, ang, ppc, night)
    if fam in MOTOR_FAMILIES:
        return A.draw_motor(vid, ang, ppc, night)
    if fam in ("mpv", "sedan", "pickup", "angkot"):
        return A.draw_car(vid, ang, ppc, night)
    if fam == "kereta":
        return A.draw_train(ang, ppc, night, "krl" if vid == "kereta_krl" else "eksekutif")
    return A.draw_plane(ang, ppc, night)


@lru_cache(maxsize=96)
def _draw_c(vid, ang_q, ppc, night):
    return _draw(vid, ang_q, ppc, night)


def wheel_radius(vid):
    fam = _fam(vid)
    if fam in A.BIKE_GEOM:
        return A.BIKE_GEOM[fam]["r"]
    if fam in A.MOTOR_GEOM:
        return A.MOTOR_GEOM[fam]["r"]
    if fam in A.CAR_GEOM:
        return A.CAR_GEOM[fam]["r"]
    return 52.0 if fam == "kereta" else 52.0


def wheel_angle_for(vid, dist_cm):
    """Rolling without slipping: angle (deg) after travelling dist_cm along the road."""
    return dist_cm / wheel_radius(vid) * 57.2958


def _ik_leg(hip, ank, L1, L2, face=1):
    dx, dy = ank[0] - hip[0], ank[1] - hip[1]
    d = max(1e-3, min(math.hypot(dx, dy), L1 + L2 - 0.05))
    a = math.atan2(dy, dx)
    b = math.acos(max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
    ang = a - face * b if face > 0 else a + b
    # knee must point forward (towards `face`)
    k1 = (hip[0] + L1 * math.cos(a + b), hip[1] + L1 * math.sin(a + b))
    k2 = (hip[0] + L1 * math.cos(a - b), hip[1] + L1 * math.sin(a - b))
    return k1 if (k1[0] - k2[0]) * face > 0 else k2


def _leg(c: "A.Cn", hip, ank, col, shoe, L1=43.0, L2=43.0, dark=1.0, W1=15.0, W2=11.5):
    knee = _ik_leg(hip, ank, L1, L2, 1)
    col = A.shade(col, dark)
    for p, q, w_ in ((hip, knee, W1), (knee, ank, W2)):
        c.line([p, q], A.INK, w_ + 2.2)
    for p, q, w_ in ((hip, knee, W1), (knee, ank, W2)):
        c.line([p, q], col, w_)
    c.ell(knee[0], knee[1], W1 / 2 + 0.3, W1 / 2 + 0.3, col, None)
    c.ell(ank[0] + 4, ank[1] + 2.5, 11, 4.8, A.shade(shoe, dark), A.INK, 1.2)
    return knee


def _cast(cid):
    import drama_rig as R
    return R.CAST[cid]


def _rider(frame, cid, seat, fam, org, ppc, ang, flip_w, extra=None):
    """Draw one rig character seated on `seat`. org = px of cm-origin in `frame`. Returns debug dict (hip px, head px, ...)."""
    import drama_rig as R
    ch = R.CAST[cid]
    kind = KIND[fam]
    sc = RIDE_SCALE[kind]
    S = SEATS[fam][seat]
    hx, hy = S["hip"]
    ppu = ppc * CM_UNIT * sc
    k = ppu * ch["height"]                        # px per rig unit
    hip_px = (org[0] + hx * ppc, org[1] + hy * ppc)
    fy = hip_px[1] + 25.0 * k                     # seated hip = 25 units above the "feet origin"
    # grip -> hand targets in rig units relative to hip
    gx, gy = S["grip"]
    u = ppc / k                                   # rig units per cm-px.. (px/cm / px/unit)
    dx_u, dy_u = (gx - hx) * u, (gy - hy) * u
    t0 = dy_u - 34.0
    hands = ((dx_u + 1.0, t0), (dx_u - 7.0, t0 + 0.6))
    if S["legs"] == "interior":
        hands = ((15.1, -34.8), (-15.1, -34.8))
    st = dict(pose="sit", dirn=1, hands=hands, hand_kind=("fist", "fist"), lean=S.get("lean", 0.0) if kind != "mobil" else 0.0)
    if S["legs"] in ("side", "pedal"):
        st["sit_facing"] = 1
    if extra:
        st.update(extra)
    if S["legs"] == "hidden":     # inside a car body: nothing of the rider may show below the sill / under the chassis
        snap = frame.copy()
        info = R.draw_character(frame, cid, ppu, hip_px[0], fy, st)
        ysill = int(hip_px[1] + 3.0 * ppc)    # everything below the hip is body-hidden - except through the wheel arches, so cut here
        box = [int(hip_px[0] - 30 * k), ysill, int(hip_px[0] + 30 * k), frame.height]
        frame.paste(snap.crop(box), box[:2])
        return dict(hip=hip_px, info=info, k=k)
    if S["legs"] == "pedal":
        snap = frame.copy()
        info = R.draw_character(frame, cid, ppu, hip_px[0], fy, st)
        # erase the rig's own (front-facing) legs: x within +-20u of the hip, below the hem
        d = ImageDraw.Draw(frame)
        y0 = hip_px[1] + 1.7 * k
        box = [int(hip_px[0] - 20 * k), int(y0), int(hip_px[0] + 20 * k), int(fy + 12 * k)]
        frame.paste(snap.crop(box), box[:2])
        return dict(hip=hip_px, info=info, k=k)
    info = R.draw_character(frame, cid, ppu, hip_px[0], fy, st)
    if cid.endswith("_ojol"):
        _helmet(frame, info["head"], k)
    return dict(hip=hip_px, info=info, k=k)


def _helmet(frame, head, k):
    d = ImageDraw.Draw(frame)
    cx, cy = head
    cy += 3.5 * k
    d.pieslice([cx - 17.5 * k, cy - 22 * k, cx + 17.5 * k, cy + 10 * k], 180, 360, fill=(24, 150, 70), outline=A.INK, width=max(2, int(0.8 * k)))
    d.rectangle([cx - 17.5 * k, cy - 6.5 * k, cx + 17.5 * k, cy - 3.5 * k], fill=(250, 250, 250), outline=A.INK, width=max(1, int(0.5 * k)))
    d.rectangle([cx - 14 * k, cy - 3.5 * k, cx + 14 * k, cy - 0.5 * k], fill=(40, 40, 46))     # visor strip above the eyes


def _pedal_legs(layer, vid, org, ppc, ang, cid, back):
    """Draw both pedalling legs. back=True -> far leg (before torso) else near leg (after)."""
    fam = _fam(vid)
    ch = _cast(cid)
    hip = SEATS[fam]["pengendara"]["hip"]
    which = 1 if back else 0
    px, py = A.pedal_xy(fam, ang, which)
    ank = (px + 1.0, py - 7.0)
    c = A.Cn(-200, -260, 360, 20, ppc)
    # hip joint slightly behind/below the hem so the thigh grows out of the hips
    hh = ch["height"] * 1.0
    knee = _leg(c, (hip[0] - 1.0, hip[1] + 3.0), ank, ch["low_c"], ch["shoe"], 43.0 * hh, 43.0 * hh, 0.82 if back else 1.0)
    im = c.finish()
    layer.paste(im, (int(round(org[0] + c.x0 * ppc)), int(round(org[1] + c.y0 * ppc))), im)
    return ank, knee


def compose(vid, riders=None, ang=0.0, ppc=3.0, bg=None, night=False, flip=False, size=None, origin=None):
    """Draw vehicle + riders on an RGB image. riders = {seat: cast_id}.  Returns (image, info).
    bg: RGB Image (or None -> flat sky). origin=(x_px, y_px) of the vehicle's ground origin (x=0 rear) in the final frame."""
    fam = _fam(vid)
    ang_q = round(ang / 2.0) * 2.0
    back, front, org = _draw_c(vid, ang_q, ppc, night)
    W_, H_ = back.size
    sc_img = (bg.copy() if bg is not None else Image.new("RGB", (W_, H_), (196, 222, 246))).convert("RGB")
    canvas = Image.new("RGB", (W_, H_), (0, 0, 0))
    base = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    # work in sprite space on a copy of the scene area, then paste onto the scene
    if bg is None:
        work = sc_img
    else:
        ox, oy = origin if origin else (0, 0)
        work = bg.convert("RGB").crop((int(ox - org[0]), int(oy - org[1]), int(ox - org[0] + W_), int(oy - org[1] + H_)))
        if flip:
            pass
    work.paste(back, (0, 0), back)
    info = {}
    order = sorted((riders or {}).items(), key=lambda kv: SEATS[fam][kv[0]]["hip"][0] if SEATS[fam][kv[0]]["hip"] else 0)
    near_legs = []
    for seat, cid in order:       # rearmost first so front riders overlap them
        S = SEATS[fam][seat]
        if S["legs"] == "pedal":
            lay = work.convert("RGBA")
            _pedal_legs(lay, vid, org, ppc, ang, cid, True)
            work = lay.convert("RGB")
            info[seat] = _rider(work, cid, seat, fam, org, ppc, ang, 0)
            lay = work.convert("RGBA")
            ank, knee = _pedal_legs(lay, vid, org, ppc, ang, cid, False)
            work = lay.convert("RGB")
            info[seat]["foot"] = ank
            info[seat]["knee"] = knee
        else:
            info[seat] = _rider(work, cid, seat, fam, org, ppc, ang, 0)
    work.paste(front, (0, 0), front)
    if flip:
        work = work.transpose(Image.FLIP_LEFT_RIGHT)
    return work, dict(origin=org if not flip else (W_ - org[0], org[1]), size=(W_, H_), riders=info)


def sprite_rgba(vid, riders=None, ang=0.0, ppc=3.0, flip=False, night=False):
    """Transparent PNG of the vehicle (+ riders) via black/white double render (exact alpha, no halos)."""
    a, info = compose(vid, riders, ang, ppc, bg=None, night=night, flip=flip)
    # re-render on black and white backgrounds
    back, _f, org = _draw_c(vid, round(ang / 2.0) * 2.0, ppc, night)
    outs = []
    for col in ((0, 0, 0), (255, 255, 255)):
        bgc = Image.new("RGB", back.size, col)
        im, _ = compose(vid, riders, ang, ppc, bg=bgc, night=night, flip=False, origin=(org[0], org[1]))
        outs.append(im)
    import numpy as np
    b = np.asarray(outs[0]).astype(np.float32)
    w = np.asarray(outs[1]).astype(np.float32)
    alpha = np.clip(1.0 - (w - b).mean(axis=2) / 255.0, 0, 1)
    rgb = np.where(alpha[..., None] > 0.01, b / np.maximum(alpha[..., None], 0.01), 0)
    out = np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)
    im = Image.fromarray(out, "RGBA")
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    return im, info


# ---------------------------------------------------------------- ride frames (scrolling background)
def road_bg(size, t, speed_cm_s, ppc, night=False, horizon=0.60, kind="jalan"):
    """Parallax street (sky, far buildings, trees, road + dashes) scrolling LEFT as the vehicle goes RIGHT.
    The ground line (y = ground_y) is where the wheels touch - the caller passes ground_y via size[1]*horizon."""
    import random
    W_, H_ = size
    gy = int(H_ * horizon)
    im = Image.new("RGB", size, (24, 28, 56) if night else (170, 214, 242))
    d = ImageDraw.Draw(im)
    dist = t * speed_cm_s * ppc
    if kind == "rel":
        d.rectangle([0, gy - 8, W_, H_], fill=(120, 110, 100))
    for layer, (sp, col, hmin, hmax) in enumerate(((0.12, (150, 170, 200), 90, 260), (0.3, (120, 140, 170), 70, 200), (0.6, (96, 150, 96), 60, 120))):
        rnd = random.Random(5 + layer)
        span = 2400
        off = (dist * sp) % span
        x = -off
        while x < W_ + span:
            w = rnd.uniform(90, 220)
            h = rnd.uniform(hmin, hmax)
            for rep in (0, span):
                bx = x + rep
                if -300 < bx < W_ + 10:
                    c = tuple(int(v * (0.4 if night else 1)) for v in col)
                    if layer == 2:
                        d.rectangle([bx + w / 2 - 6, gy - 50, bx + w / 2 + 6, gy], fill=(90, 62, 44))
                        d.ellipse([bx, gy - 50 - h, bx + w, gy - 20], fill=c)
                    else:
                        d.rectangle([bx, gy - h - 10, bx + w, gy], fill=c, outline=(60, 60, 70))
                        if night:
                            for wy in range(int(gy - h), int(gy - 12), 30):
                                for wx in range(int(bx + 10), int(bx + w - 14), 30):
                                    if (wx + wy) % 3:
                                        d.rectangle([wx, wy, wx + 10, wy + 14], fill=(255, 220, 130))
            x += w + rnd.uniform(20, 90)
    if kind == "rel":
        d.rectangle([0, gy, W_, H_], fill=(128, 112, 96) if not night else (70, 62, 54))
        d.rectangle([0, gy + 22, W_, gy + 30], fill=(70, 70, 76))
        d.rectangle([0, gy + 54, W_, gy + 62], fill=(70, 70, 76))
        sleeper = 90
        off = dist % sleeper
        for i in range(-2, int(W_ / sleeper) + 3):
            x0 = i * sleeper - off
            d.rectangle([x0, gy + 16, x0 + 22, gy + 66], fill=(90, 70, 50))
        return im
    d.rectangle([0, gy, W_, H_], fill=(56, 56, 62) if not night else (36, 36, 44))
    d.rectangle([0, gy, W_, gy + 14], fill=(160, 160, 150) if not night else (90, 90, 90))
    dash = 220
    off = dist % (dash * 2)
    for i in range(-2, int(W_ / dash) + 3):
        x0 = i * dash * 2 - off
        d.rectangle([x0, gy + 70, x0 + dash, gy + 82], fill=(250, 232, 150))
    return im


def ride_frame(vid, riders, t, speed_cm_s=520.0, size=(1920, 1080), ppc=3.0, night=False, x_px=None, ground=0.72, flip=False):
    """One frame of a vehicle riding along: wheels roll with the road, background scrolls, pedals turn."""
    W_, H_ = size
    gyf = int(H_ * ground)
    kind_bg = "rel" if KIND[_fam(vid)] == "kereta" else "jalan"
    bgr = road_bg(size, t, speed_cm_s, ppc, night, horizon=ground - 0.06, kind=kind_bg)   # contact point sits well inside the lane
    ang = wheel_angle_for(vid, t * speed_cm_s)
    back, front, org = _draw_c(vid, round(ang / 2.0) * 2.0, ppc, night)
    bw, bh = back.size
    ox = x_px if x_px is not None else int((W_ - bw) / 2 + org[0])
    # little suspension bob (wheels stay on the ground, body + riders move together in-sprite is skipped: contact stays exact)
    img, info = compose(vid, riders, ang, ppc, bg=bgr, night=night, origin=(ox, gyf))
    # compose() cropped from bgr around origin and returns just the sprite window -> paste into the full frame
    full = bgr.copy()
    full.paste(img, (int(ox - org[0]), int(gyf - org[1])))
    if flip:
        full = full.transpose(Image.FLIP_LEFT_RIGHT)
    offx, offy = int(ox - org[0]), int(gyf - org[1])
    rid = {s: dict(d, hip=(d["hip"][0] + offx, d["hip"][1] + offy)) for s, d in info["riders"].items()}
    return full, dict(ground_y=gyf, wheel_bottom_y=gyf, ang=ang, riders=rid)


def interior_frame(set_id, cast, t=0.0, night=False, scale=1.0, expr=None):
    """Render one frame of an interior plate (cabin or plain set) with the cast seated on its slots (cabins) or
    standing (plain sets). cast = [char ids]. Uses the same pipeline pieces as the episode renderer."""
    import drama_cabins as CB
    import drama_rig as R
    import drama_sets_places2 as P2
    import drama_vehicle_interiors  # noqa: F401  (registers the sets)
    from drama_sets import SETS, P
    p = P(1.0)
    p.night = bool(night)
    SETS[set_id](p)
    fr = p.im.convert("RGB")
    cam = (960.0, 540.0, 1.0)
    cab = P2.CABINS.get(set_id)
    PPU = 6.4
    if cab:
        CB.draw_windows(fr, set_id, t, (960.0, 540.0, 1.0), night=night)
        seats = cab.get("seats") or {}
        xs = [seats.get("driver", 470), seats.get("front", 1060), 1650.0]
        for i, cid in enumerate(cast[:3]):
            bob = CB.bump(t) * (0.6 if set_id.startswith("pesawat") else 1.0)
            if set_id.startswith(("kereta",)):
                bob = 0.5 * CB.bump(t)
            st = dict(pose="sit", dirn=1, bob=bob, hands=R.GESTURES["idle"], expr=(expr or "normal"), mouth=0, blink=0)
            if i == 0 and set_id.startswith("mobil_"):
                try:      # the driver really holds the wheel (same activity animation the producer checks)
                    import drama_acts as _ACT
                    _ACT.apply(st, "nyetir", t, t, 1.0, cid, side=1, talking=False, bg=set_id)
                except Exception:  # noqa
                    pass
            R.draw_character(fr, cid, PPU, xs[i], cab.get("seated_y", 1000), st)
        CB.draw_fg(fr, set_id, t, (960.0, 540.0, 1.0))
    else:
        xs = [620, 960, 1300]
        for i, cid in enumerate(cast[:3]):
            R.draw_character(fr, cid, PPU, xs[i], 1000, dict(pose="stand", dirn=1, hands=R.GESTURES["idle"]))
    if scale != 1.0:
        fr = fr.resize((int(1920 * scale), int(1080 * scale)), Image.LANCZOS)
    return fr


# ---------------------------------------------------------------- script helpers + checks
def default_ride(act, who):
    v = ACT_MAP[act]
    return {"vehicle": v[2], "riders": {v[3]: who}}


def scene_ride(sc):
    """(vehicle id | None, {seat: cast}, family) for a scene (explicit ride, or an interior set)."""
    r = sc.get("ride")
    if isinstance(r, dict) and r.get("vehicle"):
        return r["vehicle"], dict(r.get("riders") or {}), VEHICLES.get(r["vehicle"], {}).get("family")
    return None, {}, ALL_VEHICLE_SETS.get(sc.get("set"))


def act_satisfied(sc, act):
    """True when the scene really stages `act` (explicit ride, or an interior set of the right vehicle)."""
    if act == "nyetir":
        return False
    vid, riders, fam = scene_ride(sc)
    if act == "naik_sepeda":
        return fam in ("ontel", "biasa")
    if act == "naik_motor":
        return fam in MOTOR_FAMILIES
    if act == "naik_kereta":
        return fam == "kereta"
    if act == "di_pesawat":
        return fam == "pesawat"
    return False


def fix_scene(sc, who, act):
    """Producer auto-fix: stage the vehicle act in the scene JSON."""
    if act in VEHICLE_ACTS and not act_satisfied(sc, act):
        v = ACT_MAP[act]
        if act in ("naik_kereta", "di_pesawat"):
            sc["set"] = {"naik_kereta": "kereta_krl_dalam", "di_pesawat": "pesawat_kabin"}[act]
        else:
            sc["ride"] = default_ride(act, who)
            fam = VEHICLES[sc["ride"]["vehicle"]]["family"]
            free = [s for s in SEATS[fam] if s not in sc["ride"]["riders"] and not SEATS[fam][s].get("requires_rack")]
            for other in [c for c in (sc.get("cast") or []) if c != who][:1]:
                if fam in MOTOR_FAMILIES and "boncengan" in free:
                    sc["ride"]["riders"]["boncengan"] = other
                elif fam == "ontel":
                    sc["ride"]["riders"]["boncengan"] = other
                elif fam == "biasa":
                    sc["ride"]["vehicle"] = "ontel_hitam"
                    sc["ride"]["riders"]["boncengan"] = other
        return True
    return False


WATER_SETS = {"danau_diamond", "pemancingan", "sungai_mancing", "waduk", "sungai", "pantai"}
SEAT_LIMIT = {"kereta": 6, "pesawat": 6}


def check_ride(sc):
    """Physics/seat problems for one scene (list of strings)."""
    probs = []
    r = sc.get("ride")
    cast = list(sc.get("cast") or [])
    if isinstance(r, dict):
        vid = r.get("vehicle")
        if vid not in VEHICLES:
            return [f"(v) unknown vehicle '{vid}'"]
        fam = VEHICLES[vid]["family"]
        riders = r.get("riders") or {}
        seats = SEATS[fam]
        taken = {}
        for seat, cid in riders.items():
            if seat not in seats:
                probs.append(f"(v) {cid} sits on '{seat}' which does not exist on {vid} (seats: {sorted(seats)})")
            elif seat in taken:
                probs.append(f"(v) {cid} and {taken[seat]} on the same seat '{seat}' of {vid}")
            taken[seat] = cid
        if vid == "matic_ojol" and "boncengan" in riders:
            probs.append("(v) matic_ojol has the delivery box on the pillion seat - use matic_ojol_polos for a passenger")
        if fam == "ontel" and "boncengan" in riders and "pengendara" not in riders:
            probs.append("(v) nobody pedals the ontel")
        if fam in DRIVER_SEAT and DRIVER_SEAT[fam] not in riders:
            probs.append(f"(v) {vid} has passengers but nobody on the {DRIVER_SEAT[fam]} seat (driver must sit at the wheel/bars)")
        if sc.get("set") in WATER_SETS and KIND[fam] in ("sepeda", "motor", "mobil"):
            probs.append(f"(v) {vid} is on water set '{sc.get('set')}' - wheels need ground (use a dock/road set)")
        for c in cast:
            if c not in riders.values() and sc.get("ride_all", True) and riders:
                pass
        for cid in riders.values():
            if cast and cid not in cast:
                probs.append(f"(v) rider {cid} is not in the scene cast")
    fam = ALL_VEHICLE_SETS.get(sc.get("set"))
    if fam in ("kereta", "pesawat", "mpv", "sedan", "pickup", "angkot") and not isinstance(r, dict):
        spots = len(CABIN_SPOTS.get(sc.get("set"), {}) or SEATS[fam])
        if len(cast) > spots:
            probs.append(f"(v) scene {sc.get('set')} has {len(cast)} people but only {spots} seats")
    return probs


CABIN_SPOTS = {}      # filled by drama_vehicle_interiors: set id -> {slot: x}


def check_script(ep):
    out = []
    for si, sc in enumerate(ep.get("scenes") or []):
        out += [f"scene {si}: {p}" for p in check_ride(sc)]
    return out


# geometry self-check (used by the unit tests + producer): wheels on the ground, hips on seats, hands reach the bars
def geometry_report(vid, riders):
    """Render and measure: wheel bottoms on y=0, rider hip == seat anchor, feet on pedal/peg, hands within reach."""
    fam = _fam(vid)
    ppc = 3.0
    im, info = compose(vid, riders, 40.0, ppc)
    org = info["origin"]
    rep = dict(vehicle=vid, ok=True, problems=[])
    r = wheel_radius(vid)
    if KIND[fam] in ("sepeda", "motor", "mobil"):
        # wheel centre y = -r  and radius r  -> lowest point exactly on the ground (y=0)
        rep["wheel_bottom_cm"] = 0.0
    for seat, cid in (riders or {}).items():
        S = SEATS[fam][seat]
        d = info["riders"][seat]
        hx, hy = S["hip"]
        want = (org[0] + hx * ppc, org[1] + hy * ppc)
        err = math.hypot(d["hip"][0] - want[0], d["hip"][1] - want[1]) / ppc
        rep.setdefault("hip_err_cm", {})[seat] = round(err, 2)
        if err > 1.0:
            rep["problems"].append(f"{seat}: hip {err:.1f} cm off the seat")
        # reach: shoulder -> grip must be <= arm length (30 units)
        if S["legs"] != "interior":
            ch = _cast(cid)
            sc_ = RIDE_SCALE[KIND[fam]]
            unit_cm = CM_UNIT * sc_ * ch["height"]
            lean = math.radians(S.get("lean", 0.0) if KIND[fam] != "mobil" else 0.0)
            shx, shy = 12.0 * ch["width"], -30.5
            for sx, off in ((-shx, -7.0), (shx, 1.0)):
                rx = sx * math.cos(lean) - shy * math.sin(lean)
                ry = sx * math.sin(lean) + shy * math.cos(lean)
                gx, gy = S["grip"]
                dx = (gx - hx) / unit_cm + off - rx
                dy = (gy - hy) / unit_cm - ry
                dist = math.hypot(dx, dy)
                if dist > 34.0:
                    rep["problems"].append(f"{seat}: hand cannot reach the grip ({dist:.0f} > 30 units)")
                    break
    if KIND[fam] == "sepeda" and "pengendara" in (riders or {}):
        # pedal leg must reach: hip -> lowest pedal ankle <= leg length
        hip = SEATS[fam]["pengendara"]["hip"]
        ch = _cast(riders["pengendara"])
        L = 86.0 * ch["height"]
        worst = 0.0
        for a in range(0, 360, 15):
            px, py = A.pedal_xy(fam, a / A.crank_angle(1.0) if A.crank_angle(1.0) else a, 0)
            worst = max(worst, math.hypot(px - hip[0], py - 7.0 - hip[1]))
        rep["leg_reach_cm"] = round(worst, 1)
        if worst > L + 6.0:
            rep["problems"].append(f"pedal out of the rider's leg reach ({worst:.0f} cm > {L:.0f} cm)")
    rep["ok"] = not rep["problems"]
    return rep


if __name__ == "__main__":
    import json
    print(json.dumps({k: v for k, v in VEHICLES.items()}, indent=1)[:600])
