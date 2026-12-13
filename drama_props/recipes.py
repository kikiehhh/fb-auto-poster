"""BT-62 procedural prop recipes in the films' flat-vector set style (same INK, same stroke widths,
same muted palette as drama_sets*.py). Coordinates are WORLD px (1920x1080 plate units) with the
origin at the prop's anchor point: x=0 is the centre, y=0 the floor/contact line, y<0 is up.

Every recipe is `fn(p, rnd)` drawing on a PropPainter; `RECIPES[slug] = (fn, (w, h))` gives the
bounding box (world px) that the painter allocates. Variants come from `rnd` (seeded per name) so
"kursi kayu jati" and "kursi kayu mahoni" are different but stable."""
from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageFilter

INK = (38, 28, 30)
SS = 3          # supersample


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


WOODS = [(150, 104, 66), (126, 86, 56), (176, 126, 80), (110, 74, 52), (164, 112, 70)]


class PropPainter:
    """Transparent painter with the same API as drama_sets.P (rect/ell/poly/line), origin = anchor."""

    def __init__(self, w, h, res=1.5, pad=14):
        self.w, self.h, self.res, self.pad = w, h, res, pad
        self.k = res * SS
        self.W = int((w + 2 * pad) * self.k)
        self.H = int((h + 2 * pad) * self.k)
        self.im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def P(self, x, y):
        return ((x + self.w / 2 + self.pad) * self.k, (y + self.h + self.pad) * self.k)

    def _w(self, w):
        return max(1, int(round(w * self.k)))

    def rect(self, x0, y0, x1, y1, fill, ol=INK, w=4, r=0):
        a, b = self.P(min(x0, x1), min(y0, y1)), self.P(max(x0, x1), max(y0, y1))
        if r:
            self.d.rounded_rectangle([a, b], radius=r * self.k, fill=fill, outline=ol, width=self._w(w) if ol else 0)
        else:
            self.d.rectangle([a, b], fill=fill, outline=ol, width=self._w(w) if ol else 0)

    def ell(self, cx, cy, rx, ry, fill, ol=INK, w=4):
        a, b = self.P(cx - rx, cy - ry), self.P(cx + rx, cy + ry)
        self.d.ellipse([a, b], fill=fill, outline=ol, width=self._w(w) if ol else 0)

    def poly(self, pts, fill, ol=INK, w=4):
        self.d.polygon([self.P(x, y) for x, y in pts], fill=fill)
        if ol:
            self.line(list(pts) + [pts[0]], ol, w)

    def line(self, pts, fill, w=4):
        P_ = [self.P(x, y) for x, y in pts]
        ww = self._w(w)
        self.d.line(P_, fill=fill, width=ww, joint="curve")
        r = ww / 2
        for x, y in (P_[0], P_[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def word(self, txt, x, y, size, fill):
        from pathlib import Path as _P
        from PIL import ImageFont
        f = _P(__file__).resolve().parent.parent / "drama_assets" / "fonts" / "LuckiestGuy-Regular.ttf"
        font = ImageFont.truetype(str(f), int(size * self.k)) if f.exists() else ImageFont.load_default()
        self.d.text(self.P(x, y), txt, font=font, fill=fill, anchor="mm")

    def arc(self, cx, cy, rx, ry, a0, a1, fill, w=4):
        a, b = self.P(cx - rx, cy - ry), self.P(cx + rx, cy + ry)
        self.d.arc([a, b], a0, a1, fill=fill, width=self._w(w))

    def finish(self, outline=5.0):
        """Outer INK contour (like drama_rig.Cv.finish) then downsample. Returns (RGBA, anchor_px)."""
        im = self.im
        if outline > 0:
            # grow the silhouette by ~outline world px: blur + low threshold (MaxFilter is too slow here)
            a = im.getchannel("A").filter(ImageFilter.GaussianBlur(outline * self.k / 2.0))
            a = a.point(lambda v: 0 if v < 3 else (255 if v > 14 else int((v - 3) * 255 / 11)))
            base = Image.new("RGBA", im.size, INK + (0,))
            base.putalpha(a)
            base.alpha_composite(im)
            im = base
        out = im.resize((max(1, self.W // SS), max(1, self.H // SS)), Image.LANCZOS)
        bb = out.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox() or (0, 0, out.width, out.height)
        out = out.crop(bb)
        ax, ay = self.P(0, 0)
        return out, (ax / SS - bb[0], ay / SS - bb[1])


def _odd(v):
    v = max(3, int(v))
    return v if v % 2 else v + 1


# ------------------------------------------------------------------ furniture
def piano(p, rnd):
    body = rnd.choice([(58, 44, 48), (70, 46, 36), (44, 40, 52)])
    hi = shade(body, 1.35)
    p.rect(-225, -390, 225, -40, body, w=5)                       # cabinet
    p.rect(-240, -420, 240, -385, hi, w=5, r=6)                   # lid
    p.rect(-200, -360, 200, -235, shade(body, 1.18), w=3)         # front panel
    p.rect(-120, -345, 120, -300, (226, 214, 180), w=3)           # music sheet
    for i in range(6):
        p.line([(-105, -333 + i * 6), (105, -333 + i * 6)], (150, 130, 110), 1.5)
    p.rect(-255, -235, 255, -170, shade(body, 0.85), w=5)          # key bed
    for i in range(20):                                            # white keys
        x = -240 + i * 24
        p.rect(x, -228, x + 24, -182, (244, 240, 230), w=2)
    for i in range(20):                                            # black keys (2-3 pattern)
        if i % 7 in (2, 6):
            continue
        x = -240 + i * 24 + 16
        p.rect(x, -228, x + 14, -204, (28, 24, 26), ol=None)
    p.rect(-230, -170, -195, 0, body, w=4)                         # legs
    p.rect(195, -170, 230, 0, body, w=4)
    p.rect(-180, -150, 180, -40, shade(body, 0.92), w=3)          # lower panel
    for x in (-40, 0, 40):                                         # pedals
        p.rect(x - 10, -24, x + 10, -8, (214, 180, 90), w=2)
    if rnd.random() < 0.6:                                         # spooky dust + cobweb
        p.line([(140, -420), (240, -330)], (220, 220, 226), 2)
        p.line([(180, -420), (240, -380)], (220, 220, 226), 2)
        p.line([(200, -420), (215, -395), (240, -365)], (220, 220, 226), 1.5)


def kursi(p, rnd):
    wood = rnd.choice(WOODS)
    dk, lt = shade(wood, 0.78), shade(wood, 1.18)
    p.rect(-70, -330, -48, 0, dk, w=4)                             # back posts (rear legs)
    p.rect(48, -330, 70, 0, dk, w=4)
    for i, y in enumerate((-310, -265, -220)):                     # back slats
        p.rect(-60, y, 60, y + 22, lt if i == 0 else wood, w=3, r=4)
    p.poly([(-95, -165), (95, -165), (80, -135), (-80, -135)], lt, w=4)   # seat top (perspective)
    p.rect(-82, -140, 82, -118, wood, w=4)                         # seat front
    p.rect(-80, -118, -58, 0, wood, w=4)                           # front legs
    p.rect(58, -118, 80, 0, wood, w=4)
    p.line([(-66, -55), (66, -55)], dk, 7)                         # stretcher
    p.line([(-40, -300), (-20, -296)], shade(lt, 1.1), 3)          # wood grain highlight


def kursi_plastik(p, rnd):
    c = rnd.choice([(214, 64, 58), (56, 120, 200), (60, 160, 90), (236, 190, 60)])
    p.poly([(-75, -300), (75, -300), (85, -165), (-85, -165)], c, w=4)
    for x in (-40, 0, 40):
        p.rect(x - 8, -280, x + 8, -200, shade(c, 0.7), ol=None, r=6)
    p.poly([(-100, -170), (100, -170), (90, -128), (-90, -128)], shade(c, 1.12), w=4)
    p.poly([(-90, -130), (-70, -130), (-80, 0), (-100, 0)], c, w=4)
    p.poly([(70, -130), (90, -130), (100, 0), (80, 0)], c, w=4)


def meja(p, rnd):
    wood = rnd.choice(WOODS)
    p.poly([(-200, -270), (200, -270), (180, -240), (-180, -240)], shade(wood, 1.2), w=4)
    p.rect(-190, -245, 190, -215, wood, w=4)
    p.rect(-170, -215, 170, -185, shade(wood, 0.85), w=3)          # apron / drawer
    p.rect(-25, -210, 25, -192, shade(wood, 0.7), w=2)
    p.ell(0, -201, 5, 5, (214, 180, 90), w=1.5)
    for x in (-178, 152):
        p.rect(x, -215, x + 26, 0, shade(wood, 0.9), w=4)


def ranjang(p, rnd):
    wood = rnd.choice(WOODS)
    sheet = rnd.choice([(196, 214, 236), (236, 206, 206), (214, 230, 200)])
    p.rect(-290, -330, -250, 0, shade(wood, 0.85), w=4)            # head board
    p.rect(-290, -330, -170, -300, wood, w=4, r=8)
    p.rect(250, -200, 290, 0, shade(wood, 0.85), w=4)              # foot board
    p.rect(-260, -160, 260, -80, wood, w=4)                        # frame
    p.rect(-255, -215, 255, -158, sheet, w=4, r=18)                # mattress
    p.rect(-245, -250, -130, -205, (248, 246, 240), w=4, r=18)     # pillow
    p.poly([(-110, -212), (250, -212), (255, -150), (-100, -150)], shade(sheet, 0.9), w=3)   # blanket
    for x in (-270, 260):
        p.rect(x, -80, x + 14, 0, shade(wood, 0.7), w=3)


def ranjang_rs(p, rnd):
    metal = (196, 202, 210)
    p.line([(-280, -330), (-280, -110)], metal, 12); p.line([(-280, -330), (-280, -110)], INK, 3)
    p.rect(-290, -340, -250, -150, metal, w=4, r=6)
    p.rect(250, -260, 290, -150, metal, w=4, r=6)
    p.rect(-270, -170, 270, -135, (150, 160, 172), w=4)
    p.rect(-265, -215, 265, -168, (232, 238, 246), w=4, r=14)       # white mattress
    p.rect(-255, -245, -150, -205, (250, 250, 252), w=4, r=16)
    p.poly([(-120, -210), (265, -210), (268, -160), (-110, -160)], (150, 200, 214), w=3)   # green-blue blanket
    for x in (-215, 200):                                          # legs + wheels
        p.rect(x, -135, x + 14, -26, metal, w=3)
        p.ell(x + 7, -14, 14, 14, (60, 60, 66), w=3)
    p.line([(-200, -190), (-170, -190)], (120, 130, 140), 3)


def kursi_roda(p, rnd):
    seat = rnd.choice([(40, 46, 60), (70, 40, 40)])
    p.ell(-10, -120, 120, 120, None, w=9)                          # big wheel
    p.ell(-10, -120, 104, 104, None, ol=(150, 156, 166), w=4)
    for a in range(0, 180, 30):
        import math
        dx, dy = 100 * math.cos(math.radians(a)), 100 * math.sin(math.radians(a))
        p.line([(-10 - dx, -120 - dy), (-10 + dx, -120 + dy)], (170, 176, 186), 2)
    p.rect(-70, -330, -50, -120, (180, 186, 196), w=3)             # back post
    p.rect(-75, -320, -45, -190, seat, w=3, r=4)                   # back rest
    p.rect(-70, -200, 90, -175, seat, w=4, r=6)                    # seat
    p.line([(80, -175), (100, -40)], (180, 186, 196), 7)           # front post + footrest
    p.rect(90, -45, 140, -32, (90, 96, 106), w=3)
    p.ell(110, -16, 16, 16, (60, 60, 66), w=3)
    p.line([(-70, -330), (-110, -330)], (60, 60, 66), 9)           # handle


def tiang_infus(p, rnd):
    metal = (196, 202, 210)
    p.line([(0, -470), (0, -20)], metal, 9); p.line([(0, -470), (0, -20)], INK, 2)
    p.line([(-45, -460), (45, -460)], metal, 7)
    p.rect(14, -455, 60, -380, (226, 240, 248), w=3, r=10)         # IV bag
    p.rect(18, -420, 56, -384, (236, 248, 216), ol=None, r=8)
    p.line([(37, -380), (37, -300), (60, -250)], (200, 216, 230), 2.5)
    for dx in (-60, 0, 60):
        p.line([(0, -20), (dx, -6)], metal, 6)
        p.ell(dx, -6, 7, 7, (60, 60, 66), w=2)


def lemari(p, rnd):
    wood = rnd.choice(WOODS)
    p.rect(-170, -640, 170, -20, wood, w=5)
    p.rect(-185, -665, 185, -630, shade(wood, 1.15), w=5, r=4)
    p.line([(0, -620), (0, -40)], INK, 4)
    for x0 in (-150, 15):
        p.rect(x0, -600, x0 + 135, -340, shade(wood, 1.1), w=3)
        p.rect(x0, -320, x0 + 135, -60, shade(wood, 1.1), w=3)
    for x in (-18, 18):
        p.ell(x, -330, 7, 7, (220, 186, 90), w=2)
    p.rect(-160, -20, -130, 0, shade(wood, 0.7), w=3)
    p.rect(130, -20, 160, 0, shade(wood, 0.7), w=3)


def pintu(p, rnd):
    wood = rnd.choice(WOODS)
    p.rect(-140, -620, 140, 0, shade(wood, 0.65), w=5)            # frame
    p.rect(-115, -600, 115, 0, wood, w=4)                          # door leaf
    for y0 in (-575, -300):
        p.rect(-90, y0, 90, y0 + 230, shade(wood, 1.12), w=3)
    p.ell(85, -300, 11, 11, (220, 186, 90), w=3)


def lilin(p, rnd):
    p.ell(0, -8, 40, 10, (180, 170, 150), w=3)
    p.rect(-14, -90, 14, -8, (246, 240, 220), w=3)
    p.line([(0, -90), (0, -100)], INK, 2)
    p.ell(0, -114, 8, 16, (255, 200, 80), w=2)


# ------------------------------------------------------------------ kitchen / house
def panci(p, rnd):
    c = rnd.choice([(190, 196, 204), (214, 90, 60), (90, 130, 190)])
    p.rect(-70, -80, 70, -4, c, w=4, r=10)
    p.ell(0, -80, 72, 12, shade(c, 1.15), w=4)
    p.ell(0, -92, 20, 7, shade(c, 0.7), w=3)                        # lid knob
    for s in (-1, 1):                                               # side handles
        p.line([(s * 70, -60), (s * 94, -60)], (60, 56, 60), 9)
    p.line([(-45, -60), (-30, -20)], shade(c, 1.25), 3)


def kompor(p, rnd):
    p.rect(-110, -60, 110, 0, (214, 216, 222), w=4, r=6)
    p.rect(-110, -70, 110, -56, (60, 60, 66), w=3)
    for x in (-55, 55):
        p.ell(x, -70, 34, 8, (40, 40, 44), w=3)
        p.ell(x, -74, 22, 5, (90, 140, 230), ol=None)
    for x in (-60, 60):
        p.ell(x, -30, 12, 12, (60, 60, 66), w=2)


def galon(p, rnd):
    p.rect(-60, -140, 60, 0, (100, 170, 230), w=4, r=26)
    p.rect(-58, -110, 58, -60, (150, 200, 240), ol=None, r=10)
    p.rect(-22, -172, 22, -136, (60, 120, 200), w=4, r=6)
    p.line([(-40, -120), (-40, -30)], (220, 240, 255), 5)


def ember(p, rnd):
    c = rnd.choice([(60, 150, 220), (230, 80, 70), (240, 190, 60)])
    p.poly([(-62, -100), (62, -100), (48, 0), (-48, 0)], c, w=4)
    p.ell(0, -100, 62, 12, shade(c, 0.75), w=4)
    p.arc(0, -100, 60, 70, 180, 360, INK, 3)


def sapu(p, rnd):
    p.line([(-20, -360), (25, -90)], (170, 130, 80), 10); p.line([(-20, -360), (25, -90)], INK, 2)
    p.poly([(5, -100), (45, -100), (90, 0), (-30, 0)], (224, 196, 120), w=4)
    for x in (-15, 10, 35, 60):
        p.line([(x * 0.6 + 15, -95), (x, -4)], (170, 140, 80), 2)


def tv(p, rnd):
    p.rect(-150, -190, 150, -30, (40, 40, 48), w=5, r=8)
    p.rect(-135, -178, 135, -44, (70, 110, 150), w=3)
    p.line([(-120, -160), (-60, -100)], (140, 180, 210), 6)
    p.rect(-30, -30, 30, -12, (50, 50, 58), w=3)
    p.rect(-70, -14, 70, 0, (50, 50, 58), w=3, r=4)


def kipas(p, rnd):
    c = rnd.choice([(80, 150, 210), (230, 230, 236), (230, 120, 80)])
    p.line([(0, -230), (0, -12)], (90, 96, 106), 12); p.line([(0, -230), (0, -12)], INK, 2)
    p.ell(0, -10, 70, 12, (90, 96, 106), w=4)
    p.ell(0, -290, 80, 80, (236, 240, 246), w=4)
    for a in (0, 120, 240):
        import math
        x, y = 50 * math.cos(math.radians(a)), 50 * math.sin(math.radians(a))
        p.ell(x, -290 + y, 32, 22, c, w=3)
    p.ell(0, -290, 14, 14, shade(c, 0.7), w=3)
    for i in range(-3, 4):
        p.line([(i * 22, -366 + abs(i) * 4), (i * 22, -214 - abs(i) * 4)], (150, 156, 166), 1.5)


def gitar(p, rnd):
    body = rnd.choice([(196, 120, 50), (150, 70, 40), (60, 50, 60)])
    p.rect(-9, -300, 9, -150, (90, 60, 40), w=3)
    p.rect(-14, -330, 14, -296, (60, 40, 30), w=3, r=4)
    p.ell(0, -110, 62, 66, body, w=4)
    p.ell(0, -170, 46, 46, body, w=4)
    p.ell(0, -125, 50, 52, body, ol=None)
    p.ell(0, -140, 16, 16, (40, 30, 28), w=2)
    p.rect(-22, -80, 22, -70, (60, 40, 30), w=2)
    for dx in (-4, 0, 4):
        p.line([(dx, -320), (dx, -76)], (230, 226, 210), 1)


def cermin(p, rnd):
    wood = rnd.choice(WOODS)
    p.ell(0, -260, 95, 140, wood, w=5)
    p.ell(0, -260, 78, 122, (190, 214, 228), w=3)
    p.line([(-40, -320), (10, -360)], (236, 246, 252), 6)
    p.line([(-50, -280), (-20, -305)], (236, 246, 252), 4)
    p.rect(-14, -122, 14, -20, shade(wood, 0.8), w=3)
    p.rect(-70, -20, 70, 0, shade(wood, 0.8), w=3, r=4)


def kotak_peti(p, rnd):
    wood = rnd.choice(WOODS)
    p.rect(-120, -150, 120, 0, wood, w=5)
    p.rect(-130, -180, 130, -140, shade(wood, 1.15), w=5, r=8)
    for x in (-80, 80):
        p.rect(x - 8, -180, x + 8, 0, (110, 110, 118), w=2)
    p.rect(-16, -150, 16, -118, (220, 186, 90), w=3)


def sofa(p, rnd):
    c = rnd.choice([(170, 70, 60), (80, 110, 150), (120, 140, 80)])
    p.rect(-260, -260, 260, -120, shade(c, 0.9), w=5, r=30)
    p.rect(-230, -160, 230, -90, shade(c, 1.12), w=4, r=18)
    p.line([(0, -160), (0, -92)], INK, 3)
    for s in (-1, 1):
        p.rect(s * 260 - 40, -190, s * 260 + 40, -60, c, w=5, r=22)
    p.rect(-250, -70, 250, -30, shade(c, 0.75), w=4)
    for x in (-230, 210):
        p.rect(x, -30, x + 20, 0, (70, 50, 40), w=3)


RECIPES = {
    "piano": (piano, (520, 430)), "kursi": (kursi, (200, 340)), "kursi_plastik": (kursi_plastik, (210, 310)),
    "meja": (meja, (410, 280)), "ranjang": (ranjang, (590, 340)), "ranjang_rs": (ranjang_rs, (590, 350)),
    "kursi_roda": (kursi_roda, (280, 340)), "tiang_infus": (tiang_infus, (140, 480)), "lemari": (lemari, (380, 670)),
    "pintu": (pintu, (290, 630)), "lilin": (lilin, (90, 130)), "panci": (panci, (200, 100)),
    "kompor": (kompor, (230, 80)), "galon": (galon, (130, 180)), "ember": (ember, (130, 120)),
    "sapu": (sapu, (140, 370)), "tv": (tv, (310, 200)), "kipas": (kipas, (170, 380)), "gitar": (gitar, (140, 340)),
    "cermin": (cermin, (200, 410)), "peti": (kotak_peti, (270, 190)), "sofa": (sofa, (610, 270)),
}


def render(slug, seed_text="", res=1.5):
    """Draw recipe `slug` -> (RGBA image, anchor px in that image). Raises KeyError if no recipe."""
    fn, (w, h) = RECIPES[slug]
    rnd = random.Random(f"{slug}|{seed_text}")
    p = PropPainter(w, h, res=res)
    fn(p, rnd)
    return p.finish(outline=5.0)


# ------------------------------------------------------------------ t876u Nicol arcs + RS arc props
def pas_foto(p, rnd):
    for i, (dx, dy, a) in enumerate(((-18, -6, 0), (-6, -3, 0), (6, 0, 0))):
        p.rect(-40 + dx, -120 + dy, 40 + dx, dy, (250, 250, 248), w=3)
        p.rect(-34 + dx, -114 + dy, 34 + dx, -6 + dy, (206, 44, 44), ol=None)
        p.ell(dx, -72 + dy, 16, 19, (236, 196, 160), ol=None)               # face
        p.rect(-12 + dx, -94 + dy, 12 + dx, -84 + dy, (40, 34, 34), ol=None, r=4)   # hair
        p.poly([(-26 + dx, -6 + dy), (26 + dx, -6 + dy), (18 + dx, -40 + dy), (-18 + dx, -40 + dy)], (240, 240, 244), ol=None)
        p.line([(dx, -40 + dy), (dx, -10 + dy)], (40, 40, 60), 3)


def berkas_folder(p, rnd):
    c = rnd.choice([(236, 196, 80), (90, 150, 210), (220, 110, 80)])
    p.rect(-95, -150, 85, 0, shade(c, 0.85), w=4, r=4)
    p.rect(-80, -165, 80, -10, (250, 250, 246), w=3)                         # papers sticking out
    for y in range(-150, -40, 14):
        p.line([(-66, y), (60, y)], (150, 150, 160), 2)
    p.poly([(-95, -120), (95, -128), (95, 0), (-95, 0)], c, w=4)
    p.rect(-30, -78, 30, -56, (250, 250, 246), w=2)                          # label
    p.line([(-20, -67), (20, -67)], INK, 2)


def peta(p, rnd):
    pts = [(-120, -150), (-40, -165), (40, -150), (120, -165), (120, 0), (40, 15), (-40, 0), (-120, 15)]
    p.poly(pts, (236, 222, 178), w=4)
    for x in (-40, 40):
        p.line([(x, -165 if x < 0 else -150), (x, 15 if x < 0 else 0)], shade((236, 222, 178), 0.8), 3)
    p.line([(-100, -100), (-50, -60), (10, -90), (60, -40), (100, -70)], (200, 60, 60), 4)
    p.ell(-60, -30, 18, 12, (120, 180, 110), w=2)
    p.ell(60, -120, 22, 14, (120, 170, 220), w=2)
    p.line([(80, -40), (96, -24)], (200, 60, 60), 4); p.line([(96, -40), (80, -24)], (200, 60, 60), 4)


def amplop(p, rnd):
    c = rnd.choice([(244, 236, 214), (250, 250, 246), (236, 214, 170)])
    p.rect(-80, -100, 80, 0, c, w=4, r=3)
    p.line([(-80, -100), (0, -45), (80, -100)], INK, 3)
    p.line([(-80, 0), (-15, -50)], shade(c, 0.8), 2); p.line([(80, 0), (15, -50)], shade(c, 0.8), 2)
    p.rect(-60, -30, -10, -12, (90, 170, 100), w=2)                          # banknote peeking



def botol_minyak(p, rnd):
    p.rect(-34, -170, 34, 0, (244, 200, 60), w=4, r=12)                      # oil (yellow)
    p.rect(-20, -205, 20, -168, (250, 220, 120), w=3, r=5)
    p.rect(-24, -228, 24, -204, (230, 70, 50), w=3, r=4)                     # cap
    p.rect(-36, -120, 36, -60, (220, 60, 50), w=3)                           # label
    p.ell(0, -90, 14, 14, (250, 220, 80), w=2)
    p.line([(-20, -160), (-20, -20)], (255, 236, 170), 5)


def karung_beras(p, rnd):
    c = (238, 234, 222)
    p.poly([(-110, -230), (-80, -250), (80, -250), (110, -230), (125, -20), (100, 0), (-100, 0), (-125, -20)], c, w=5)
    p.line([(-80, -250), (-60, -275), (-20, -262), (20, -276), (60, -262), (80, -250)], c, 5)
    p.line([(-100, -238), (100, -238)], (200, 70, 60), 4)                    # stitching
    p.rect(-62, -170, 62, -90, (230, 220, 200), ol=(60, 130, 70), w=4, r=6)
    p.line([(-40, -146), (40, -146)], (60, 130, 70), 6)
    p.line([(-30, -120), (30, -120)], (200, 70, 60), 5)
    for y in (-60, -200):
        p.line([(-90, y), (90, y + 6)], shade(c, 0.85), 2)


def termos_jamu(p, rnd):
    c = rnd.choice([(220, 60, 60), (60, 140, 90)])
    p.rect(-40, -230, 40, -10, c, w=4, r=18)
    p.rect(-44, -250, 44, -222, shade(c, 0.7), w=4, r=8)                     # lid
    p.rect(-44, -14, 44, 0, shade(c, 0.7), w=3, r=4)
    for y in (-180, -140):
        p.ell(-10, y, 16, 10, (246, 220, 120), w=2)                          # flower print
    p.line([(40, -190), (62, -170), (62, -90), (40, -70)], (60, 60, 66), 6)  # handle
    p.rect(70, -70, 112, 0, (220, 236, 240), w=3)                            # glass of jamu
    p.rect(74, -50, 108, -4, (226, 160, 40), ol=None)


def rempeyek(p, rnd):
    import math
    p.rect(-75, -175, 75, 0, (236, 246, 250), w=4, r=14)                     # toples (clear jar)
    p.rect(-62, -198, 62, -170, (230, 70, 60), w=4, r=6)                      # red lid
    for j, (x, y) in enumerate(((-32, -30), (24, -48), (-14, -84), (30, -110), (-36, -128), (6, -150))):
        pts = []
        for k in range(10):                                                   # lacy, irregular flat cracker
            a_ = k / 10 * 2 * math.pi
            r = 30 + (9 if k % 2 else -4) + ((j * 7 + k * 5) % 6)
            pts.append((x + r * math.cos(a_), y + 0.45 * r * math.sin(a_)))
        p.poly(pts, (238, 200, 120), w=2)
        for (dx, dy) in ((-10, -2), (8, 3), (0, -6)):                         # peanuts
            p.ell(x + dx, y + dy, 6, 4, (150, 90, 50), w=1.5)
    p.rect(-48, -112, 48, -70, (250, 236, 170), w=2.5, r=4)                    # label
    p.word("PEYEK", 0, -91, 26, (200, 60, 50))


def nasi_uduk(p, rnd):
    p.poly([(-70, -10), (70, -10), (55, -70), (-55, -70)], (240, 236, 220), w=4)   # brown paper wrap
    p.poly([(-55, -70), (55, -70), (25, -100), (-25, -100)], (200, 160, 110), w=4)
    p.poly([(-90, 0), (90, 0), (70, -16), (-70, -16)], (110, 160, 80), w=3)
    p.line([(-40, -60), (40, -60)], (220, 60, 50), 3)                         # rubber band
    p.rect(-10, -100, 10, -60, (230, 60, 50), ol=None)


def gerobak(p, rnd):
    c = rnd.choice([(60, 130, 190), (200, 80, 60), (60, 150, 100)])
    p.rect(-230, -330, 230, -110, c, w=5)                                    # cart body
    p.rect(-230, -400, 230, -330, (240, 236, 226), w=4)                      # glass case
    for x in (-150, -50, 50, 150):
        p.line([(x, -400), (x, -330)], INK, 3)
    p.rect(-250, -470, 250, -400, (250, 214, 70), w=5, r=6)                   # roof
    p.rect(-200, -290, 200, -160, shade(c, 1.15), w=3)
    p.rect(-120, -260, 120, -190, (250, 250, 246), w=3)                       # sign panel
    p.line([(-90, -225), (90, -225)], (200, 60, 50), 8)
    p.line([(230, -150), (330, -170)], (110, 80, 60), 8)                     # push handle
    for x in (-150, 150):
        p.ell(x, -60, 55, 55, (60, 60, 66), w=5)
        p.ell(x, -60, 20, 20, (170, 176, 186), w=3)
    p.rect(-240, -110, 240, -95, shade(c, 0.7), w=3)


def genangan_oli(p, rnd):
    p.ell(0, -12, 150, 14, (40, 34, 30), ol=None)
    p.ell(-30, -14, 110, 10, (66, 58, 44), ol=None)
    p.ell(40, -16, 40, 4, (170, 160, 120), ol=None)                         # sheen
    p.ell(-60, -12, 20, 3, (140, 200, 180), ol=None)


def rantai_putus(p, rnd):
    import math
    for i in range(9):
        x, y = -170 + i * 22, -20 - 18 * math.sin(i * 0.6)
        p.ell(x, y, 13, 8, None, ol=(90, 92, 100), w=4)
    for i in range(5):
        x, y = 50 + i * 20, -10 - (i % 2) * 6
        p.ell(x, y, 13, 8, None, ol=(90, 92, 100), w=4)
    p.line([(38, -30), (30, -40)], (240, 200, 80), 3)                         # snap spark
    p.line([(42, -26), (50, -40)], (240, 200, 80), 3)


def helm_fullface(p, rnd):
    c = rnd.choice([(30, 150, 80), (40, 40, 48), (220, 220, 226)])
    # side view, facing right: round shell + chin bar + dark visor band + vents
    p.poly([(-95, -60), (-100, -130), (-70, -185), (-10, -205), (55, -190), (95, -140), (100, -80), (90, -20),
            (20, -8), (-60, -14), (-92, -30)], c, w=5)
    p.poly([(20, -150), (95, -140), (100, -80), (40, -78), (14, -100)], (40, 60, 90), w=4)   # visor
    p.line([(40, -135), (80, -128)], (160, 196, 230), 6)
    p.poly([(40, -70), (98, -70), (90, -20), (30, -14)], shade(c, 0.8), w=4)                  # chin bar
    for x in (60, 72):
        p.line([(x, -56), (x, -32)], INK, 2.5)
    p.ell(10, -112, 12, 12, shade(c, 0.7), w=3)                                               # visor pivot
    p.line([(-60, -170), (-10, -190)], shade(c, 1.25), 7)                                      # shine
    p.rect(-92, -32, -40, -14, (60, 60, 66), w=3, r=4)                                         # neck pad


def jaket_ojol(p, rnd):
    g = (30, 160, 80)
    p.poly([(-120, -260), (-40, -280), (40, -280), (120, -260), (160, -120), (120, -110), (110, -200),
            (100, 0), (-100, 0), (-110, -200), (-120, -110), (-160, -120)], g, w=5)
    p.poly([(-40, -280), (0, -240), (40, -280)], shade(g, 0.7), w=3)           # collar
    p.line([(0, -240), (0, 0)], INK, 3)                                       # zip
    p.rect(-90, -180, -20, -150, (250, 250, 246), w=2)                        # reflective stripe
    p.rect(20, -180, 90, -150, (250, 250, 246), w=2)
    p.line([(-160, -120), (-120, -110)], (20, 110, 60), 4)


RECIPES.update({
    "pas_foto": (pas_foto, (170, 150)), "berkas_folder": (berkas_folder, (210, 180)), "peta": (peta, (260, 200)),
    "amplop": (amplop, (180, 120)), "botol_minyak": (botol_minyak, (90, 240)), "karung_beras": (karung_beras, (270, 290)),
    "termos_jamu": (termos_jamu, (260, 260)), "rempeyek": (rempeyek, (170, 210)), "nasi_uduk": (nasi_uduk, (200, 110)),
    "gerobak": (gerobak, (620, 480)), "genangan_oli": (genangan_oli, (320, 40)), "rantai_putus": (rantai_putus, (420, 80)),
    "helm_fullface": (helm_fullface, (220, 220)), "jaket_ojol": (jaket_ojol, (340, 300)),
})
