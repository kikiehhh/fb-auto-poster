#!/usr/bin/env python3
"""BT-54: art for the 5 new characters (3 anak + kakek/nenek). Usage: python drama_new_cast_art.py OUTDIR
Writes <id>_sheet.png (depan, belakang, 6 ekspresi) and cast_new.jpg (kartu semua)."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import drama_rig as R
import drama_v3_sheets as V

ROOT = Path(__file__).resolve().parent
NEW = ["ucil", "naya", "bejo", "sastro", "inem"]
POSE = {"ucil": ("point_r", "happy"), "naya": ("explain", "normal"), "bejo": ("shrug", "worried"),
        "sastro": ("cup_explain", "happy"), "inem": ("akimbo", "angry")}
EXPRS = {"ucil": [("normal", 0, "Biasa"), ("happy", 0, "Cekikikan"), ("smug", 0, "Licik"), ("shock", 0, "Kaget"), ("scared", 0, "Ketahuan!"), ("sad", 0, "Pura-pura nangis")],
         "naya": [("normal", 0, "Serius"), ("smug", 0, "Sok tahu"), ("angry", 0, "Kesal"), ("shock", 0, "Kaget"), ("worried", 0, "Bingung"), ("happy", 0, "Senang")],
         "bejo": [("normal", 0, "Lugu"), ("worried", 0, "Bingung"), ("shock", 0, "Hah?"), ("happy", 0, "Ceria"), ("sad", 0, "Mau nangis"), ("scared", 0, "Takut gelap")],
         "sastro": [("normal", 0, "Ramah"), ("shock", 0, "Hah? Apa?"), ("happy", 0, "Ketawa"), ("worried", 0, "Ketahuan"), ("sad", 0, "Sedih"), ("smug", 0, "Sok bijak")],
         "inem": [("normal", 0, "Biasa"), ("angry", 0, "Ngomel"), ("happy", 0, "Ketawa"), ("shock", 0, "Kaget"), ("smug", 0, "Bangga"), ("sad", 0, "Sedih")]}
ACC = {"ucil": (214, 70, 50), "naya": (60, 100, 190), "bejo": (230, 170, 30), "sastro": (140, 96, 60), "inem": (176, 60, 84)}


def roster():
    return {c["id"]: c for c in json.loads((ROOT / "drama_auto" / "roster.json").read_text())["cast"]}


def one_sheet(cid, out):
    r = roster()[cid]
    W, H = 1920, 1080
    acc = ACC[cid]
    img = V.background(acc)
    d = ImageDraw.Draw(img)
    fT, fB, fb, fs = V.font(V._find("luckiest"), 76), V.font(V._find("poppins-extrabold"), 30), V.font(V._find("poppins-bold"), 26), V.font(V._find("poppins-bold"), 22)
    d.text((48, 60), r["name"].upper(), font=fT, fill=(255, 255, 255), anchor="lm", stroke_width=4, stroke_fill=(40, 26, 26))
    d.text((W - 48, 60), "PARAREL STORY - PEMERAN BARU", font=fB, fill=(255, 240, 200), anchor="rm")
    V.panel(d, (36, 150, 440, 1050)); d.text((60, 184), "Depan", font=fb, fill=(90, 66, 60), anchor="lm")
    V.floor_shadow(img, 238, 1006, 130); V.character(img, cid, 238, 1006, 700 * 0.98)
    V.panel(d, (464, 150, 868, 1050)); d.text((488, 184), "Belakang", font=fb, fill=(90, 66, 60), anchor="lm")
    V.floor_shadow(img, 666, 1006, 130); V.character(img, cid, 666, 1006, 700 * 0.98, view="back")
    V.panel(d, (892, 150, 1296, 1050)); d.text((916, 184), "Pose khas", font=fb, fill=(90, 66, 60), anchor="lm")
    g, ex = POSE[cid]
    V.floor_shadow(img, 1094, 1006, 130)
    V.character(img, cid, 1094, 1006, 700 * 0.98, hands=R.GESTURES[g], expr=ex, turn=0.3, look=0.3)
    V.panel(d, (1320, 150, 1884, 590)); d.text((1344, 184), "Ekspresi", font=fb, fill=(90, 66, 60), anchor="lm")
    for i, (e, m, lab) in enumerate(EXPRS[cid]):
        b = V.bust(cid, e, m, (156, 178))
        x, y = 1344 + (i % 3) * 180, 208 + (i // 3) * 190
        b = b.resize((120, 136))
        d.rounded_rectangle([x - 3, y - 3, x + 150, y + 180], radius=14, fill=(250, 242, 228), outline=(170, 150, 136), width=2)
        img.paste(b, (x + 14, y)); d.text((x + 74, y + 164), lab, font=V.font(V._find("poppins-bold"), 17), fill=(70, 50, 46), anchor="mm")
    V.panel(d, (1320, 612, 1884, 1050))
    y = 636
    for lab, val in [("Umur / peran", f"{r['age']} th - {r['role']}"), ("Sifat", r["bio"]), ("Khas", "\u201c" + r["catchphrases"][0] + "\u201d")]:
        d.text((1344, y), lab, font=fb, fill=acc, anchor="lm"); y += 30
        for ln in V.wrap(d, val, V.font(V._find("poppins-bold"), 19), 520)[:7]:
            d.text((1344, y), ln, font=V.font(V._find("poppins-bold"), 19), fill=(52, 40, 38), anchor="lm"); y += 26
        y += 8
    img.save(out)


def cast_card(out):
    ro = roster()
    tw, th = 480, 860
    img = Image.new("RGB", (5 * tw + 40, th + 170), (247, 241, 230))
    d = ImageDraw.Draw(img)
    fT, fN = V.font(V._find("luckiest"), 72), V.font(V._find("luckiest"), 42)
    fB, fs = V.font(V._find("poppins-bold"), 21), V.font(V._find("poppins-bold"), 17)
    d.rectangle([0, 0, img.width, 120], fill=(230, 150, 30))
    d.text((40, 62), "PARAREL STORY - PEMERAN BARU", font=fT, fill=(255, 255, 255), anchor="lm", stroke_width=4, stroke_fill=(40, 26, 26))
    d.text((img.width - 40, 62), "3 anak + kakek & nenek", font=fB, fill=(255, 245, 220), anchor="rm")
    for i, cid in enumerate(NEW):
        r = ro[cid]
        x0, y0 = 20 + i * tw, 150
        V.panel(d, (x0 + 10, y0, x0 + tw - 10, y0 + th - 20), r=24)
        g, ex = POSE[cid]
        V.floor_shadow(img, x0 + tw / 2, y0 + 420, 90)
        V.character(img, cid, x0 + tw / 2, y0 + 420, 470 * R.CAST[cid]["height"] / 0.9, hands=R.GESTURES[g], expr=ex, turn=0.3, look=0.3)
        d = ImageDraw.Draw(img)
        d.text((x0 + tw / 2, y0 + 462), r["name"].upper(), font=fN, fill=(60, 40, 36), anchor="mm")
        d.text((x0 + tw / 2, y0 + 498), f"{r['age']} th", font=fB, fill=ACC[cid], anchor="mm")
        yy = y0 + 530
        for ln in V.wrap(d, r["bio"], fs, tw - 60)[:10]:
            d.text((x0 + tw / 2, yy), ln, font=fs, fill=(60, 48, 44), anchor="mm"); yy += 22
        for k, ln in enumerate(V.wrap(d, "\u201c" + r["catchphrases"][0] + "\u201d", fs, tw - 60)[:2]):
            d.text((x0 + tw / 2, y0 + th - 90 + k * 22), ln, font=fs, fill=(40, 90, 160), anchor="mm")
        d.text((x0 + tw / 2, y0 + th - 42), f"Suara: {r['voice']}", font=fB, fill=(90, 66, 60), anchor="mm")
    img.convert("RGB").save(out, quality=92)


if __name__ == "__main__":
    o = Path(sys.argv[1]); o.mkdir(parents=True, exist_ok=True)
    for c in NEW:
        one_sheet(c, o / f"{c}_sheet.png")
    cast_card(o / "cast_new.jpg")
    print("ok")
