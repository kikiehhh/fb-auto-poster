"""Extra staging for Bayu Vlog (BT-40): the reggae angkot of Mas Suzuki, phone/live HUD gags,
sleeping 'Zzz', chase overlay, music cue layer (full-volume DJ tracks, doppler 'passing angkot')
and extra synthesized SFX. All drawings/sounds are original and generated in code."""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BACK_FX = {"angkot_pass", "angkot_window", "angkot_ride", "ghost_shadow", "angkot_door", "angkot_drift"}
FRONT_FX = {"floor_label", "now_playing", "live_hud", "phone_dead", "zzz", "chase", "heart_count", "spray"}
from pathlib import Path

INK = (20, 16, 18)
_FD = Path(__file__).resolve().parent / "drama_assets" / "fonts"
REGGAE = ((226, 44, 44), (250, 206, 40), (40, 160, 70))
# gedung_tua broken windows (world coords, drama_sets_more.set_gedung_tua)
WINDOWS = {"gedung_tua": [(220, 160, 440, 520), (1480, 160, 1700, 520)]}


def _font(path, size):
    try:
        return ImageFont.truetype(str(path), max(8, int(size)))
    except Exception:  # noqa
        return ImageFont.load_default()


# ------------------------------------------------------------------ the angkot
def angkot_sprite(scale, t=0.0, lights=True):
    """LAMBORGINI angkot (v2 art lives in drama_angkot_art.py)."""
    import drama_angkot_art as AA
    return AA.angkot_sprite(scale, t, lights)


def _music_notes(d, x, y, t, s, n=4):
    for i in range(n):
        ph = (t * 0.9 + i / n) % 1.0
        nx, ny = x + (i - n / 2) * 70 * s + 30 * s * math.sin(ph * 6), y - ph * 260 * s
        a = int(255 * (1 - ph))
        c = REGGAE[i % 3] + (a,)
        d.ellipse([nx - 14 * s, ny - 10 * s, nx + 14 * s, ny + 10 * s], fill=c, outline=INK + (a,), width=max(1, int(3 * s)))
        d.line([nx + 12 * s, ny, nx + 12 * s, ny - 50 * s], fill=INK + (a,), width=max(1, int(5 * s)))
        d.line([nx + 12 * s, ny - 50 * s, nx + 32 * s, ny - 38 * s], fill=INK + (a,), width=max(1, int(5 * s)))


def door_amount(u):
    """0-0.29 open, 0.29-0.61 hold fully open (character steps in), 0.61-1 close."""
    u = max(0.0, min(1.0, float(u)))
    if u < 0.29:
        return (u / 0.29) ** 0.7
    if u < 0.61:
        return 1.0
    return 1.0 - ((u - 0.61) / 0.39) ** 0.8


def _parked_blit(frame, cam, bg, doors=None, layer="full"):
    """Paint the live parked LAMBORGINI (same pose as the baked plate) with animated doors.
    layer='full' covers the baked closed van; layer='doors' is just the moving panels (in front of riders)."""
    import drama_angkot_art as AA
    park = AA.parked_of(bg)
    if not park:
        return
    x, y, s = park
    cx, cy, z = cam
    sc = AA.PARK_SCALE * s * z
    if layer == "doors":
        if not doors or max(doors.values()) < 0.02:
            return
        _spr, panel = AA.angkot_sprite(sc, 0.0, doors=doors, split=True, driver=False)
        spr = panel
    else:
        spr = AA.angkot_sprite(sc, 0.0, doors=doors or {}, driver=False)
    px, py, _m, _sc0 = AA.parked_paste(x, y, s)
    sx = int((px - cx) * z + frame.size[0] / 2)
    sy = int((py - cy) * z + frame.size[1] / 2)
    if frame.mode == "RGBA":
        frame.alpha_composite(spr, (sx, sy))
    else:
        frame.paste(spr, (sx, sy), spr)


def _doors_from_fx(f, t):
    u = 0.0 if f["t1"] <= f["t0"] else (t - f["t0"]) / (f["t1"] - f["t0"])
    a = door_amount(u)
    which = (f.get("p") or {}).get("door") or "geser"
    if which in ("both", "all"):
        return {"geser": a, "supir": a}
    key = "supir" if "supir" in str(which) else "geser"
    return {key: a}



def drift_state(S, t):
    """Active angkot_drift envelope: curve (-1..1), speed (>=1), roll degrees, lean units."""
    out = dict(curve=0.0, speed=1.0, roll=0.0, lean=0.0, env=0.0, mode=None, u=0.0)
    if not S:
        return out
    for f in S.get("fx") or []:
        if f.get("kind") != "angkot_drift" or not (f["t0"] <= t < f["t1"]):
            continue
        u = (t - f["t0"]) / max(0.01, f["t1"] - f["t0"])
        env = math.sin(math.pi * min(1.0, max(0.0, u)))
        mode = (f.get("p") or {}).get("mode") or "drift"
        side = float((f.get("p") or {}).get("side") or -1.0)
        if mode == "speed":
            curve, speed, roll, lean = 0.18 * env * math.sin(2 * math.pi * u * 2.0), 1.0 + 1.5 * env, 3.0 * env * side, 6.0 * env * side
        elif mode == "turn":
            curve, speed, roll, lean = 0.55 * env * side, 1.2, 7.0 * env * side, 10.0 * env * side
        else:
            curve, speed, roll, lean = 0.85 * env * side, 1.0 + 0.85 * env, 12.0 * env * side, 16.0 * env * side
        out = dict(curve=curve, speed=speed, roll=roll, lean=lean, env=env, mode=mode, u=u)
    return out


def draw_back(frame, f, t, u, cam, bg):
    """Back-layer fx (behind the characters), world coords via cam=(cx, cy, z)."""
    cx, cy, z = cam
    k, p = f["kind"], f.get("p") or {}
    W, H = frame.size

    def scr(x, y):
        return (x - cx) * z + W / 2, (y - cy) * z + H / 2
    if k == "angkot_drift":
        # Exterior cut: the LAMBORGINI tilts and slides with skid marks. (Interior is handled by
        # angkot_ride + camera roll + character lean; this branch is a no-op inside the cabin.)
        if bg == "angkot_dalam":
            return
        import drama_angkot_art as AA
        side = float(p.get("side") or -1.0)
        env = math.sin(math.pi * min(1.0, max(0.0, u)))
        slide = side * (80 + 220 * env)
        roll = -14.0 * env * side
        gy = float(p.get("y", 1010))
        x = float(p.get("x", 960)) + slide
        sc = float(p.get("scale", 1.05))
        spr = angkot_sprite(sc * z, t)
        spr = spr.rotate(roll, resample=Image.BICUBIC, expand=True)
        sx, sy = scr(x, gy)
        d = ImageDraw.Draw(frame, "RGBA")
        # skid marks under the van
        for i in range(5):
            yk = sy - 8 - i * 6
            x0 = sx - side * (40 + i * 50)
            x1 = sx - side * (180 + i * 80) * env
            d.line([(x0, yk), (x1, yk + side * 8)], fill=(30, 28, 32, int(200 * env)), width=6 - i)
        # dust puffs
        for i in range(4):
            px = sx - side * (60 + i * 40) * env
            py = sy - 20 - i * 10
            rr = int((18 + i * 8) * env * z)
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(180, 180, 176, int(110 * env)))
        if frame.mode == "RGBA":
            frame.alpha_composite(spr, (int(sx - spr.width / 2), int(sy - spr.height * 0.85)))
        else:
            frame.paste(spr, (int(sx - spr.width / 2), int(sy - spr.height * 0.85)), spr)
        return
    if k == "angkot_door":
        _parked_blit(frame, cam, bg, doors=_doors_from_fx(f, t), layer="full")
    elif k == "angkot_pass":
        x0, x1 = float(p.get("x0", -700)), float(p.get("x1", 2600))
        gy = float(p.get("y", 1010))
        sc = float(p.get("scale", 0.95))
        e = {"out": 1 - (1 - u) ** 2, "in": u * u}.get(p.get("ease"), u)
        x = x0 + (x1 - x0) * e
        spr = angkot_sprite(sc * z, t)
        sx, sy = scr(x, gy)
        frame.alpha_composite(spr, (int(sx - spr.width / 2), int(sy - spr.height))) if frame.mode == "RGBA" else \
            frame.paste(spr, (int(sx - spr.width / 2), int(sy - spr.height)), spr)
        d = ImageDraw.Draw(frame, "RGBA")
        _music_notes(d, sx, sy - spr.height * 0.95, t, z * sc)
    elif k == "ghost_shadow":
        # BT-40 t713u: the ghost is never shown in openings/previews - only her black shadow sliding over the
        # wall, flickering, with two tiny red eye glints. Builds curiosity without spoiling her look.
        import drama_rig as R
        x0, x1 = float(p.get("x0", 300)), float(p.get("x1", 1600))
        gy = float(p.get("y", 980))
        x = x0 + (x1 - x0) * (u * u * (3 - 2 * u))
        flick = 0.35 if (int(t * 17) % 7 in (0, 3)) else 1.0
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        sx, sy = scr(x, gy)
        R.draw_character(layer, p.get("ghost", "kunti"), 6.4 * z * float(p.get("scale", 1.15)), sx, sy, dict(expr="normal"))
        a = np.asarray(layer.split()[3]).astype(np.float32) * (0.78 * flick)
        sil = Image.new("RGBA", frame.size, (6, 4, 10, 0))
        sil.putalpha(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(1, int(6 * z)))))
        frame.alpha_composite(sil) if frame.mode == "RGBA" else frame.paste(sil, (0, 0), sil)
        if flick > 0.5:
            d = ImageDraw.Draw(frame, "RGBA")
            hx, hy = scr(x, gy - 150 * 1.15)
            for sd in (-1, 1):
                d.ellipse([hx + sd * 12 * z - 3 * z, hy - 3 * z, hx + sd * 12 * z + 3 * z, hy + 3 * z], fill=(255, 30, 30, 200))
    elif k == "angkot_window":
        wins = WINDOWS.get(bg) or [(220, 160, 440, 520), (1480, 160, 1700, 520)]
        sc = float(p.get("scale", 0.32))
        x = -500 + (2420 + 500) * u
        gy = float(p.get("y", 500))
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer, "RGBA")
        # disco light spill + the angkot itself, far away outside
        for i, (a0, b0, a1, b1) in enumerate(wins):
            p0, p1 = scr(a0, b0), scr(a1, b1)
            c = REGGAE[(i + int(t * 5)) % 3]
            dl.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=c + (70,))
        spr = angkot_sprite(sc * z, t)
        sx, sy = scr(x, gy)
        layer.alpha_composite(spr, (int(sx - spr.width / 2), int(sy - spr.height)))
        _music_notes(dl, sx, sy - spr.height, t, z * sc * 1.6, 3)
        mask = Image.new("L", frame.size, 0)
        dm = ImageDraw.Draw(mask)
        for (a0, b0, a1, b1) in wins:
            p0, p1 = scr(a0 + 6, b0 + 6), scr(a1 - 6, b1 - 6)
            dm.rectangle([p0[0], p0[1], p1[0], p1[1]], fill=255)
        frame.paste(layer, (0, 0), Image.fromarray(np.minimum(np.asarray(mask), np.asarray(layer.split()[3]))))
    elif k == "angkot_ride":
        # Rear-POV windshield: the road rushes TOWARD the camera (vanishing-point dashes, trees/lamps
        # growing as they approach, night-friendly street lights). Drawn into SA.WINDOWS (the windshield).
        import drama_sets_angkot as SA
        for (a0, b0, a1, b1) in SA.WINDOWS:
            p0, p1 = scr(a0, b0), scr(a1, b1)
            ww, hh = int(p1[0] - p0[0]), int(p1[1] - p0[1])
            if ww <= 4 or hh <= 4:
                continue
            band = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
            db = ImageDraw.Draw(band)
            # sky (dusk/night: still reads after the night grade)
            for y in range(hh):
                u = y / max(1, hh)
                c = (int(24 + 30 * u), int(28 + 40 * u), int(50 + 40 * u))
                db.line([(0, y), (ww, y)], fill=c)
            hz = hh * 0.42
            curve = float(p.get("curve") or 0.0)   # t781u: drift/turn shifts the vanishing point
            spd = float(p.get("speed") or 1.0)
            vp = ww / 2 + curve * ww * 0.28
            # distant city silhouette
            rng = random.Random(3)
            for n in range(14):
                bx = (n * ww / 10 - (t * 18 * spd) % (ww / 10))
                hgt = hh * (0.10 + 0.10 * ((n * 17) % 5) / 5)
                db.rectangle([bx, hz - hgt, bx + ww * 0.12, hz], fill=(40, 44, 62))
                if n % 2 == 0:
                    db.rectangle([bx + 8, hz - hgt + 8, bx + 22, hz - hgt + 20], fill=(255, 220, 140, 180))
            # road trapezoid (skewed when drifting)
            db.polygon([(vp - ww * 0.06, hz), (vp + ww * 0.06, hz), (ww * 1.25 + curve * ww, hh), (-ww * 0.25 + curve * ww, hh)], fill=(70, 70, 78))
            db.polygon([(vp - ww * 0.055, hz), (vp - ww * 0.04, hz), (ww * 0.08 + curve * ww, hh), (-0.02 * ww + curve * ww, hh)], fill=(200, 200, 196))
            db.polygon([(vp + ww * 0.04, hz), (vp + ww * 0.055, hz), (ww * 1.02 + curve * ww, hh), (ww * 0.92 + curve * ww, hh)], fill=(200, 200, 196))
            # centre dashes rushing toward the camera
            for i in range(8):
                ph = ((t * 1.7 * spd) + i / 8) % 1.0
                y0_ = hz + (hh - hz) * ph ** 2
                y1_ = hz + (hh - hz) * min(1.0, ph + 0.08) ** 2
                wd = 3 + 16 * ph
                db.polygon([(vp - wd * 0.45, y0_), (vp + wd * 0.45, y0_),
                            (vp + wd, y1_), (vp - wd, y1_)], fill=(250, 230, 140))
            # roadside trees + lamps growing as they approach
            for i in range(5):
                ph = ((t * 0.85 * spd) + i / 5) % 1.0
                sc_ = 0.15 + 1.85 * ph ** 2
                y_ = hz + (hh - hz) * ph ** 2
                for sd in (-1, 1):
                    x_ = vp + sd * (ww * 0.08 + ww * 0.62 * ph ** 2)
                    # lamp
                    db.rectangle([x_ - 3 * sc_, y_ - 90 * sc_, x_ + 3 * sc_, y_], fill=(70, 70, 80), outline=INK)
                    db.ellipse([x_ - 14 * sc_, y_ - 110 * sc_, x_ + 14 * sc_, y_ - 82 * sc_], fill=(255, 230, 150), outline=INK)
                    # tree further out
                    tx = x_ + sd * 36 * sc_
                    db.rectangle([tx - 5 * sc_, y_ - 40 * sc_, tx + 5 * sc_, y_], fill=(90, 70, 50))
                    db.ellipse([tx - 22 * sc_, y_ - 90 * sc_, tx + 22 * sc_, y_ - 28 * sc_],
                               fill=(50, 120, 70) if i % 2 else (60, 140, 80), outline=INK)
            # speed streaks (more / longer when drifting or flooring it)
            n_st = 6 + (8 if abs(curve) > 0.2 or spd > 1.25 else 0)
            for i in range(n_st):
                yy = hh * (0.48 + 0.06 * (i % 8))
                sx0 = (i * 180 - t * 1400 * spd) % (ww + 200) - 100
                db.line([sx0, yy, sx0 + 70 + i * 10 + 40 * max(0.0, spd - 1), yy + curve * 18],
                        fill=(255, 255, 255, 120), width=2)
            frame.paste(band, (int(p0[0]), int(p0[1])))
        # side windows: buildings / poles / trees whizzing past (scroll outward, nearer = faster)
        for wi, (a0, b0, a1, b1) in enumerate(getattr(SA, "SIDE_WINDOWS", [])):
            p0, p1 = scr(a0, b0), scr(a1, b1)
            ww, hh = int(p1[0] - p0[0]), int(p1[1] - p0[1])
            if ww <= 4 or hh <= 4:
                continue
            band = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
            db = ImageDraw.Draw(band)
            for y in range(hh):
                u_ = y / max(1, hh)
                db.line([(0, y), (ww, y)], fill=(int(50 + 70 * u_), int(70 + 80 * u_), int(110 + 60 * u_)))
            dirn = -1 if wi == 0 else 1
            for layer_i, (spd, col, hmin, hmax, wmin) in enumerate(((60, (60, 66, 90), 0.25, 0.55, 40),
                                                                   (240, (36, 40, 56), 0.35, 0.9, 30))):
                rng_ = random.Random(10 + wi * 7 + layer_i)
                period = ww * 2.2
                for n in range(7):
                    bx = (n * period / 7 + dirn * t * spd * z * float(p.get("speed") or 1.0)) % period - ww * 0.4
                    wd_ = rng_.uniform(wmin, wmin * 2.2) * z
                    hg_ = hh * rng_.uniform(hmin, hmax)
                    db.rectangle([bx, hh - hg_, bx + wd_, hh], fill=col)
                    if layer_i == 0:
                        db.rectangle([bx + 6 * z, hh - hg_ + 8 * z, bx + 14 * z, hh - hg_ + 18 * z], fill=(255, 220, 140))
            frame.paste(band, (int(p0[0]), int(p0[1])))



def draw_front(frame, f, t, u, anchors, fonts):
    """Front overlays in screen space. fonts=(FONT_T, FONT_B, FONT_M)."""
    FT, FB, FM = fonts
    k, p = f["kind"], f.get("p") or {}
    W, H = frame.size
    d = ImageDraw.Draw(frame, "RGBA")
    a_in = min(1.0, u * 6) * min(1.0, (1 - u) * 6) if f["t1"] - f["t0"] > 0.4 else 1.0
    A = int(255 * a_in)

    def txt(xy, s, font, fill, stroke=5, anchor="mm"):
        d.text(xy, s, font=font, fill=fill[:3] + (A,), anchor=anchor, stroke_width=stroke, stroke_fill=INK + (A,))
    if k == "flicker":   # t859u: hospital tube lights flicker / brown out (black pulses over the whole frame)
        on = (int(t * 13) % 5) in (0, 2) or int(t * 7) % 9 == 4
        if on:
            d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(210 * a_in)))
        return
    if k == "angkot_door_fg":
        cam = (anchors or {}).get("_cam") or (960, 540, 1.0)
        _parked_blit(frame, cam, (f.get("p") or {}).get("bg") or "", doors=_doors_from_fx(f, t), layer="doors")
        return
    if k == "floor_label":
        # BT-40 t749u: lift-style floor plate ("LANTAI 2") that drops in when the characters arrive on a new floor
        txt_ = str(p.get("text", "LANTAI 2"))[:14]
        sub_ = str(p.get("label", ""))[:34]
        slide = min(1.0, u * 6.0)
        out_ = max(0.0, (u - 0.82) / 0.18)
        y = -150 + 290 * (1 - (1 - slide) ** 3) - 260 * out_
        w_ = 620
        x0_, x1_ = W / 2 - w_ / 2, W / 2 + w_ / 2
        d.rounded_rectangle([x0_, y, x1_, y + 150], radius=26, fill=(30, 70, 140, 255), outline=INK + (255,), width=6)
        d.rounded_rectangle([x0_ + 12, y + 12, x1_ - 12, y + 138], radius=18, outline=(250, 206, 40, 255), width=3)
        d.polygon([(x0_ + 50, y + 100), (x0_ + 90, y + 40), (x0_ + 130, y + 100)], fill=(250, 206, 40, 255), outline=INK + (255,))
        d.text((W / 2 + 40, y + (62 if sub_ else 76)), txt_, font=_font(FT, 92), fill=(255, 255, 255, 255), anchor="mm",
               stroke_width=5, stroke_fill=INK + (255,))
        if sub_:
            d.text((W / 2 + 40, y + 118), sub_, font=_font(FB, 26), fill=(250, 230, 140, 255), anchor="mm")
        return
    if k == "now_playing":
        label = str(p.get("text", ""))[:48]
        slide = min(1.0, u * 5)
        y = -90 + 200 * slide if u < 0.85 else 110 - (u - 0.85) / 0.15 * 200
        fnt = _font(FB, 40)
        tw = d.textlength("NOW PLAYING  " + label, font=fnt)
        x0 = W / 2 - tw / 2 - 90
        d.rounded_rectangle([x0, y - 38, W / 2 + tw / 2 + 40, y + 38], radius=30, fill=(30, 30, 34, 230), outline=REGGAE[1] + (255,), width=5)
        for i in range(5):    # equalizer bars
            hh = 10 + 24 * abs(math.sin(t * 9 + i * 1.3))
            d.rectangle([x0 + 22 + i * 12, y + 22 - hh, x0 + 30 + i * 12, y + 22], fill=REGGAE[i % 3] + (255,))
        d.text((x0 + 100, y), "NOW PLAYING  ", font=fnt, fill=REGGAE[1] + (255,), anchor="lm")
        d.text((x0 + 100 + d.textlength("NOW PLAYING  ", font=fnt), y), label, font=fnt, fill=(255, 255, 255, 255), anchor="lm")
    elif k == "live_hud":
        v = int(p.get("viewers", 2))
        x0, y0 = 40, 100
        d.rounded_rectangle([x0, y0, x0 + 132, y0 + 56], radius=14, fill=(230, 30, 40, A), outline=INK + (A,), width=4)
        txt((x0 + 66, y0 + 28), "LIVE", _font(FT, 40), (255, 255, 255), 3)
        d.rounded_rectangle([x0 + 146, y0, x0 + 340, y0 + 56], radius=14, fill=(20, 20, 24, int(200 * a_in)))
        d.ellipse([x0 + 160, y0 + 16, x0 + 196, y0 + 40], outline=(255, 255, 255, A), width=4)
        d.ellipse([x0 + 172, y0 + 22, x0 + 184, y0 + 34], fill=(255, 255, 255, A))
        txt((x0 + 270, y0 + 28), f"{v} nonton", _font(FB, 30), (255, 255, 255), 2)
        if p.get("subs") is not None:
            txt((x0 + 170, y0 + 92), f"{int(p['subs'])} subscriber", _font(FB, 30), (255, 214, 70), 4)
    elif k == "heart_count":
        pop = min(1.0, u * 5)
        txt((W - 420, 300 - u * 80), str(p.get("text", "+1 PENONTON!")), _font(FT, int(80 * pop) + 1), (255, 120, 160), 7)
    elif k == "phone_dead":
        cx, cy = W / 2, H / 2 - 40
        g = random.Random(int(t * 24))
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(110 * a_in)))
        d.rounded_rectangle([cx - 150, cy - 260, cx + 150, cy + 260], radius=36, fill=(16, 16, 20, A), outline=(200, 200, 210, A), width=8)
        for i in range(8):     # glitch bars
            yy = cy - 220 + g.random() * 440
            d.rectangle([cx - 130, yy, cx + 130, yy + 6 + g.random() * 14], fill=(g.choice([200, 60, 255]), 40, g.choice([60, 220]), int(160 * a_in)))
        txt((cx, cy - 40), str(p.get("text", "LIVE TERPUTUS")), _font(FT, 46), (255, 80, 80), 5)
        txt((cx, cy + 40), "0 nonton", _font(FB, 34), (255, 255, 255), 3)
    elif k == "zzz" and p.get("who") in anchors and 80 <= anchors[p["who"]]["head"][0] <= W - 80:
        hx, hy = anchors[p["who"]]["head"]  # sleeper off-frame -> no floating Z's over someone else
        for i in range(3):
            ph = (u * 3 + i / 3) % 1.0
            txt((hx + 90 + i * 40 + 20 * math.sin(ph * 6), hy - 80 - ph * 160), "Z", _font(FT, 50 + i * 16), (180, 210, 255), 5)
    elif k == "chase":
        rnd = random.Random(int(t * 24))
        d.rectangle([0, 0, W, H], fill=(120, 0, 10, int(50 * a_in)))
        for i in range(26):
            y = rnd.uniform(0, H)
            x = rnd.uniform(-200, W)
            d.line([x, y, x + rnd.uniform(200, 500), y], fill=(255, 255, 255, int(120 * a_in)), width=int(rnd.uniform(2, 6)))
        if p.get("text"):
            txt((W / 2, 140), str(p["text"]), _font(FT, 96), (255, 60, 60), 8)
    elif k == "spray" and p.get("who") in anchors:
        hx, hy = anchors[p["who"]].get("hand_r", anchors[p["who"]]["head"])
        rnd = random.Random(5)
        for i in range(30):
            vx, vy = rnd.uniform(200, 800), rnd.uniform(-500, -100)
            tt = (u * 2 + i / 30) % 1.0
            px, py = hx + vx * tt * 0.8, hy + vy * tt + 700 * tt * tt
            r = rnd.uniform(6, 13)
            d.ellipse([px - r, py - r * 1.2, px + r, py + r * 1.2], fill=(150, 200, 250, 220), outline=(30, 60, 110, 255), width=2)


# ------------------------------------------------------------------ audio
def make_sfx(name, SR=44100):
    rng = np.random.default_rng(abs(hash(name)) % 997)

    def tt(d):
        return np.arange(int(SR * d)) / SR

    def tone(f, d, kind="sine"):
        ph = 2 * np.pi * np.cumsum(np.broadcast_to(np.asarray(f, float), (int(SR * d),))) / SR
        return (2 * ((ph / (2 * np.pi)) % 1) - 1) if kind == "saw" else (np.sign(np.sin(ph)) if kind == "square" else np.sin(ph))
    if name == "ghost_reveal":   # creepy reveal: reversed breathy swell + low drone + detuned high screech
        d = 2.4
        x = tt(d)
        breath = rng.standard_normal(len(x)) * (x / d) ** 2.5
        drone = tone(46, d, "saw") * 0.5 + tone(46.7, d, "saw") * 0.5
        screech = (tone(1720 + 60 * np.sin(2 * np.pi * 7 * x), d) + tone(1810, d)) * np.clip((x - 1.6) / 0.15, 0, 1) * np.exp(-np.clip(x - 1.75, 0, None) / 0.35)
        return 0.22 * breath + 0.18 * drone * np.minimum(1, x / 0.4) + 0.16 * screech
    if name == "horn":       # 'tin tiiin' angkot klakson
        out = np.zeros(int(SR * 1.0))
        for s0, d in ((0.0, 0.18), (0.3, 0.55)):
            x = tone(415, d, "square") + tone(523, d, "square")
            out[int(s0 * SR):int(s0 * SR) + len(x)] += x * np.minimum(1, (d - tt(d)) / 0.02)
        return 0.18 * out
    if name == "engine":
        d = 2.2
        f = 38 + 20 * np.minimum(1, tt(d) / 1.2)
        x = tone(f, d, "saw") + 0.5 * tone(f * 2.02, d, "saw")
        return 0.25 * x * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * tt(d))) * np.minimum(1, tt(d) / 0.2) * np.minimum(1, (d - tt(d)) / 0.3)
    if name == "brake":
        d = 0.9
        return 0.25 * tone(2300 + 300 * np.sin(2 * np.pi * 13 * tt(d)), d) * np.minimum(1, (d - tt(d)) / 0.2)
    if name == "skid":
        d = 1.5
        t_ = tt(d)
        hiss = rng.standard_normal(len(t_))
        f = 1600 - 700 * (t_ / d)
        return 0.28 * (tone(f, d, "saw") * 0.35 + hiss * 0.7) * np.minimum(1, t_ / 0.08) * np.minimum(1, (d - t_) / 0.3)
    if name == "record_scratch":
        d = 0.5
        f = 300 + 1500 * np.abs(np.sin(2 * np.pi * 3 * tt(d)))
        return 0.3 * (tone(f, d, "saw") * 0.4 + rng.standard_normal(len(tt(d))) * 0.6) * np.exp(-tt(d) / 0.25)
    if name in ("phone_off", "phone_on"):
        notes = (1318, 988, 659) if name == "phone_off" else (659, 988, 1318)
        out = np.zeros(int(SR * 0.9))
        for i, fr in enumerate(notes):
            x = tone(fr, 0.2) * np.exp(-tt(0.2) / 0.08)
            out[int(i * 0.22 * SR):int(i * 0.22 * SR) + len(x)] += x
        return 0.35 * out
    if name == "snore":     # 'grookk... fiuuu'
        d = 2.0
        t_ = tt(d)
        inhale = (t_ < 1.0) * rng.standard_normal(len(t_)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 34 * t_)))
        exhale = (t_ >= 1.1) * tone(900 - 300 * np.clip(t_ - 1.1, 0, 1), d) * 0.5
        e = np.sin(np.pi * np.clip(t_ / 1.0, 0, 1)) + np.sin(np.pi * np.clip((t_ - 1.1) / 0.9, 0, 1))
        return 0.3 * (inhale * 0.6 + exhale) * e
    if name == "scream_f":  # ghost shriek + 'hihihi'
        d = 1.6
        t_ = tt(d)
        f = 900 + 500 * np.sin(2 * np.pi * 7 * t_) * (t_ < 0.7) + 1300 * (t_ >= 0.7)
        gate = np.where(t_ < 0.7, 1.0, (np.sin(2 * np.pi * 6 * t_) > 0).astype(float))
        x = tone(f, d, "saw") * 0.4 + tone(f * 1.5, d) * 0.4
        y = x * gate * np.minimum(1, t_ / 0.05) * np.minimum(1, (d - t_) / 0.2)
        k = int(0.09 * SR)   # cheap echo
        y[k:] += 0.45 * y[:-k]
        return 0.22 * y
    if name == "heartbeat":
        out = np.zeros(int(SR * 1.6))
        for s0 in (0.0, 0.25, 0.8, 1.05):
            x = tone(55 + 40 * np.exp(-tt(0.18) * 30), 0.18) * np.exp(-tt(0.18) / 0.06)
            out[int(s0 * SR):int(s0 * SR) + len(x)] += x
        return 0.6 * out
    if name == "run_steps":
        out = np.zeros(int(SR * 2.0))
        s0 = 0.0
        while s0 < 1.9:
            x = rng.standard_normal(int(SR * 0.06)) * np.exp(-tt(0.06) / 0.015)
            out[int(s0 * SR):int(s0 * SR) + len(x)] += x
            s0 += 0.16
        return 0.3 * out
    return None


def build_cue_layer(cues, N, SR, load_music):
    """cues: list of dict(t0, t1, track, gain, mode). Returns (layer, active_mask). 'pass' = a car passing:
    quiet -> FULL -> quiet over the cue with a small doppler pitch drop."""
    layer = np.zeros(N, np.float32)
    active = np.zeros(N, np.float32)
    cache = {}
    for c in cues:
        if not c.get("track"):
            continue
        s0, s1 = int(c["t0"] * SR), min(N, int(c["t1"] * SR))
        n = s1 - s0
        if n <= 0:
            continue
        if c["track"] not in cache:
            cache[c["track"]] = load_music(c["track"])
        m = cache[c["track"]]
        off = int(float(c.get("offset") or 0.0) * SR)
        if 0 < off < len(m) - SR:
            m = m[off:]
        if c.get("mode") == "pass":
            u = np.linspace(0, 1, n)
            rate = 1.035 - 0.07 * (1 / (1 + np.exp(-(u - 0.5) * 12)))        # doppler: higher -> lower
            idx = np.cumsum(rate)
            idx = idx % (len(m) - 2)
            seg = np.interp(idx, np.arange(len(m)), m).astype(np.float32)
            env = 0.06 + 0.94 * np.exp(-((u - 0.5) / 0.2) ** 2)                # redup - FULL - redup
        else:
            seg = np.resize(m, n).astype(np.float32)
            env = np.ones(n, np.float32)
            f = min(n // 2, int(0.08 * SR))
            if f:
                env[:f] = np.linspace(0, 1, f)
                env[-f:] = np.linspace(1, 0, f)
        layer[s0:s1] += seg * env * float(c.get("gain", 0.9))
        active[s0:s1] = np.maximum(active[s0:s1], env)
    return layer, active


def ghost_silhouette(img, cid, ppu, x, y, alpha=0.85, blur=8, eyes=True, marks=True):
    """BT-40 t713u: mystery treatment for thumbnails/openings - the ghost only as a dark blurred shadow with two
    red pin-prick eyes and a '??', never her actual face."""
    import drama_rig as R
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    R.draw_character(layer, cid, ppu, x, y, dict(expr="normal"))
    a = np.asarray(layer.split()[3]).astype(np.float32) * alpha
    bb = layer.getbbox()
    sil = Image.new("RGBA", img.size, (6, 4, 12, 0))
    sil.putalpha(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur)))
    img.paste(sil, (0, 0), sil) if img.mode != "RGBA" else img.alpha_composite(sil)
    if bb and (eyes or marks):
        d = ImageDraw.Draw(img, "RGBA")
        hx, hy = (bb[0] + bb[2]) / 2, bb[1] + (bb[3] - bb[1]) * 0.11
        if eyes:
            for sd in (-1, 1):
                ex = hx + sd * ppu * 4.6
                d.ellipse([ex - ppu * 0.9, hy - ppu * 0.6, ex + ppu * 0.9, hy + ppu * 0.6], fill=(255, 30, 30, 230))
        if marks:
            f = ImageFont.truetype(str(Path(__file__).with_name("drama_assets") / "fonts" / "Poppins-ExtraBold.ttf"), int(ppu * 16)) \
                if (Path(__file__).with_name("drama_assets") / "fonts" / "Poppins-ExtraBold.ttf").is_file() else ImageFont.load_default()
            d.text((hx, bb[1] + (bb[3] - bb[1]) * 0.42), "??", font=f, fill=(255, 255, 255, 240), anchor="mb", stroke_width=int(ppu * 0.9),
                   stroke_fill=(20, 10, 20))
    return img
