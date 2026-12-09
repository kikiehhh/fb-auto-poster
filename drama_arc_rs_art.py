#!/usr/bin/env python3
"""t859u: character sheets for arc RS (Iqbal + the two hospital ghosts + Tari) and one cast card.
Usage: python drama_arc_rs_art.py OUTDIR  -> <id>_sheet.png + cast.jpg"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import drama_new_cast_art as NC
import drama_rig as R
import drama_v3_sheets as V

CAST = ["iqbal", "tari", "suster_ngesot", "hantu_dokter"]
NC.POSE.update({"iqbal": ("fist_up", "happy"), "tari": ("explain", "happy"), "suster_ngesot": ("both_out", "angry"),
                "hantu_dokter": ("point_r", "angry")})
NC.EXPRS.update({
    "iqbal": [("happy", 0, "Ceria"), ("smug", 0, "Rank Mythic"), ("worried", 0, "Ngitung peluang"), ("scared", 0, "Penakut!"),
              ("shock", 0, "Kaget"), ("strain", 0, "Lari ngos-ngosan")],
    "tari": [("normal", 0, "Ramah"), ("happy", 0, "Senyum"), ("sad", 0, "Merajuk"), ("shock", 0, "Kaget"), ("worried", 0, "Bingung"),
             ("smug", 0, "Pinter dagang")],
    "suster_ngesot": [("normal", 0, "Diam"), ("angry", 0, "Periksa!"), ("shock", 0, "Menjerit"), ("sad", 0, "Merintih"),
                      ("scared", 0, "Berdengung"), ("worried", 0, "Mengintai")],
    "hantu_dokter": [("normal", 0, "Dingin"), ("angry", 0, "OPERASI!"), ("shock", 0, "Harap tenang!"), ("sad", 0, "Tak pulang"),
                     ("worried", 0, "Visite"), ("smug", 0, "Dokter jaga")]})
NC.ACC.update({"iqbal": (40, 170, 120), "tari": (200, 110, 50), "suster_ngesot": (120, 30, 40), "hantu_dokter": (70, 80, 96)})


def cast_card(out):
    ro = NC.roster()
    tw, th = 480, 900
    img = Image.new("RGB", (len(CAST) * tw + 40, th + 170), (247, 241, 230))
    d = ImageDraw.Draw(img)
    fT, fN = V.font(V._find("luckiest"), 64), V.font(V._find("luckiest"), 40)
    fB, fs = V.font(V._find("poppins-bold"), 21), V.font(V._find("poppins-bold"), 17)
    d.rectangle([0, 0, img.width, 120], fill=(36, 44, 70))
    d.text((40, 62), "BAYU VLOG - ARC RUMAH SAKIT", font=fT, fill=(255, 255, 255), anchor="lm", stroke_width=4, stroke_fill=(20, 16, 26))
    d.text((img.width - 40, 62), "Eps.15-19", font=fB, fill=(200, 230, 255), anchor="rm")
    for i, cid in enumerate(CAST):
        r = ro[cid]
        x0, y0 = 20 + i * tw, 150
        dark = cid in ("suster_ngesot", "hantu_dokter")
        V.panel(d, (x0 + 10, y0, x0 + tw - 10, y0 + th - 20), r=24)
        if dark:
            d.rounded_rectangle((x0 + 10, y0, x0 + tw - 10, y0 + 440), radius=24, fill=(28, 34, 40))
        g, ex = NC.POSE[cid]
        base = y0 + (360 if cid == "suster_ngesot" else 420)
        V.floor_shadow(img, x0 + tw / 2, base, 90)
        V.character(img, cid, x0 + tw / 2, base, 320 * R.CAST[cid]["height"] / 0.9, hands=R.GESTURES[g], expr=ex, turn=0.3, look=0.3)
        d = ImageDraw.Draw(img)
        d.text((x0 + tw / 2, y0 + 466), r["name"].upper(), font=fN, fill=(60, 40, 36), anchor="mm")
        d.text((x0 + tw / 2, y0 + 502), "hantu" if not r.get("age") else f"{r['age']} th", font=fB, fill=NC.ACC[cid], anchor="mm")
        yy = y0 + 534
        for ln in V.wrap(d, r["bio"], fs, tw - 60)[:11]:
            d.text((x0 + tw / 2, yy), ln, font=fs, fill=(60, 48, 44), anchor="mm"); yy += 22
        for k, ln in enumerate(V.wrap(d, "\u201c" + r["catchphrases"][0] + "\u201d", fs, tw - 60)[:2]):
            d.text((x0 + tw / 2, y0 + th - 90 + k * 22), ln, font=fs, fill=(40, 90, 160), anchor="mm")
        d.text((x0 + tw / 2, y0 + th - 42), f"Suara: {r['voice']}", font=fB, fill=(90, 66, 60), anchor="mm")
    img.convert("RGB").save(out, quality=92)


if __name__ == "__main__":
    o = Path(sys.argv[1]); o.mkdir(parents=True, exist_ok=True)
    for c in CAST:
        NC.one_sheet(c, o / f"{c}_sheet.png")
    cast_card(o / "cast.jpg")
    print("ok")
