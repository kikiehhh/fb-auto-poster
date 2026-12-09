#!/usr/bin/env python3
"""Flat-vector cut-out character rig for the drama channel (drama_yt.py).

Every character is ORIGINAL to this project (Pak Harjo, Bu Ningsih, Bayu,
Kang Ujang, Mbak Dewi). Nothing here is traced from or modelled on another
channel's cast. Characters are built from separate parts so they can move:

  legs (walk cycle / sitting), torso (lean, breathing), two-bone arms with
  IK hand targets (gestures), hands, head (turn, tilt, eyes, brows, blink,
  4 mouth shapes for lip sync, expressions) and props (phone, box, cup).

Units: a standing character is ~100 units tall, origin at the feet,
y grows downward (image convention).
"""
from __future__ import annotations

import math
from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

SS = 2  # supersample factor for part sprites
INK = (38, 28, 30)

# ---------------------------------------------------------------- helpers

def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


_LUT = [0] * 256
for _i in range(256):
    _LUT[_i] = 0 if _i < 3 else (255 if _i > 14 else int((_i - 3) * 255 / 11))


class Cv:
    """Unit-space drawing canvas (origin anywhere), supersampled."""

    def __init__(self, x0, y0, x1, y1, ppu):
        self.k = ppu * SS
        self.x0, self.y0 = x0, y0
        self.W = max(4, int((x1 - x0) * self.k) + 4)
        self.H = max(4, int((y1 - y0) * self.k) + 4)
        self.im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.ppu = ppu

    def p(self, x, y):
        return ((x - self.x0) * self.k, (y - self.y0) * self.k)

    def s(self, v):
        return v * self.k

    def ell(self, cx, cy, rx, ry, fill, outline=None, w=0.0):
        a = self.p(cx - rx, cy - ry)
        b = self.p(cx + rx, cy + ry)
        self.d.ellipse([a, b], fill=fill, outline=outline,
                       width=max(1, int(self.s(w))) if outline else 0)

    def poly(self, pts, fill, outline=None, w=0.0):
        P = [self.p(x, y) for x, y in pts]
        self.d.polygon(P, fill=fill)
        if outline:
            self.line(pts + [pts[0]], outline, w)

    def line(self, pts, fill, w):
        P = [self.p(x, y) for x, y in pts]
        ww = max(1, int(self.s(w)))
        self.d.line(P, fill=fill, width=ww, joint="curve")
        r = ww / 2
        for x, y in (P[0], P[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=None, w=0.0):
        a = self.p(x0, y0)
        b = self.p(x1, y1)
        self.d.rounded_rectangle([a, b], radius=self.s(r), fill=fill, outline=outline,
                                 width=max(1, int(self.s(w))) if outline else 0)

    def arc(self, cx, cy, rx, ry, a0, a1, fill, w):
        a = self.p(cx - rx, cy - ry)
        b = self.p(cx + rx, cy + ry)
        self.d.arc([a, b], a0, a1, fill=fill, width=max(1, int(self.s(w))))

    def shade_in(self, draw_fn, color, alpha=255, clip=None):
        """Draw `draw_fn(cv)` clipped to what is already painted (or to `clip` polygon)."""
        layer = Cv.__new__(Cv)
        layer.__dict__.update(self.__dict__)
        layer.im = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        layer.d = ImageDraw.Draw(layer.im)
        draw_fn(layer, color)
        base_a = self.im.getchannel("A")
        if clip is not None:
            base_a = Image.new("L", self.im.size, 0)
            ImageDraw.Draw(base_a).polygon([self.p(x, y) for x, y in clip], fill=255)
        la = layer.im.getchannel("A")
        from PIL import ImageChops
        m = ImageChops.multiply(base_a, la)
        if alpha < 255:
            m = m.point(lambda v: v * alpha // 255)
        solid = Image.new("RGBA", self.im.size, color + (255,))
        self.im.paste(solid, (0, 0), m)

    def finish(self, outline=0.9, ink=INK, pivot=(0.0, 0.0)):
        im = self.im
        if outline > 0:
            sig = max(0.6, self.s(outline) / 2.0)
            a = im.getchannel("A").filter(ImageFilter.GaussianBlur(sig)).point(_LUT)
            base = Image.new("RGBA", im.size, ink + (0,))
            base.putalpha(a)
            base.alpha_composite(im)
            im = base
        out = im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)
        px, py = self.p(*pivot)
        return out, (px / SS, py / SS)


def spline(pts, n=10, closed=True):
    """Catmull-Rom spline through control points -> smooth polygon."""
    P = list(pts)
    m = len(P)
    out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = P[(i - 1) % m] if closed or i > 0 else P[0]
        p1, p2 = P[i], P[(i + 1) % m]
        p3 = P[(i + 2) % m] if closed or i + 2 < m else P[-1]
        for j in range(n):
            t = j / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in range(2)))
    if not closed:
        out.append(P[-1])
    return out


def mirror_pts(half):
    """Right-half control points (top->bottom, x>=0) -> closed symmetric outline."""
    left = [(-x, y) for x, y in reversed(half) if abs(x) > 1e-6]
    return half + left


def hijab_outline(rx, ry, hy, fx, style="bergo"):
    """Soft khimar/bergo silhouette: dome over the head, close at the cheeks,
    flowing over the shoulders to a rounded hem on the chest."""
    sx = fx * 0.22
    top = hy - ry - 3.6
    half = [(0, top), (rx * 0.72, top + 1.3), (rx + 2.2, hy - ry * 0.45), (rx + 3.0, hy + 0.5),
            (rx + 2.0, hy + 8.5), (rx + 1.0, hy + 12.8), (rx + 4.0, hy + 17.0), (rx + 5.0, hy + 22.0),
            (rx + 3.2, hy + 27.8), (rx * 0.6, hy + 31.6), (0, hy + 32.6)]
    if style == "pashmina":  # shorter drape, slightly pointed front
        half = half[:7] + [(rx + 5.2, hy + 22.0), (rx + 2.8, hy + 27.5), (rx * 0.5, hy + 31.5), (0, hy + 33.5)]
    pts = mirror_pts(half)
    return [(x + sx, y) for x, y in spline(pts, 8)]


# ---------------------------------------------------------------- cast

CAST = {
    "harjo": dict(
        name="Pak Harjo", skin=(196, 138, 96), hair=(170, 168, 162), face="wide",
        top="batik", top_c=(156, 84, 44), top_c2=(232, 186, 96), sleeve="short",
        lower="sarung", low_c=(36, 104, 84), low_c2=(214, 196, 120), shoe=(110, 72, 50),
        head_wear="peci", stache="gray", belly=True, height=0.97, width=1.12,
        voice=("jv-ID-DimasNeural", "-8Hz", "-6%"),
        desc="Bapak 56 th, pensiunan pegawai kelurahan. Gengsian, keras kepala, aslinya baik.",
    ),
    "ningsih": dict(
        name="Bu Ningsih", skin=(214, 160, 118), face="oval",
        top="gamis", top_c=(212, 92, 112), top_c2=(240, 200, 120), sleeve="long",
        lower="dress", low_c=(212, 92, 112), low_c2=(190, 70, 92), shoe=(120, 60, 60),
        head_wear="hijab", hijab=(36, 140, 142), hijab2=(236, 228, 210), blush=True,
        height=0.93, width=1.02,
        voice=("id-ID-GadisNeural", "-6Hz", "+6%"),
        desc="Ibu 50 th, pemilik warung. Cerewet, teliti soal duit, paling tegas di rumah.",
    ),
    "bayu": dict(
        name="Bayu", skin=(208, 156, 112), hair=(30, 24, 22), face="young",
        top="hoodie", top_c=(246, 190, 44), top_c2=(220, 150, 30), sleeve="long",
        lower="pants", low_c=(62, 86, 140), shoe=(240, 240, 236), shoe2=(214, 60, 60),
        head_wear="spiky", height=1.0, width=0.96,
        voice=("id-ID-ArdiNeural", "+10Hz", "+12%"),
        desc="Anak 22 th, 'konten kreator' periang dan lucu, suka pamer, bangga diri, agak sombong. Channel baru 7 subscriber, live cuma ditonton 2-10 orang.",
    ),
    "ujang": dict(
        name="Kang Ujang", skin=(170, 112, 76), hair=(26, 20, 18), face="long",
        top="vest", top_c=(236, 116, 36), top_c2=(70, 74, 84), sleeve="long",
        lower="pants", low_c=(70, 70, 78), shoe=(40, 36, 36),
        head_wear="cap", cap=(200, 44, 52), stache="thin", height=1.02, width=0.98,
        voice=("su-ID-JajangNeural", "+0Hz", "+4%"),
        desc="Kurir paket langganan gang. Ramah, logat Sunda, selalu buru-buru.",
    ),
    "dewi": dict(
        name="Mbak Dewi", skin=(226, 180, 140), hair=(36, 26, 26), face="oval",
        top="blouse", top_c=(96, 168, 98), top_c2=(240, 236, 220), sleeve="short",
        lower="skirt", low_c=(48, 60, 104), low_c2=(38, 48, 86), shoe=(60, 40, 40),
        head_wear="ponytail", glasses=True, blush=True, height=0.95, width=0.95,
        voice=("su-ID-TutiNeural", "+12Hz", "+8%"),
        desc="Tetangga sebelah, ratu gosip grup WA RT. Kepo tapi setia kawan.",
    ),
    "darmi": dict(
        name="Bu Darmi", skin=(205, 148, 104), face="wide",
        top="gamis", print="floral", top_c=(222, 160, 64), top_c2=(150, 52, 48), sleeve="long",
        lower="dress", low_c=(222, 160, 64), low_c2=(196, 132, 44), shoe=(96, 52, 42),
        head_wear="hijab", hijab=(124, 34, 60), hijab2=(46, 32, 36), pin=(240, 206, 96),
        brow_c=(42, 28, 26), brow_w=1.75, mole=True, stern=7, belly=True, height=0.94, width=1.14,
        desc="Ibu kos 52 th. Galak, judes, hafal tanggal jatuh tempo semua anak kos.",
    ),
    "karto": dict(
        name="Pak Karto", skin=(180, 122, 84), hair=(204, 202, 196), face="wide",
        top="singlet", top_c=(246, 244, 236), top_c2=(214, 210, 200), sleeve="none",
        lower="sarung", low_c=(112, 72, 50), low_c2=(230, 200, 124), shoe=(64, 46, 38),
        head_wear="bald", stache="thick", belly=True, towel=True, height=0.98, width=1.1,
        brow_c=(190, 188, 182), brow_w=1.6,
        desc="Suami Bu Darmi, 58 th, pensiunan satpam. Santai, pecinta burung perkutut.",
    ),
}

# --- backup cast ("Kos Bu Darmi" extended universe). Original designs, same rig/art style.
BACKUP_CAST = {
    "sumi": dict(
        name="Bu Sumi", skin=(212, 156, 114), face="oval",
        top="gamis", print="dots", top_c=(84, 136, 196), top_c2=(246, 246, 240), sleeve="long",
        lower="dress", low_c=(84, 136, 196), low_c2=(64, 112, 170), shoe=(120, 70, 60),
        head_wear="hijab", hijab_style="pashmina", hijab=(226, 116, 148), hijab2=(250, 228, 234), pin=(250, 250, 250),
        blush=True, height=0.92, width=1.06,
    ),
    "gondo": dict(
        name="Pak Gondo", skin=(186, 128, 88), hair=(58, 52, 50), temple=(176, 172, 166), face="long",
        top="kemeja", top_c=(128, 40, 46), top_c2=(214, 172, 82), collar=(150, 52, 56), sleeve="long",
        lower="pants", low_c=(48, 44, 44), shoe=(30, 26, 26),
        head_wear="short", stache="thin", brow_w=1.6, brow_c=(40, 34, 32), belly=True, stern=5,
        height=0.99, width=1.08,
    ),
    "joko": dict(
        name="Mas Joko", skin=(176, 118, 80), hair=(26, 22, 20), face="young",
        top="jacket", top_c=(30, 118, 138), top_c2=(250, 198, 60), sleeve="long",
        lower="pants", low_c=(50, 54, 64), shoe=(34, 34, 36),
        head_wear="helmet", helmet=(30, 118, 138), helmet2=(250, 198, 60), beard="stubble",
        height=1.0, width=1.0,
    ),
    "rara": dict(
        name="Rara", skin=(226, 178, 138), hair=(58, 38, 32), face="young",
        top="kaos", graphic="star", top_c=(236, 128, 170), top_c2=(255, 236, 120), sleeve="short",
        lower="pants", low_c=(72, 102, 162), shoe=(248, 248, 246), shoe2=(236, 110, 160),
        head_wear="long", hair_clip=(250, 210, 90), blush=True, height=0.92, width=0.9,
    ),
    "wiryo": dict(
        name="Mbah Wiryo", skin=(178, 122, 86), hair=(222, 222, 216), face="long",
        top="kemeja", top_c=(170, 196, 164), top_c2=(150, 176, 146), sleeve="long",
        lower="sarung", low_c=(96, 64, 118), low_c2=(214, 190, 120), shoe=(80, 56, 44),
        head_wear="peci", stache="gray", brow_c=(214, 212, 206), brow_w=1.6,
        height=0.9, width=0.98,
    ),
    "bambang": dict(
        name="Pak RT Bambang", skin=(196, 140, 98), hair=(34, 28, 26), face="wide",
        top="kemeja", top_c=(196, 170, 112), top_c2=(170, 140, 86), badge=(240, 202, 92), pen=True, sleeve="short",
        lower="pants", low_c=(72, 66, 60), shoe=(36, 30, 28),
        head_wear="short", glasses=True, glasses_c=(30, 30, 32), stache="thin", belly=True,
        height=0.98, width=1.1,
    ),
    "asep": dict(
        name="Kang Asep", skin=(190, 130, 90), hair=(24, 20, 18), face="wide",
        top="kaos", graphic="stripe", top_c=(244, 244, 238), top_c2=(214, 64, 60), sleeve="short",
        lower="pants", low_c=(98, 76, 54), shoe=(60, 44, 34),
        head_wear="cap", cap=(40, 110, 190), height=1.0, width=1.04,
    ),
    "doni": dict(
        name="Doni", skin=(200, 142, 100), hair=(20, 18, 18), face="long",
        top="kaos", graphic="dumbbell", top_c=(42, 46, 54), top_c2=(242, 192, 62), sleeve="short",
        lower="pants", low_c=(124, 124, 130), shoe=(240, 92, 52), shoe2=(250, 250, 250),
        head_wear="short", beard="goatee", height=1.03, width=1.14,
    ),
    "ucup": dict(
        name="Ucup", skin=(204, 150, 108), hair=(30, 22, 20), face="young",
        top="hoodie", top_c=(62, 66, 96), top_c2=(46, 50, 74), sleeve="long",
        lower="pants", low_c=(40, 40, 46), shoe=(246, 246, 244), shoe2=(70, 180, 120),
        head_wear="curly", glasses=True, glasses_c=(24, 24, 28), height=0.97, width=0.92,
    ),
    "ratna": dict(
        name="Bu Ratna", skin=(230, 186, 148), face="oval",
        top="gamis", top_c=(242, 236, 226), top_c2=(200, 168, 92), sleeve="long",
        lower="dress", low_c=(242, 236, 226), low_c2=(220, 210, 196), shoe=(170, 130, 70),
        head_wear="hijab", hijab_style="pashmina", hijab=(148, 88, 168), hijab2=(240, 222, 248), pin=(250, 214, 110),
        glasses=True, glasses_c=(190, 150, 62), blush=True, height=0.95, width=1.0,
    ),
    "tole": dict(
        name="Tole", skin=(204, 146, 102), hair=(22, 18, 16), face="young",
        top="kaos", graphic="pad", top_c=(220, 62, 52), top_c2=(250, 222, 92), sleeve="short",
        lower="pants", low_c=(62, 92, 150), shoe=(240, 240, 236), shoe2=(220, 62, 52),
        head_wear="short", height=0.74, width=0.86, head_scale=1.2,
    ),
    "tari": dict(
        name="Tari", skin=(198, 142, 100), hair=(40, 28, 24), face="oval",
        top="blouse", top_c=(250, 234, 206), top_c2=(196, 108, 80), sleeve="short",
        lower="skirt", low_c=(140, 92, 62), low_c2=(118, 76, 50), shoe=(110, 70, 50),
        head_wear="bun", blush=True, height=0.9, width=0.92,
    ),
    "kevin": dict(
        name="Kevin", skin=(232, 190, 150), hair=(150, 98, 54), face="young",
        top="kaos", graphic="stripe", top_c=(250, 250, 248), top_c2=(30, 30, 34), sleeve="short",
        lower="pants", low_c=(30, 30, 36), shoe=(250, 250, 250), shoe2=(40, 160, 222),
        head_wear="short", height=1.02, width=0.95,
    ),
    # --- arc "Udin & Angkot Suzuki" (Dec 2026)
    "udin": dict(
        name="Udin", skin=(200, 144, 100), hair=(24, 20, 20), hair2=(250, 120, 40), face="wide", chubby=True,
        top="kaos", graphic="pad", top_c=(246, 132, 52), top_c2=(255, 236, 140), sleeve="short",
        lower="pants", low_c=(70, 80, 110), shoe=(60, 50, 44), shoe2=(240, 240, 236),
        head_wear="mohawk", belly=6.0, blush=True, height=0.95, width=1.4,
        desc="Anak Pak Karto (penjual es lilin), anak kos baru. Gemuk bulat, pipi tembem, rambut mohawk ala anak funk, perut buncit. Polos/dongo, gampang ketiduran pas obrolan serius.",
    ),
    "suzuki": dict(
        name="Mas Suzuki", skin=(196, 140, 98), hair=(138, 116, 102), hair2=(188, 172, 160), face="young",
        top="kaos", graphic="text:ONE HEART", top_c=(214, 40, 52), top_c2=(255, 255, 255), sleeve="short",
        lower="pants", low_c=(40, 40, 48), shoe=(220, 40, 40), shoe2=(250, 250, 250),
        head_wear="wibu", headset=(28, 28, 32), headset_led=(60, 255, 140), stache="santa", height=1.0, width=0.95,
        desc="Sopir angkot warna-warni ala reggae dengan 2 salon besar. Rambut wibu jabrik cokelat-abu (ash brown) dengan ahoge besar, kaos merah bertuliskan ONE HEART, kumis putih tebal ala Santa, headset gaming, nyetir ugal-ugalan.",
    ),
    # --- BT-54 (t848u): 3 anak + kakek-nenek, Pararel (bisa crossover Komplek Diamond)
    "ucil": dict(
        name="Ucil", skin=(206, 148, 104), hair=(24, 18, 16), face="young",
        top="kaos", graphic="stripe", top_c=(70, 170, 90), top_c2=(250, 240, 120), sleeve="short",
        lower="pants", low_c=(180, 96, 52), shoe=(60, 60, 66), shoe2=(240, 80, 60),
        head_wear="cap", cap=(214, 56, 48), height=0.76, width=0.84, head_scale=1.2,
        desc="Anak 9 th, anak Pak Harjo & Bu Ningsih. Jailnya level dewa: jebakan, prank, rencana A sampai Z.",
    ),
    "naya": dict(
        name="Naya", skin=(222, 170, 128), hair=(30, 22, 24), face="oval",
        top="kaos", graphic="star", top_c=(250, 250, 244), top_c2=(90, 120, 200), sleeve="short",
        lower="dress", low_c=(70, 96, 170), low_c2=(52, 76, 140), shoe=(250, 250, 248), shoe2=(250, 250, 248),
        head_wear="bun", glasses=True, glasses_c=(36, 40, 120), blush=True, height=0.78, width=0.84, head_scale=1.18,
        desc="Anak 8 th, putri Pak RT Bambang. Kacamata tebal, sangat pintar, hobi koreksi orang dewasa.",
    ),
    "bejo": dict(
        name="Bejo", skin=(196, 140, 96), hair=(120, 82, 46), face="wide",
        top="kaos", graphic="pad", top_c=(250, 214, 60), top_c2=(220, 90, 70), sleeve="short",
        lower="pants", low_c=(80, 150, 190), shoe=(230, 60, 60), shoe2=(60, 150, 230),
        head_wear="spiky", blush=True, belly=2.5, height=0.72, width=0.94, head_scale=1.22,
        desc="Anak 7 th, cucu Mbah Sastro & Nek Inem. Polos, lola, jawabannya selalu nyasar tapi bikin ngakak.",
    ),
    "sastro": dict(
        name="Mbah Sastro", skin=(178, 124, 88), hair=(226, 224, 218), temple=(226, 224, 218), face="long",
        top="batik", top_c=(120, 84, 52), top_c2=(226, 190, 110), sleeve="short",
        lower="pants", low_c=(110, 104, 92), shoe=(70, 52, 40),
        head_wear="short", glasses=True, glasses_c=(60, 44, 36), stache="gray", brow_c=(214, 212, 206), brow_w=1.7,
        belly=True, height=0.88, width=1.0,
        desc="Kakek 75 th, pensiunan guru SD. Pendengarannya kurang, salah dengar terus, cerita zaman dulu makin ngawur.",
    ),
    "inem": dict(
        name="Nek Inem", skin=(186, 130, 92), hair=(214, 212, 208), face="wide",
        top="blouse", top_c=(176, 60, 84), top_c2=(240, 214, 140), sleeve="long",
        lower="skirt", low_c=(110, 70, 44), low_c2=(214, 180, 110), shoe=(90, 62, 48),
        head_wear="bun", glasses=True, glasses_c=(150, 110, 60), blush=True, belly=True, height=0.84, width=1.06,
        desc="Nenek 70 th, penjual jamu gendong. Blak-blakan, tangan baja, hobi sinetron dan bahasa gaul yang salah pakai.",
    ),
    "kunti": dict(
        name="Hantu Gedung Tua", skin=(226, 234, 238), hair=(8, 6, 10), face="oval", ghost=True,
        top="gamis", top_c=(238, 236, 230), top_c2=(200, 196, 190), sleeve="long",
        lower="dress", low_c=(238, 236, 230), low_c2=(210, 206, 200), shoe=(232, 232, 226),
        head_wear="long", height=1.06, width=0.92,
        desc="Hantu perempuan seram di gedung tua: baju putih panjang, rambut hitam terurai, mata merah.",
    ),    # --- t859u arc "Rumah Sakit" (Dec 2026): two genuinely SCARY hospital ghosts (not the friendly gedung-tua one)
    "suster_ngesot": dict(
        name="Suster Ngesot", skin=(196, 210, 202), hair=(10, 8, 12), face="oval", ghost=True,
        top="nurse", top_c=(232, 230, 218), top_c2=(196, 192, 182), sleeve="short",
        lower="dress", low_c=(232, 230, 218), low_c2=(190, 184, 172), shoe=(226, 226, 218),
        head_wear="long", nurse_cap=(238, 236, 226), blood=True, ngesot=True, height=1.0, width=0.9,
        desc="Hantu suster RS Harapan Kota: seragam perawat putih kuno bernoda darah, topi perawat, rambut basah menutupi muka, "
             "mata cekung merah. Tidak pernah berdiri: menyeret badannya di lantai (ngesot) pakai kedua tangan, makin lama makin cepat.",
    ),
    "hantu_dokter": dict(
        name="Hantu Dokter", skin=(170, 186, 192), hair=(150, 150, 152), face="long", ghost=True, ghost_fringe=False,
        top="labcoat", top_c=(236, 236, 228), top_c2=(206, 206, 198), sleeve="long", shirt_c=(54, 62, 72),
        lower="pants", low_c=(46, 50, 58), shoe=(26, 26, 30), stetho=(36, 40, 48),
        head_wear="none", mask=(168, 204, 220), blood=True, height=1.12, width=0.92,
        desc="Hantu dokter jaga malam: jas dokter panjang bernoda darah, masker bedah berdarah, stetoskop, kulit abu-abu retak, "
             "mata hitam cekung dengan titik merah. Jangkung, jalannya pelan dan kaku, suaranya berat menggema; 'pasien' yang kabur harus 'diperiksa'.",
    ),
}
CAST.update(BACKUP_CAST)


def _apply_cast_looks(path=None):
    """Owner/Loki look overrides: drama_auto/cast_looks.json {"looks": {id: {base?, name?, hair:[r,g,b], head_wear, ...}}}.
    Unknown ids become new characters copied from `base` (default "udin"); list colours become tuples.
    A broken file never breaks rendering."""
    import json as _json
    p = Path(path) if path else Path(__file__).resolve().parent / "drama_auto" / "cast_looks.json"
    if not p.is_file():
        return 0
    try:
        looks = (_json.loads(p.read_text()) or {}).get("looks") or {}
    except Exception:  # noqa
        return 0
    n = 0
    for cid, spec in looks.items():
        if not isinstance(spec, dict) or not str(cid).replace("_", "").isalnum():
            continue
        spec = dict(spec)
        base_id = spec.pop("base", None) or ("udin" if cid not in CAST else cid)
        base = dict(CAST.get(cid) or CAST.get(base_id) or CAST["udin"])
        for k, v in spec.items():
            if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
                v = tuple(int(x) for x in v)
            if v is None:
                base.pop(k, None)
            else:
                base[k] = v
        CAST[cid] = base
        n += 1
    return n


_apply_cast_looks()

# expression table: eye open, pupil r, brow (lift, tilt), default mouth
EXPR = {
    "normal": dict(eye=1.0, pup=1.55, brow=(0, 0), mouth="smile0"),
    "happy": dict(eye=0.0, pup=1.5, brow=(1.2, 0), mouth="grin"),
    "shock": dict(eye=1.25, pup=0.95, brow=(3.0, -4), mouth="o"),
    "angry": dict(eye=0.85, pup=1.4, brow=(-1.0, 16), mouth="frown"),
    "sad": dict(eye=0.85, pup=1.5, brow=(0.8, -14), mouth="frown"),
    "smug": dict(eye=0.55, pup=1.45, brow=(0.5, 6), mouth="smirk"),
    "worried": dict(eye=1.0, pup=1.3, brow=(1.5, -12), mouth="wavy"),
    "talk": dict(eye=1.0, pup=1.55, brow=(0.6, 0), mouth="smile0"),
    # BT-40: real fear/panic face - wide eyes, tiny pupils, brows up + pinched, mouth open screaming, sweat
    "scared": dict(eye=1.35, pup=0.8, brow=(3.4, -15), mouth="scream", sweat=True),
    # t861u: running / effort face - squinting eyes, furrowed brows, clenched teeth, sweat (never a smile)
    "strain": dict(eye=0.7, pup=1.25, brow=(-0.6, 15), mouth="grit", sweat=True),
}


def _face_pts(kind, cx, cy, rx, ry, n=48):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        e = {"wide": 2.6, "oval": 2.1, "young": 2.25, "long": 2.2}.get(kind, 2.2)
        x = rx * (abs(c) ** (2 / e)) * (1 if c >= 0 else -1)
        y = ry * (abs(s) ** (2 / e)) * (1 if s >= 0 else -1)
        if s > 0:  # lower half: chin taper
            taper = {"wide": 0.06, "oval": 0.2, "young": 0.16, "long": 0.14}.get(kind, 0.15)
            x *= 1 - taper * s ** 2
            if kind == "long":
                y *= 1.08
        pts.append((cx + x, cy + y))
    return pts


# ---------------------------------------------------------------- head

@lru_cache(maxsize=160)
def head_sprite(cid, ppu, expr="normal", mouth=0, blink=False, look=0.0, turn=0.0, layer="front"):
    """Head with neck-joint pivot. look/turn in [-1,1] (quantised by caller).

    layer="back" returns only long hair that must sit behind the torso."""
    ch = CAST[cid]
    skin = ch["skin"]
    sk2 = shade(skin, 0.86)
    E = EXPR.get(expr, EXPR["normal"])
    cv = Cv(-30, -50, 30, 26, ppu) if ch.get("head_wear") in ("wibu", "goku") else Cv(-28, -42, 28, 26, ppu)
    hx, hy = 0.0, -14.0
    rx, ry = (13.6, 14.2) if ch["face"] == "wide" else (12.4, 14.0)
    if ch["face"] == "long":
        rx, ry = 11.8, 14.4
    if ch.get("chubby"):  # Udin: round full face with puffy cheeks
        rx, ry = 15.4, 14.4
    T = turn
    fx = T * 3.2  # feature shift
    hw = ch.get("head_wear")

    # --- back layers
    if hw == "hijab":
        hc, hc2 = ch["hijab"], ch["hijab2"]
        hout = hijab_outline(rx, ry, hy, fx, ch.get("hijab_style", "bergo"))
        _main_im, _main_d = cv.im, cv.d
        cv.im = Image.new("RGBA", _main_im.size, (0, 0, 0, 0))
        cv.d = ImageDraw.Draw(cv.im)
        cv.poly(hout, hc)
        # fabric shading: far-side shadow band, folds falling from the chin, crown highlight
        def _hs(c2, col):
            side = 1 if T <= 0 else -1
            c2.poly([(side * (rx - 1.0), hy - ry), (side * (rx + 9), hy - ry), (side * (rx + 9), hy + 40),
                     (side * (rx * 0.35), hy + 40), (side * (rx + 0.5), hy + 10)], col)
        cv.shade_in(_hs, shade(hc, 0.86), clip=hout)
        def _hl(c2, col):
            c2.ell(-3.5 + fx * 0.3, hy - ry - 0.8, rx * 0.55, 2.6, col)
        cv.shade_in(_hl, mix(hc, (255, 255, 255), 0.13), clip=hout)
        def _folds(c2, col):
            for xs, x1, y1 in ((-0.38, -0.55, 33.0), (0.0, 0.05, 34.0), (0.42, 0.62, 33.0)):
                c2.line(spline([(rx * xs + fx * 0.3, hy + 15.5), (rx * (xs + x1) * 0.5 + fx * 0.25, hy + 24),
                                (rx * x1 + fx * 0.2, hy + y1)], 6, closed=False), col, 0.45)
        cv.shade_in(_folds, shade(hc, 0.8), clip=hout)
        hijab_layer = cv.im
        cv.im, cv.d = _main_im, _main_d
        cv.im.alpha_composite(hijab_layer)
    if layer == "back":
        if hw == "long":
            hc = ch["hair"]
            cv.poly(spline([(-rx - 2.2, hy - 4), (-rx - 3.4, hy + 12), (-rx - 2.6, hy + 25), (-rx + 3, hy + 27),
                            (rx - 3, hy + 27), (rx + 2.6, hy + 25), (rx + 3.4, hy + 12), (rx + 2.2, hy - 4)], 6), hc)
            cv.ell(-fx * 0.5, hy - 1.5, rx + 2.0, ry + 1.4, hc)
        elif hw == "bun":
            hc = ch["hair"]
            cv.ell(-fx * 0.5, hy - 1, rx + 1.2, ry + 1.0, hc)
        if hw == "ponytail":
            hc = ch["hair"]
            cv.poly([(-rx - 1.5, hy), (rx + 1.5, hy), (rx + 2.5, hy + 22), (-rx - 2.5, hy + 22)], hc)
            cv.ell(-fx * 0.5, hy - 1, rx + 1.6, ry + 1.2, hc)
        return cv.finish(outline=0.9, pivot=(0, 0))
    if hw == "ponytail":
        hc = ch["hair"]
        cv.ell(-fx * 0.5, hy - 1, rx + 1.6, ry + 1.2, hc)
        # ponytail swish on the side
        cv.ell(rx + 3.5 - fx * 0.6, hy - 6, 3.8, 6.5, hc)
    # neck
    if hw != "hijab":
        cv.rrect(-4.2, -6, 4.2, 2, 2, sk2)
    # ears
    if hw != "hijab":
        for s in (-1, 1):
            ex = s * (rx - 0.4) - T * 2.2
            vis = 1.0 if s * T <= 0.35 else 0.0
            if vis:
                cv.ell(ex, hy + 1, 2.6, 3.6, skin)
                cv.ell(ex, hy + 1, 1.2, 2.0, sk2)

    # --- face
    face = _face_pts(ch["face"], hx + fx * 0.15, hy, rx, ry)
    cv.poly(face, skin)
    # cheek shading on the far side
    def _sh(c2, col):
        side = 1 if T <= 0 else -1
        c2.ell(hx + side * (rx + 3.2) + fx * 0.3, hy + 5, 4.4, ry + 1, col)
    cv.shade_in(_sh, sk2, clip=face)

    # --- hair / headwear front
    if hw == "peci":
        # gray side hair
        for s in (-1, 1):
            cv.poly([(s * (rx - 0.6) - T * 1.5, hy - 7), (s * (rx + 0.6) - T * 1.5, hy - 4),
                     (s * (rx - 0.4) - T * 1.5, hy + 1.5), (s * (rx - 2.0) - T * 1.5, hy - 4)], ch["hair"])
        pc = (28, 26, 30)
        cv.rrect(-rx + 0.6 + fx * 0.3, hy - ry - 3.2, rx - 0.6 + fx * 0.3, hy - ry + 6.2, 2.2, pc)
        cv.line([(-rx + 1.5 + fx * 0.3, hy - ry + 1.5), (rx - 1.5 + fx * 0.3, hy - ry + 1.5)], (64, 60, 70), 0.6)
        # forehead wrinkles
        cv.arc(fx, hy - ry + 10.5, 4.5, 1.6, 200, 340, sk2, 0.45)
    elif hw == "bald":
        hc = ch["hair"]
        for sd in (-1, 1):  # gray hair ring around the sides
            cv.poly(spline([(sd * (rx - 2.2) - T * 1.5, hy - 9.5), (sd * (rx + 0.9) - T * 1.5, hy - 7.5),
                            (sd * (rx + 1.2) - T * 1.5, hy - 2), (sd * (rx - 0.2) - T * 1.5, hy + 2.5),
                            (sd * (rx - 1.6) - T * 1.5, hy - 2.5)], 6), hc, INK, 0.4)
        def _shine(c2, col):
            c2.ell(-3.2 + fx * 0.4, hy - ry + 3.6, 3.4, 1.6, col)
        cv.shade_in(_shine, mix(skin, (255, 255, 255), 0.35), clip=face)
        cv.arc(fx, hy - ry + 9.5, 4.8, 1.6, 200, 340, shade(skin, 0.78), 0.45)
        cv.arc(fx, hy - ry + 11.6, 3.6, 1.2, 205, 335, shade(skin, 0.78), 0.4)
    elif hw == "spiky":
        # neat short textured cut: rounded crown with a little volume, side-swept fringe,
        # tidy tapered sideburns (kept Bayu's black hair + youthful quiff, no messy spikes)
        hc = ch["hair"]
        base_y = hy - ry + 6
        top = hy - ry
        o = fx * 0.35
        crown = [(-rx - 0.7, base_y + 3.0), (-rx - 0.3, top + 2.6), (-rx + 3.2, top - 1.8),
                 (-3.5, top - 3.4), (1.5, top - 5.2), (6.0, top - 6.0), (9.5, top - 4.2),
                 (rx + 0.6, top + 1.6), (rx + 0.9, base_y + 3.4),
                 # fringe edge: swept from the parting (left, high) down to the right temple
                 (rx - 1.2, base_y + 1.6), (rx - 3.6, base_y - 0.4), (rx - 5.6, base_y + 0.6),
                 (2.0, base_y - 1.6), (-1.5, base_y - 2.4), (-5.0, base_y - 3.0), (-rx + 1.4, base_y - 1.0)]
        crown = [(x + o, y) for x, y in crown]
        hair_poly = spline(crown, 5, closed=True)
        cv.poly(hair_poly, hc)
        cv.line(spline([(x, y) for x, y in crown[8:]] + [crown[0]], 5, closed=False), INK, 0.55)
        hl = mix(hc, (255, 255, 255), 0.2)
        # parting + comb lines + soft shine on the crown
        cv.line(spline([(-4.4 + o, top - 2.4), (-5.0 + o, top + 1.2), (-5.0 + o, base_y - 3.2)], 5, closed=False), shade(hc, 0.55), 0.5)
        for dx in (0.0, 4.2):
            cv.line(spline([(-1.6 + dx + o, top - 3.0 - dx * 0.2), (2.2 + dx + o, top - 0.2), (4.6 + dx * 0.8 + o, base_y - 2.2)], 5, closed=False), shade(hc, 0.6), 0.4)
        cv.arc(2.5 + o, top - 1.2, 5.0, 2.0, 205, 300, hl, 0.7)
        for sd in (-1, 1):  # tidy sideburns (only on the visible side, like the ears)
            if sd * T > 0.35:
                continue
            cv.poly([(sd * (rx - 0.2) - T * 1.4, base_y + 1.0), (sd * (rx + 0.25) - T * 1.4, base_y + 6.0),
                     (sd * (rx - 1.6) - T * 1.4, base_y + 5.4)], hc)
    elif hw == "cap":
        hc = ch["hair"]
        for s in (-1, 1):
            cv.poly([(s * (rx - 0.2) - T * 1.4, hy - 6), (s * (rx + 0.5) - T * 1.4, hy + 3),
                     (s * (rx - 2.4) - T * 1.4, hy + 2)], hc)
        cc = ch["cap"]
        cv.ell(fx * 0.3, hy - ry + 0.6, rx + 0.6, 7.0, cc)
        cv.poly([(-rx - 0.4 + fx * 0.3, hy - ry + 3.0), (rx + 0.4 + fx * 0.3, hy - ry + 3.0),
                 (rx + 0.4 + fx * 0.3, hy - ry + 5.6), (-rx - 0.4 + fx * 0.3, hy - ry + 5.6)], shade(cc, 0.8))
        # backwards brim peeking out behind
        cv.ell(-rx * 0.85 - fx * 0.6 - 2.5, hy - ry + 3.0, 3.5, 1.5, shade(cc, 0.7))
        cv.ell(fx * 0.3, hy - ry - 5.6, 1.4, 0.9, shade(cc, 0.75))
    elif hw == "ponytail":
        hc = ch["hair"]
        cv.poly([(-rx - 1 + fx * 0.3, hy + 1), (-rx + 0.5 + fx * 0.3, hy - ry + 2), (-2 + fx * 0.4, hy - ry - 1.5),
                 (rx - 0.5 + fx * 0.3, hy - ry + 2), (rx + 1 + fx * 0.3, hy + 1), (rx - 3 + fx * 0.4, hy - ry + 6),
                 (1 + fx * 0.5, hy - ry + 4.2), (-4 + fx * 0.5, hy - ry + 6.8), (-rx + 2.5 + fx * 0.3, hy - ry + 6.5)], hc)
        cv.ell(rx - 0.5 - fx * 0.2, hy - ry + 2.5, 1.6, 1.2, (230, 90, 120))  # hair tie
    elif hw == "short":
        # neat short cut with a side parting (no spikes); optional grey temples
        hc = ch["hair"]
        o = fx * 0.35
        top = hy - ry
        base_y = top + 6.5
        cap = [(-rx - 0.6, base_y + 3.2), (-rx - 0.4, top + 2.4), (-rx + 3.5, top - 1.6), (-1.0, top - 3.0),
               (5.0, top - 2.8), (rx - 1.5, top - 0.6), (rx + 0.6, top + 3.0), (rx + 0.8, base_y + 3.2),
               (rx - 1.4, base_y + 0.8), (rx - 5.0, base_y - 1.2), (0.0, base_y - 2.0), (-4.5, base_y - 2.6),
               (-rx + 1.6, base_y - 0.6)]
        cap = [(x + o, y) for x, y in cap]
        cv.poly(spline(cap, 5, closed=True), hc)
        cv.line(spline([(-4.0 + o, top - 2.4), (-4.4 + o, base_y - 2.8)], 3, closed=False), shade(hc, 0.6), 0.5)
        cv.arc(3.0 + o, top - 0.6, 4.6, 1.8, 205, 300, mix(hc, (255, 255, 255), 0.22), 0.6)
        for sd in (-1, 1):
            if sd * T > 0.35:
                continue
            cv.poly([(sd * (rx - 0.2) - T * 1.4, base_y + 1.0), (sd * (rx + 0.25) - T * 1.4, base_y + 5.4),
                     (sd * (rx - 1.6) - T * 1.4, base_y + 4.8)], ch.get("temple", hc))
    elif hw == "curly":
        # soft round curls hugging the crown
        hc = ch["hair"]
        o = fx * 0.35
        top = hy - ry
        curls = [(-rx + 0.2, top + 6.5), (-rx + 1.6, top + 2.2), (-rx + 5.0, top - 0.8), (-2.6, top - 2.2),
                 (1.6, top - 2.6), (5.6, top - 1.4), (rx - 2.2, top + 1.4), (rx - 0.2, top + 5.6),
                 (-4.5, top + 3.6), (0.0, top + 3.0), (4.2, top + 3.6)]
        for i, (x, y) in enumerate(curls):
            cv.ell(x + o, y, 3.4, 3.1, hc)
        for i, (x, y) in enumerate(curls[:8]):
            cv.arc(x + o, y, 2.0, 1.7, 200 + i * 23, 320 + i * 23, shade(hc, 0.6), 0.4)
        cv.arc(-1.0 + o, top + 0.2, 3.0, 1.2, 205, 300, mix(hc, (255, 255, 255), 0.22), 0.5)
    elif hw in ("long", "bun"):
        # centre-parted hair framing the face (long: locks to the shoulders; bun: knot on top)
        hc = ch["hair"]
        o = fx * 0.35
        top = hy - ry
        if hw == "bun":
            cv.ell(-1.0 + o * 0.6, top - 4.2, 5.2, 4.2, hc, INK, 0.5)
            cv.arc(-1.0 + o * 0.6, top - 4.2, 3.0, 2.2, 200, 330, shade(hc, 0.62), 0.45)
        capp = [(-rx - 1.0, hy + 2.0), (-rx - 0.6, top + 2.0), (-rx + 4.0, top - 1.8), (0.5, top - 2.6),
                (rx - 4.0, top - 1.8), (rx + 0.6, top + 2.0), (rx + 1.0, hy + 2.0), (rx - 1.4, hy - 2.0),
                (rx - 2.6, top + 6.8), (2.4, top + 4.6), (0.6, top + 2.2), (-1.4, top + 4.6), (-rx + 2.6, top + 6.8),
                (-rx + 1.4, hy - 2.0)]
        capp = [(x + o, y) for x, y in capp]
        cv.poly(spline(capp, 5, closed=True), hc)
        cv.line(spline([(0.6 + o, top - 2.4), (0.6 + o, top + 2.2)], 2, closed=False), shade(hc, 0.6), 0.45)
        cv.arc(-4.5 + o, top + 0.6, 3.6, 1.4, 205, 300, mix(hc, (255, 255, 255), 0.22), 0.55)
        if hw == "long":
            for sd in (-1, 1):  # locks falling in front of the shoulders
                if sd * T > 0.45:
                    continue
                xo = sd * (rx + 0.6) + o * 0.5
                cv.poly(spline([(xo - sd * 1.6, hy - 2.0), (xo + sd * 1.4, hy + 4.0), (xo + sd * 1.8, hy + 13.0),
                                (xo - sd * 1.0, hy + 16.0), (xo - sd * 2.4, hy + 8.0)], 5), hc)
        if ch.get("hair_clip"):
            cv.rrect(-rx + 3.0 + o, top + 3.2, -rx + 6.4 + o, top + 4.6, 0.6, ch["hair_clip"], INK, 0.3)
    elif hw == "mohawk":
        # funk/punk mohawk: shaved sides (stubble shadow) + tall spiky ridge down the middle
        hc = ch["hair"]
        o = fx * 0.35
        top = hy - ry
        def _shaved(c2, col):
            c2.ell(o, top + 4.0, rx - 0.6, 6.0, col)
        cv.shade_in(_shaved, mix(skin, (50, 40, 40), 0.35), clip=face)
        spikes = [(-5.0, top + 5.0), (-7.0, top - 4.0), (-3.6, top - 2.6), (-3.8, top - 11.0), (-1.0, top - 4.0),
                  (0.6, top - 14.0), (2.2, top - 4.2), (4.6, top - 11.2), (5.2, top - 2.6), (8.2, top - 5.2),
                  (5.8, top + 5.0)]
        cv.poly([(x + o, y) for x, y in spikes], hc, INK, 0.55)
        tip = ch.get("hair2", mix(hc, (255, 255, 255), 0.35))
        for x, y in ((-3.8, top - 11.0), (0.6, top - 14.0), (4.6, top - 11.2), (-7.0, top - 4.0), (8.2, top - 5.2)):
            cv.ell(x + o, y + 1.8, 1.2, 1.9, tip)
    elif hw == "wibu":
        # BT-40 v2: BIG spiky anime hair (shonen style) in a loud colour, coloured tips, pointy bangs and a
        # huge curly ahoge on top. The gaming headset is drawn over it later.
        hc = ch["hair"]
        tip = ch.get("hair2", mix(hc, (255, 255, 255), 0.45))
        o = fx * 0.35
        top = hy - ry
        crown = [(-rx - 2.0, hy + 3.0), (-rx - 8.5, hy - 4.0), (-rx - 3.0, top + 6.0), (-rx - 9.0, top - 1.0),
                 (-rx + 0.5, top + 1.0), (-rx - 2.5, top - 8.0), (-5.0, top - 2.0), (-6.0, top - 12.5),
                 (-1.0, top - 3.5), (1.5, top - 13.5), (3.5, top - 3.0), (8.0, top - 11.5), (rx - 1.0, top - 0.5),
                 (rx + 7.5, top - 6.0), (rx + 2.0, top + 3.0), (rx + 9.0, top + 4.0), (rx + 2.6, hy - 2.0),
                 (rx + 7.0, hy + 2.0), (rx + 1.6, hy + 4.0), (rx - 0.6, hy - 2.0),
                 # pointy bangs over the forehead
                 (rx - 2.0, top + 10.0), (rx - 4.8, top + 5.2), (4.0, top + 11.0), (1.6, top + 5.4),
                 (-1.4, top + 11.6), (-3.8, top + 5.2), (-6.6, top + 10.4), (-rx + 1.8, top + 5.0), (-rx + 0.2, hy - 2.0)]
        cv.poly([(x + o, y) for x, y in crown], hc, INK, 0.55)
        for x, y in ((-rx - 9.0, top - 1.0), (-rx - 2.5, top - 8.0), (-6.0, top - 12.5), (1.5, top - 13.5),
                     (8.0, top - 11.5), (rx + 7.5, top - 6.0), (rx + 9.0, top + 4.0), (rx + 7.0, hy + 2.0), (-rx - 8.5, hy - 4.0)):
            tx_, ty_ = x + o, y
            cv.poly([(tx_, ty_), (tx_ + (1.6 if x < 0 else -1.6), ty_ + 3.2), (tx_ + (3.0 if x < 0 else -3.0), ty_ + 1.0)], tip)
        cv.arc(-3.0 + o, top + 0.6, 6.0, 2.0, 200, 320, mix(hc, (255, 255, 255), 0.5), 0.8)   # shine
        # giant ahoge: a curly strand springing out of the crown
        ah = [(0.6 + o, top - 10.0), (2.4 + o, top - 17.0), (6.6 + o, top - 19.5), (8.4 + o, top - 16.6),
              (6.4 + o, top - 14.6), (5.0 + o, top - 16.4), (4.2 + o, top - 16.8), (3.6 + o, top - 12.0)]
        cv.poly(ah, hc, INK, 0.45)
    elif hw == "goku":
        # t859u Iqbal: big jet-black spiky shonen hair (Goku-style silhouette, original drawing): tall flame
        # spikes fanning up and out, three pointy bangs over the forehead + one long forelock. No dye tips.
        hc = ch["hair"]
        o = fx * 0.35
        top = hy - ry
        crown = [(-rx - 0.8, hy + 2.0), (-rx - 9.5, hy - 6.0), (-rx - 2.6, top + 6.5), (-rx - 11.0, top - 3.0),
                 (-rx + 0.2, top + 0.4), (-rx - 5.0, top - 12.0), (-4.6, top - 3.0), (-5.4, top - 16.5),
                 (-0.6, top - 4.0), (2.6, top - 18.5), (4.4, top - 3.6), (10.6, top - 15.0), (rx - 1.4, top - 0.6),
                 (rx + 9.6, top - 8.0), (rx + 1.8, top + 4.0), (rx + 10.6, top + 3.6), (rx + 2.4, hy - 3.0),
                 (rx + 6.6, hy + 2.6), (rx + 0.6, hy + 2.6),
                 # bangs: three sharp points over the forehead, the middle one longest
                 (rx - 2.4, top + 9.0), (rx - 4.6, top + 4.6), (4.6, top + 12.6), (2.2, top + 5.0),
                 (0.0, top + 14.0), (-2.4, top + 5.0), (-5.4, top + 11.0), (-7.6, top + 4.8), (-rx + 1.0, top + 8.4),
                 (-rx + 0.4, hy - 2.0)]
        cv.poly([(x + o, y) for x, y in crown], hc, INK, 0.55)
        cv.arc(-2.0 + o, top - 2.0, 7.0, 2.2, 200, 320, mix(hc, (255, 255, 255), 0.32), 0.9)   # glossy shine
        cv.arc(5.5 + o, top - 7.0, 3.0, 1.2, 200, 320, mix(hc, (255, 255, 255), 0.25), 0.6)
    elif hw == "helmet":
        # open-face half helmet, visor flipped up (ojek look, no brand)
        hc = ch.get("hair", (30, 24, 22))
        for sd in (-1, 1):
            if sd * T > 0.35:
                continue
            cv.poly([(sd * (rx - 0.2) - T * 1.4, hy - 6), (sd * (rx + 0.4) - T * 1.4, hy + 1.5),
                     (sd * (rx - 2.0) - T * 1.4, hy + 1.0)], hc)
        mc = ch["helmet"]
        o = fx * 0.3
        shell = spline([(-rx - 2.2, hy - 3.0), (-rx - 1.8, hy - ry), (-5, hy - ry - 6.0), (5, hy - ry - 6.0),
                        (rx + 1.8, hy - ry), (rx + 2.2, hy - 3.0), (rx - 1.0, hy - 5.6), (0, hy - ry + 4.6),
                        (-rx + 1.0, hy - 5.6)], 6)
        shell = [(x + o, y) for x, y in shell]
        cv.poly(shell, mc, INK, 0.55)
        cv.shade_in(lambda c2v, col: c2v.ell(-4 + o, hy - ry - 3.2, 6.0, 2.0, col), mix(mc, (255, 255, 255), 0.3), clip=shell)
        cv.line(spline([(-rx + 0.4 + o, hy - ry + 1.0), (o, hy - ry - 1.4), (rx - 0.4 + o, hy - ry + 1.0)], 5, closed=False),
                ch.get("helmet2", (240, 240, 236)), 1.0)
        cv.rrect(-rx + 1.5 + o, hy - ry - 4.8, rx - 1.5 + o, hy - ry - 2.6, 1.0, (150, 190, 214), INK, 0.35)  # visor up
        for sd in (-1, 1):  # chin strap
            if sd * T > 0.35:
                continue
            cv.line([(sd * (rx - 0.4) - T * 1.4, hy - 3.0), (sd * (rx - 3.0) - T * 1.0, hy + 11.0)], (40, 40, 44), 0.6)
    elif hw == "hijab":
        hc, hc2 = ch["hijab"], ch["hijab2"]
        hout = hijab_outline(rx, ry, hy, fx, ch.get("hijab_style", "bergo"))
        # face opening: soft oval from the forehead to under the chin; cheeks tucked in
        ocx, ocy, orx, ory = fx * 0.15, hy + 1.6, rx - 1.5, ry - 0.7
        from PIL import ImageChops
        m = Image.new("L", cv.im.size, 0)
        ImageDraw.Draw(m).polygon([cv.p(x, y) for x, y in hout], fill=255)
        hole = Image.new("L", cv.im.size, 0)
        ImageDraw.Draw(hole).ellipse([cv.p(ocx - orx, ocy - ory), cv.p(ocx + orx, ocy + ory)], fill=255)
        m = ImageChops.subtract(m, hole)
        m = ImageChops.multiply(m, hijab_layer.getchannel("A"))
        cv.im.paste(hijab_layer, (0, 0), m)
        def _rim(c2, col):  # shadow the fabric right around the face so it reads as wrapping
            c2.ell(ocx, ocy, orx + 1.6, ory + 1.4, col)
        sh = Image.new("RGBA", cv.im.size, (0, 0, 0, 0))
        cv2 = Cv.__new__(Cv); cv2.__dict__.update(cv.__dict__); cv2.im = sh; cv2.d = ImageDraw.Draw(sh)
        _rim(cv2, shade(hc, 0.84) + (255,))
        sm = ImageChops.multiply(sh.getchannel("A"), m)
        cv.im.paste(Image.new("RGBA", cv.im.size, shade(hc, 0.84) + (255,)), (0, 0), sm)
        # inner cap (ciput) band peeking at the forehead
        cv.arc(ocx, ocy, orx + 0.2, ory + 0.2, 206, 334, hc2, 1.5)
        cv.arc(ocx, ocy, orx, ory, 0, 360, INK, 0.5)
        # shoulder/chin seam + pin
        cv.ell(ocx - orx * 0.32, ocy + ory + 1.6, 1.1, 1.1, ch.get("pin", (244, 214, 110)), INK, 0.3)

    # --- eyes
    ey = hy - 0.5
    eo = E["eye"]
    for s in (-1, 1):
        ex = s * 5.0 + fx
        far = (s * T) < 0  # eye on the side away from turn
        wsc = 1.0 - (0.22 * abs(T) if far else 0.0)
        erx, ery = 3.3 * wsc, 4.1
        if blink == 2 or blink is True:
            cv.arc(ex, ey + 0.8, erx, 1.4, 10, 170, INK, 0.75)
        elif eo == 0.0:  # happy ^^
            cv.arc(ex, ey + 1.6, erx, 2.8, 200, 340, INK, 0.9)
        else:
            ery2 = ery * eo
            cv.ell(ex, ey, erx * (1.08 if eo > 1.1 else 1.0), ery2, (252, 252, 250), INK, 0.6)
            pr = E["pup"]
            px = ex + look * 1.3 * wsc + T * 0.6
            py = ey + (0.4 if expr in ("sad", "worried") else 0.2)
            cv.ell(px, py, pr * wsc, pr * 1.15, INK)
            cv.ell(px + 0.5, py - 0.6, pr * 0.35, pr * 0.35, (255, 255, 255))
            lidf = 0.55 if eo < 0.8 else 0.0
            if blink == 1:
                lidf = max(lidf, 0.6) + (0.15 if lidf else 0.0)
            if lidf:  # eyelid (heavy-lidded look or half blink)
                lid_top = ey - ery2 - 0.5
                lid_y = ey - ery2 + 2 * ery2 * lidf
                cv.poly([(ex - erx - 0.6, lid_top), (ex + erx + 0.6, lid_top),
                         (ex + erx + 0.6, lid_y), (ex - erx - 0.6, lid_y)], skin)
                cv.line([(ex - erx - 0.2, lid_y), (ex + erx + 0.2, lid_y)], INK, 0.7)
        if ch.get("glasses") and ch.get("glasses_style") == "bold":
            # t859u Iqbal: cool thick rectangular frames with a light blue tinted lens (eyes stay readable)
            gc = ch.get("glasses_c", (24, 24, 28))
            lens = Image.new("RGBA", cv.im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lens).rounded_rectangle([cv.p(ex - erx - 1.9, ey - 4.2), cv.p(ex + erx + 1.9, ey + 4.0)],
                                                   radius=max(1, int(cv.s(1.4))), fill=(120, 190, 255, 70))
            cv.im.alpha_composite(lens)
            cv.rrect(ex - erx - 1.9, ey - 4.2, ex + erx + 1.9, ey + 4.0, 1.4, None, gc, 1.0)
            cv.line([(ex - erx - 1.2, ey - 3.2), (ex - erx + 0.8, ey - 3.2)], (255, 255, 255), 0.35)
        elif ch.get("glasses"):
            cv.ell(ex, ey, erx + 1.4, 4.6, None, ch.get("glasses_c", (70, 50, 46)), 0.55)
        # brows
        lift, tilt = E["brow"]
        if ch.get("stern") and expr not in ("happy", "sad", "worried", "shock"):
            tilt += ch["stern"]
            lift -= 0.4
        by = ey - 5.6 - lift
        inner = s * 1.6 + fx
        outer = s * 8.2 + fx
        t = math.radians(tilt)
        bc = (60, 56, 56) if cid == "harjo" else ch.get("hair", (40, 30, 28))
        if cid == "ningsih":
            bc = (52, 36, 30)
        bc = ch.get("brow_c", bc)
        bw = ch.get("brow_w", 1.5 if cid in ("harjo", "ujang") else 1.1)
        b0 = (inner, by + math.sin(t) * 1.8)
        b1 = (outer, by - math.sin(t) * 1.2 - 0.6)
        if bw > 1.55:  # thick, slightly arched brow
            mid = ((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2 - 0.7)
            cv.line(spline([b0, mid, b1], 5, closed=False), bc, bw)
        else:
            cv.line([b0, b1], bc, bw)
    if ch.get("glasses"):
        cv.line([(-1.7 + fx, ey - 0.5), (1.7 + fx, ey - 0.5)], ch.get("glasses_c", (70, 50, 46)), 0.5)

    # --- nose
    nx = fx * 1.25
    cv.arc(nx, hy + 3.6, 1.6, 1.2, 20, 160, shade(skin, 0.7), 0.6)
    if ch.get("blush"):
        for s in (-1, 1):
            cv.ell(s * 7.2 + fx, hy + 5, 2.2, 1.2, mix(skin, (236, 110, 110), 0.45))

    if ch.get("mole"):
        cv.ell(4.6 + fx * 1.15, hy + 8.4, 0.42, 0.42, (70, 44, 36))
    # --- mouth
    mx, my = fx * 1.15, hy + 8.0
    mfill = (120, 36, 44)
    tongue = (226, 104, 110)
    base = E["mouth"]
    if mouth == 0:
        if base == "smile0":
            cv.arc(mx, my - 1.0, 2.8, 1.6, 20, 160, INK, 0.7)
        elif base == "grin":
            cv.poly([(mx - 4.2, my - 1.2), (mx + 4.2, my - 1.2), (mx + 2.6, my + 2.4), (mx - 2.6, my + 2.4)], mfill, INK, 0.55)
            cv.poly([(mx - 3.8, my - 1.0), (mx + 3.8, my - 1.0), (mx + 3.2, my + 0.2), (mx - 3.2, my + 0.2)], (255, 255, 255))
        elif base == "o":
            cv.ell(mx, my + 0.6, 1.9, 2.6, mfill, INK, 0.55)
        elif base == "frown":
            cv.arc(mx, my + 1.4, 2.8, 1.6, 200, 340, INK, 0.7)
        elif base == "smirk":
            cv.line([(mx - 2.6, my), (mx + 1.0, my - 0.2), (mx + 3.0, my - 1.4)], INK, 0.65)
        elif base == "wavy":
            cv.line([(mx - 3, my), (mx - 1.5, my - 0.7), (mx, my), (mx + 1.5, my - 0.7), (mx + 3, my)], INK, 0.6)
        elif base == "grit":   # clenched teeth (effort / panic run)
            cv.rrect(mx - 3.6, my - 1.6, mx + 3.6, my + 1.6, 0.9, (255, 255, 255), INK, 0.6)
            cv.line([(mx - 3.4, my), (mx + 3.4, my)], INK, 0.35)
            for gx in (-1.8, 0.0, 1.8):
                cv.line([(mx + gx, my - 1.4), (mx + gx, my + 1.4)], INK, 0.25)
        elif base == "scream":
            cv.ell(mx, my + 1.4, 2.7, 3.4, mfill, INK, 0.6)
            cv.ell(mx, my + 3.0, 1.6, 1.2, tongue)
            cv.rrect(mx - 2.0, my - 1.9, mx + 2.0, my - 1.2, 0.3, (255, 255, 255))
    else:
        mouth = min(5, mouth)
        w = [0, 1.9, 2.4, 2.9, 3.3, 3.7][mouth] * (1.15 if base == "grin" else 1.0)
        h = [0, 0.9, 1.7, 2.5, 3.2, 3.9][mouth] * (1.25 if base in ("o",) else 1.0)
        if base == "scream":   # screaming while talking: always wide open
            w, h = max(w, 2.7), max(h, 3.4) * 1.15
        if base == "grit":     # panting through clenched teeth: wide, short opening
            w, h = max(w, 3.4), min(max(h, 1.4), 2.4)
        if base in ("frown", "wavy", "o", "scream", "grit"):
            cv.ell(mx, my + 0.8, w * (0.8 if base == "o" else 0.9), h * 0.9, mfill, INK, 0.55)
            if mouth >= 3:
                cv.ell(mx, my + 0.8 + h * 0.45, w * 0.5, h * 0.3, tongue)
        else:
            cv.poly([(mx - w, my - h * 0.35), (mx + w, my - h * 0.35), (mx + w * 0.6, my + h * 0.75),
                     (mx, my + h), (mx - w * 0.6, my + h * 0.75)], mfill, INK, 0.55)
            if mouth >= 3:
                cv.ell(mx, my + h * 0.55, w * 0.55, h * 0.32, tongue)
            if mouth >= 2:
                cv.poly([(mx - w * 0.9, my - h * 0.3), (mx + w * 0.9, my - h * 0.3),
                         (mx + w * 0.8, my - h * 0.02), (mx - w * 0.8, my - h * 0.02)], (255, 255, 255))
    if E.get("sweat") and layer == "front":   # cold-sweat drops on the temple + forehead lines
        for sx_, sy_, sc_ in ((rx - 2.6, hy - 6.0, 1.0), (rx - 0.6, hy - 1.0, 0.7)):
            x_ = sx_ + fx * 0.6
            cv.poly(spline([(x_, sy_ - 2.6 * sc_), (x_ + 1.3 * sc_, sy_ + 0.4 * sc_), (x_, sy_ + 1.6 * sc_),
                            (x_ - 1.3 * sc_, sy_ + 0.4 * sc_)], 4, closed=True), (150, 210, 255), INK, 0.35)
        for k_ in range(2):
            cv.arc(fx, hy - ry + 6.0 + k_ * 1.4, 3.2 - k_ * 0.6, 0.6, 200, 340, shade(skin, 0.6), 0.4)
    if ch.get("stache") == "gray":
        cv.poly([(mx - 4.6, my - 1.6), (mx - 0.5, my - 3.6), (mx + 0.5, my - 3.6), (mx + 4.6, my - 1.6),
                 (mx + 3.6, my - 0.6), (mx, my - 2.2), (mx - 3.6, my - 0.6)], (196, 194, 188))
    elif ch.get("stache") == "thick":
        sc = ch.get("hair", (200, 200, 196))
        pts = spline([(mx - 5.6, my - 0.4), (mx - 3.2, my - 3.4), (mx, my - 3.0), (mx + 3.2, my - 3.4),
                      (mx + 5.6, my - 0.4), (mx + 2.8, my - 1.4), (mx, my - 1.9), (mx - 2.8, my - 1.4)], 6)
        cv.poly(pts, sc, INK, 0.45)
        for xx in (-3.0, -1.2, 1.2, 3.0):
            cv.line([(mx + xx, my - 2.8), (mx + xx * 1.15, my - 1.6)], shade(sc, 0.8), 0.3)
    elif ch.get("stache") == "thin":
        cv.line([(mx - 3.4, my - 1.4), (mx, my - 2.3), (mx + 3.4, my - 1.4)], (40, 30, 26), 0.7)
    elif ch.get("stache") == "santa":
        # thick bushy white Santa-Claus mustache: two fluffy lobes with curled tips, puffs of fur
        wc = (248, 248, 244)
        for sd in (-1, 1):
            lobe = [(mx, my - 3.4), (mx + sd * 3.0, my - 4.2), (mx + sd * 6.6, my - 3.0), (mx + sd * 8.6, my - 0.6),
                    (mx + sd * 9.6, my - 2.8), (mx + sd * 9.0, my + 0.8), (mx + sd * 6.4, my + 1.8), (mx + sd * 3.2, my + 0.6),
                    (mx, my - 0.6)]
            cv.poly(spline(lobe, 5, closed=True), wc, INK, 0.55)
            for k_ in range(3):
                cv.arc(mx + sd * (2.2 + k_ * 2.2), my - 1.2, 1.4, 0.9, 20, 160, (206, 206, 214), 0.4)
    if ch.get("beard") == "goatee":
        bc = ch.get("hair", (40, 30, 26))
        cv.poly(spline([(mx - 2.0, my + 3.6), (mx + 2.0, my + 3.6), (mx + 1.4, my + 6.6), (mx, my + 7.4),
                        (mx - 1.4, my + 6.6)], 5), bc)
    elif ch.get("beard") == "stubble":
        for i in range(22):
            a = math.radians(200 + i * 6.4)
            for rr in (0.0, 1.3):
                x = mx + math.cos(a) * (8.4 - rr) * -1
                y = my - 1.0 + abs(math.sin(a)) * (6.2 - rr)
                cv.ell(x, y, 0.28, 0.28, mix(skin, (60, 50, 50), 0.45))
    if ch.get("chubby"):  # puffy round cheeks
        for s in (-1, 1):
            cv.ell(s * 9.6 + fx, hy + 5.6, 3.4, 2.4, mix(skin, (236, 120, 110), 0.30))
    if ch.get("ghost"):
        # scary: dark sunken sockets + glowing red pupils, black fringe hanging over the forehead
        for s in (-1, 1):   # BT-40 v2: deep black hollow sockets, tiny pinprick eyes, grey veins
            ex = s * 5.0 + fx
            cv.ell(ex, ey + 1.0, 5.0, 5.8, (52, 40, 56))
            cv.ell(ex, ey + 0.6, 3.9, 4.4, (4, 2, 6))
            cv.ell(ex + look * 0.8, ey + 0.4, 0.75, 0.8, (255, 30, 30))
            cv.ell(ex + look * 0.8, ey + 0.4, 0.28, 0.28, (255, 230, 220))
            cv.line([(ex + s * 3.6, ey + 3.6), (ex + s * 4.6, ey + 6.4), (ex + s * 4.0, ey + 8.4)], (150, 160, 170), 0.3)
        hc = ch.get("hair", (14, 12, 14))
        top = hy - ry
        _fringe = ch.get("ghost_fringe", True)
        if not _fringe:   # t859u hantu dokter: no hair over the face; grey receding comb-over + cracked skin
            cv.poly([(-rx - 0.6, hy - 3.0), (-rx - 0.4, top + 4.0), (-4.0, top - 0.6), (3.0, top - 0.8),
                     (rx + 0.4, top + 4.0), (rx + 0.6, hy - 3.0), (rx - 1.2, top + 6.0), (-rx + 1.2, top + 6.0)], hc)
            for (ax, ay), (bx, by_) in (((-7.0, top + 7.0), (-4.0, top + 11.0)), ((5.0, top + 8.0), (8.0, top + 12.0)),
                                       ((-9.0, hy + 4.0), (-6.0, hy + 8.0))):
                cv.line([(ax + fx, ay), (bx + fx, by_)], (110, 120, 130), 0.35)
        # long, messy wet hair hanging OVER the face: a heavy fringe + uneven strands down past the chin
        if _fringe:
          cv.poly([(-rx - 1.4, top + 1.0), (rx + 1.4, top + 1.0), (rx + 0.4, ey + 1.0), (6.4 + fx, ey - 2.8),
                 (4.6 + fx, ey + 2.2), (2.2 + fx, ey - 3.0), (0.4 + fx, ey + 4.4), (-1.8 + fx, ey - 2.4),
                 (-4.4 + fx, ey + 1.8), (-6.6 + fx, ey - 2.0), (-rx - 0.4, ey + 1.6)], hc)
        for x0_, len_, w_ in (((-rx + 1.2, 19, 1.6), (-6.0, 15, 1.1), (-2.6, 9, 0.8), (3.4, 17, 1.2), (7.0, 12, 1.0),
                              (rx - 1.0, 21, 1.7)) if _fringe else ()):
            xs_ = x0_ + fx
            cv.poly(spline([(xs_ - w_, ey - 2.0), (xs_ + w_, ey - 2.0), (xs_ + w_ * 0.9 + 0.8, ey + len_ * 0.5),
                            (xs_ + 0.4, ey + len_), (xs_ - w_ * 0.8 + 0.6, ey + len_ * 0.55)], 5, closed=True), hc)
        cv.line([(mx - 1.4, my + 2.0), (mx - 1.0, my + 6.0)], (150, 10, 20), 0.6)  # blood drip
    if ch.get("mask"):   # surgical mask (hantu dokter): pale blue, pleats, blood-soaked at the mouth
        mcol = ch["mask"]
        cv.poly([(-rx + 1.6 + fx, hy + 2.2), (rx - 1.6 + fx, hy + 2.2), (rx - 3.0 + fx, hy + 11.6),
                 (fx, hy + 13.2), (-rx + 3.0 + fx, hy + 11.6)], mcol, INK, 0.5)
        for yy in (5.0, 7.6, 10.0):
            cv.line([(-rx + 2.6 + fx, hy + yy), (rx - 2.6 + fx, hy + yy)], shade(mcol, 0.8), 0.35)
        cv.ell(fx + 0.6, hy + 9.0, 2.6, 2.0, (150, 14, 24))
        cv.line([(fx + 0.6, hy + 10.6), (fx + 0.9, hy + 15.0)], (150, 14, 24), 0.5)
        for sd in (-1, 1):
            cv.line([(sd * (rx - 1.6) + fx, hy + 3.0), (sd * (rx + 0.6) - T * 1.5, hy - 1.0)], (230, 236, 240), 0.4)
    if ch.get("nurse_cap"):   # old-fashioned white nurse cap with a red cross, stained
        top = hy - ry
        cc = ch["nurse_cap"]
        cv.poly([(-8.0 + fx * 0.4, top + 3.6), (8.0 + fx * 0.4, top + 3.6), (6.4 + fx * 0.4, top - 3.4),
                 (-6.4 + fx * 0.4, top - 3.4)], cc, INK, 0.5)
        cv.rrect(-1.0 + fx * 0.4, top - 2.4, 1.0 + fx * 0.4, top + 2.6, 0.2, (190, 20, 30))
        cv.rrect(-2.6 + fx * 0.4, top - 0.9, 2.6 + fx * 0.4, top + 1.1, 0.2, (190, 20, 30))
        cv.ell(5.0 + fx * 0.4, top + 1.4, 1.2, 0.9, (120, 10, 20))
    if ch.get("headset"):
        hcol, led = ch["headset"], ch.get("headset_led", (60, 255, 140))
        top = hy - ry
        cv.arc(fx * 0.2, hy - 2.0, rx + 3.2, ry + 5.0, 195, 345, hcol, 2.0)
        for s in (-1, 1):
            if s * T > 0.45:
                continue
            cx = s * (rx + 1.6) - T * 2.2
            cv.rrect(cx - 2.8, hy - 4.0, cx + 2.8, hy + 5.0, 1.6, hcol, INK, 0.5)
            cv.rrect(cx - 1.4 * s - 0.6, hy - 1.6, cx - 1.4 * s + 0.6, hy + 2.6, 0.5, led)
        side = -1 if T > 0.2 else 1
        mxc = side * (rx + 1.6)
        cv.line(spline([(mxc, hy + 3.0), (mxc - side * 3.0, hy + 9.0), (mx + side * 4.6, my + 0.6)], 5, closed=False), hcol, 0.9)
        cv.ell(mx + side * 4.6, my + 0.6, 1.1, 1.1, (40, 40, 44))
    return cv.finish(outline=0.9, pivot=(0, 0))


# ---------------------------------------------------------------- body parts

def _belly(ch):
    """Belly bulge in rig units: True -> 2.5 (default), a number -> that bulge (Udin: big round belly)."""
    b = ch.get("belly")
    if b is True:
        return 2.5
    try:
        return float(b or 0)
    except (TypeError, ValueError):
        return 0.0


@lru_cache(maxsize=96)
def _shirt_text(cv, txt, col, sh):
    """Big chest print (e.g. 'ONE HEART') - words stacked on lines so the letters stay readable at medium shots."""
    from PIL import ImageFont
    words = txt.split()
    fp = Path(__file__).resolve().parent / "drama_assets" / "fonts" / "Poppins-ExtraBold.ttf"
    maxw, lh = (2 * sh - 5.0), 8.6
    y = -29.0 + (2 - len(words)) * 0.0
    for wd in words:
        px = 100
        f = ImageFont.truetype(str(fp), px)
        w_px = f.getlength(wd)
        size_u = min(lh, maxw * px / w_px * 0.98 * 1.0)      # unit height of the font box
        fpx = max(8, int(size_u * cv.k))
        f = ImageFont.truetype(str(fp), fpx)
        cx, cy = cv.p(0, y + size_u * 0.52)
        cv.d.text((cx, cy), wd, font=f, fill=col, anchor="mm")
        y += size_u * 0.92 + 0.6


def torso_sprite(cid, ppu, seated=False):
    """Torso from hip (0,0) up to neck (0,-34). Pivot at hip."""
    ch = CAST[cid]
    W = ch["width"]
    c, c2 = ch["top_c"], ch["top_c2"]
    cv = Cv(-24, -40, 24, 36 if (ch["lower"] in ("dress",) or ch["top"] == "labcoat") and not seated else 6, ppu)
    sh = 13.0 * W
    wa = 11.0 * W
    top = ch["top"]
    body = [(-sh + 2, -34), (sh - 2, -34), (sh + 0.6, -30), (sh, -20), (wa + _belly(ch), -8),
            (wa, 1), (-wa, 1), (-wa - _belly(ch), -8), (-sh, -20), (-sh - 0.6, -30)]
    if top == "labcoat" and not seated:
        # t859u hantu dokter: knee-length doctor's coat hanging open over the trousers
        body = [(-sh + 2, -34), (sh - 2, -34), (sh + 0.6, -30), (sh, -20), (wa + 2, -4),
                (wa + 4.5, 20), (-wa - 4.5, 20), (-wa - 2, -4), (-sh, -20), (-sh - 0.6, -30)]
    if top == "gamis" and not seated:
        # long dress continues to the ankles
        body = [(-sh + 2, -34), (sh - 2, -34), (sh + 0.6, -30), (sh, -20), (wa + 1, -4),
                (wa + 6, 31), (-wa - 6, 31), (-wa - 1, -4), (-sh, -20), (-sh - 0.6, -30)]
    cv.poly(body, c)
    if _belly(ch) >= 4 and not seated:  # big round belly pushing the shirt out
        bb = _belly(ch)
        cv.ell(0, -10.0, wa + bb * 0.75, 11.5, c, INK, 0.5)
        cv.arc(0, -9.5, wa * 0.7, 7.0, 20, 160, shade(c, 0.8), 0.5)
        cv.ell(0, -6.0, 0.9, 0.7, shade(c, 0.6))  # navel bump

    def _side(c2v, col):
        c2v.poly([(sh * 0.45, -36), (sh + 4, -36), (wa + 9, 34), (wa * 0.4, 34)], col)
    cv.shade_in(_side, shade(c, 0.85))

    if top == "batik":
        # original kawung-ish dot motif
        for yy in range(-30, 0, 6):
            for xx in range(-14, 15, 6):
                ox = 3 if (yy // 6) % 2 else 0
                def _m(c2v, col, X=xx + ox, Y=yy):
                    c2v.ell(X, Y, 1.5, 1.0, col)
                    c2v.ell(X, Y, 0.55, 0.55, shade(c, 0.6))
                cv.shade_in(_m, c2)
        cv.poly([(-4, -34), (0, -28), (4, -34)], shade(c, 0.7))
        for yy in (-27, -20, -13, -6):
            cv.ell(0, yy, 0.7, 0.7, (240, 230, 210))
        cv.line([(0, -28), (0, 0)], shade(c, 0.6), 0.45)
    elif top == "hoodie":
        cv.ell(0, -33, 9.5, 3.4, shade(c, 0.82))  # hood collar
        cv.rrect(-7, -14, 7, -4, 2.2, shade(c, 0.9), INK, 0.4)  # pocket
        cv.line([(-2.4, -31), (-2.8, -21)], (250, 250, 240), 0.55)
        cv.line([(2.4, -31), (2.8, -21)], (250, 250, 240), 0.55)
        cv.rrect(-wa - 0.5, -3, wa + 0.5, 1, 1, shade(c, 0.78))
    elif top == "vest":
        # undershirt sleeves colour visible at the neck
        cv.poly([(-4, -34), (0, -27), (4, -34)], c2)
        cv.line([(-sh + 1, -14), (sh - 1, -14)], (236, 236, 224), 1.4)  # reflective strip
        cv.line([(-sh + 1, -14), (sh - 1, -14)], (180, 190, 200), 0.4)
        cv.rrect(3, -27, 9, -21, 0.8, (250, 246, 230), INK, 0.3)  # name badge
        cv.line([(0, -27), (0, 1)], shade(c, 0.7), 0.5)
    elif top == "blouse":
        cv.poly([(-5, -34), (-1, -29), (0, -31), (1, -29), (5, -34), (3, -35), (-3, -35)], c2)
        for yy in (-25, -18, -11):
            cv.ell(0, yy, 0.6, 0.6, c2)
        cv.line([(-wa, -3), (wa, -3)], shade(c, 0.75), 0.6)
    elif top == "singlet":
        skin = ch["skin"]
        # skin shoulders/chest under a white tank top
        cv.poly([(-sh + 2, -34), (sh - 2, -34), (sh + 0.6, -30), (sh - 1, -22), (-sh + 1, -22), (-sh - 0.6, -30)], skin)
        tank = spline([(-sh + 4.5, -34.5), (-3.8, -34.5), (0, -27.5), (3.8, -34.5), (sh - 4.5, -34.5), (sh - 2.5, -24),
                       (wa + _belly(ch), -8), (wa, 1), (-wa, 1),
                       (-wa - _belly(ch), -8), (-sh + 2.5, -24)], 4)
        cv.poly(tank, c, INK, 0.45)
        cv.shade_in(lambda c2v, col: c2v.poly([(sh * 0.45, -36), (sh + 4, -36), (wa + 9, 4), (wa * 0.4, 4)], col),
                    shade(c, 0.9), clip=tank)
        cv.arc(0, -9, 6.5, 3.0, 20, 160, shade(c, 0.86), 0.4)  # belly crease
    elif top == "gamis":
        cv.line([(-wa - 1, -5), (wa + 1, -5)], shade(c, 0.72), 0.9)  # belt line
        for xx in (-6, 0, 6):
            cv.line([(xx, -2), (xx * 1.4, 30)], shade(c, 0.86), 0.5)  # folds
        cv.rrect(-wa - 6, 27.5, wa + 6, 31, 1, c2)
    elif top == "kaos":
        cv.arc(0, -34.5, 5.0, 2.6, 0, 180, shade(c, 0.72), 0.8)  # crew neck
        g = ch.get("graphic")
        if g == "star":
            pts = []
            for i in range(10):
                a = math.radians(-90 + i * 36)
                r = 4.6 if i % 2 == 0 else 2.0
                pts.append((math.cos(a) * r, -19 + math.sin(a) * r))
            cv.poly(pts, c2, INK, 0.35)
        elif g == "stripe":
            for yy in (-24, -19, -14):
                cv.line([(-sh + 1, yy), (sh - 1, yy)], c2, 1.3)
        elif g == "dumbbell":
            cv.line([(-4.5, -19), (4.5, -19)], c2, 1.0)
            for xx in (-5.2, 5.2):
                cv.rrect(xx - 1.0, -22, xx + 1.0, -16, 0.5, c2)
        elif isinstance(g, str) and g.startswith("text:"):
            _shirt_text(cv, g[5:], c2, sh)
        elif g == "pad":
            cv.rrect(-5.5, -22.5, 5.5, -15.5, 2.6, c2, INK, 0.35)
            cv.ell(-2.8, -19, 1.0, 1.0, shade(c2, 0.6))
            cv.ell(2.8, -19.8, 0.6, 0.6, shade(c2, 0.6))
            cv.ell(3.8, -18.4, 0.6, 0.6, shade(c2, 0.6))
        cv.line([(-wa, -1.5), (wa, -1.5)], shade(c, 0.78), 0.5)
    elif top == "kemeja":
        cc = ch.get("collar", c2)
        cv.poly([(-6, -35), (-0.4, -29.5), (-2.6, -27.4), (-7.2, -31.8)], cc, INK, 0.35)
        cv.poly([(6, -35), (0.4, -29.5), (2.6, -27.4), (7.2, -31.8)], cc, INK, 0.35)
        cv.line([(0, -29.5), (0, 1)], shade(c, 0.66), 0.45)
        for yy in (-25, -19, -13, -7):
            cv.ell(0.9, yy, 0.55, 0.55, (240, 236, 226))
        cv.rrect(-9.5, -26, -4.5, -20.5, 0.6, shade(c, 0.9), INK, 0.3)  # pocket
        if ch.get("badge"):
            cv.rrect(4.0, -26.5, 9.5, -22.5, 0.6, ch["badge"], INK, 0.3)
        if ch.get("pen"):
            cv.line([(-8.2, -28.5), (-8.2, -23.0)], (40, 70, 160), 0.6)
    elif top == "jacket":
        # riding jacket: high collar, centre zip, reflective chest band and a plain patch
        cv.poly([(-7, -35.4), (7, -35.4), (6.2, -31.2), (-6.2, -31.2)], shade(c, 0.8), INK, 0.35)
        cv.line([(0, -31), (0, 1)], (60, 60, 64), 0.6)
        cv.line([(-sh + 1, -21), (sh - 1, -21)], c2, 1.6)
        cv.line([(-sh + 1, -21), (sh - 1, -21)], (230, 232, 236), 0.4)
        cv.rrect(3.4, -29.5, 9.2, -25.5, 0.8, (250, 248, 240), INK, 0.3)
        cv.line([(4.4, -27.5), (8.2, -27.5)], c, 0.5)
        for xx in (-7, 7):
            cv.line([(xx, -14), (xx * 0.9, -7)], shade(c, 0.7), 0.5)  # pocket slits
        cv.rrect(-wa - 0.5, -3, wa + 0.5, 1, 1, shade(c, 0.78))
    elif top == "labcoat":
        # open white coat: dark shirt + tie in the V, lapels, chest pocket with pens, stethoscope round the neck
        inner = ch.get("shirt_c", (60, 70, 80))
        cv.poly([(-5.5, -34.5), (5.5, -34.5), (2.6, -6), (-2.6, -6)], inner, INK, 0.4)
        cv.poly([(-1.0, -32), (1.0, -32), (1.6, -14), (0, -11.5), (-1.6, -14)], (120, 20, 30))
        for sd in (-1, 1):
            cv.poly([(sd * 5.5, -34.5), (sd * 9.5, -33.5), (sd * 4.6, -21), (sd * 2.6, -6)], shade(c, 0.9), INK, 0.4)
        cv.line([(0, -6), (0, 20 if not seated else 1)], shade(c, 0.7), 0.5)
        cv.rrect(-10.5, -27, -5.0, -21, 0.6, shade(c, 0.92), INK, 0.3)
        for k_, pc in enumerate(((40, 60, 160), (190, 30, 30))):
            cv.line([(-9.4 + k_ * 1.6, -29.0), (-9.4 + k_ * 1.6, -25.0)], pc, 0.55)
        cv.rrect(5.0, -27, 10.5, -23.5, 0.5, (250, 250, 246), INK, 0.3)   # name tag
        cv.line([(6.0, -25.2), (9.6, -25.2)], (60, 60, 60), 0.35)
        st_c = ch.get("stetho", (40, 44, 52))
        cv.line(spline([(-6.0, -34.0), (-7.4, -26.0), (-3.6, -18.5)], 5, closed=False), st_c, 0.8)
        cv.line(spline([(6.0, -34.0), (7.0, -27.0), (4.0, -20.0)], 5, closed=False), st_c, 0.8)
        cv.ell(-3.4, -17.6, 1.6, 1.6, (200, 204, 210), INK, 0.4)
        if not seated:
            for xx in (-wa + 1.5, wa - 1.5):
                cv.rrect(xx - 3.0, 4.0, xx + 3.0, 9.5, 0.6, shade(c, 0.92), INK, 0.3)   # side pockets
    elif top == "nurse":
        # t859u suster ngesot: old white nurse uniform, round collar, red-cross badge, button placket
        cv.arc(0, -34.0, 6.0, 3.4, 0, 180, shade(c, 0.78), 1.0)
        cv.line([(0, -31), (0, 1)], shade(c, 0.72), 0.45)
        for yy in (-27, -20, -13, -6):
            cv.ell(0.9, yy, 0.55, 0.55, (220, 220, 214))
        cv.rrect(4.4, -28.0, 9.4, -23.0, 0.6, (250, 250, 248), INK, 0.3)
        cv.rrect(6.4, -27.4, 7.4, -23.6, 0.1, (190, 20, 30)); cv.rrect(4.9, -26.0, 8.9, -25.0, 0.1, (190, 20, 30))
        cv.line([(-wa, -3), (wa, -3)], shade(c, 0.75), 0.7)
    if ch.get("blood"):   # dried blood splatter + drips (ghost costumes only)
        bc_ = (128, 12, 22)
        def _bl(c2v, col):
            for (x_, y_, r_) in ((-6.5, -18.0, 3.2), (-4.0, -14.5, 1.8), (7.5, -9.0, 2.6), (3.0, -2.0, 1.6), (-8.0, -4.0, 1.2),
                                 (5.5, 10.0, 2.2), (-6.0, 14.0, 1.6)):
                c2v.ell(x_, y_, r_, r_ * 0.8, col)
            for (x_, y_, l_) in ((-6.5, -16.0, 6.0), (7.5, -7.0, 5.0), (5.5, 12.0, 4.0)):
                c2v.line([(x_, y_), (x_ + 0.3, y_ + l_)], col, 0.7)
        cv.shade_in(_bl, bc_)
    if ch.get("print") == "dots":
        def _dt(c2v, col):
            for yy in range(-31, 30, 5):
                for xx in range(-20, 21, 5):
                    c2v.ell(xx + (2.5 if (yy // 5) % 2 else 0), yy, 0.8, 0.8, col)
        cv.shade_in(_dt, c2)
    if ch.get("print") == "floral":  # original daster print: small 5-petal flowers + leaves
        import random as _r
        rng = _r.Random(7)
        def _fl(c2v, col):
            for yy in range(-31, 30, 6):
                for xx in range(-20, 21, 6):
                    X = xx + (3 if (yy // 6) % 2 else 0) + rng.uniform(-0.8, 0.8)
                    Y = yy + rng.uniform(-0.8, 0.8)
                    for a in range(5):
                        t = math.radians(a * 72 + yy * 7)
                        c2v.ell(X + math.cos(t) * 0.95, Y + math.sin(t) * 0.95, 0.75, 0.75, col)
        cv.shade_in(_fl, c2)
        def _ct(c2v, col):
            for yy in range(-31, 30, 6):
                for xx in range(-20, 21, 6):
                    c2v.ell(xx + (3 if (yy // 6) % 2 else 0), yy, 0.42, 0.42, col)
        cv.shade_in(_ct, (246, 220, 140))
    if ch.get("towel"):  # small striped towel over the left shoulder
        tw = (250, 250, 246)
        x0 = -sh + 4.2
        tp = spline([(x0, -35.8), (x0 + 6.0, -35.2), (x0 + 5.6, -22), (x0 + 4.4, -15.5), (x0 + 1.0, -16.2),
                     (x0 - 0.4, -26)], 4)
        cv.poly(tp, tw, INK, 0.45)
        for yy in (-30, -27.6):
            cv.line([(x0 + 0.1, yy), (x0 + 5.8, yy + 0.3)], (70, 130, 190), 0.6)
        cv.line([(x0 + 1.2, -18.6), (x0 + 4.8, -18.2)], (70, 130, 190), 0.6)
    out = cv.finish(outline=0.85, pivot=(0, 0))
    return out


@lru_cache(maxsize=96)
def arm_seg_sprite(cid, ppu, seg, length):
    """Arm segment pointing straight down from pivot (0,0). seg: upper|fore."""
    ch = CAST[cid]
    sleeve = ch["sleeve"]
    c = ch["top_c"] if ch["top"] not in ("vest",) else ch["top_c2"]
    if ch["top"] == "gamis":
        c = ch["top_c"]
    skin = ch["skin"]
    L = length
    cv = Cv(-L - 4, -L - 4, L + 4, L + 4, ppu)
    # tapered limb segments (shoulder > elbow > wrist) so the arm reads as
    # upper arm + forearm with a joint, not a rubber hose
    r0, r1 = (3.5, 2.85) if seg == "upper" else (2.85, 2.3)

    def taper(y0, y1, a, b, col):
        cv.ell(0, y0, a, a, col)
        cv.ell(0, y1, b, b, col)
        cv.poly([(-a, y0), (a, y0), (b, y1), (-b, y1)], col)

    if seg == "upper":
        col = skin if sleeve == "none" else c
        taper(0, L, r0, r1, col)
        if ch["top"] == "vest":
            cv.rrect(-r0, -r0, r0, 4.5, r0 * 0.6, ch["top_c"])  # vest shoulder
        if sleeve == "short":
            taper(L * 0.5 + 1.0, L, r0 - 0.35, r1 - 0.1, skin)
            cv.poly([(-r0 - 0.25, L * 0.42), (r0 + 0.25, L * 0.42), (r0 + 0.1, L * 0.5 + 1.2), (-r0 - 0.1, L * 0.5 + 1.2)],
                    shade(c, 0.8))
        # soft muscle shade on the inner side
        def _sh(c2, colr):
            c2.poly([(r0 * 0.35, -r0), (r0 + 1, -r0), (r1 + 1, L + r1), (r1 * 0.3, L + r1)], colr)
        cv.shade_in(_sh, shade(col, 0.88))
    else:
        col = c if sleeve == "long" else skin
        taper(0, L, r0, r1, col)
        def _sh(c2, colr):
            c2.poly([(r0 * 0.35, -r0), (r0 + 1, -r0), (r1 + 1, L + r1), (r1 * 0.3, L + r1)], colr)
        cv.shade_in(_sh, shade(col, 0.88))
        if sleeve == "long":
            cv.poly([(-r1 - 0.35, L - 2.3), (r1 + 0.35, L - 2.3), (r1 + 0.35, L + 0.3), (-r1 - 0.35, L + 0.3)], shade(col, 0.82))
    return cv.finish(outline=0.8, pivot=(0, 0))


@lru_cache(maxsize=96)
def hand_sprite(cid, ppu, kind="fist"):
    ch = CAST[cid]
    skin = ch["skin"]
    cv = Cv(-6, -6, 6, 6, ppu)
    if kind == "open":
        cv.ell(0, 0.5, 3.0, 3.4, skin)
        for i, a in enumerate((-40, -15, 10, 35)):
            t = math.radians(a)
            cv.line([(math.sin(t) * 1.5, 1.0), (math.sin(t) * 4.2, 1 + math.cos(t) * 3.2 + 0.4)], skin, 1.3)
        cv.line([(-2.4, 0), (-4.5, -1.5)], skin, 1.3)
    else:
        cv.ell(0, 0.6, 3.1, 3.0, skin)
        cv.line([(-1.2, -0.6), (-3.2, -2.0)], skin, 1.4)  # thumb
        cv.line([(-1.0, 2.2), (1.6, 2.2)], shade(skin, 0.75), 0.35)
    return cv.finish(outline=0.75, pivot=(0, 0))


@lru_cache(maxsize=96)
def leg_sprite(cid, ppu, seated=False):
    """One leg from hip pivot (0,0) down to sole (0,34). Front view."""
    ch = CAST[cid]
    low = ch["lower"]
    c = ch["low_c"]
    L = 34.0
    cv = Cv(-10, -4, 10, L + 4, ppu)
    if low == "pants":
        if seated:
            cv.rrect(-4.8, -2, 4.8, 9, 3.5, c)  # foreshortened thigh
            cv.rrect(-4.0, 7, 4.0, L - 2.5, 3.0, shade(c, 0.92))
        else:
            cv.rrect(-4.6, -2, 4.6, L - 2.5, 3.6, c)
            cv.line([(1.8, 3), (1.6, L - 5)], shade(c, 0.85), 0.45)
    else:
        # legs hidden by sarung/dress/skirt: only ankles
        skin = ch["skin"]
        if low == "skirt":
            cv.rrect(-2.4, 16, 2.4, L - 2, 2.0, skin)
        else:
            cv.rrect(-2.4, 24, 2.4, L - 2, 2.0, skin)
    # shoe / sandal
    s = ch["shoe"]
    if low == "pants":
        cv.ell(0.8, L - 1.8, 5.2, 2.8, s)
        if ch.get("shoe2"):
            cv.line([(-3.2, L - 2.6), (4.6, L - 2.6)], ch["shoe2"], 0.8)
        cv.rrect(-4.2, L - 1.0, 5.8, L + 0.6, 0.6, shade(s, 0.75))
    else:
        cv.ell(0.6, L - 0.9, 4.0, 1.7, s)
        cv.line([(-1.4, L - 2.6), (2.4, L - 1.2)], shade(s, 0.6), 0.8)
    return cv.finish(outline=0.8, pivot=(0, 0))


@lru_cache(maxsize=64)
def lower_cover_sprite(cid, ppu, seated=False):
    """Sarung / skirt tube from waist (0,0). None for pants/gamis."""
    ch = CAST[cid]
    low = ch["lower"]
    if low not in ("sarung", "skirt"):
        return None
    c, c2 = ch["low_c"], ch["low_c2"]
    W = ch["width"]
    wa = 11.0 * W
    cv = Cv(-24, -4, 24, 36, ppu)
    if seated:
        # shins (in the shadow under the lap) first, then the lap with knees
        shin = shade(c, 0.78)
        cv.poly([(-wa - 1.5, 6), (wa + 1.5, 6), (wa + 0.5, 23.5), (-wa - 0.5, 23.5)], shin)
        cv.line([(0, 9), (0, 23)], shade(c, 0.6), 0.5)
        lap = [(-wa - 1, -1), (wa + 1, -1), (wa + 5.5, 4), (wa + 5, 9), (-wa - 5, 9), (-wa - 5.5, 4)]
        cv.poly(lap, c)
        for sx in (-1, 1):
            cv.ell(sx * (wa * 0.5 + 1.5), 7.8, wa * 0.55 + 1.5, 2.6, c)
        pts = None
    else:
        bot = 26 if low == "sarung" else 18
        pts = [(-wa - 0.5, -1), (wa + 0.5, -1), (wa + 4, bot), (-wa - 4, bot)]
    if pts is not None:
        cv.poly(pts, c)
    if low == "sarung":
        def _check(c2v, col):
            for xx in range(-20, 21, 5):
                c2v.line([(xx, -2), (xx, 30)], col, 1.1)
            for yy in range(2, 30, 5):
                c2v.line([(-22, yy), (22, yy)], col, 1.1)
        cv.shade_in(_check, shade(c, 0.78))
        def _check2(c2v, col):
            for xx in range(-20, 21, 10):
                c2v.line([(xx + 2.5, -2), (xx + 2.5, 30)], col, 0.4)
        cv.shade_in(_check2, c2)
        cv.rrect(-wa - 0.8, -2, wa + 0.8, 1.5, 0.8, shade(c, 0.7))
        if not seated:
            cv.poly([(-2, 0), (2, 0), (4, 9), (-1, 7)], shade(c, 0.66))  # knot fold
        else:
            cv.line([(-wa - 4, 9.2), (wa + 4, 9.2)], shade(c, 0.6), 0.6)
    else:
        cv.line([(-3, 2), (-5, 17)], c2, 0.5)
        cv.line([(4, 2), (6, 17)], c2, 0.5)
    return cv.finish(outline=0.85, pivot=(0, 0))


# ---------------------------------------------------------------- props

@lru_cache(maxsize=64)
def prop_sprite(kind, ppu, var=0):
    if kind == "phone":
        cv = Cv(-5, -8, 5, 8, ppu)
        cv.rrect(-3.0, -5.6, 3.0, 5.6, 0.9, (40, 44, 56))
        cv.rrect(-2.4, -5.0, 2.4, 5.0, 0.6, (70, 150, 220) if var else (52, 56, 70))
        cv.ell(-1.4, -4.0, 0.7, 0.7, (20, 20, 24))
        cv.ell(-1.4, -4.0, 0.35, 0.35, (120, 160, 220))
        if var:  # recording dot
            cv.ell(1.4, -4.1, 0.55, 0.55, (230, 40, 40))
        return cv.finish(outline=0.5, pivot=(0, 0))
    if kind == "cup":
        cv = Cv(-6, -7, 7, 5, ppu)
        cv.rrect(-3.4, -4.6, 3.4, 3.2, 1.0, (246, 244, 236))
        cv.arc(3.6, -0.8, 2.0, 2.0, 270, 90, (246, 244, 236), 0.8)
        cv.ell(0, -4.4, 3.2, 0.9, (110, 66, 40))
        cv.line([(-3, -1.2), (3, -1.2)], (200, 60, 60), 0.6)
        return cv.finish(outline=0.55, pivot=(0, 0))
    if kind == "eslilin":  # ice pop in a plastic tube, held at the bottom
        cv = Cv(-3, -16, 3, 3, ppu)
        cv.rrect(-1.5, -14.5, 1.5, 1.5, 1.4, (246, 150, 186))
        cv.rrect(-0.9, -13.6, 0.0, -2.0, 0.4, (255, 214, 228))
        cv.line([(-1.5, -9), (1.5, -9.6)], (255, 255, 255), 0.35)
        return cv.finish(outline=0.5, pivot=(0, 0))
    if kind == "senter":  # flashlight, lens pointing +x
        cv = Cv(-6, -4, 9, 4, ppu)
        cv.rrect(-5, -1.6, 4, 1.6, 0.8, (60, 64, 76))
        cv.poly([(4, -1.8), (7.5, -3.0), (7.5, 3.0), (4, 1.8)], (210, 60, 50))
        cv.ell(7.5, 0, 0.9, 3.0, (255, 246, 190))
        cv.rrect(-1.5, -2.0, 0.5, -1.4, 0.3, (240, 200, 60))
        return cv.finish(outline=0.5, pivot=(0, 0))
    if kind == "box":
        cv = Cv(-16, -26, 16, 2, ppu)
        bc = (200, 150, 92)
        cv.poly([(-13, -16), (-7, -22), (15, -22), (13, -16)], shade(bc, 1.12))  # top
        cv.poly([(13, -16), (15, -22), (15, -4), (13, 0)], shade(bc, 0.82))  # side
        cv.rrect(-13, -16, 13, 0, 0.4, bc)
        cv.line([(-13, -8.5), (13, -8.5)], (236, 210, 150), 1.6)  # tape
        cv.line([(0, -16), (0, 0)], (236, 210, 150), 1.6)
        cv.rrect(-11, -14.5, -2.5, -10.5, 0.4, (252, 252, 248), INK, 0.25)  # label
        for yy in (-13.6, -12.6, -11.6):
            cv.line([(-10.2, yy), (-4.0, yy)], (140, 140, 150), 0.3)
        cv.rrect(3, -5.5, 11, -1.8, 0.5, (226, 48, 48))  # COD sticker
        return cv.finish(outline=0.8, pivot=(0, 0))
    if kind == "cat":
        # small orange tabby, sitting; pivot at the chest so it sits in the arms / at the hip
        fur, fur2, pink = (226, 148, 64), (240, 200, 140), (236, 160, 160)
        cv = Cv(-11, -18, 13, 6, ppu)
        cv.line([(6, -2), (10, -6), (11, -11)], fur, 1.6)
        cv.ell(1.0, -2.5, 6.2, 5.0, fur)
        cv.ell(1.5, -1.5, 4.0, 3.2, fur2)
        cv.ell(-2.0, -10.0, 5.0, 4.6, fur)
        cv.poly([(-6.4, -12.0), (-5.6, -16.4), (-3.2, -13.2)], fur)
        cv.poly([(-6.2, -12.4), (-5.5, -15.4), (-4.0, -13.0)], pink)
        cv.poly([(1.2, -13.0), (2.8, -16.2), (3.8, -11.8)], fur)
        cv.poly([(1.6, -13.0), (2.7, -15.4), (3.4, -12.0)], pink)
        cv.ell(-4.0, -10.2, 0.7, 0.9, (30, 24, 20))
        cv.ell(-1.0, -10.2, 0.7, 0.9, (30, 24, 20))
        cv.ell(-3.8, -10.5, 0.25, 0.3, (255, 255, 255))
        cv.ell(-0.8, -10.5, 0.25, 0.3, (255, 255, 255))
        cv.poly([(-2.7, -8.8), (-2.0, -8.2), (-1.3, -8.8)], (220, 100, 110))
        cv.line([(-2.8, -7.3), (-2.0, -7.7), (-1.2, -7.3)], (80, 40, 40), 0.25)
        cv.ell(-2.5, 1.5, 1.6, 1.2, fur2)
        cv.ell(2.0, 1.6, 1.6, 1.2, fur2)
        return cv.finish(outline=0.55, pivot=(0, 0))
    raise KeyError(kind)


# ---------------------------------------------------------------- poses

GESTURES = {
    # hand targets relative to feet origin (x screen, y up negative), (R, L)
    # R = screen-right hand, L = screen-left hand
    "idle": ((15.1, -34.8), (-15.1, -34.8)),
    "akimbo": ((15.5, -41), (-15.5, -41)),
    "point_r": ((41.3, -60.5), (-15.1, -34.8)),
    "point_l": ((15.1, -34.8), (-41.3, -60.5)),
    "wave_r": ((24.5, -91), (-15.1, -34.8)),
    "shrug": ((29, -64), (-29, -64)),
    "shock": ((23, -91), (-23, -91)),
    "think_r": ((3.5, -66.0), (-15.1, -34.8)),
    "facepalm_r": ((5.5, -76), (-15.1, -34.8)),
    "scratch_r": ((9.5, -84), (-15.1, -34.8)),
    "eat_pop": ((5.5, -57.5), (-15.1, -34.8)),
    "phone_r": ((24, -86), (-15.1, -34.8)),
    "phone_low": ((13, -48), (-15.1, -34.8)),
    "hold_box": ((13.5, -47), (-13.5, -47)),
    "box_offer": ((20.5, -53), (-6.5, -53.5)),
    "cross": ((-5, -50), (5, -50)),
    "clasp": ((2.5, -45), (-2.5, -45)),
    "sip": ((6.0, -68.0), (-14, -46)),
    "cup_low": ((15, -47), (-14, -46)),
    "explain": ((33, -52), (-15.1, -34.8)),
    "both_out": ((37, -54), (-37, -54)),
    "fist_up": ((22, -88), (-15.1, -34.8)),
    "phone_wave": ((24, -86), (-24.5, -91)),
    "talk_r": ((24, -45), (-15.1, -34.8)),
    "talk_l": ((15.1, -34.8), (-24, -45)),
    "cup_explain": ((15, -47), (-31, -60)),
    "cup_shrug": ((29, -62), (-29, -64)),
}
HAND_KIND = {"wave_r": ("open", "fist"), "phone_wave": ("fist", "open"), "cup_explain": ("fist", "open"),
             "cup_shrug": ("fist", "open"), "point_l": ("fist", "fist"), "shrug": ("open", "open"), "shock": ("open", "open"),
             "explain": ("open", "fist"), "both_out": ("open", "open"), "point_r": ("fist", "fist"),
             "facepalm_r": ("open", "fist"), "scratch_r": ("open", "fist"), "clasp": ("fist", "fist")}


def elbow_pref(sx, sy, tx, ty, L1, L2, side):
    """-1..1: which of the two IK elbow solutions looks natural (soft, continuous).
    Natural elbows hang down (gravity) for side/forward reaches and point outward
    for overhead ones."""
    dx, dy = tx - sx, ty - sy
    d = max(1e-3, min(math.hypot(dx, dy), L1 + L2 - 0.05))
    a = math.atan2(dy, dx)
    b = math.acos(max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
    over = max(0.0, min(1.0, ((sy - 12) - ty) / 8.0 + 0.5))
    # hand brought to the face on the inner side of the shoulder (chin, mouth, eyes): the elbow
    # stays low in front of the chest; only reaches above the brow (head scratch) lift it out
    inner = _smooth01((-side * (tx - sx) + 1.0) / 4.0)
    over_in = max(0.0, min(1.0, ((sy - 17) - ty) / 5.0 + 0.5))
    over = over + (over_in - over) * inner
    wy = 3.0 + (0.25 - 3.0) * over
    sc = []
    for sgn in (1, -1):
        ang = a + sgn * b
        sc.append(side * (sx + L1 * math.cos(ang)) + wy * (sy + L1 * math.sin(ang)))
    return math.tanh((sc[0] - sc[1]) / 6.0)


def ik(sx, sy, tx, ty, L1, L2, side, w=None):
    """Two-bone IK. `w` (-1..1) picks/blends the elbow solution; callers pass a
    time-smoothed value so the elbow glides instead of flipping during tweens."""
    dx, dy = tx - sx, ty - sy
    d = math.hypot(dx, dy)
    d = max(1e-3, min(d, L1 + L2 - 0.05))
    a = math.atan2(dy, dx)
    cosb = (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)
    b = math.acos(max(-1, min(1, cosb)))
    if w is None:
        w = elbow_pref(sx, sy, tx, ty, L1, L2, side)
    ang = a + b * w
    ex, ey = sx + L1 * math.cos(ang), sy + L1 * math.sin(ang)
    # actual hand position (clamped)
    hx = ex + (tx - ex) / max(1e-3, math.hypot(tx - ex, ty - ey)) * L2
    hy = ey + (ty - ey) / max(1e-3, math.hypot(tx - ex, ty - ey)) * L2
    return (ex, ey), (hx, hy)


def seg_angle(x0, y0, x1, y1):
    """PIL rotate() angle (deg, CCW) that maps a down-pointing sprite onto the vector."""
    return math.degrees(math.atan2(x1 - x0, y1 - y0))


# ---------------------------------------------------------------- compositing

_ROT_CACHE = {}
_ROT_BYTES = [0]


def _paste_rot(frame, sprite, pivot, angle, at):
    im, (px, py) = sprite, pivot
    if abs(angle) > 0.05:
        ow, oh = im.size
        k = (id(im), round(angle * 4) / 4)
        hit = _ROT_CACHE.get(k)
        if hit is not None and hit[0] is im:
            im2 = hit[1]
        else:
            im2 = im.rotate(k[1], resample=Image.BILINEAR, expand=True)
            _ROT_BYTES[0] += im2.width * im2.height * 4 + im.width * im.height * 4
            if _ROT_BYTES[0] > 120 * 1024 * 1024:      # per-process memory cap for the cache
                _ROT_CACHE.clear()
                _ROT_BYTES[0] = im2.width * im2.height * 4
            _ROT_CACHE[k] = (im, im2)
        angle = k[1]
        t = math.radians(angle)
        dx, dy = px - ow / 2, py - oh / 2
        nx = dx * math.cos(t) + dy * math.sin(t)
        ny = -dx * math.sin(t) + dy * math.cos(t)
        px, py = im2.width / 2 + nx, im2.height / 2 + ny
        im = im2
    frame.paste(im, (int(round(at[0] - px)), int(round(at[1] - py))), im)


def _smooth01(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def _rot(x, y, ang_deg, ox, oy):
    """Rotate point around origin visually CCW (image coords)."""
    t = math.radians(ang_deg)
    dx, dy = x - ox, y - oy
    return ox + dx * math.cos(t) + dy * math.sin(t), oy - dx * math.sin(t) + dy * math.cos(t)


def sit_legs_sprite(cid, ppu, face=1, which="both"):
    """Side-sit legs for a bench: thighs go toward `face` (+1 right / -1 left), shins hang, feet on the floor."""
    ch = CAST[cid]
    c, s = ch["low_c"], ch["shoe"]
    x0, x1 = (-8, 34) if face >= 0 else (-34, 8)
    cv = Cv(x0, -8, x1, 36, ppu)
    pair = ((0.82, -1.6, -2.2), (1.0, 0.6, 0.4))
    if which == "far":
        pair = pair[:1]
    if which == "near":
        pair = pair[1:]
    for shade_k, ox, oy in pair:
        col = shade(c, shade_k)
        hx, hy = ox, oy
        kx, ky = face * (16.5 + ox * 0.3), 4.2 + oy
        fx_, fy_ = kx + face * 2.4, 26.5 + oy * 0.4
        # thigh
        cv.poly([(hx - 3, hy - 3.6), (hx + 3, hy - 2.2), (kx + 3.6, ky - 2.4), (kx + 3.6, ky + 4.2),
                 (hx + 2, hy + 5.4), (hx - 3.2, hy + 3.4)], col, INK, 0.45)
        cv.ell(hx, hy + 0.6, 5.0, 4.2, col)
        cv.ell(kx, ky + 0.8, 4.4, 4.0, col, INK, 0.4)
        # shin
        cv.poly([(kx - 3.2, ky - 1.0), (kx + 3.4, ky - 1.0), (fx_ + 3.0, fy_ - 1.2), (fx_ - 3.0, fy_ + 1.4)],
                shade(col, 0.94), INK, 0.4)
        # shoe, pointing in the facing direction
        cv.ell(fx_ + face * 2.2, fy_ + 0.4, 5.6, 2.6, s, INK, 0.4)
        if ch.get("shoe2"):
            cv.line([(fx_ - 2, fy_ - 0.4), (fx_ + face * 5.0, fy_ - 0.6)], ch["shoe2"], 0.7)
        _sx0, _sx1 = sorted((fx_ - face * 3.2, fx_ + face * 5.4))   # sole (works for both facings)
        cv.rrect(_sx0, fy_ + 0.8, _sx1, fy_ + 2.4, 0.6, shade(s, 0.75))
    return cv.finish(outline=0.7, pivot=(0, 0))




# t854u: no steering-wheel graphic anywhere (it looked odd): the driver just reaches forward with both arms.
SHOW_STEERING_WHEEL = False


def _wheel_pov_sprite(kk, steer=0.0):
    """Rear-seat POV steering wheel: the plane faces the driver, so the camera
    sees it nearly edge-on / from behind — not a disk facing the lens. `steer` in degrees."""
    rx, ry = 12.8, 4.0
    cv = Cv(-20, -14, 20, 18, kk)
    cv.line([(0.0, 1.0), (1.0, 12.0)], (42, 40, 48), 2.6)          # column into the dash
    cv.ell(0, 1.55, rx + 0.25, ry + 0.2, None, (36, 20, 24), 3.8)  # far lip / thickness
    cv.ell(0, 0, rx, ry, None, INK, 3.8)
    cv.ell(0, 0, rx, ry, None, (210, 38, 48), 2.7)                  # red rim
    cv.arc(0, 0, rx, ry, 15, 165, (255, 92, 100), 1.1)              # near-edge highlight
    for ang in (90, 210, 330):
        a = math.radians(ang + steer)
        cv.line([(0.22 * rx * math.cos(a), -0.22 * ry * math.sin(a)),
                 (0.84 * rx * math.cos(a), -0.84 * ry * math.sin(a))], (168, 168, 176), 1.3)
    cv.ell(0, 0.25, 2.3, 1.05, (46, 44, 50), INK, 0.45)            # back of the hub (no horn face)
    cv.ell(0, -0.2, 1.3, 0.45, (78, 76, 82))
    return cv.finish(outline=0.5), (rx, ry)


def _wheel_pov_layout(hip_x, hip_y, steer=0.0, *, offset_x=-8.0, offset_y=-11.0):
    """Centre + elliptical grips (just above 3 and 9 o'clock) in character units."""
    wcx, wcy = hip_x + offset_x, hip_y + offset_y
    rx, ry = 12.8, 4.0
    grips = []
    for base_a in (8.0, 172.0):
        a = math.radians(base_a + steer)
        grips.append((wcx + rx * math.cos(a), wcy - ry * math.sin(a)))
    return wcx, wcy, rx, ry, grips


def draw_character_rear(frame, cid, ppu, fx, fy, st):
    """Rear / 3-4 view for the angkot POV: back of the head and shoulders, arms reaching forward
    (driver grips a turning wheel). When the head turns to talk, a sliver of the face peeks out."""
    ch = CAST[cid]
    k = ppu * ch["height"] * float(st.get("scale", 1.0))
    bob = st.get("bob", 0.0)
    lean = st.get("lean", 0.0)
    turn = max(-1.0, min(1.0, float(st.get("turn", 0.0))))
    look = float(st.get("look", 0.0))
    driving = st.get("pose") == "drive"
    mouth = int(st.get("mouth", 0))
    expr = st.get("expr", "normal")

    def S(x, y):
        return fx + x * k, fy + y * k

    hip_y = -25.0 + bob
    hip_x = 0.0
    neck_y = hip_y - 34.0
    nx, ny = hip_x, neck_y
    # lean into turns: whole upper body tilts
    # head
    kk = round(k, 2)
    hx, hy = 0.0, neck_y - 14.0 + st.get("head_dy", 0.0)
    skin = ch["skin"]
    hair = ch.get("hair", (30, 24, 22))
    cv = Cv(-28, -46, 28, 10, kk)
    # neck from behind
    cv.rrect(-3.6, -2, 3.6, 8, 2, skin, INK, 0.45)
    # skull
    cv.ell(turn * 1.4, -16, 13.0, 15.2, skin, INK, 0.55)
    hw = ch.get("head_wear", "short")
    # hair from behind
    if hw == "wibu":
        hc, tip = hair, ch.get("hair2", hair)
        cv.ell(turn * 1.2, -18, 14.0, 16.0, hc, INK, 0.5)  # hair mass
        spikes = [(-16, -18), (-22, -28), (-12, -24), (-18, -36), (-4, -28), (-8, -42), (2, -30),
                  (10, -40), (12, -26), (20, -34), (16, -20), (10, -16), (-10, -16)]
        cv.poly([(x + turn * 1.2, y) for x, y in spikes], hc, INK, 0.5)
        for x, y in ((-22, -28), (-18, -36), (-8, -42), (10, -40), (20, -34)):
            cv.ell(x + turn * 1.2, y, 1.8, 1.8, tip)
        cv.poly([(0, -30), (4, -44), (10, -42), (6, -36)], hc, INK, 0.4)  # ahoge
    elif hw == "goku":
        cv.ell(turn * 1.2, -18, 14.0, 16.0, hair, INK, 0.5)
        spikes = [(-15, -12), (-25, -22), (-14, -24), (-22, -38), (-6, -30), (-9, -46), (1, -32), (8, -48),
                  (11, -30), (22, -40), (16, -22), (26, -18), (14, -12)]
        cv.poly([(x + turn * 1.2, y) for x, y in spikes], hair, INK, 0.5)
    elif hw == "mohawk":
        cv.ell(turn * 1.2, -16, 13.0, 15.2, skin)
        for i, (x, y, r) in enumerate(((-2, -32, 5.5), (0, -36, 5.0), (3, -32, 4.6), (-4, -28, 4.2), (5, -28, 4.0))):
            cv.ell(x + turn, y, r, r, ch.get("hair2", (226, 110, 30)) if i % 2 else hair, INK, 0.4)
    elif hw == "spiky":
        cv.poly(spline([(-13, -12), (-16, -24), (-10, -34), (-4, -30), (0, -38), (5, -30), (10, -36),
                        (15, -24), (13, -12), (0, -10)], 5), hair, INK, 0.5)
        for x, y in ((-12, -32), (0, -38), (11, -34)):
            cv.poly([(x, y), (x - 2, y + 6), (x + 3, y + 5)], hair, INK, 0.35)
    elif hw in ("bald", "shiny"):
        # BT-49: bald heads stay bald from behind (Nicol: shiny dome + highlight, no hair)
        cv.ell(turn * 1.4 - 4.0, -23, 4.2, 3.0, shade(skin, 1.28))
        if hw == "shiny":
            cv.ell(turn * 1.4 - 5.0, -24, 1.6, 1.1, (255, 255, 255))
    else:
        # short / default bowl from behind
        cv.poly(spline([(-13, -12), (-15, -22), (-8, -32), (0, -34), (8, -32), (15, -22), (13, -12),
                        (8, -10), (0, -12), (-8, -10)], 5), hair, INK, 0.5)
    # ears
    for sd in (-1, 1):
        if sd * turn > 0.55:
            continue
        cv.ell(sd * 13.2 + turn * 1.2, -14, 2.6, 3.4, skin, INK, 0.4)
    # headset (Suzuki) — band + cups visible from behind
    if ch.get("headset"):
        hc = ch["headset"]
        cv.arc(turn * 1.2, -18, 14.5, 12.0, 200, 340, hc, 2.4)
        for sd in (-1, 1):
            cv.rrect(sd * 14.5 - 2.4 + turn, -18, sd * 14.5 + 2.4 + turn, -8, 1.6, hc, INK, 0.4)
            led = ch.get("headset_led", (60, 255, 140))
            cv.ell(sd * 14.5 + turn, -13, 0.8, 1.1, led)
    # face peek when they turn to talk
    if abs(turn) > 0.22:
        sd = 1 if turn > 0 else -1
        ox = sd * (6 + 8 * abs(turn))
        cv.ell(ox, -15, 8.0 * abs(turn) + 4.0, 11.0, skin, INK, 0.45)
        # one eye
        ex, ey = ox + sd * 1.4, -16.2
        if expr == "happy":
            cv.arc(ex, ey, 2.6, 2.2, 200, 340, INK, 0.7)
        else:
            cv.ell(ex, ey, 2.6, 3.0, (255, 255, 255), INK, 0.4)
            cv.ell(ex + look * 0.8, ey, 1.15, 1.3, (30, 24, 22))
            if expr == "scared":
                cv.ell(ex, ey, 3.0, 3.4, (255, 255, 255), INK, 0.4)
                cv.ell(ex, ey, 1.3, 1.4, (30, 24, 22))
        # brow + nose + mouth
        cv.line([(ex - 2.4, ey - 3.6), (ex + 2.4, ey - 3.2)], INK, 0.6)
        cv.line([(ox + sd * 5.2, -14), (ox + sd * 6.2, -11)], INK, 0.6)
        my = -9.0
        if mouth >= 3 or expr == "scared":
            cv.ell(ox + sd * 1.0, my, 2.4, 2.0 + 0.4 * mouth, (80, 30, 36), INK, 0.4)
        elif mouth >= 1:
            cv.ell(ox + sd * 1.0, my, 2.0, 1.1 + 0.3 * mouth, (80, 30, 36), INK, 0.35)
        else:
            cv.line([(ox - 1.6, my), (ox + 2.4, my)], INK, 0.55)
        if ch.get("stache") == "santa" and abs(turn) > 0.35:
            cv.poly([(ox - 2, my - 1.4), (ox + sd * 6, my - 2.2), (ox + sd * 7, my + 0.6), (ox, my + 1.0)],
                    (248, 248, 244), INK, 0.35)
    face_mode = abs(turn) > 0.22
    if not face_mode:
        him, hpiv = cv.finish(outline=0.85, pivot=(0, 0))
        _paste_rot(frame, him, hpiv, lean * 0.6 + st.get("tilt", 0.0), S(hx, hy + 16))

    wheel_grips = None

    # shoulders / back of the shirt
    top = ch["top_c"]
    sh = Cv(-30, -8, 30, 28, kk)
    sh.poly([(-18, 2), (-22, 16), (-10, 22), (10, 22), (22, 16), (18, 2), (8, -2), (-8, -2)], top, INK, 0.55)
    sh.rrect(-8, -2, 8, 4, 2, shade(top, 0.8), INK, 0.35)  # collar from behind
    shim, spv = sh.finish(outline=0.8, pivot=(0, 0))
    _paste_rot(frame, shim, spv, lean, S(hip_x, hip_y - 28))
    if face_mode:
        # t758u: when they turn to talk, use the REAL rig head (same face, hair, colours as the standing rig)
        hs_ = st.get("head_scale", 1.0) * ch.get("head_scale", 1.0)
        hk_ = round(kk * hs_, 2)
        tq = max(-1.0, min(1.0, round(turn * 4) / 4.0))
        hd_ = head_sprite(cid, hk_, expr, mouth, int(st.get("blink", 0)), round(look * 4) / 4.0, tq)
        _paste_rot(frame, hd_[0], hd_[1], lean * 0.6 + st.get("tilt", 0.0), S(hip_x, neck_y + 1.5 + st.get("head_dy", 0.0)))

    # arms reaching forward (down toward the dash / wheel)
    hands = st.get("hands") or GESTURES["idle"]
    hk = st.get("hand_kind", ("fist", "fist"))
    # default rear-view hand targets (standing-space-ish, relative to hip+34)
    # shoulders in unit space
    sh_y = hip_y - 30.5
    sh_x = 12.0 * ch["width"]
    if driving:
        # rim in front of the shirt, but edge-on (faces the driver, not the camera)
        steer = st.get("steer", 0.0)
        wcx, wcy, _rx, _ry, wheel_grips = _wheel_pov_layout(hip_x, hip_y, steer)
        (wim, wpv), _ = _wheel_pov_sprite(kk, steer)
        if SHOW_STEERING_WHEEL:
            _paste_rot(frame, wim, wpv, lean * 0.25, S(wcx, wcy))
        # t854u: no wheel graphic. Both hands reach FORWARD toward the dash, close together
        # in front of the chest (a little sway with steer). drive_free_r still lets the right hand go.
        hk = ("fist", "fist")
        arm_pts = []
        free_r = bool(st.get("drive_free_r"))
        sway = 0.08 * steer
        forward_grips = [
            (hip_x + 5.5 + sway, hip_y - 18.0),   # screen-right hand
            (hip_x - 5.5 + sway, hip_y - 18.0),   # screen-left hand
        ]
        for idx in (0, 1):
            sx = sh_x * (1 if idx == 0 else -1)
            sy = sh_y
            if idx == 0 and free_r:
                tx0, ty0 = (hands or GESTURES["idle"])[0]
                gx = max(sh_x + 2, tx0) + hip_x
                gy = max(sh_y + 5, ty0 + hip_y + 34.0)
                (mx, my), (gx, gy) = ik(sx, sy, gx, gy, 15.0, 14.0, 1)
            else:
                gx, gy = forward_grips[idx]
                mx, my = (sx + gx) / 2, (sy + gy) / 2 + 1.5
            up = arm_seg_sprite(cid, kk, "upper", 13)
            fo = arm_seg_sprite(cid, kk, "fore", 12)
            _paste_rot(frame, up[0], up[1], seg_angle(sx, sy, mx, my), S(sx, sy))
            _paste_rot(frame, fo[0], fo[1], seg_angle(mx, my, gx, gy), S(mx, my))
            h = hand_sprite(cid, kk, "fist")
            _paste_rot(frame, h[0], h[1], seg_angle(mx, my, gx, gy) + (0 if (idx == 0 and free_r) else 90), S(gx, gy))
            arm_pts.append((sx, sy, mx, my, gx, gy, "fist", 13, 12))
        head_pt = S(hx, hy)
        return {"head": head_pt, "hand_r": S(arm_pts[0][4], arm_pts[0][5]), "mouth": S(hx, hy + 8)}
    elif st.get("grab"):
        # gripping the overhead handle (raised right or left)
        hands = ((16, -70), (-10, -28))
        hk = ("fist", "fist")

    arm_pts = []
    L1, L2 = 15.0, 14.0
    for idx, s in ((0, 1), (1, -1)):
        sx, sy = sh_x * s, sh_y
        tx0, ty0 = hands[idx]
        tx, ty = tx0 + hip_x, ty0 + (hip_y + 34.0)
        if not st.get("grab"):
            if ty < sh_y + 5:
                tx = s * max(sh_x + 3, s * tx)
            ty = max(sh_y + 5, ty)
        (ex, ey), (hx2, hy2) = ik(sx, sy, tx, ty, L1, L2, s)
        arm_pts.append((sx, sy, ex, ey, hx2, hy2, hk[idx] if idx < len(hk) else "fist", L1, L2))
        up = arm_seg_sprite(cid, kk, "upper", L1)
        fo = arm_seg_sprite(cid, kk, "fore", L2)
        _paste_rot(frame, up[0], up[1], seg_angle(sx, sy, ex, ey), S(sx, sy))
        _paste_rot(frame, fo[0], fo[1], seg_angle(ex, ey, hx2, hy2), S(ex, ey))
        h = hand_sprite(cid, kk, arm_pts[-1][6])
        _paste_rot(frame, h[0], h[1], seg_angle(ex, ey, hx2, hy2), S(hx2, hy2))
        if st.get("prop") and idx == 0 and str(st.get("prop")).startswith("phone"):
            pr = prop_sprite("phone", kk, 1 if st["prop"] == "phone_rec" else 0)
            _paste_rot(frame, pr[0], pr[1], 0, S(hx2 - 1.0, hy2 - 4.0))

    head_pt = S(hx, hy)
    hand_pt = S(arm_pts[0][4], arm_pts[0][5]) if arm_pts else head_pt
    return {"head": head_pt, "hand_r": hand_pt, "mouth": S(hx, hy + 8)}


def draw_character(frame, cid, ppu, fx, fy, st):
    """Draw character on RGB `frame`. (fx, fy) = feet position in screen px.

    All motion values are continuous (the caller eases/smooths them):
      pose stand|sit|walk, phase (walk cycle 0..1), dirn (+1 right / -1 left)
      hands ((Rx,Ry),(Lx,Ly)) IK targets in standing-body units, hand_kind
      expr, mouth 0..5, blink 0/1/2, look, turn (-1..1)
      tilt (head deg), head_dy (units), head_scale, bob (units, + = down),
      sway (hip x units), lean (torso deg), tail (ponytail deg), prop, box
    """
    if CAST[cid].get("ngesot"):
        # t859u suster ngesot: never stands or walks - she sits on the floor and drags herself along with
        # her arms (jerky scoots). Any walk becomes a floor drag; feet stay on the ground line.
        st = dict(st)
        moving = st.get("pose") == "walk"
        d = st.get("dirn") or -1
        ph = st.get("phase", 0.0)
        st["pose"] = "sit"
        st["sit_facing"] = 1 if d > 0 else -1
        st.pop("view", None)
        jerk = abs(math.sin(math.pi * 2 * ph)) if moving else 0.0
        st["lean"] = -d * (16.0 + 10.0 * jerk) if moving else -d * 8.0
        st["bob"] = st.get("bob", 0.0) + 1.2 * jerk
        fy = fy + (21.0 - 1.5 * jerk) * ppu * CAST[cid]["height"]
        if moving or st.get("expr") in ("angry", "smug", "scared"):
            reach = 1 if d > 0 else -1
            st["hands"] = ((reach * (24 + 6 * jerk), -26 + 6 * jerk), (reach * (18 - 4 * jerk), -24))
    if st.get("view") == "back":
        return draw_character_rear(frame, cid, ppu, fx, fy, st)
    ch = CAST[cid]
    k = ppu * ch["height"]
    pose = st.get("pose", "stand")
    driving = pose == "drive"
    seated = pose in ("sit", "drive")
    W = ch["width"]
    bob = st.get("bob", 0.0)
    lean = st.get("lean", 0.0)
    sway = st.get("sway", 0.0)
    phase = st.get("phase", 0.0)
    dirn = st.get("dirn", 1)
    walk = pose == "walk"
    running = walk and st.get("running", False)

    def S(x, y):  # unit -> screen
        return fx + x * k, fy + y * k

    hip_y = (-25.0 if seated else -34.0) + bob
    hip_x = 0.0 if seated else sway
    w2 = 2 * math.pi * phase
    if walk:
        # body rises while a foot swings, settles on each contact; lean into travel
        hip_y -= (3.2 if running else 1.4) * abs(math.sin(w2))
        lean += -dirn * (8.0 if running else 2.5) + 1.3 * math.sin(w2)

    kk = round(k, 2)
    lower = ch["lower"]
    hip_dx = 5.6 * W
    leg = leg_sprite(cid, kk, seated)
    sprite, piv = leg
    order = (-1, 1)
    if walk:  # the planted (stance) leg is drawn first, the swinging leg on top
        order = (1, -1) if math.sin(w2) > 0 else (-1, 1)
    sit_face = st.get("sit_facing") or 0
    if seated and sit_face:
        sl, spv = sit_legs_sprite(cid, kk, 1 if sit_face >= 0 else -1, "far")
        _paste_rot(frame, sl, spv, 0, S(hip_x, hip_y))
    elif True:
      for s in order:
        if seated:
            lx = s * (hip_dx + 0.8)
            if lower == "pants":
                _paste_rot(frame, sprite, piv, 0, S(lx, hip_y - 1 + 26 - 34 + 9))
            else:
                _paste_rot(frame, sprite, piv, 0, S(lx, hip_y - 9))
            continue
        lift = fx_off = 0.0
        if walk:
            th = w2 + (0 if s == 1 else math.pi)
            lift = (8.2 if running else 4.4) * max(0.0, math.sin(th)) ** 1.2      # foot lifts on its swing (knee bend)
            fx_off = -dirn * (5.0 if running else 2.6) * math.cos(th)            # forward on swing, back on stance (no skating)
        if lower == "pants":
            lx = hip_x * 0.6 + s * hip_dx
            _paste_rot(frame, sprite, piv, fx_off * 1.7, S(lx, hip_y - lift))
        else:
            lx = hip_x * 0.4 + s * (hip_dx - 2) + fx_off
            _paste_rot(frame, sprite, piv, 0, S(lx, hip_y - lift * 0.8))
    cover = lower_cover_sprite(cid, kk, seated)
    if cover is not None:
        sw = (math.sin(w2) * 2.0) if walk else -sway * 0.8
        _paste_rot(frame, cover[0], cover[1], sw, S(hip_x, hip_y))

    q = lambda v: round(v * 20) / 20
    turn_q = q(st.get("turn", 0.0))
    tilt_t = lean
    tilt = st.get("tilt", 0.0) + tilt_t * 0.6
    head_dy = st.get("head_dy", 0.0)

    def T(x, y):  # torso-local -> unit (rotated around the hip)
        return _rot(hip_x + x, y, tilt_t, hip_x, hip_y)

    neck_y = hip_y - 34.0
    if ch.get("head_wear") in ("ponytail", "long", "bun"):
        _hsb = ch.get("head_scale", 1.0)
        hb = head_sprite(cid, round(kk * _hsb, 2), "normal", 0, 0, 0.0, turn_q, "back")
        nbx, nby = T(0, neck_y + 1.5 + head_dy)
        _paste_rot(frame, hb[0], hb[1], tilt + st.get("tail", 0.0), S(nbx, nby))
    tor = torso_sprite(cid, kk, seated)
    _paste_rot(frame, tor[0], tor[1], tilt_t, S(hip_x, hip_y))
    if seated and sit_face:
        sl, spv = sit_legs_sprite(cid, kk, 1 if sit_face >= 0 else -1, "near")
        _paste_rot(frame, sl, spv, 0, S(hip_x, hip_y))
    if seated and lower == "dress":
        lap = Cv(-24, -4, 24, 30, kk)
        wa = 11.0 * W
        lap.poly([(-wa - 1, -1), (wa + 1, -1), (wa + 4, 8), (wa + 3, 23), (-wa - 3, 23), (-wa - 4, 8)], ch["top_c"])
        lap.rrect(-wa - 3, 20, wa + 3, 23.5, 1, ch["top_c2"])
        im, pv = lap.finish(outline=0.85)
        _paste_rot(frame, im, pv, 0, S(0, hip_y))

    sh_y = hip_y - 30.5
    sh_x = 12.0 * W
    L1, L2 = 15.5, 14.5
    hands = st.get("hands", GESTURES["idle"])
    hk = st.get("hand_kind", ("fist", "fist"))
    if driving:
        # Same rear-POV wheel as draw_character_rear: plane faces the driver (edge-on /
        # from behind). Hands grip the rim; the screen-right hand may let go (drive_free_r).
        steer = st.get("steer", 0.0)
        wcx, wcy, wrx, wry, grip_xy = _wheel_pov_layout(hip_x, hip_y, steer, offset_x=0.0, offset_y=-13.0 + bob * 0.3)
        (wim, wpv), _ = _wheel_pov_sprite(kk, steer)
        if SHOW_STEERING_WHEEL:
            _paste_rot(frame, wim, wpv, 0, S(wcx, wcy))
            grip = [(gx_ - hip_x, gy_ - (hip_y + 34.0)) for gx_, gy_ in grip_xy]
        else:
            # t854u: both arms reach forward, hands close together in front of the chest
            sway = 0.08 * steer
            grip = [(6.0 + sway, -52.0), (-6.0 + sway, -52.0)]
        if st.get("drive_free_r"):
            hands = (hands[0], grip[1])
        else:
            hands = (grip[0], grip[1])
            hk = ("fist", "fist")
    nx, ny = T(0, neck_y)
    head_tilt = st.get("tilt", 0.0) + tilt_t * 0.6
    arm_draws = []
    for idx, s in ((0, 1), (1, -1)):
        sx, sy = T(s * sh_x, sh_y)
        tx0, ty0 = hands[idx]
        tx = tx0 + hip_x
        ty = ty0 + (hip_y + 34.0)
        # hand-to-head gestures (chin, mouth, forehead, scratch): the target is defined relative
        # to the head, so the hand stays glued to the face while the head nods/tilts/bobs and
        # when the character sits (no sliding or jitter against the face).
        hf = _smooth01((-55.0 - ty0) / 6.0) * _smooth01((sh_x + 2.0 - s * tx0) / 4.0)
        if hf > 0:
            rx, ry = tx0, ty0 + 68.0                       # offset from the standing neck point
            gx, gy = _rot(nx + rx, ny + head_dy + ry, head_tilt, nx, ny)
            tx, ty = tx + (gx - tx) * hf, ty + (gy - ty) * hf
        if walk and st.get("arm_free", (True, True))[idx]:
            th = w2 + (0 if s == 1 else math.pi)
            # arm swings opposite to the same-side leg, elbow bends on the forward swing
            swing = math.cos(th)
            tx += dirn * (6.0 if running else 3.2) * swing
            ty -= (4.0 if running else 1.8) * max(0.0, swing) + 0.6 * abs(math.sin(th))
        # foreshortening: a hand brought up to the face comes toward the camera, so the arm is
        # drawn shorter instead of folding into a tight "V" (keeps the arm straight-looking)
        d = math.hypot(tx - sx, ty - sy)
        f = 1.0 - hf * (1.0 - max(0.62, min(1.0, d / 18.5)))
        l1, l2 = round(L1 * f * 4) / 4, round(L2 * f * 4) / 4
        ew = st.get("elbow_w")
        (ex, ey), (hx, hy) = ik(sx, sy, tx, ty, l1, l2, s, None if ew is None else ew[idx])
        # arm in front of the head when the hand is raised on the inner side of the shoulder
        # (forearm/hand over the face or hijab instead of the forearm vanishing behind it)
        af = st.get("arm_front")
        front = af[idx] if af is not None else (ty0 < -60.0 and s * tx0 < sh_x - 1.0)
        arm_draws.append((sx, sy, ex, ey, hx, hy, hk[idx], l1, l2, front))

    def _draw_arm(a):
        sx, sy, ex, ey, hx, hy, _, l1, l2, _f = a
        up = arm_seg_sprite(cid, kk, "upper", l1)
        fo = arm_seg_sprite(cid, kk, "fore", l2)
        _paste_rot(frame, up[0], up[1], seg_angle(sx, sy, ex, ey), S(sx, sy))
        _paste_rot(frame, fo[0], fo[1], seg_angle(ex, ey, hx, hy), S(ex, ey))

    for a in arm_draws:
        if not a[9]:
            _draw_arm(a)

    hs = st.get("head_scale", 1.0) * ch.get("head_scale", 1.0)
    hk2 = round(kk * hs, 2) if abs(hs - 1.0) > 0.004 else kk
    hd = head_sprite(cid, hk2, st.get("expr", "normal"), int(st.get("mouth", 0)), int(st.get("blink", 0)),
                     q(st.get("look", 0.0)), turn_q)
    _paste_rot(frame, hd[0], hd[1], tilt, S(nx, ny + 1.5 + head_dy))
    for a in arm_draws:
        if a[9]:
            _draw_arm(a)

    box = st.get("box")
    if box:
        b = prop_sprite("box", kk)
        bdx, bdy = box if isinstance(box, tuple) else (0.0, 0.0)
        # the box rides on the hands (so lifts/offers/walk bob carry it)
        mx = (arm_draws[0][4] + arm_draws[1][4]) / 2
        my = (arm_draws[0][5] + arm_draws[1][5]) / 2
        _paste_rot(frame, b[0], b[1], (arm_draws[1][5] - arm_draws[0][5]) * 1.2, S(mx + bdx, my + 9 + bdy))
    if st.get("act"):   # BT-49: activity tools (rod/line/bobber/fish, plate+spoon, broom, wok, gamepad) under the hands
        import drama_acts as _ACT
        _ACT.draw_tools(frame, st, arm_draws, S, kk, (hip_x, hip_y + 34.0))
    prop = st.get("prop")
    for i, (sx, sy, ex, ey, hx, hy, kind, _l1, _l2, _fr) in enumerate(arm_draws):
        if prop and i == 0:
            if prop.startswith("phone"):
                p = prop_sprite("phone", kk, 1 if prop == "phone_rec" else 0)
                _paste_rot(frame, p[0], p[1], 0, S(hx - 1.0, hy - 4.0))
            elif prop == "cup":
                p = prop_sprite("cup", kk)
                _paste_rot(frame, p[0], p[1], 0, S(hx - 0.5, hy - 1.5))
            elif prop == "eslilin":
                p = prop_sprite("eslilin", kk)
                _paste_rot(frame, p[0], p[1], 0, S(hx - 0.3, hy - 1.0))
            elif prop == "senter":
                p = prop_sprite("senter", kk)
                _paste_rot(frame, p[0], p[1], 0, S(hx, hy - 0.8))
            elif prop == "cat":
                p = prop_sprite("cat", kk)
                _paste_rot(frame, p[0], p[1], 0, S(hx - 0.5, hy - 2.0))
            elif str(prop).startswith("lib:"):   # BT-62: prop-library object in the hand (drama_props_auto)
                try:
                    import drama_props_auto as _PA
                    p = _PA.held_sprite(prop, ppu * float(st.get("scale", 1.0)))
                    _paste_rot(frame, p[0], p[1], 0, S(hx, hy - 1.0))
                except Exception:  # noqa  (a missing library file never breaks a render)
                    pass
        h = hand_sprite(cid, kk, kind)
        _paste_rot(frame, h[0], h[1], seg_angle(ex, ey, hx, hy), S(hx, hy))
    return {"head": S(nx, ny - 14 + head_dy), "hand_r": S(*arm_draws[0][4:6]), "mouth": S(nx, ny - 6 + head_dy)}
