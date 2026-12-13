"""t859u arc 'Rumah Sakit': the inside of RS Harapan Kota (the exterior is `rumah_sakit` in drama_sets_places2) plus the
pos perbatasan (Kenari | Diamond) and the permanent Warkop Mbak Tari. Same flat-vector style, 1920x1080 world, feet
line ~860-1000, day/night via p.night. The hospital sets are built to be SCARY at night: one dead or flickering tube,
long shadows, stains, an abandoned wheelchair/stretcher, cold blue light in the morgue.

  rs_lobi        lobi IGD / pendaftaran: kursi tunggu, jam mati 00:00, kursi roda kosong
  rs_lorong      lorong panjang (perspektif), pintu bernomor, brankar, papan arah KAMAR JENAZAH
  rs_bangsal     bangsal Mawar: 3 ranjang bertirai, tiang infus, monitor jantung, jendela bulan
  rs_kamar_mayat kamar jenazah: laci-laci baja, brankar berselimut dengan label jempol kaki, lampu biru
  rs_parkir      parkir belakang RS malam: ambulans tua, lampu tiang, portal, pintu darurat
  pos_perbatasan pos ronda RT 05 | pos satpam Diamond (dipindah dari drama_sets_diamond / bt47)
  warung_kopi    (dibungkus) Warkop gerobak yang sama + papan WARKOP MBAK TARI + kucing Tari (pemilik tetap)
"""
from __future__ import annotations

import random

from drama_sets import INK, SETS, FONT_BOLD, shade
from drama_sets_komplek import _sky, _wires, _pavement, _tree, _lamp, _night

TILE = (214, 220, 214)
WALL = (186, 212, 198)          # old hospital mint green
WALL_N = (70, 92, 86)


def _wall(p, y1=760):
    n = _night(p)
    p.rect(0, 0, 1920, y1, WALL_N if n else WALL, None)
    p.rect(0, y1 - 150, 1920, y1, shade(WALL_N if n else WALL, 0.86), None)       # darker dado
    p.line([(0, y1 - 150), (1920, y1 - 150)], shade(WALL, 0.6), 3)
    rnd = random.Random(y1)
    for _ in range(14):                                                           # damp stains / peeling paint
        x, y = rnd.uniform(40, 1880), rnd.uniform(60, y1 - 200)
        p.ell(x, y, rnd.uniform(18, 60), rnd.uniform(10, 34), shade(WALL_N if n else WALL, 0.9), None)


def _floor(p, y0=760):
    n = _night(p)
    c = (120, 128, 126) if n else TILE
    p.rect(0, y0, 1920, 1080, c, None)
    p.line([(0, y0), (1920, y0)], INK, 4)
    for x in range(-200, 2200, 120):                                              # tile seams
        p.line([(960 + (x - 960) * 0.55, y0), (x, 1080)], shade(c, 0.88), 2)
    for y in (800, 860, 940, 1030):
        p.line([(0, y), (1920, y)], shade(c, 0.88), 2)


def _tube(p, x, y, w=220, on=True):
    n = _night(p)
    p.rect(x - w / 2, y - 12, x + w / 2, y + 12, (250, 252, 240) if on else (110, 116, 112), INK, 3, 6)
    if n and on:
        p.ell(x, y + 40, w * 0.9, 60, None, (240, 255, 230), 2)


def _chair_row(p, x0, y, n=4, col=(70, 120, 170)):
    for i in range(n):
        x = x0 + i * 92
        p.rect(x, y - 70, x + 76, y - 10, col, INK, 3, 8)
        p.rect(x, y - 14, x + 76, y + 6, shade(col, 0.8), INK, 3, 4)
    p.rect(x0 - 6, y + 6, x0 + n * 92 - 10, y + 16, (150, 150, 156), INK, 3)
    for k in (x0 + 10, x0 + n * 92 - 30):
        p.rect(k, y + 16, k + 12, y + 70, (130, 130, 136), INK, 2)


def _wheelchair(p, x, y, s=1.0):
    p.ell(x, y - 50 * s, 50 * s, 50 * s, None, (40, 40, 44), 6)
    p.ell(x, y - 50 * s, 8 * s, 8 * s, (150, 150, 156), INK, 2)
    p.rect(x - 40 * s, y - 120 * s, x + 50 * s, y - 100 * s, (60, 90, 140), INK, 3, 4)
    p.rect(x - 46 * s, y - 210 * s, x - 30 * s, y - 100 * s, (60, 90, 140), INK, 3, 4)
    p.line([(x - 40 * s, y - 210 * s), (x - 70 * s, y - 218 * s)], (40, 40, 44), 5)
    p.ell(x + 60 * s, y - 8 * s, 12 * s, 12 * s, (40, 40, 44), INK, 2)


def _stretcher(p, x, y, w=380, body=False, tag=False):
    n = _night(p)
    p.rect(x, y - 120, x + w, y - 96, (200, 204, 210), INK, 3, 6)
    if body:   # a covered shape under a white sheet, one foot with a toe tag sticking out
        p.ell(x + w * 0.5, y - 128, w * 0.46, 30, (236, 236, 228) if not n else (196, 204, 210), INK, 3)
        p.ell(x + w * 0.12, y - 150, 36, 26, (236, 236, 228) if not n else (196, 204, 210), INK, 3)
        if tag:
            p.ell(x + w - 6, y - 118, 14, 10, (190, 200, 190), INK, 2)
            p.rect(x + w + 4, y - 112, x + w + 44, y - 92, (250, 246, 220), INK, 2, 3)
            p.line([(x + w + 4, y - 102), (x + w - 2, y - 114)], INK, 2)
    else:
        p.rect(x + 10, y - 132, x + w - 10, y - 118, (236, 236, 230), INK, 2, 6)
    for k in (x + 30, x + w - 30):
        p.line([(k, y - 96), (k, y - 20)], (120, 120, 126), 6)
        p.ell(k, y - 12, 14, 14, (40, 40, 44), INK, 2)


def _door(p, x, y0, y1, w, label, col=(150, 170, 180), ajar=False):
    n = _night(p)
    p.rect(x, y0, x + w, y1, shade(col, 0.55 if n else 1.0), INK, 4)
    p.rect(x + w * 0.3, y0 + 40, x + w * 0.7, y0 + 120, (40, 46, 52) if n else (180, 214, 230), INK, 3)
    if ajar:
        p.poly([(x + w, y0), (x + w + 30, y0 + 20), (x + w + 30, y1 - 10), (x + w, y1)], (14, 14, 18), INK, 3)
    p.rect(x + 10, y0 - 46, x + w - 10, y0 - 8, (250, 250, 244), INK, 3, 6)
    p.text(x + w / 2, y0 - 27, label, 22, (40, 50, 60), font=FONT_BOLD)


def _exit_sign(p, x, y, text="KELUAR", flicker=False):
    p.rect(x - 90, y - 26, x + 90, y + 26, (40, 170, 90) if not flicker else (30, 80, 50), INK, 3, 6)
    p.text(x, y, text, 24, (230, 255, 230), font=FONT_BOLD)


def set_rs_lobi(p):
    """Lobi IGD / pendaftaran RS Harapan Kota."""
    n = _night(p)
    _wall(p, 780)
    _floor(p, 780)
    p.rect(1120, 470, 1820, 790, (226, 220, 206) if not n else (110, 104, 96), INK, 5, 10)          # counter
    p.rect(1100, 450, 1840, 480, (180, 60, 60), INK, 4, 6)
    p.rect(1180, 300, 1760, 370, (40, 110, 180), INK, 4, 10)
    p.text(1470, 335, "PENDAFTARAN  |  INFORMASI", 32, (255, 255, 255), font=FONT_BOLD)
    p.rect(1260, 400, 1400, 450, (60, 64, 70), INK, 3, 4)                                          # old monitor
    p.rect(1270, 408, 1390, 442, (40, 60, 50) if n else (150, 210, 230), None)
    p.ell(760, 160, 70, 70, (250, 250, 246), INK, 5)                                                # stopped clock 00:00
    p.line([(760, 160), (760, 108)], INK, 5); p.line([(760, 160), (764, 118)], INK, 3)
    p.text(760, 250, "00:00", 26, (190, 40, 40) if n else (60, 60, 66), font=FONT_BOLD)
    _chair_row(p, 120, 860, 4); _chair_row(p, 620, 860, 3, (60, 140, 120))
    _wheelchair(p, 1000, 980, 0.9)
    p.rect(80, 230, 400, 420, (250, 246, 230), INK, 4, 8)
    p.text(240, 270, "JAM BESUK", 30, (160, 40, 40), font=FONT_BOLD)
    p.text(240, 325, "11.00 - 13.00", 26, (60, 60, 66)); p.text(240, 370, "17.00 - 19.00", 26, (60, 60, 66))
    p.rect(470, 260, 620, 420, (250, 250, 244), INK, 3, 6); p.text(545, 300, "DILARANG", 18, (190, 40, 40), font=FONT_BOLD)
    p.text(545, 330, "MEROKOK", 18, (190, 40, 40), font=FONT_BOLD); p.ell(545, 380, 26, 26, None, (190, 40, 40), 5)
    for x, on in ((300, True), (960, not n), (1500, True)):
        _tube(p, x, 40, 260, on)
    _exit_sign(p, 1780, 120, "IGD ->")


def set_rs_lorong(p):
    """Lorong panjang lantai 2: perspektif satu titik ke pintu ganda di ujung (gelap)."""
    n = _night(p)
    vx, vy = 960, 470
    wall = WALL_N if n else WALL
    p.rect(0, 0, 1920, 1080, shade(wall, 0.9), None)
    p.poly([(0, 0), (vx - 170, vy - 130), (vx - 170, vy + 110), (0, 1080)], wall, INK, 4)           # left wall
    p.poly([(1920, 0), (vx + 170, vy - 130), (vx + 170, vy + 110), (1920, 1080)], wall, INK, 4)      # right wall
    p.poly([(0, 0), (1920, 0), (vx + 170, vy - 130), (vx - 170, vy - 130)], (226, 230, 226) if not n else (60, 70, 68), INK, 4)
    fl = (120, 128, 126) if n else TILE
    p.poly([(0, 1080), (1920, 1080), (vx + 170, vy + 110), (vx - 170, vy + 110)], fl, INK, 4)
    for k in range(1, 9):                                                                              # floor seams
        t = k / 9
        y = vy + 110 + (1080 - vy - 110) * t * t
        x0 = (vx - 170) - (vx - 170) * t * t
        p.line([(x0, y), (1920 - x0, y)], shade(fl, 0.86), 2)
    p.rect(vx - 170, vy - 130, vx + 170, vy + 110, (10, 10, 14), INK, 4)                              # dark end (double door)
    p.line([(vx, vy - 130), (vx, vy + 110)], (60, 60, 66), 3)
    p.rect(vx - 60, vy - 112, vx - 20, vy - 60, (70, 120, 110) if n else (160, 200, 210), None)
    p.rect(vx + 20, vy - 112, vx + 60, vy - 60, (70, 120, 110) if n else (160, 200, 210), None)
    # doors on both walls (perspective trapezoids) with numbers
    for side in (-1, 1):
        for i, (a, b) in enumerate(((0.08, 0.24), (0.40, 0.52), (0.66, 0.74))):
            xa = vx + side * (960 - (960 - 170) * a) if side > 0 else vx - (960 - (960 - 170) * a)
            xb = vx + side * (960 - (960 - 170) * b) if side > 0 else vx - (960 - (960 - 170) * b)
            xa, xb = (960 + side * (960 - (790 * a))), (960 + side * (960 - (790 * b)))
            ta, tb = 1 - a, 1 - b
            p.poly([(xa, vy + 110 + 470 * ta * 0.98 - 20), (xa, vy - 130 - 360 * ta * 0.55),
                    (xb, vy - 130 - 360 * tb * 0.55), (xb, vy + 110 + 470 * tb * 0.98 - 20)],
                   shade((150, 170, 180), 0.55 if n else 1.0), INK, 3)
            num = ("20" + str(1 + i)) if side < 0 else ("21" + str(1 + i))
            p.text((xa + xb) / 2, vy - 130 - 360 * ((ta + tb) / 2) * 0.55 - 24, num, int(30 * ((ta + tb) / 2) + 12), (230, 230, 220) if n else (60, 60, 66), font=FONT_BOLD)
    for k, on in ((0.15, True), (0.45, False), (0.7, True)):                                          # ceiling tubes
        y = vy - 130 - (vy - 130) * (1 - k)
        w = 340 * (1 - k) + 60
        p.rect(960 - w / 2, y - 10, 960 + w / 2, y + 10, (250, 252, 240) if on else (90, 96, 92), INK, 3, 5)
    _stretcher(p, 1280, 1000, 420)                                                                     # empty stretcher on the right
    p.rect(120, 360, 470, 430, (250, 250, 244), INK, 4, 8)
    p.text(295, 395, "<- BANGSAL MAWAR", 28, (40, 90, 60), font=FONT_BOLD)
    p.rect(1450, 360, 1820, 430, (250, 250, 244), INK, 4, 8)
    p.text(1635, 395, "KAMAR JENAZAH ->", 28, (150, 30, 30), font=FONT_BOLD)
    if n:   # wet drag marks on the floor (the suster ngesot comes from here)
        p.poly([(880, 640), (900, 640), (790, 1080), (740, 1080)], (70, 34, 34), None)
        p.poly([(990, 640), (1006, 640), (1060, 1080), (1015, 1080)], (70, 34, 34), None)


def set_rs_bangsal(p):
    """Bangsal Mawar: tiga ranjang bertirai, infus, monitor jantung, jendela bulan."""
    n = _night(p)
    _wall(p, 790)
    _floor(p, 790)
    p.rect(760, 120, 1160, 420, (20, 30, 60) if n else (160, 210, 236), INK, 6)
    if n:
        p.ell(1060, 200, 46, 46, (250, 246, 210), None)
    p.line([(960, 120), (960, 420)], INK, 5); p.line([(760, 270), (1160, 270)], INK, 5)
    p.rect(30, 60, 1890, 80, (170, 170, 176), INK, 3)                                                  # curtain rail
    for x0, x1, drawn in ((40, 330, True), (640, 700, True), (1240, 1300, True), (1600, 1880, False)):
        if drawn:
            p.rect(x0, 80, x1, 760, (160, 200, 196) if not n else (70, 96, 96), INK, 3)
            for xx in range(int(x0) + 30, int(x1), 40):
                p.line([(xx, 84), (xx, 756)], shade((160, 200, 196), 0.8), 2)
    for i, x in enumerate((360, 960, 1520)):
        p.rect(x - 230, 700, x + 230, 760, (230, 230, 226) if not n else (150, 156, 160), INK, 4, 10)  # mattress
        p.rect(x - 240, 760, x + 240, 790, (170, 176, 184), INK, 4)
        p.rect(x - 250, 600, x - 220, 860, (170, 176, 184), INK, 3)                                     # headboard
        p.line([(x - 220, 860), (x - 220, 900)], INK, 4); p.line([(x + 220, 790), (x + 220, 900)], INK, 4)
        if i == 2:   # an occupied-looking bed: blanket lump
            p.ell(x, 700, 180, 34, (200, 150, 160) if not n else (110, 80, 90), INK, 3)
            p.ell(x - 170, 690, 40, 26, (240, 240, 236), INK, 3)
    p.line([(700, 860), (700, 380)], (150, 150, 156), 6)                                                # IV pole
    p.rect(670, 390, 730, 470, (220, 240, 250), INK, 3, 10); p.line([(700, 470), (680, 700)], (200, 220, 230), 2)
    p.rect(1210, 520, 1340, 620, (40, 44, 50), INK, 4, 8)                                               # heart monitor
    p.line([(1220, 580), (1250, 580), (1262, 545), (1278, 605), (1290, 580), (1330, 580)], (90, 255, 140), 3)
    p.rect(1260, 620, 1290, 860, (150, 150, 156), INK, 3)
    p.rect(60, 440, 260, 520, (250, 250, 244), INK, 3, 6); p.text(160, 480, "BANGSAL MAWAR", 18, (40, 90, 60), font=FONT_BOLD)
    _tube(p, 500, 30, 240, True); _tube(p, 1400, 30, 240, not n)


def set_rs_kamar_mayat(p):
    """Kamar jenazah: dinding laci baja, brankar berselimut + label jempol kaki, lampu biru dingin, saluran air."""
    n = _night(p)
    p.rect(0, 0, 1920, 820, (60, 80, 96) if n else (168, 188, 200), None)
    for r in range(3):                                                                                  # steel drawers
        for c in range(5):
            x, y = 80 + c * 230, 120 + r * 200
            p.rect(x, y, x + 210, y + 180, (150, 160, 168) if not n else (96, 110, 122), INK, 4, 6)
            p.rect(x + 70, y + 76, x + 140, y + 100, (210, 214, 220), INK, 3, 6)
            p.rect(x + 60, y + 20, x + 150, y + 50, (250, 246, 230), INK, 2, 4)
            p.text(x + 105, y + 35, f"{r * 5 + c + 1:02d}", 18, (60, 60, 66), font=FONT_BOLD)
    p.poly([(1230, 520), (1290, 520), (1290, 700), (1230, 700)], (10, 10, 14), INK, 3)                   # one drawer pulled out
    p.rect(1240, 120, 1880, 230, (250, 250, 244), INK, 4, 8)
    p.text(1560, 175, "KAMAR JENAZAH", 44, (150, 30, 30), font=FONT_BOLD)
    p.rect(1300, 250, 1820, 300, (250, 250, 244), INK, 3, 6)
    p.text(1560, 275, "DILARANG MASUK TANPA IZIN", 22, (60, 60, 66), font=FONT_BOLD)
    p.rect(0, 820, 1920, 1080, (96, 110, 118) if n else (184, 196, 200), None)
    p.line([(0, 820), (1920, 820)], INK, 4)
    p.ell(960, 960, 50, 16, (40, 44, 50), INK, 3)                                                       # floor drain
    _stretcher(p, 1320, 1010, 460, body=True, tag=True)
    p.rect(1300, 360, 1880, 380, (190, 200, 206), INK, 3)                                               # steel table edge
    for x in (300, 960, 1600):
        p.rect(x - 140, 20, x + 140, 44, (200, 240, 255) if (n and x != 960) else (90, 100, 110), INK, 3, 6)


def set_rs_parkir(p):
    """Parkir belakang RS (malam): pintu darurat, ambulans tua, lampu tiang, portal, garis parkir."""
    n = _night(p)
    _sky(p, 560)
    p.rect(0, 220, 1920, 860, (176, 184, 190) if not n else (60, 66, 76), INK, 5)
    for r in range(3):
        for c in range(10):
            lit = (r * 3 + c) % 7 == 0
            p.rect(60 + c * 186, 260 + r * 120, 160 + c * 186, 340 + r * 120,
                   ((255, 226, 140) if lit else (30, 36, 50)) if n else (170, 210, 230), INK, 3)
    p.rect(860, 600, 1060, 860, (80, 90, 100), INK, 5)                                                   # emergency door
    p.rect(870, 560, 1050, 600, (40, 170, 90), INK, 3, 6); p.text(960, 580, "PINTU DARURAT", 20, (230, 255, 230), font=FONT_BOLD)
    p.rect(0, 860, 1920, 1080, (70, 72, 78) if n else (120, 122, 128), None); p.line([(0, 860), (1920, 860)], INK, 4)
    for x in range(100, 1900, 300):
        p.line([(x, 880), (x - 60, 1080)], (240, 240, 230), 5)
    p.rect(120, 120, 520, 190, (40, 110, 180), INK, 4, 8); p.text(320, 155, "P  PARKIR BELAKANG", 30, (255, 255, 255), font=FONT_BOLD)
    # old ambulance, rusty
    p.rect(1260, 660, 1720, 860, (230, 228, 220), INK, 5, 14); p.rect(1610, 690, 1720, 780, (60, 80, 100) if n else (150, 200, 230), INK, 3)
    p.rect(1350, 720, 1480, 750, (190, 50, 50), None); p.rect(1400, 695, 1430, 775, (190, 50, 50), None)
    p.ell(1300, 740, 30, 20, (150, 100, 70), None)
    for wx in (1350, 1640):
        p.ell(wx, 860, 38, 38, (30, 30, 34), INK, 4)
    _lamp(p, 640, 860, n); _lamp(p, 1880, 860, n)
    p.rect(0, 800, 260, 820, (230, 60, 60), INK, 3)                                                       # portal bar
    _tree(p, 140, 860, 0.9, 59)


def set_pos_perbatasan(p):
    """POS PERBATASAN: pos ronda RT 05 (kiri) | pos satpam Diamond (kanan), garis batas di tengah. 'ADU NASIB'."""
    _sky(p, 620); _wires(p); _tree(p, 150, 860, 1.0, 5)
    p.rect(1560, 600, 1900, 860, (190, 190, 205), INK, 4); p.text(1730, 640, "DIAMOND ->", 28, (60, 50, 120), font=FONT_BOLD)
    _pavement(p)
    p.poly([(440, 470), (960, 380), (1480, 470)], (170, 60, 60), INK, 6)
    p.rect(480, 470, 1440, 860, (226, 214, 190), INK, 6)
    p.rect(520, 640, 1400, 700, (150, 100, 60), INK, 4)
    p.rect(560, 700, 640, 860, (130, 86, 50), INK, 3); p.rect(1280, 700, 1360, 860, (130, 86, 50), INK, 3)
    p.rect(520, 520, 880, 600, (250, 246, 230), INK, 4, 8); p.text(700, 560, "POS RONDA RT 05", 26, (80, 40, 30), font=FONT_BOLD)
    p.rect(1040, 520, 1400, 600, (250, 246, 230), INK, 4, 8); p.text(1220, 560, "SATPAM DIAMOND", 26, (30, 56, 110), font=FONT_BOLD)
    p.line([(960, 480), (960, 860)], INK, 4)
    p.rect(700, 600, 760, 640, (240, 240, 236), INK, 3, 6); p.rect(1160, 600, 1220, 640, (240, 240, 236), INK, 3, 6)
    p.ell(730, 612, 18, 6, (150, 90, 50), None); p.ell(1190, 612, 18, 6, (150, 90, 50), None)
    p.rect(870, 330, 1050, 380, (250, 246, 230), INK, 3, 8); p.text(960, 355, "ADU NASIB", 24, (150, 40, 40), font=FONT_BOLD)
    p.rect(1450, 560, 1500, 700, (30, 30, 36), INK, 3, 6); p.ell(1475, 540, 22, 22, (255, 220, 120) if _night(p) else (240, 236, 200), INK, 3)
    _lamp(p, 1500, 860, _night(p))
    p.rect(0, 930, 1920, 1080, (76, 76, 84), None); p.line([(0, 930), (1920, 930)], INK, 4)
    for x in range(40, 1900, 200):
        p.rect(x, 1000, x + 110, 1014, (250, 230, 140), None)


try:   # the plain gerobak warkop lives in drama_sets_extra; make sure it is registered before we wrap it
    import drama_sets_extra  # noqa: F401
except Exception:  # noqa
    pass
_BASE_WARKOP = SETS.get("warung_kopi")
if getattr(_BASE_WARKOP, "__name__", "") == "set_warung_kopi" and getattr(_BASE_WARKOP, "__module__", "") == __name__:
    _BASE_WARKOP = getattr(_BASE_WARKOP, "_base", None)


def _warkop_day(p):
    """Same gerobak layout as drama_sets_extra.set_warung_kopi, painted for daytime (blue sky, unlit windows)."""
    p.vgrad(0, 860, (118, 186, 236), (214, 236, 248))
    for cx_, cy_, r_ in ((300, 150, 46), (380, 130, 60), (460, 156, 44), (1500, 110, 50), (1580, 96, 64), (1660, 120, 46)):
        p.ell(cx_, cy_, r_ * 1.3, r_ * 0.8, (250, 252, 255), None)
    for x, h in ((0, 380), (260, 300), (480, 420), (1400, 340), (1650, 400)):
        p.rect(x, 860 - h, x + 240, 860, (176, 168, 186), INK, 3)
        for wx in range(x + 30, x + 200, 60):
            p.rect(wx, 860 - h + 40, wx + 26, 860 - h + 76, (196, 224, 244), INK, 2)
    p.poly([(520, 260), (1400, 260), (1460, 360), (460, 360)], (220, 80, 60), INK, 6)
    for x in range(520, 1400, 80):
        p.line([(x, 260), (x - 30, 360)], (240, 140, 110), 6)
    for x in (540, 1380):
        p.rect(x, 360, x + 20, 862, (120, 90, 60), INK, 4)
    p.rect(600, 560, 1320, 820, (150, 104, 66), INK, 6)
    p.rect(580, 540, 1340, 572, (190, 140, 90), INK, 5)
    p.ell(700, 840, 46, 46, (60, 50, 46), INK, 5); p.ell(1220, 840, 46, 46, (60, 50, 46), INK, 5)
    for x in (680, 790):
        p.ell(x, 510, 46, 34, (190, 190, 196), INK, 4)
        p.line([(x + 40, 500), (x + 70, 480)], INK, 6)
        p.ell(x, 478, 18, 8, INK, None)
    p.rect(880, 470, 940, 540, (240, 240, 230), INK, 3)
    p.rect(960, 470, 1020, 540, (240, 240, 230), INK, 3)
    for i in range(6):
        p.ell(1080 + i * 36, 524, 16, 12, (200, 140, 60), INK, 2)
    p.line([(960, 360), (960, 400)], INK, 3)
    p.ell(960, 420, 22, 26, (236, 226, 200), INK, 3)
    p.rect(700, 600, 1220, 680, (250, 240, 210), INK, 4, r=10)
    p.text(960, 640, "KOPI \u2022 GORENGAN \u2022 ES TEH", 40, (170, 50, 40))
    p.rect(200, 800, 560, 826, (150, 104, 66), INK, 5)
    for x in (220, 530):
        p.rect(x, 826, x + 16, 900, (130, 90, 56), INK, 4)
    p.rect(1360, 800, 1760, 826, (150, 104, 66), INK, 5)
    for x in (1380, 1730):
        p.rect(x, 826, x + 16, 900, (130, 90, 56), INK, 4)
    p.rect(0, 860, 1920, 1080, (150, 142, 134), None)
    p.line([(0, 860), (1920, 860)], INK, 4)


def set_warung_kopi(p):
    """Warkop gerobak Gang Kenari = WARKOP MBAK TARI (t859u: pemilik tetap Tari). Papan nama + kucing oranye Tari."""
    _warkop_day(p)   # t859u: Warkop Mbak Tari is a DAYTIME hangout (night scenes get the normal night grade)
    p.rect(700, 150, 1220, 222, (120, 60, 40), INK, 5, 12)
    p.text(960, 186, "WARKOP MBAK TARI", 40, (255, 236, 170), font=FONT_BOLD)
    p.rect(1480, 520, 1700, 600, (250, 246, 230), INK, 3, 8)
    p.text(1590, 548, "KOPI TUBRUK 4RB", 20, (90, 50, 30), font=FONT_BOLD); p.text(1590, 578, "MENDOAN 1RB", 20, (90, 50, 30), font=FONT_BOLD)
    # Tari's ginger cat asleep at the end of the bench
    cx, cy = 300, 836
    p.ell(cx, cy, 52, 26, (236, 150, 60), INK, 3)
    p.ell(cx + 46, cy - 14, 24, 20, (236, 150, 60), INK, 3)
    p.poly([(cx + 34, cy - 30), (cx + 40, cy - 46), (cx + 48, cy - 32)], (236, 150, 60), INK, 2)
    p.poly([(cx + 52, cy - 32), (cx + 62, cy - 44), (cx + 64, cy - 26)], (236, 150, 60), INK, 2)
    p.line([(cx + 40, cy - 14), (cx + 48, cy - 14)], INK, 2); p.line([(cx + 52, cy - 14), (cx + 60, cy - 14)], INK, 2)
    p.line([(cx - 50, cy + 6), (cx - 86, cy - 10)], (236, 150, 60), 8)


set_warung_kopi._base = _BASE_WARKOP
RS = {"rs_lobi": set_rs_lobi, "rs_lorong": set_rs_lorong, "rs_bangsal": set_rs_bangsal, "rs_kamar_mayat": set_rs_kamar_mayat,
      "rs_parkir": set_rs_parkir, "pos_perbatasan": set_pos_perbatasan, "warung_kopi": set_warung_kopi}
RS_ROOMS = {"rs_lobi": "indoor", "rs_lorong": "indoor", "rs_bangsal": "indoor", "rs_kamar_mayat": "indoor",
            "rs_parkir": "outdoor", "pos_perbatasan": "outdoor", "warung_kopi": "outdoor"}
NOTES = {
    "rs_lobi": "Lobi IGD RS Harapan Kota: kursi tunggu, jam dinding mati di 00:00, kursi roda kosong yang kadang bergerak sendiri.",
    "rs_lorong": "Lorong lantai 2 RS Harapan Kota: pintu 201-213, lampu kedip, brankar kosong, papan KAMAR JENAZAH ->. Jejak seretan di lantai (Suster Ngesot).",
    "rs_bangsal": "Bangsal Mawar: 3 ranjang bertirai, infus, monitor jantung. Ranjang 3 'ada isinya' padahal bangsal kosong (Hantu Dokter keliling visite).",
    "rs_kamar_mayat": "Kamar jenazah: laci baja 01-15, satu laci terbuka, brankar berselimut dengan label jempol kaki. Lampu biru dingin.",
    "rs_parkir": "Parkir belakang RS: pintu darurat, ambulans tua berkarat, lampu tiang. Titik jemput darurat.",
    "pos_perbatasan": "Pos perbatasan Gang Kenari | Komplek Diamond: pos ronda RT 05 + pos satpam Diamond (Pak Burhan). Tempat kenalan & 'ADU NASIB'.",
    "warung_kopi": "WARKOP MBAK TARI (pemilik TETAP: Tari). Gerobak kopi di mulut Gang Kenari: kopi tubruk, mendoan, es teh. Kucing oranye Tari tidur di bangku.",
}
# walkable ground (drama_zones): interiors stand on the tiled floor; the corridor floor is the trapezoid foreground
# ground extends past both frame edges: characters enter / exit / run off-screen (x < 0 or x > 1920)
ZONES = {"rs_lobi": {"ground": [(-600, 800, 2520, 1080)]}, "rs_lorong": {"ground": [(-600, 820, 2520, 1080)]},
         "rs_bangsal": {"ground": [(-600, 820, 2520, 1080)]}, "rs_kamar_mayat": {"ground": [(-600, 840, 2520, 1080)]},
         "rs_parkir": {"ground": [(-600, 870, 2520, 1080)]}, "pos_perbatasan": {"ground": [(-600, 860, 2520, 1080)]}}

SETS.update(RS)
try:
    from drama_sets_komplek import ROOMS, LAMPS, HANGOUTS
    for k in RS:
        ROOMS[k] = RS_ROOMS[k]
        LAMPS.setdefault(k, (960, 60) if RS_ROOMS[k] == "indoor" else (960, 200))
    HANGOUTS.update({"rs_lobi": ["bayu", "udin", "iqbal"], "rs_lorong": ["bayu", "udin", "iqbal", "suster_ngesot"],
                     "rs_bangsal": ["bayu", "udin", "iqbal", "hantu_dokter"],
                     "rs_kamar_mayat": ["bayu", "udin", "iqbal", "hantu_dokter", "suster_ngesot"],
                     "rs_parkir": ["bayu", "udin", "iqbal", "nicol"], "pos_perbatasan": ["bayu", "nicol", "burhan", "udin", "iqbal"],
                     "warung_kopi": ["tari", "bayu", "udin", "iqbal", "nicol"]})
except Exception:  # noqa
    pass
try:
    import drama_zones as _Z
    for k, v in ZONES.items():
        _Z.ZONES.setdefault(k, v)
except Exception:  # noqa
    pass
try:
    import drama_sets_places2 as _P2
    _P2.NOTES.update(NOTES)
except Exception:  # noqa
    pass
