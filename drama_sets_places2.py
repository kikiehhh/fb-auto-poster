"""BT-49 (t836u + owner follow-ups): more shooting spots in the same flat-vector style.

  CITY      : places Bayu (Pararel Story) can visit in the wider city (shared world with Komplek Diamond)
  NICOL     : Nicol's recurring spots (Komplek Diamond): lakes / fishing spots, his white MPV (3 interior views),
              pom bensin, warkop driver, pangkalan ojol, bandara, cuci mobil, bengkel mobil, rental PS, tol, Polres, KUA
Every set has a day and a night look (p.night). World space 1920x1080, ground/feet line ~860-1000 like the other sets.
Water sets keep open water to the right of x~1150 at feet height so a fishing bobber always lands IN the water.
"""
from __future__ import annotations

import math
import random

from drama_sets import INK, SETS, FONT_BOLD, shade
from drama_sets_komplek import _sky, _wires, _pavement, _tree, _lamp, _nameplate, _night, _fence

NEON = (110, 240, 200)


def _win(p, x0, y0, x1, y1, lit=None):
    n = _night(p)
    c = ((255, 226, 140) if lit is None or lit else (40, 50, 70)) if n else (170, 210, 230)
    p.rect(x0, y0, x1, y1, c, INK, 3)
    if not n:
        p.line([(x0 + 8, y1 - 8), (x0 + (x1 - x0) * 0.45, y0 + 8)], (230, 245, 252), 3)


def _sign(p, cx, cy, text, w, fill, ink=(255, 255, 255), size=34, lit=True):
    p.rect(cx - w / 2, cy - 34, cx + w / 2, cy + 34, fill, INK, 5, 12)
    col = ink
    if _night(p) and lit:
        p.rect(cx - w / 2 - 6, cy - 40, cx + w / 2 + 6, cy + 40, None, shade(fill, 1.4), 3, 14)
    p.text(cx, cy, text, size, col)


def _ground(p, y=860, c=(170, 160, 146)):
    _pavement(p, y, c, shade(c, 0.88))


def _grass(p, y=860, c=(118, 176, 92)):
    c = shade(c, 0.45) if _night(p) else c
    p.rect(0, y, 1920, 1080, c, None)
    p.line([(0, y), (1920, y)], INK, 4)
    rnd = random.Random(y)
    for _ in range(70):
        x, yy = rnd.uniform(0, 1920), rnd.uniform(y + 10, 1075)
        p.line([(x, yy), (x - 5, yy - 14)], shade(c, 0.8), 3)
        p.line([(x, yy), (x + 6, yy - 12)], shade(c, 0.8), 3)


def _road(p, y0=700, y1=1080, lanes=True):
    p.rect(0, y0, 1920, y1, (60, 60, 66) if _night(p) else (76, 76, 84), None)
    p.line([(0, y0), (1920, y0)], INK, 4)
    if lanes:
        ym = (y0 + y1) / 2
        for x in range(-40, 1960, 170):
            p.rect(x, ym - 7, x + 90, ym + 7, (250, 230, 140), None)


def _mpv(p, x, y, s=1.0, col=(246, 246, 248), flip=False):
    """Nicol's white MPV (side view), green 'OJOL' stripe, roof sign. (x, y) = rear-bottom corner (or front if flip)."""
    def X(v):
        return x - v * s if flip else x + v * s

    def Y(v):
        return y + v * s
    body = [(0, -40), (0, -150), (40, -160), (120, -250), (430, -255), (520, -165), (600, -150), (610, -60), (600, -40)]
    p.poly([(X(a), Y(b)) for a, b in body], col, INK, 5)
    glass = (60, 80, 110) if _night(p) else (150, 200, 230)
    p.poly([(X(a), Y(b)) for a, b in ((130, -240), (260, -242), (260, -165), (60, -162))], glass, INK, 3)
    p.poly([(X(a), Y(b)) for a, b in ((275, -242), (420, -244), (500, -168), (275, -165))], glass, INK, 3)
    p.line([(X(5), Y(-100)), (X(605), Y(-100))], NEON, int(10 * s) or 1)
    p.line([(X(268), Y(-160)), (X(268), Y(-45))], shade(col, 0.8), 3)
    p.rect(min(X(250), X(370)), Y(-285), max(X(250), X(370)), Y(-255), (40, 40, 44), INK, 3, 6)
    p.text((X(250) + X(370)) / 2, Y(-270), "OJOL", int(20 * s), NEON, font=FONT_BOLD)
    p.rect(min(X(560), X(605)), Y(-140), max(X(560), X(605)), Y(-118), (255, 236, 160) if _night(p) else (250, 240, 200), INK, 2)
    for wx in (120, 480):
        p.ell(X(wx), Y(-40), 50 * s, 50 * s, (30, 30, 34), INK, 4)
        p.ell(X(wx), Y(-40), 22 * s, 22 * s, (190, 190, 196), INK, 3)
    p.rect(min(X(150), X(220)), Y(-90), max(X(150), X(220)), Y(-76), (60, 60, 66), None)  # number plate-ish trim


def _people_dots(p, x0, x1, y, n=8, seed=1):
    rnd = random.Random(seed)
    for _ in range(n):
        x = rnd.uniform(x0, x1)
        c = rnd.choice([(220, 90, 80), (80, 120, 200), (240, 200, 80), (120, 180, 110), (200, 140, 200)])
        if _night(p):
            c = shade(c, 0.6)
        p.ell(x, y - 70, 14, 14, (200, 150, 110), INK, 2)
        p.rect(x - 16, y - 56, x + 16, y - 6, c, INK, 2, 6)


# ====================================================================== CITY (Bayu / Pararel)
def set_puskesmas(p):
    """Puskesmas Kenari Jaya: loket antrean, kursi tunggu, timbangan, poster cuci tangan."""
    _sky(p, 600); _wires(p); _tree(p, 1800, 860, 1.0, 4)
    p.rect(200, 330, 1700, 860, (246, 246, 240), INK, 5)
    p.rect(200, 300, 1700, 350, (60, 160, 110), INK, 4)
    _sign(p, 950, 250, "PUSKESMAS KENARI JAYA", 760, (60, 160, 110), size=36)
    p.rect(880, 600, 1040, 860, (170, 210, 230) if not _night(p) else (60, 80, 100), INK, 5)
    p.line([(960, 600), (960, 860)], INK, 3)
    for x in (300, 520, 1180, 1400):
        _win(p, x, 420, x + 160, 540)
    p.rect(1130, 610, 1290, 680, (230, 60, 60), INK, 3, 6); p.text(1210, 645, "+ UGD 24 JAM", 18, (255, 255, 255), font=FONT_BOLD)
    p.rect(300, 600, 700, 660, (250, 236, 170), INK, 3, 8); p.text(500, 630, "LOKET ANTREAN  No. 017", 20, (60, 40, 30), font=FONT_BOLD)
    for x in range(260, 800, 110):
        p.rect(x, 760, x + 90, 790, (70, 130, 200), INK, 3); p.rect(x + 8, 790, x + 16, 860, (90, 90, 96), None)
    p.rect(1420, 700, 1640, 780, (250, 250, 250), INK, 3, 6); p.text(1530, 740, "CUCI TANGAN!", 20, (40, 120, 180), font=FONT_BOLD)
    _ground(p)


def set_rumah_sakit(p):
    """RS Harapan Kota: lobi IGD, ambulans parkir, tanda H besar."""
    _sky(p, 560)
    p.rect(160, 160, 1760, 860, (236, 240, 246), INK, 5)
    for r in range(4):
        for c in range(9):
            _win(p, 220 + c * 170, 200 + r * 110, 330 + c * 170, 280 + r * 110, lit=(r + c) % 3 != 0)
    p.ell(1640, 120, 70, 70, (230, 60, 60), INK, 5); p.text(1640, 120, "H", 70, (255, 255, 255))
    _sign(p, 700, 120, "RS HARAPAN KOTA", 640, (40, 110, 180))
    p.rect(760, 660, 1160, 860, (200, 220, 230) if not _night(p) else (80, 100, 120), INK, 5)
    p.rect(700, 620, 1220, 666, (230, 60, 60), INK, 4); p.text(960, 643, "IGD  |  EMERGENCY", 26, (255, 255, 255), font=FONT_BOLD)
    # ambulance
    p.rect(1300, 690, 1700, 860, (252, 252, 252), INK, 5, 14); p.rect(1600, 720, 1700, 800, (150, 200, 230), INK, 3)
    p.rect(1380, 740, 1500, 770, (230, 60, 60), None); p.rect(1425, 715, 1455, 795, (230, 60, 60), None)
    p.rect(1450, 670, 1520, 690, (240, 60, 60) if not _night(p) else (255, 80, 80), INK, 3)
    for wx in (1380, 1620):
        p.ell(wx, 860, 36, 36, (30, 30, 34), INK, 4)
    _ground(p)


def set_mall(p):
    """Mall Galaxy Kota: atrium kaca, eskalator, toko HP, food court sign. (interior, tiles)"""
    p.rect(0, 0, 1920, 1080, (236, 230, 222) if not _night(p) else (200, 196, 190), None)
    p.rect(0, 0, 1920, 120, (250, 248, 244), INK, 0)
    for x in range(0, 1920, 160):
        p.ell(x + 80, 60, 40, 14, (255, 244, 200), None)
    shops = [("TOKO HP 2000", (230, 70, 80)), ("FASHION OKE", (80, 120, 210)), ("KOPI SENJA", (130, 90, 60)), ("GAME ZONE", (110, 60, 180))]
    for i, (t, c) in enumerate(shops):
        x = 40 + i * 470
        p.rect(x, 200, x + 440, 620, (250, 250, 250), INK, 4)
        p.rect(x, 200, x + 440, 260, c, INK, 4); p.text(x + 220, 230, t, 28, (255, 255, 255))
        p.rect(x + 30, 290, x + 410, 600, (200, 226, 236), INK, 3)
        for k in range(3):
            p.rect(x + 60 + k * 120, 470, x + 140 + k * 120, 600, shade(c, 1.2), INK, 2, 8)
    # escalator
    p.poly([(1400, 860), (1500, 860), (1880, 560), (1780, 560)], (180, 186, 196), INK, 4)
    p.line([(1400, 820), (1780, 520)], (60, 60, 70), 6)
    p.rect(560, 650, 1360, 700, (255, 200, 60), INK, 4, 10); p.text(960, 675, "MALL GALAXY KOTA  -  FOOD COURT LT. 3", 24, (60, 40, 30), font=FONT_BOLD)
    p.rect(0, 860, 1920, 1080, (226, 222, 214), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(-400, 2400, 240):
        p.line([(960 + (x - 960) * 0.3, 860), (x, 1080)], (200, 196, 188), 3)
    p.line([(0, 940), (1920, 940)], (200, 196, 188), 3)


def set_stasiun(p):
    """Stasiun Kota: peron, rel, KRL lewat, papan jadwal."""
    _sky(p, 520)
    p.poly([(0, 220), (1920, 220), (1920, 260), (0, 260)], (180, 70, 60), INK, 4)   # canopy
    for x in range(120, 1920, 360):
        p.rect(x, 260, x + 18, 760, (120, 120, 130), INK, 3)
    # train at the far track
    p.rect(-20, 420, 1940, 640, (236, 236, 240), INK, 5, 16)
    p.rect(-20, 560, 1940, 590, (230, 60, 60), None); p.rect(-20, 590, 1940, 604, (250, 200, 50), None)
    for x in range(30, 1900, 230):
        _win(p, x, 450, x + 170, 540)
    p.rect(0, 640, 1920, 700, (110, 100, 96), INK, 3)
    for x in range(0, 1920, 60):
        p.rect(x, 660, x + 30, 676, (90, 70, 50), None)
    p.line([(0, 655), (1920, 655)], (190, 190, 200), 5); p.line([(0, 690), (1920, 690)], (190, 190, 200), 5)
    p.rect(0, 700, 1920, 760, (250, 220, 80), INK, 4)   # yellow safety line edge
    p.rect(0, 760, 1920, 1080, (200, 196, 188), None)
    p.rect(700, 290, 1220, 380, (30, 30, 36), INK, 4, 8)
    p.text(960, 318, "STASIUN KOTA", 28, (255, 200, 60))
    p.text(960, 356, "KRL 17:05  >>  JALUR 2  (TERLAMBAT 10')", 18, (120, 255, 160), font=FONT_BOLD)
    p.rect(100, 860, 360, 900, (90, 130, 200), INK, 3); p.rect(1560, 860, 1820, 900, (90, 130, 200), INK, 3)


def set_pantai(p):
    """Pantai Pasir Kenari: laut, ombak, payung, gerobak kelapa muda."""
    n = _night(p)
    _sky(p, 520)
    sea = (40, 70, 120) if n else (60, 150, 210)
    p.rect(0, 520, 1920, 760, sea, None); p.line([(0, 520), (1920, 520)], shade(sea, 0.8), 3)
    for i, y in enumerate((570, 620, 680, 730)):
        for x in range(-100 + i * 60, 1920, 240):
            p.line([(x, y), (x + 40, y - 10), (x + 80, y)], (240, 250, 255), 4)
    p.ell(960, 520, 120, 40 if not n else 0.1, (255, 220, 140) if not n else sea, None)
    sand = (180, 160, 120) if n else (246, 220, 160)
    p.rect(0, 760, 1920, 1080, sand, None)
    p.poly([(0, 760), (300, 742), (700, 770), (1100, 748), (1500, 770), (1920, 750), (1920, 780), (0, 780)], (240, 250, 255) if not n else (150, 170, 200), None)
    for x, c in ((260, (230, 70, 70)), (1600, (60, 120, 210))):
        p.line([(x, 980), (x, 720)], (200, 200, 200), 6)
        p.poly([(x - 170, 760), (x, 660), (x + 170, 760)], c, INK, 4)
    p.rect(1100, 800, 1360, 930, (200, 150, 90), INK, 4); p.text(1230, 830, "ES KELAPA MUDA", 18, (255, 255, 255), font=FONT_BOLD)
    for k in range(3):
        p.ell(1160 + k * 70, 880, 26, 24, (110, 160, 70), INK, 3)
    p.ell(480, 1000, 60, 22, (230, 200, 140), INK, 3)   # sand castle
    p.rect(450, 950, 510, 1000, (230, 200, 140), INK, 3)


def set_alun_alun(p):
    """Alun-alun kota: beringin kembar, tugu, odong-odong, pedagang."""
    _sky(p, 600)
    p.rect(820, 260, 1100, 860, (230, 226, 210), INK, 5)
    p.poly([(800, 260), (960, 130), (1120, 260)], (200, 170, 90), INK, 5)
    p.text(960, 420, "TUGU", 40, (90, 70, 50)); p.text(960, 470, "KOTA", 40, (90, 70, 50))
    _tree(p, 380, 860, 2.0, 11); _tree(p, 1560, 860, 2.0, 12)
    # odong-odong
    p.rect(1240, 780, 1520, 880, (250, 120, 160), INK, 4, 14)
    for k in range(3):
        p.ell(1280 + k * 90, 760, 30, 30, (255, 220, 60), INK, 3)
    p.text(1380, 840, "ODONG2", 20, (255, 255, 255), font=FONT_BOLD)
    p.rect(120, 800, 300, 880, (240, 160, 70), INK, 4); p.text(210, 830, "CILOK", 20, (255, 255, 255), font=FONT_BOLD)
    _grass(p, 860)
    p.rect(0, 960, 1920, 1080, (186, 176, 160) if not _night(p) else (90, 86, 80), None)
    if _night(p):
        for x in range(60, 1920, 160):
            p.ell(x, 60, 8, 8, (255, 220, 120), None)


def set_kafe(p):
    """Kafe kekinian 'Ngopi Dulu': interior, neon, tanaman gantung, meja kayu, barista bar."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (90, 70, 60) if n else (214, 190, 160), None)
    for x in range(0, 1920, 120):
        p.rect(x, 0, x + 60, 600, shade((214, 190, 160) if not n else (90, 70, 60), 0.94), None)
    p.rect(360, 90, 1560, 200, (30, 30, 30), INK, 4, 20)
    p.text(960, 145, "NGOPI DULU", 70, (255, 120, 170) if n else (250, 236, 200))
    p.rect(180, 420, 1740, 700, (110, 76, 50), INK, 5)   # bar
    p.rect(160, 400, 1760, 440, (150, 110, 70), INK, 4)
    p.rect(1300, 300, 1500, 400, (200, 200, 210), INK, 4, 8); p.text(1400, 350, "ESPRESSO", 18, (60, 60, 70), font=FONT_BOLD)
    for i, x in enumerate(range(260, 1200, 150)):
        p.rect(x, 330, x + 60, 400, (240, 240, 230), INK, 3, 6)
    p.rect(1560, 230, 1820, 380, (40, 40, 40), INK, 4, 8)
    for i, t in enumerate(("KOPI SUSU 25K", "MATCHA 30K", "ROTI BAKAR 20K")):
        p.text(1690, 260 + i * 40, t, 16, (255, 255, 255), font=FONT_BOLD)
    for x in (120, 1800):
        p.line([(x, 0), (x, 220)], (60, 60, 60), 3); p.ell(x, 240, 50, 40, (80, 150, 80), INK, 3)
    p.rect(0, 860, 1920, 1080, (120, 90, 64) if not n else (70, 52, 40), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(0, 1920, 200):
        p.line([(x, 860), (x - 120, 1080)], (100, 74, 52), 3)
    p.rect(1500, 780, 1760, 800, (150, 110, 70), INK, 3); p.rect(1620, 800, 1640, 900, (80, 60, 40), None)


def set_minimarket(p):
    """Minimarket 'IndoMaju 24 Jam': etalase kaca, kasir, rak snack, ATM."""
    n = _night(p)
    _sky(p, 520)
    p.rect(120, 260, 1800, 860, (246, 246, 246), INK, 5)
    p.rect(120, 260, 1800, 360, (220, 40, 40), INK, 4)
    p.rect(120, 360, 1800, 390, (40, 80, 200), INK, 3); p.rect(120, 390, 1800, 410, (250, 210, 40), INK, 3)
    p.text(960, 310, "INDOMAJU  24 JAM", 56, (255, 255, 255))
    p.rect(200, 440, 1300, 820, (240, 250, 255) if not n else (255, 246, 210), INK, 4)
    for r in range(3):
        p.rect(240, 500 + r * 100, 1260, 512 + r * 100, (150, 150, 160), None)
        for x in range(250, 1250, 46):
            c = random.Random(x * 7 + r).choice([(230, 80, 80), (250, 200, 60), (80, 160, 220), (110, 190, 100)])
            p.rect(x, 455 + r * 100, x + 36, 500 + r * 100, c, INK, 1)
    p.rect(1360, 440, 1560, 860, (180, 220, 236) if not n else (220, 236, 240), INK, 4)  # door
    p.rect(1600, 520, 1760, 760, (60, 90, 160), INK, 4, 8); p.text(1680, 560, "ATM", 30, (255, 255, 255))
    p.rect(1630, 600, 1730, 660, (150, 220, 230), INK, 3)
    _ground(p, 860, (190, 186, 180))
    p.rect(300, 900, 520, 960, (60, 120, 70), INK, 3); p.text(410, 930, "PARKIR MOTOR", 16, (255, 255, 255), font=FONT_BOLD)


def set_sawah(p):
    """Sawah & kebun pinggir kota: padi, orang-orangan sawah, gubuk, pematang."""
    n = _night(p)
    _sky(p, 520)
    for i, (x, h) in enumerate(((0, 200), (500, 260), (1100, 220), (1500, 280))):
        p.poly([(x - 200, 520), (x + 300, 520 - h), (x + 800, 520)], (90, 140, 110) if not n else (40, 60, 70), INK, 3)
    rice = (130, 190, 80) if not n else (50, 80, 50)
    p.rect(0, 520, 1920, 1080, rice, None)
    for k, y in enumerate(range(560, 1080, 46)):
        p.line([(0, y), (1920, y)], shade(rice, 0.85), 3)
        for x in range(-20 + (k % 2) * 30, 1940, 60):
            p.line([(x, y), (x - 4, y - 22)], shade(rice, 1.15), 3); p.line([(x, y), (x + 6, y - 20)], shade(rice, 1.15), 3)
    p.poly([(700, 1080), (860, 520), (900, 520), (1060, 1080)], (170, 140, 100) if not n else (80, 66, 50), INK, 3)  # pematang
    p.rect(1380, 560, 1640, 720, (200, 160, 100), INK, 4); p.poly([(1350, 570), (1510, 470), (1670, 570)], (150, 110, 60), INK, 4)
    p.text(1510, 650, "GUBUK", 22, (90, 60, 40), font=FONT_BOLD)
    p.line([(420, 860), (420, 620)], (120, 86, 60), 6); p.line([(350, 680), (490, 680)], (120, 86, 60), 6)
    p.ell(420, 600, 30, 30, (250, 220, 160), INK, 3); p.poly([(370, 590), (420, 540), (470, 590)], (210, 180, 80), INK, 3)


def set_studio_podcast(p):
    """Studio podcast 'Ngobrol Kenari': meja, 2 mic arm, lampu ring, panel busa, papan ON AIR."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (40, 40, 52), None)
    for r in range(7):
        for c in range(16):
            col = (70, 60, 110) if (r + c) % 2 else (56, 50, 92)
            p.rect(c * 120, r * 100, c * 120 + 116, r * 100 + 96, col, None)
    p.rect(760, 60, 1160, 150, (200, 30, 40), INK, 5, 16); p.text(960, 105, "ON AIR", 54, (255, 240, 240))
    p.rect(420, 200, 1500, 320, (20, 20, 26), INK, 4, 12); p.text(960, 260, "NGOBROL KENARI  podcast", 46, NEON)
    for x in (200, 1720):
        p.ell(x, 420, 90, 90, None, (255, 250, 230), 14); p.line([(x, 510), (x, 860)], (90, 90, 96), 6)
    p.rect(300, 700, 1620, 760, (150, 100, 60), INK, 5)   # desk
    p.rect(340, 760, 380, 900, (90, 60, 40), None); p.rect(1540, 760, 1580, 900, (90, 60, 40), None)
    for x, dirn in ((640, 1), (1280, -1)):
        p.line([(x, 700), (x, 600), (x + dirn * 90, 540)], (60, 60, 66), 6)
        p.rect(x + dirn * 90 - 18, 490, x + dirn * 90 + 18, 560, (30, 30, 34), INK, 3, 10)
    p.rect(860, 660, 1060, 700, (30, 30, 36), INK, 3, 6)
    for k in range(5):
        p.rect(880 + k * 36, 668, 900 + k * 36, 692, (120, 255, 160) if k < 3 else (255, 200, 80), None)
    p.rect(0, 860, 1920, 1080, (60, 56, 70), None); p.line([(0, 860), (1920, 860)], INK, 4)
    p.ell(960, 980, 700, 70, (90, 60, 120), None)   # rug


def set_sekolah_sma(p):
    """SMA Negeri 3 Kota: gedung 2 lantai, lapangan upacara, tiang bendera, mading."""
    _sky(p, 560)
    p.rect(160, 260, 1760, 860, (246, 236, 200), INK, 5)
    p.rect(160, 540, 1760, 560, (190, 170, 130), INK, 3)
    for row, y in enumerate((310, 600)):
        for x in range(220, 1720, 190):
            _win(p, x, y, x + 130, y + 150, lit=(x // 190 + row) % 2 == 0)
    _sign(p, 960, 210, "SMA NEGERI 3 KOTA", 640, (40, 90, 160))
    p.rect(1840, 200, 1852, 860, (180, 180, 186), INK, 3)
    p.rect(1852, 210, 1916, 250, (230, 40, 40), INK, 3); p.rect(1852, 250, 1916, 290, (255, 255, 255), INK, 3)
    p.rect(60, 640, 150, 820, (200, 120, 70), INK, 3); p.text(105, 660, "MADING", 14, (255, 255, 255), font=FONT_BOLD)
    _ground(p, 860, (200, 190, 170))


def set_pasar_malam(p):
    """Pasar malam / alun-alun timur: bianglala, lampu warna-warni, kios jajanan."""
    _sky(p, 600)
    cx, cy, r = 1460, 400, 260
    p.ell(cx, cy, r, r, None, (200, 200, 210), 8)
    for k in range(10):
        a = 2 * math.pi * k / 10
        p.line([(cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a))], (200, 200, 210), 4)
        col = [(240, 80, 80), (250, 200, 60), (80, 160, 230), (120, 200, 110)][k % 4]
        p.rect(cx + r * math.cos(a) - 28, cy + r * math.sin(a), cx + r * math.cos(a) + 28, cy + r * math.sin(a) + 44, col, INK, 3, 6)
    p.line([(cx, cy), (cx - 160, 860)], (150, 150, 160), 8); p.line([(cx, cy), (cx + 160, 860)], (150, 150, 160), 8)
    for i, (t, c) in enumerate((("SOSIS BAKAR", (230, 90, 60)), ("ARUM MANIS", (240, 130, 190)), ("LEMPAR GELANG", (80, 120, 210)))):
        x = 60 + i * 340
        p.rect(x, 600, x + 300, 860, (250, 240, 220), INK, 4)
        p.poly([(x - 20, 600), (x + 150, 520), (x + 320, 600)], c, INK, 4)
        p.text(x + 150, 640, t, 20, (60, 40, 30), font=FONT_BOLD)
    for x in range(0, 1920, 60):
        p.ell(x + 30, 500 + 20 * math.sin(x / 90), 8, 8, [(255, 90, 90), (255, 220, 80), (110, 200, 255)][(x // 60) % 3], None)
    _ground(p, 860, (150, 140, 126))


CITY = {"puskesmas": set_puskesmas, "rumah_sakit": set_rumah_sakit, "mall": set_mall, "stasiun": set_stasiun,
        "pantai": set_pantai, "alun_alun": set_alun_alun, "kafe": set_kafe, "minimarket": set_minimarket,
        "sawah": set_sawah, "studio_podcast": set_studio_podcast, "sekolah_sma": set_sekolah_sma, "pasar_malam": set_pasar_malam}
CITY_ROOMS = {k: "outdoor" for k in CITY}
CITY_ROOMS.update({"mall": "indoor", "kafe": "indoor", "studio_podcast": "indoor"})


# ====================================================================== NICOL (Komplek Diamond)
def _water(p, y0=640, x0=0, x1=1920, y1=1080):
    n = _night(p)
    c = (36, 60, 96) if n else (90, 160, 200)
    p.rect(x0, y0, x1, y1, c, None)
    rnd = random.Random(int(y0 + x0))
    for _ in range(40):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0 + 10, y1 - 6)
        w = 30 + (y - y0) * 0.12
        p.line([(x - w, y), (x + w, y)], shade(c, 1.25), 3)
    if n:   # moon reflection
        for k in range(6):
            p.rect(1580 - 30 + k * 4, y0 + 20 + k * 40, 1580 + 30 - k * 4, y0 + 28 + k * 40, (230, 230, 200), None)


def _reeds(p, x, y, n=7, s=1.0, seed=3):
    rnd = random.Random(seed)
    for k in range(n):
        xx = x + rnd.uniform(-60, 60) * s
        h = rnd.uniform(110, 190) * s
        p.line([(xx, y), (xx + rnd.uniform(-14, 14), y - h)], (90, 130, 60) if not _night(p) else (40, 60, 40), 5)
        p.rect(xx - 6 * s + 0, y - h - 6, xx + 6 * s, y - h + 34 * s, (130, 90, 60), INK, 2, 6)


def _dock(p, x0=60, x1=1150, y=880):
    """Wooden dock (perspective planks) where characters stand; posts in the water."""
    wood = (170, 120, 76) if not _night(p) else (100, 72, 50)
    p.poly([(x0, y), (x1, y), (x1 + 40, 1080), (x0 - 80, 1080)], wood, INK, 4)
    for k in range(1, 7):
        yy = y + (1080 - y) * (k / 7) ** 1.15
        p.line([(x0 - 80 * k / 7, yy), (x1 + 40 * k / 7, yy)], shade(wood, 0.78), 3)
    for xx in (x0 + 40, x1 - 30):
        p.rect(xx - 14, y - 70, xx + 14, y + 10, shade(wood, 0.85), INK, 3)
    p.rect(x1 - 6, y - 10, x1 + 34, 1080, shade(wood, 0.7), INK, 3)


def _bucket(p, x, y):
    p.poly([(x - 34, y - 70), (x + 34, y - 70), (x + 26, y), (x - 26, y)], (60, 140, 210), INK, 3)
    p.line([(x - 30, y - 70), (x, y - 110), (x + 30, y - 70)], (90, 90, 96), 3)


def set_danau_diamond(p):
    """Danau Diamond: danau di belakang Komplek Diamond (10 menit dari Gang Kenari). Dermaga kayu kecil,
    ilalang/rumput gajah, bangku, ember pancing. Tempat favorit Nicol mancing dan ngelamun."""
    n = _night(p)
    _sky(p, 560)
    for x, h, c in ((-100, 220, (100, 150, 130)), (500, 300, (80, 130, 120)), (1200, 240, (96, 146, 126))):
        p.poly([(x - 200, 600), (x + 400, 600 - h), (x + 1000, 600)], c if not n else shade(c, 0.35), INK, 3)
    for x in range(1350, 1900, 120):   # Diamond rooftops far across the lake
        p.rect(x, 520, x + 90, 600, (110, 120, 170) if not n else (40, 44, 80), INK, 2)
        p.rect(x + 20, 540, x + 40, 560, (255, 226, 140) if n else (170, 205, 230), None)
    _water(p, 600)
    _reeds(p, 1360, 900, 6, 1.0, 5); _reeds(p, 1840, 1000, 7, 1.2, 9); _reeds(p, 40, 870, 5, 0.9, 2)
    _dock(p)
    _bucket(p, 220, 1000)
    p.rect(860, 800, 1060, 820, (130, 90, 60), INK, 3)  # bench on the dock
    for xx in (870, 1040):
        p.rect(xx, 820, xx + 12, 880, (110, 76, 50), None)
    p.rect(120, 640, 420, 700, (250, 246, 230), INK, 4, 10)
    p.text(270, 670, "DANAU DIAMOND", 26, (40, 80, 120), font=FONT_BOLD)
    p.rect(260, 700, 276, 880, (120, 86, 60), INK, 2)
    if n:
        p.ell(160, 820, 14, 14, (255, 236, 150), None)   # lantern on the dock post


def set_pemancingan(p):
    """Pemancingan Berbayar 'Mang Oleh': kolam beton, saung bambu, timbangan ikan, papan harga."""
    n = _night(p)
    _sky(p, 520); _tree(p, 1780, 640, 1.0, 21)
    p.rect(0, 520, 1920, 640, (120, 170, 100) if not n else (40, 60, 44), None)
    p.rect(1100, 360, 1560, 600, (200, 170, 110), INK, 4)   # saung
    p.poly([(1060, 380), (1330, 250), (1600, 380)], (150, 110, 60), INK, 4)
    p.text(1330, 440, "SAUNG", 24, (90, 60, 40), font=FONT_BOLD)
    _sign(p, 520, 450, "PEMANCINGAN MANG OLEH", 760, (40, 120, 90), size=32)
    p.text(520, 520, "Rp 25.000 / jam  |  ikan ditimbang  |  galatama tiap Minggu", 20, (40, 60, 40) if not n else (220, 236, 220), font=FONT_BOLD)
    # pond: concrete edge path on the left (characters), water right
    p.rect(1080, 640, 1920, 1080, (150, 146, 140), INK, 4)
    _water(p, 660, 1110, 1920, 1080)
    p.rect(0, 640, 1080, 1080, (176, 170, 160) if not n else (90, 86, 80), None)
    p.line([(0, 640), (1080, 640)], INK, 4); p.line([(1080, 640), (1080, 1080)], INK, 5)
    p.rect(1050, 640, 1110, 1080, (200, 196, 188), INK, 3)   # concrete lip
    for k in range(3):
        p.rect(700 + k * 120, 900, 780 + k * 120, 960, (60, 140, 210), INK, 3)   # stools
    p.rect(120, 760, 300, 880, (90, 90, 100), INK, 3); p.text(210, 790, "TIMBANGAN", 16, (255, 255, 255), font=FONT_BOLD)
    p.rect(150, 810, 270, 860, (240, 240, 240), INK, 2)


def set_sungai_mancing(p):
    """Sungai Cibening (spot mancing): tepian berumput + batu besar, sungai mengalir, jembatan bambu di jauh."""
    n = _night(p)
    _sky(p, 520)
    _tree(p, 160, 640, 1.4, 31); _tree(p, 520, 620, 1.1, 32)
    p.rect(0, 520, 1920, 640, (110, 160, 90) if not n else (36, 56, 40), None)
    p.line([(1150, 470), (1150, 540)], (130, 100, 60), 5); p.line([(1700, 470), (1700, 540)], (130, 100, 60), 5)
    p.line([(1150, 480), (1700, 480)], (160, 120, 70), 6); p.line([(1150, 520), (1700, 520)], (160, 120, 70), 6)
    # river curving bottom-right
    c = (60, 120, 150) if not n else (30, 50, 80)
    p.poly([(900, 560), (1920, 540), (1920, 1080), (1140, 1080), (1080, 820)], c, INK, 3)
    rnd = random.Random(4)
    for _ in range(30):
        x, y = rnd.uniform(1150, 1900), rnd.uniform(580, 1060)
        p.line([(x - 30, y), (x + 30, y + 4)], shade(c, 1.35), 3)
    _grass(p, 640)
    p.poly([(900, 560), (1920, 540), (1920, 1080), (1140, 1080), (1080, 820)], c, INK, 3)
    for _ in range(18):
        x, y = rnd.uniform(1160, 1900), rnd.uniform(640, 1060)
        p.line([(x - 40, y), (x + 40, y + 6)], shade(c, 1.35), 3)
    for x, y, r in ((1010, 960, 70), (1160, 900, 46), (300, 1000, 50)):
        p.ell(x, y, r * 1.3, r, (150, 146, 140) if not n else (80, 78, 76), INK, 4)
    p.rect(60, 860, 330, 910, (250, 246, 230), INK, 3, 8); p.text(195, 885, "SUNGAI CIBENING", 18, (40, 80, 120), font=FONT_BOLD)


def set_waduk(p):
    """Waduk Sukamaju: tanggul beton miring, pagar, rakit ikan (keramba), menara pintu air."""
    n = _night(p)
    _sky(p, 500)
    _water(p, 500, 0, 1920, 1080)
    for x in range(200, 900, 220):   # keramba / fish pens
        p.rect(x, 600, x + 160, 650, (170, 130, 80) if not n else (90, 70, 50), INK, 3)
        p.line([(x + 80, 600), (x + 80, 650)], INK, 2)
    p.rect(1500, 300, 1620, 640, (200, 196, 188), INK, 4); p.rect(1470, 280, 1650, 320, (150, 70, 60), INK, 4)
    p.text(1560, 260, "PINTU AIR", 20, (255, 255, 255) if n else (60, 40, 30), font=FONT_BOLD)
    # tanggul (embankment walkway) on the left, characters stand here
    p.poly([(0, 760), (1060, 760), (1160, 1080), (0, 1080)], (190, 186, 178) if not n else (96, 94, 90), INK, 4)
    p.line([(0, 800), (1072, 800)], (160, 156, 150), 3)
    for x in range(30, 1060, 90):
        p.rect(x, 700, x + 10, 760, (230, 230, 230), INK, 2)
    p.line([(0, 712), (1060, 712)], (230, 230, 230), 5); p.line([(0, 736), (1060, 736)], (230, 230, 230), 5)
    p.rect(280, 600, 640, 660, (250, 246, 230), INK, 4, 10); p.text(460, 630, "WADUK SUKAMAJU", 24, (40, 80, 120), font=FONT_BOLD)
    p.rect(450, 660, 466, 760, (120, 120, 130), None)


# ---------------------------------------------------------------- the white MPV, inside
def _scenery_strip(p, x0, y0, x1, y1):
    """Static fallback view through a car window (the renderer scrolls a live street over it)."""
    n = _night(p)
    p.rect(x0, y0, x1, y1, (40, 48, 80) if n else (170, 214, 240), None)
    for k, x in enumerate(range(int(x0), int(x1), 110)):
        h = 60 + (k * 37) % 90
        p.rect(x, y1 - h, x + 90, y1, (120, 120, 150) if not n else (50, 54, 84), None)


MPV_FRONT_WINDOWS = [(110, 120, 520, 470), (1400, 120, 1810, 470), (640, 150, 1280, 400)]
MPV_REAR_WINDSHIELD = [(200, 110, 1720, 560)]
MPV_DASH_WINDSHIELD = [(0, 0, 1920, 620)]


def set_mobil_depan(p):
    """Inside the MPV seen from the windshield: driver (screen-left, x~620) + front passenger (x~1300) seated;
    the dashboard foreground (drawn over the characters) hides everything below the chest.
    Side windows + rear glass show the street scrolling by."""
    n = _night(p)
    trim = (70, 70, 78) if not n else (40, 40, 46)
    p.rect(0, 0, 1920, 1080, (200, 196, 190) if not n else (70, 68, 72), None)
    for (a, b, c, d) in MPV_FRONT_WINDOWS:
        _scenery_strip(p, a, b, c, d)
        p.rect(a, b, c, d, None, trim, 14, 20)
    p.rect(0, 0, 1920, 90, (180, 176, 170) if not n else (60, 58, 62), INK, 3)   # roof lining
    p.ell(960, 50, 60, 18, (255, 240, 200) if n else (230, 226, 220), INK, 3)       # dome light
    for x in (620, 1300):   # seat backs + headrests behind the occupants
        p.rect(x - 200, 300, x + 200, 1080, (60, 64, 76), INK, 5, 40)
        p.rect(x - 110, 200, x + 110, 330, (70, 74, 86), INK, 4, 30)
    p.rect(940, 560, 980, 1080, (50, 50, 56), INK, 3)   # center console post


def draw_mpv_front_seats(frame, cam):
    """Seat backs + headrests, redrawn over the animated windows (behind the seated occupants)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(frame)
    cx, cy, z = cam
    def T(x, y):
        return (x - cx) * z + 960, (y - cy) * z + 540
    for x in (620, 1300):
        a, b = T(x - 200, 300), T(x + 200, 1080)
        d.rounded_rectangle([a, b], radius=40 * z, fill=(60, 64, 76), outline=INK, width=max(1, int(5 * z)))
        a, b = T(x - 110, 200), T(x + 110, 330)
        d.rounded_rectangle([a, b], radius=30 * z, fill=(70, 74, 86), outline=INK, width=max(1, int(4 * z)))


def draw_mpv_front_fg(frame, cam):
    """Dashboard + phone holder in front of the occupants (screen space, fixed camera). No steering wheel (t854u)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(frame)
    W, H = frame.size
    k = W / 1920.0
    def R(x0, y0, x1, y1, f, r=0, w=5):
        d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=r * k, fill=f, outline=INK, width=max(1, int(w * k)))
    R(-20, 880, 1940, 1100, (52, 54, 62), 40)
    R(-20, 860, 1940, 910, (70, 72, 82), 30)
    R(580, 800, 660, 880, (40, 40, 46), 20)
    R(900, 760, 1020, 900, (30, 30, 34), 10)                                             # phone holder with the ojol app (center)
    R(910, 770, 1010, 890, (40, 200, 120), 6, 3)
    d.text((960 * k, 820 * k), "ORDER", fill=(255, 255, 255), anchor="mm")
    R(1400, 930, 1700, 990, (90, 92, 100), 10, 3)                                        # glovebox line
    d.text((1550 * k, 960 * k), "OJOL", fill=NEON, anchor="mm")


def set_mobil_belakang(p):
    """Back-seat passenger view: camera on the rear bench looking forward. Driver (x~620) and front passenger
    (x~1300) are seen from behind (rig view='back'); the windshield shows the road coming toward the car."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (190, 186, 180) if not n else (60, 58, 64), None)
    for (a, b, c, d) in MPV_REAR_WINDSHIELD:
        _scenery_strip(p, a, b, c, d)
        p.rect(a, b, c, d, None, (60, 60, 66), 16, 30)
    p.rect(880, 100, 1040, 150, (30, 30, 34), INK, 3, 8)   # rear-view mirror
    p.rect(150, 560, 1770, 760, (52, 54, 62), INK, 5, 30)  # dashboard far
    p.rect(1150, 470, 1260, 560, (30, 30, 34), INK, 3, 8); p.rect(1160, 480, 1250, 550, (40, 200, 120), None)
    p.text(1205, 515, "ORDER", 14, (255, 255, 255), font=FONT_BOLD)
    p.rect(890, 560, 1030, 1080, (50, 50, 56), INK, 3)


def draw_mpv_rear_fg(frame, cam):
    from PIL import ImageDraw
    d = ImageDraw.Draw(frame)
    W, H = frame.size
    k = W / 1920.0
    for x0, x1 in ((330, 910), (1010, 1590)):   # front seat backs (lower part) in front of the camera
        d.rounded_rectangle([x0 * k, 860 * k, x1 * k, 1120 * k], radius=50 * k, fill=(60, 64, 76), outline=INK, width=int(5 * k))


def set_mobil_dashboard(p):
    """Dashboard POV (driver's eyes): windshield road ahead, phone holder with the ojol app (map + order card),
    no steering wheel (t854u). Hands are not drawn; this is a dash POV. No characters needed."""
    n = _night(p)
    sky = (30, 36, 70) if n else (160, 206, 240)
    p.rect(0, 0, 1920, 620, sky, None)
    p.poly([(0, 620), (820, 330), (1100, 330), (1920, 620)], (70, 70, 78), None)
    for k in range(6):
        y = 340 + k * 50
        w = 6 + k * 6
        p.rect(960 - w / 2, y, 960 + w / 2, y + 20 + k * 6, (250, 230, 140), None)
    for x, s in ((200, 1.0), (1700, 1.1)):
        _tree(p, x, 520, s, int(x))
    p.rect(-40, 560, 1960, 1100, (50, 52, 60), INK, 5)
    p.rect(-40, 540, 1960, 600, (64, 66, 76), INK, 4)
    # phone holder + app
    p.rect(1180, 620, 1560, 1060, (24, 24, 28), INK, 6, 30)
    p.rect(1200, 650, 1540, 1030, (236, 242, 236), None)
    p.rect(1200, 650, 1540, 720, (40, 180, 100), None); p.text(1370, 685, "OJOL DRIVER", 26, (255, 255, 255), font=FONT_BOLD)
    p.rect(1210, 730, 1530, 900, (210, 230, 210), None)
    p.line([(1230, 880), (1300, 800), (1400, 830), (1500, 750)], (40, 120, 220), 8)
    p.ell(1500, 750, 14, 14, (230, 60, 60), INK, 3)
    p.rect(1210, 910, 1530, 1020, (255, 255, 255), INK, 3, 12)
    p.text(1370, 940, "ORDER MASUK!", 24, (40, 160, 90), font=FONT_BOLD)
    p.text(1370, 980, "Bandara  |  Rp 87.000", 20, (60, 60, 60), font=FONT_BOLD)
    p.rect(700, 600, 1000, 680, (30, 30, 34), INK, 4, 10); p.text(850, 640, "62 km/j", 26, NEON, font=FONT_BOLD)


# ---------------------------------------------------------------- driver life
def set_pom_bensin(p):
    """SPBU 34.123: kanopi merah, dispenser, petugas, antrean mobil."""
    n = _night(p)
    _sky(p, 500)
    p.rect(100, 200, 1820, 290, (220, 40, 40), INK, 5)
    p.rect(100, 290, 1820, 316, (255, 255, 255), INK, 3)
    p.text(960, 245, "SPBU  34.123   |   PERTAMAX   PERTALITE   SOLAR", 34, (255, 255, 255))
    for x in (300, 1560):
        p.rect(x, 316, x + 50, 860, (230, 230, 230), INK, 4)
    for x in (620, 1160):
        p.rect(x, 560, x + 150, 860, (240, 240, 244), INK, 4, 10)
        p.rect(x + 20, 590, x + 130, 660, (30, 30, 34), INK, 3, 6)
        p.text(x + 75, 625, "Rp 10.000", 16, (120, 255, 160), font=FONT_BOLD)
        p.rect(x, 680, x + 150, 720, (220, 40, 40), None)
        p.line([(x + 150, 700), (x + 200, 760), (x + 190, 820)], INK, 6)
    p.rect(1560, 80, 1720, 200, (220, 40, 40), INK, 4, 10); p.text(1640, 140, "SPBU", 36, (255, 255, 255))
    if n:
        for x in range(200, 1800, 200):
            p.ell(x, 300, 30, 10, (255, 250, 220), None)
    _ground(p, 860, (190, 190, 186))


def set_warkop_pinggir(p):
    """Warkop pinggir jalan 'Warkop Mang Dul': terpal biru, bangku panjang, termos, sachet kopi bergelantungan,
    motor & mobil ojol parkir. Tempat driver ngumpul."""
    n = _night(p)
    _sky(p, 560); _wires(p)
    p.poly([(100, 380), (1500, 380), (1600, 470), (0, 470)], (50, 110, 200), INK, 4)   # blue tarp
    p.rect(160, 470, 1440, 860, (220, 200, 160) if not n else (110, 100, 80), INK, 4)
    for x in range(200, 1400, 40):
        p.rect(x, 480, x + 26, 540, [(230, 80, 80), (250, 200, 60), (90, 60, 40)][(x // 40) % 3], INK, 1)
    p.rect(300, 640, 1300, 700, (150, 100, 60), INK, 4)   # counter
    for x in (420, 560, 700):
        p.rect(x, 580, x + 60, 640, (230, 230, 240), INK, 3, 10)   # jars
    p.rect(900, 560, 980, 640, (200, 60, 60), INK, 3, 8)   # termos
    p.rect(260, 820, 1340, 850, (140, 96, 60), INK, 3)     # long bench
    _nameplate(p, 800, 420, "WARKOP MANG DUL", w=460)
    _mpv(p, 1500, 1000, 0.55)
    _ground(p)
    if n:
        p.ell(800, 470, 20, 20, (255, 236, 150), None)


def set_pangkalan_ojol(p):
    """Pangkalan driver ojol di bawah pohon ketapang: barisan motor & mobil, papan 'SHELTER DRIVER', charger umum."""
    _sky(p, 560)
    _tree(p, 420, 860, 2.2, 41)
    p.rect(900, 520, 1500, 600, (40, 180, 100), INK, 4, 10)
    p.text(1200, 560, "SHELTER DRIVER ONLINE", 30, (255, 255, 255))
    p.rect(940, 600, 960, 860, (90, 90, 96), None); p.rect(1440, 600, 1460, 860, (90, 90, 96), None)
    p.rect(1000, 660, 1100, 760, (60, 60, 70), INK, 3, 8); p.text(1050, 690, "CHARGE", 14, (255, 255, 255), font=FONT_BOLD)
    for x in (1050, 1080):
        p.line([(x, 760), (x + 10, 820)], (30, 30, 30), 3)
    for i, x in enumerate((60, 260)):   # motor-motor
        p.ell(x + 30, 960, 34, 34, (30, 30, 34), INK, 3); p.ell(x + 150, 960, 34, 34, (30, 30, 34), INK, 3)
        p.poly([(x + 20, 940), (x + 60, 900), (x + 150, 900), (x + 170, 940)], (40, 160, 90) if i else (40, 140, 200), INK, 3)
    _ground(p, 860, (176, 170, 160))
    _mpv(p, 1300, 1060, 0.7)


def set_bandara_dropoff(p):
    """Bandara Internasional drop-off zone: kanopi kaca, 'KEBERANGKATAN', troli, lampu jalur, pesawat lewat di langit."""
    n = _night(p)
    _sky(p, 460)
    p.poly([(1300, 120), (1500, 100), (1520, 110), (1320, 132)], (240, 240, 244), INK, 3)   # plane far
    p.poly([(1400, 100), (1440, 70), (1460, 72), (1440, 108)], (240, 240, 244), INK, 2)
    p.rect(0, 260, 1920, 700, (200, 220, 236) if not n else (60, 80, 110), INK, 4)
    for x in range(0, 1920, 160):
        p.line([(x, 260), (x, 700)], (150, 170, 190), 4)
    p.poly([(-40, 230), (1960, 230), (1960, 300), (-40, 300)], (230, 230, 236), INK, 4)
    _sign(p, 960, 360, "KEBERANGKATAN  /  DEPARTURE", 900, (30, 60, 120), size=36)
    p.rect(1500, 420, 1840, 520, (20, 20, 30), INK, 4, 8)
    p.text(1670, 450, "GA 403  JAKARTA  ON TIME", 16, (255, 220, 80), font=FONT_BOLD)
    p.text(1670, 490, "QZ 217  BALI   BOARDING", 16, (120, 255, 160), font=FONT_BOLD)
    p.rect(0, 700, 1920, 760, (220, 216, 206), INK, 3)     # curb
    p.rect(200, 620, 320, 700, (180, 180, 190), INK, 3); p.line([(200, 620), (180, 580)], INK, 4)  # troli
    _road(p, 760, 1080)
    p.rect(1000, 780, 1300, 820, (250, 230, 140), INK, 3); p.text(1150, 800, "DROP OFF 3 MENIT", 18, (60, 40, 30), font=FONT_BOLD)


def set_cuci_mobil(p):
    """Cuci Mobil 'Kinclong': selang, busa, kain lap, tanda Rp 35rb, mobil berbusa."""
    n = _night(p)
    _sky(p, 520)
    p.rect(120, 260, 1800, 860, (220, 236, 246) if not n else (60, 76, 96), INK, 5)
    p.rect(120, 260, 1800, 350, (40, 120, 220), INK, 4)
    p.text(960, 305, "CUCI MOBIL KINCLONG  |  Rp 35.000", 44, (255, 255, 255))
    _mpv(p, 520, 900, 1.15)
    rnd = random.Random(7)
    for _ in range(40):   # foam
        x, y = rnd.uniform(560, 1220), rnd.uniform(640, 820)
        r = rnd.uniform(14, 34)
        p.ell(x, y, r, r * 0.8, (255, 255, 255), (200, 220, 236), 2)
    p.line([(1500, 860), (1460, 700), (1380, 640)], (40, 160, 90), 8)   # hose
    p.rect(1520, 760, 1640, 860, (60, 140, 210), INK, 3)   # bucket
    p.rect(0, 860, 1920, 1080, (150, 170, 190) if not n else (60, 70, 86), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(100, 1900, 260):
        p.ell(x, 960, 120, 14, (190, 210, 230) if not n else (90, 110, 130), None)   # puddles


def set_bengkel_mobil(p):
    """Bengkel Mobil 'Jaya Motor': mobil di dongkrak, ban tumpuk, kunci-kunci di dinding, oli."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (170, 166, 160) if not n else (80, 78, 76), None)
    p.rect(0, 0, 1920, 120, (240, 180, 40), INK, 4); p.text(960, 60, "BENGKEL MOBIL JAYA MOTOR", 56, (40, 30, 20))
    p.rect(80, 180, 700, 520, (120, 110, 100), INK, 4)
    for i in range(12):
        x = 110 + (i % 6) * 100
        y = 220 + (i // 6) * 140
        p.line([(x, y), (x, y + 100)], (200, 200, 210), 8); p.ell(x, y, 16, 16, None, (200, 200, 210), 6)
    for k in range(4):
        p.ell(1700, 840 - k * 60, 120, 40, (30, 30, 34), INK, 4); p.ell(1700, 840 - k * 60, 50, 16, (80, 80, 86), None)
    p.rect(900, 760, 1300, 800, (200, 40, 40), INK, 4)    # lift
    p.rect(1080, 800, 1120, 860, (120, 120, 130), INK, 3)
    _mpv(p, 790, 770, 0.95)
    p.rect(300, 760, 420, 860, (40, 40, 46), INK, 3); p.text(360, 800, "OLI", 22, (240, 200, 40), font=FONT_BOLD)
    p.rect(0, 860, 1920, 1080, (120, 116, 110) if not n else (60, 58, 56), None); p.line([(0, 860), (1920, 860)], INK, 4)
    p.ell(700, 980, 140, 22, (60, 56, 50), None)   # oil stain


def set_rental_ps(p):
    """Rental PS & warnet 'Game Center 99': bilik TV, stik, sofa, papan harga per jam, poster turnamen."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (30, 30, 44), None)
    p.rect(0, 0, 1920, 110, (110, 60, 180), INK, 4); p.text(960, 56, "GAME CENTER 99  |  PS 3K/JAM  |  PC 5K/JAM", 44, NEON)
    for i, x in enumerate((90, 690, 1290)):
        p.rect(x, 200, x + 540, 560, (60, 60, 80), INK, 4)
        p.rect(x + 40, 230, x + 500, 500, (20, 20, 24), INK, 4)
        scr = [(60, 160, 90), (200, 80, 80), (60, 120, 220)][i]
        p.rect(x + 56, 246, x + 484, 484, scr, None)
        p.text(x + 270, 365, ["FOOTBALL 26", "FIGHT!", "RANKED"][i], 34, (255, 255, 255))
        p.rect(x + 200, 560, x + 340, 600, (40, 40, 48), INK, 3)   # console
    p.rect(1700, 620, 1880, 820, (230, 60, 120), INK, 4, 8); p.text(1790, 660, "TURNAMEN", 18, (255, 255, 255), font=FONT_BOLD)
    p.text(1790, 700, "MINGGU", 18, (255, 255, 255), font=FONT_BOLD)
    p.rect(80, 760, 1600, 860, (120, 50, 60), INK, 4, 20)    # long sofa
    p.rect(0, 860, 1920, 1080, (50, 50, 64), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(0, 1920, 120):
        p.line([(x, 860), (x - 60, 1080)], (60, 60, 76), 2)


def set_jalan_tol(p):
    """Jalan tol macet total: 3 lajur, mobil-mobil berderet, gerbang tol & papan 'MACET 5 KM' (Nicol terjebak)."""
    n = _night(p)
    _sky(p, 440)
    p.rect(0, 440, 1920, 520, (90, 140, 110) if not n else (36, 50, 44), None)
    p.rect(1300, 200, 1820, 300, (30, 120, 60), INK, 4, 8); p.text(1560, 250, "TOL KOTA  |  MACET 5 KM", 30, (255, 255, 255))
    p.rect(1300, 300, 1320, 520, (120, 120, 130), None); p.rect(1800, 300, 1820, 520, (120, 120, 130), None)
    _road(p, 520, 1080, lanes=False)
    for y in (680, 880):
        for x in range(0, 1920, 140):
            p.rect(x, y - 5, x + 70, y + 5, (240, 240, 240), None)
    rnd = random.Random(3)
    for y, s in ((600, 0.45), (780, 0.6)):
        for x in range(-100, 1920, int(360 * s / 0.45)):
            col = rnd.choice([(220, 60, 60), (60, 120, 210), (240, 240, 240), (60, 60, 64), (240, 200, 60)])
            p.rect(x, y - 120 * s, x + 300 * s, y, col, INK, 3, 20 * s)
            p.rect(x + 40 * s, y - 180 * s, x + 240 * s, y - 116 * s, shade(col, 0.9), INK, 3, 16 * s)
            p.ell(x + 60 * s, y, 26 * s, 26 * s, (30, 30, 34), INK, 2); p.ell(x + 240 * s, y, 26 * s, 26 * s, (30, 30, 34), INK, 2)
            p.ell(x + 6 * s, y - 70 * s, 10 * s, 8 * s, (255, 60, 60), None)   # brake lights
    p.rect(0, 1000, 1920, 1080, (200, 196, 188), INK, 3)   # shoulder / rest area strip


def set_polres_skck(p):
    """Polres Kota: loket SKCK, antrean, papan 'PELAYANAN SKCK', banner 'Polisi Sahabat Masyarakat'.
    Nicol (mantan preman) bikin SKCK di sini - momen gugup + tobat."""
    n = _night(p)
    p.rect(0, 0, 1920, 1080, (232, 226, 210) if not n else (120, 116, 108), None)
    p.rect(0, 0, 1920, 130, (90, 70, 40), INK, 4); p.text(960, 66, "POLRES KOTA  -  RUANG PELAYANAN", 50, (255, 220, 120))
    for i, x in enumerate((140, 620, 1100)):
        p.rect(x, 260, x + 400, 660, (250, 246, 236), INK, 4)
        p.rect(x, 260, x + 400, 320, (40, 60, 120), INK, 4)
        p.text(x + 200, 290, ["SKCK", "SIM", "PENGADUAN"][i], 30, (255, 255, 255))
        p.rect(x + 40, 360, x + 360, 560, (200, 226, 236), INK, 3)
        p.rect(x, 600, x + 400, 660, (160, 120, 70), INK, 4)
    p.rect(1560, 200, 1860, 600, (220, 40, 40), INK, 4)
    p.text(1710, 300, "POLISI", 30, (255, 255, 255)); p.text(1710, 350, "SAHABAT", 30, (255, 255, 255)); p.text(1710, 400, "MASYARAKAT", 26, (255, 255, 255))
    p.rect(160, 700, 520, 760, (30, 30, 34), INK, 3, 8); p.text(340, 730, "ANTREAN SKCK  A-031", 20, (255, 80, 80), font=FONT_BOLD)
    for x in range(620, 1500, 110):
        p.rect(x, 780, x + 90, 810, (60, 120, 200), INK, 3); p.rect(x + 8, 810, x + 16, 860, (90, 90, 96), None)
    p.rect(0, 860, 1920, 1080, (210, 204, 190) if not n else (100, 96, 90), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(-400, 2400, 240):
        p.line([(960 + (x - 960) * 0.3, 860), (x, 1080)], (190, 184, 170), 3)


def set_kua(p):
    """KUA Kecamatan: gedung putih-hijau, kubah kecil, papan 'KANTOR URUSAN AGAMA', bangku tunggu pengantin."""
    _sky(p, 560); _tree(p, 140, 860, 1.2, 51); _tree(p, 1790, 860, 1.2, 52)
    p.rect(300, 340, 1620, 860, (246, 246, 240), INK, 5)
    p.rect(300, 300, 1620, 360, (40, 140, 90), INK, 4)
    p.ell(960, 260, 90, 70, (40, 140, 90), INK, 4); p.line([(960, 190), (960, 150)], INK, 4); p.ell(960, 146, 10, 10, (250, 210, 60), INK, 2)
    _sign(p, 960, 420, "KANTOR URUSAN AGAMA  KEC. DIAMOND", 980, (40, 140, 90), size=30)
    for x in (380, 600, 1220, 1440):
        _win(p, x, 500, x + 140, 640)
    p.rect(860, 560, 1060, 860, (130, 90, 60), INK, 5)
    p.rect(380, 760, 700, 790, (150, 110, 70), INK, 3)
    p.rect(1240, 700, 1560, 760, (255, 246, 220), INK, 3, 8); p.text(1400, 730, "Pendaftaran Nikah", 20, (60, 90, 60), font=FONT_BOLD)
    _ground(p)


NICOL = {"danau_diamond": set_danau_diamond, "pemancingan": set_pemancingan, "sungai_mancing": set_sungai_mancing,
         "waduk": set_waduk, "mobil_depan": set_mobil_depan, "mobil_belakang": set_mobil_belakang,
         "mobil_dashboard": set_mobil_dashboard, "pom_bensin": set_pom_bensin, "warkop_pinggir": set_warkop_pinggir,
         "pangkalan_ojol": set_pangkalan_ojol, "bandara_dropoff": set_bandara_dropoff, "cuci_mobil": set_cuci_mobil,
         "bengkel_mobil": set_bengkel_mobil, "rental_ps": set_rental_ps, "jalan_tol": set_jalan_tol,
         "polres_skck": set_polres_skck, "kua": set_kua}
NICOL_ROOMS = {k: "outdoor" for k in NICOL}
NICOL_ROOMS.update({k: "indoor" for k in ("mobil_depan", "mobil_belakang", "mobil_dashboard", "bengkel_mobil", "rental_ps", "polres_skck")})

# fishing spots: where a bobber lands (world px) - always in open water right of the standing spots
WATER_SETS = {"danau_diamond", "pemancingan", "sungai_mancing", "waduk", "sungai"}
# car cabins: windows the renderer scrolls a live street through, + fixed-camera foreground (dashboard / seats)
CABINS = {
    "mobil_depan": dict(windows=MPV_FRONT_WINDOWS, motion="side", fg=draw_mpv_front_fg,
                        seats={"driver": 620, "front": 1300}, seated_y=1010),
    "mobil_belakang": dict(windows=MPV_REAR_WINDSHIELD, motion="ahead", fg=draw_mpv_rear_fg,
                           seats={"driver": 620, "front": 1300}, seated_y=1000, view="back"),
    "mobil_dashboard": dict(windows=[], motion="dash", fg=None, seats={}, seated_y=1000),
}

# short notes for the writer (mirrored in the world bibles)
NOTES = {
    "puskesmas": "Puskesmas Kenari Jaya: antre nomor 017, timbang badan, Bayu bikin konten 'sehat itu murah'; Bu Sumi gosip di kursi tunggu.",
    "rumah_sakit": "RS Harapan Kota: IGD, ambulans. Adegan panik/haru (jenguk teman, salah kamar).",
    "mall": "Mall Galaxy Kota: toko HP, eskalator, food court lt.3. Bu Ratna flexing, Bayu vlog 'review mall', Rara caper.",
    "stasiun": "Stasiun Kota: KRL telat, kejar kereta, perpisahan/penjemputan; Mas Joko nyasar ke sini.",
    "pantai": "Pantai Pasir Kenari: liburan kos, es kelapa muda, istana pasir, sunset konten Bayu.",
    "alun_alun": "Alun-alun kota: beringin kembar, odong-odong, cilok; jalan-jalan malam minggu.",
    "kafe": "Kafe 'Ngopi Dulu': kafe kekinian, WFC, kencan Dewi, Bayu numpang wifi, harga bikin kaget.",
    "minimarket": "Minimarket IndoMaju 24 jam: jajan tengah malam, ATM, parkir motor, kasir 'sekalian pulsanya?'.",
    "sawah": "Sawah pinggir kota: pematang, gubuk, orang-orangan sawah; konten 'healing' atau pulang kampung.",
    "studio_podcast": "Studio podcast 'Ngobrol Kenari': Bayu jadi bintang tamu/siaran; papan ON AIR menyala.",
    "sekolah_sma": "SMA Negeri 3 Kota: reuni, jemput adik, lomba 17-an, Tole nanti SMA di sini.",
    "pasar_malam": "Pasar malam: bianglala, arum manis, lempar gelang; malam minggu rame.",
    "danau_diamond": "Danau Diamond: danau di belakang Komplek Diamond. Dermaga kayu kecil, ilalang. Spot favorit Nicol MANCING + ngelamun (act: mancing).",
    "pemancingan": "Pemancingan berbayar Mang Oleh: Rp25rb/jam, ikan ditimbang; Nicol vs Reza adu strike, galatama Minggu (act: mancing).",
    "sungai_mancing": "Sungai Cibening: tepian berbatu, jembatan bambu; mancing santai pagi, Om Dedi kasih wejangan (act: mancing).",
    "waduk": "Waduk Sukamaju: tanggul + keramba; mancing malam, angin kencang, cerita horor driver (act: mancing).",
    "mobil_depan": "Dalam MPV putih Nicol, kamera dari kaca depan: Nicol nyetir (kiri) + penumpang depan (kanan), jalan bergerak di jendela.",
    "mobil_belakang": "Dalam MPV, kamera dari jok belakang (sudut penumpang): Nicol nyetir dilihat dari belakang, jalan mendekat di kaca depan.",
    "mobil_dashboard": "POV dashboard: HP di holder dengan aplikasi ojol (ORDER MASUK!), jalan di depan. Buat adegan dapet order.",
    "pom_bensin": "SPBU 34.123: isi bensin, 'mulai dari nol ya', antre, struk.",
    "warkop_pinggir": "Warkop Mang Dul pinggir jalan: tempat driver ngumpul, ngopi, curhat orderan sepi.",
    "pangkalan_ojol": "Shelter/pangkalan driver online di bawah pohon ketapang: nunggu order, ngecas HP, gosip aplikasi.",
    "bandara_dropoff": "Bandara drop-off: antar penumpang, 'drop off 3 menit', koper berat, penumpang buru-buru.",
    "cuci_mobil": "Cuci Mobil Kinclong Rp35rb: mobil berbusa, ngobrol sambil nunggu, Nicol bangga mobilnya kinclong.",
    "bengkel_mobil": "Bengkel Jaya Motor: mobil di lift, servis rutin, tagihan bikin pusing.",
    "rental_ps": "Game Center 99: rental PS + PC. Nicol mabar/turnamen lawan Reza Gaspol (act: main_game).",
    "jalan_tol": "Tol macet 5 km: Nicol terjebak, penumpang ngomel, momen ngelamun/refleksi.",
    "polres_skck": "Polres Kota, loket SKCK: Nicol (mantan preman) bikin SKCK buat syarat kerja - gugup, malu, tobat.",
    "kua": "KUA Kecamatan Diamond: urusan nikah/surat; bisa buat episode Nicol-Sarah atau teman nikah.",
}

ALL = dict(CITY)
ALL.update(NICOL)
SETS.update(ALL)
try:
    from drama_sets_komplek import ROOMS, LAMPS, HANGOUTS
    for k in ALL:
        ROOMS[k] = CITY_ROOMS.get(k) or NICOL_ROOMS.get(k, "outdoor")
        LAMPS[k] = (960, 200)
    HANGOUTS.update({
        "puskesmas": ["bayu", "sumi", "ningsih"], "rumah_sakit": ["bayu", "udin", "darmi"], "mall": ["bayu", "ratna", "rara"],
        "stasiun": ["bayu", "joko", "udin"], "pantai": ["bayu", "udin", "dewi", "tari"], "alun_alun": ["bayu", "tole", "asep"],
        "kafe": ["bayu", "dewi", "rara", "kevin"], "minimarket": ["bayu", "udin", "ucup"], "sawah": ["bayu", "wiryo"],
        "studio_podcast": ["bayu", "gondo"], "sekolah_sma": ["tole", "bayu"], "pasar_malam": ["bayu", "udin", "tole", "doni"],
        "danau_diamond": ["nicol", "udin", "dedi"], "pemancingan": ["nicol", "reza", "dedi"], "sungai_mancing": ["nicol", "dedi"],
        "waduk": ["nicol", "udin"], "mobil_depan": ["nicol"], "mobil_belakang": ["nicol"], "mobil_dashboard": ["nicol"],
        "pom_bensin": ["nicol"], "warkop_pinggir": ["nicol", "udin", "joko"], "pangkalan_ojol": ["nicol", "joko"],
        "bandara_dropoff": ["nicol"], "cuci_mobil": ["nicol", "sarah"], "bengkel_mobil": ["nicol", "suzuki"],
        "rental_ps": ["nicol", "reza", "udin"], "jalan_tol": ["nicol"], "polres_skck": ["nicol", "udin"], "kua": ["nicol", "sarah"]})
except Exception:   # noqa
    pass


# ---------------------------------------------------------------- city map (shared world: Gang Kenari + Komplek Diamond + kota)
def set_peta_kota(p):
    """Illustrated city map: Gang Kenari (Bayu, Pararel Story) + Komplek Diamond (Nicol) + every city spot,
    with Danau Diamond behind Komplek Diamond. Labels = set ids so writers can pick them."""
    p.rect(0, 0, 1920, 1080, (236, 230, 210), None)
    p.rect(0, 0, 1920, 96, (40, 70, 120), INK, 0)
    p.text(960, 40, "PETA KOTA  -  dunia Pararel Story & Komplek Diamond", 44, (255, 236, 120))
    p.text(960, 80, "id di bawah tiap nama = nama latar (set) untuk penulis  |  UTARA ^", 18, (255, 255, 255), font=FONT_BOLD)
    # roads
    for y in (330, 690):
        p.rect(0, y - 22, 1920, y + 22, (90, 90, 96), INK, 3)
        for x in range(0, 1920, 90):
            p.rect(x, y - 3, x + 45, y + 3, (250, 230, 140), None)
    p.rect(938, 96, 982, 1080, (90, 90, 96), INK, 3)
    p.rect(1880, 96, 1920, 1080, (120, 120, 128), INK, 2)
    p.text(1900, 560, "TOL", 18, (255, 255, 255), font=FONT_BOLD)

    def spot(x, y, w, h, fill, t, sid, ink=(30, 24, 22)):
        p.rect(x, y, x + w, y + h, fill, INK, 3, 10)
        p.text(x + w / 2, y + h / 2 - 9, t, 15 if len(t) < 16 else 12, ink, font=FONT_BOLD)
        p.text(x + w / 2, y + h / 2 + 11, sid, 11, (70, 60, 60), font=FONT_BOLD)

    # Gang Kenari block (west)
    p.rect(30, 120, 600, 300, (250, 232, 150), INK, 4, 14)
    p.text(315, 145, "KOMPLEK GANG KENARI (Bayu)", 18, (90, 50, 30), font=FONT_BOLD)
    for i, (t, s) in enumerate((("Kos Bu Darmi", "kos_teras"), ("Warung", "warung"), ("Pos Ronda", "pos_ronda"),
                                 ("Jalan Angkot", "jalan_angkot"), ("Gedung Tua", "gedung_tua"), ("lihat peta", "komplek_map"))):
        spot(45 + (i % 3) * 182, 170 + (i // 3) * 62, 172, 54, (255, 246, 210), t, s)
    # Komplek Diamond block (east of Kenari)
    p.rect(620, 120, 920, 300, (190, 180, 235), INK, 4, 14)
    p.text(770, 145, "KOMPLEK DIAMOND (Nicol)", 16, (60, 50, 120), font=FONT_BOLD)
    spot(635, 170, 135, 54, (230, 226, 250), "Rumah A-7", "rumah_nicol_baru"); spot(775, 170, 135, 54, (230, 226, 250), "Pos Batas", "pos_perbatasan")
    spot(635, 232, 135, 54, (230, 226, 250), "Warnet", "warnet_cyber"); spot(775, 232, 135, 54, (230, 226, 250), "lihat peta", "diamond_map")
    # lakes & fishing (north-east)
    p.ell(1230, 210, 230, 92, (120, 180, 220), INK, 4)
    p.text(1230, 196, "DANAU DIAMOND", 20, (20, 60, 100), font=FONT_BOLD); p.text(1230, 222, "danau_diamond  (spot mancing Nicol)", 12, (20, 60, 100), font=FONT_BOLD)
    p.rect(1090, 280, 1140, 300, (170, 120, 76), INK, 2)   # dock
    spot(1480, 120, 190, 70, (150, 200, 236), "Pemancingan", "pemancingan")
    spot(1680, 120, 190, 70, (150, 200, 236), "Waduk", "waduk")
    spot(1480, 200, 190, 70, (150, 200, 236), "Sungai Cibening", "sungai_mancing")
    spot(1680, 200, 190, 70, (230, 200, 160), "KUA", "kua")
    # middle band: city places (Bayu)
    city = [("Pasar Kenari", "pasar"), ("Kampus", "kampus"), ("Kelurahan", "kelurahan"), ("Taman Kota", "taman"),
            ("Puskesmas", "puskesmas"), ("RS Harapan", "rumah_sakit"), ("Mall Galaxy", "mall"), ("Stasiun", "stasiun"),
            ("Alun-alun", "alun_alun"), ("Kafe Ngopi Dulu", "kafe"), ("Minimarket", "minimarket"), ("Studio Podcast", "studio_podcast"),
            ("SMA Negeri 3", "sekolah_sma"), ("Pasar Malam", "pasar_malam")]
    for i, (t, s) in enumerate(city):
        x = 30 + (i % 7) * 268 + (40 if (i % 7) >= 4 else 0)
        y = 375 + (i // 7) * 120
        spot(min(x, 1640), y, 220, 92, (246, 236, 206), t, s)
    # south band: driver life (Nicol) + far places
    nic = [("SPBU", "pom_bensin"), ("Warkop Mang Dul", "warkop_pinggir"), ("Shelter Ojol", "pangkalan_ojol"), ("Cuci Mobil", "cuci_mobil"),
           ("Bengkel Jaya", "bengkel_mobil"), ("Game Center 99", "rental_ps"), ("Polres (SKCK)", "polres_skck"),
           ("Bandara", "bandara_dropoff"), ("Tol Kota", "jalan_tol"), ("Pantai", "pantai"), ("Sawah", "sawah")]
    for i, (t, s) in enumerate(nic):
        x = 30 + (i % 6) * 305 + (40 if (i % 6) >= 3 else 0)
        y = 735 + (i // 6) * 112
        spot(min(x, 1590), y, 250, 90, (214, 236, 214) if i < 8 else (236, 226, 200), t, s)
    p.rect(30, 965, 1870, 1060, (250, 246, 236), INK, 3, 12)
    p.text(950, 990, "Mobil MPV putih Nicol: mobil_depan (kamera dari kaca depan)  |  mobil_belakang (jok penumpang)  |  mobil_dashboard (HP + aplikasi ojol)", 15, (40, 40, 70), font=FONT_BOLD)
    p.text(950, 1030, "Bayu boleh ke semua tempat kota; Nicol & Bayu ketemu di pos perbatasan / warung / angkringan. Danau 10 menit jalan kaki dari Gang Kenari.", 15, (40, 40, 70), font=FONT_BOLD)


SETS["peta_kota"] = set_peta_kota
try:
    ROOMS["peta_kota"] = "indoor"
    LAMPS["peta_kota"] = (960, 200)
except Exception:   # noqa
    pass

try:   # BT-56: vehicle interiors (sedan / pickup / KRL / eksekutif / pesawat) register themselves as sets + cabins
    import drama_vehicle_interiors  # noqa: F401
except Exception:   # noqa
    pass

try:   # t859u: RS Harapan Kota interiors, pos perbatasan, Warkop Mbak Tari
    import drama_sets_rs  # noqa: F401
except Exception:   # noqa
    pass
