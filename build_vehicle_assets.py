#!/usr/bin/env python3
"""BT-56: export the vehicle library -> drama_assets/vehicles/ (PNG sprites, interior plates, manifest.json),
a contact sheet and a short demo.   python3 build_vehicle_assets.py [--sheet OUT.jpg] [--demo OUT.mp4] [--no-export]"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import drama_vehicle_interiors as VI
import drama_vehicles as V
import drama_vehicles_art as A
from drama_sets import FONT_BOLD

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "drama_assets" / "vehicles"

RIDERS = {   # demo / showcase riders (existing cast ids)
    "ontel_hitam": {"pengendara": "bayu", "boncengan": "udin"}, "ontel_hijau": {"pengendara": "harjo"}, "ontel_krem": {"pengendara": "wiryo"},
    "biasa_merah": {"pengendara": "kevin"}, "biasa_biru": {"pengendara": "rara"}, "biasa_kuning": {"pengendara": "dewi"}, "biasa_hitam": {"pengendara": "kevin"},
    "bebek_merah": {"pengemudi": "bayu", "boncengan": "ucup"}, "bebek_biru": {"pengemudi": "asep"},
    "matic_putih": {"pengemudi": "dewi", "boncengan": "tari"}, "matic_hitam": {"pengemudi": "kevin"},
    "matic_ojol": {"pengemudi": "joko_ojol"}, "matic_ojol_polos": {"pengemudi": "joko_ojol", "boncengan": "ningsih"},
    "sport_merah": {"pengemudi": "bayu"}, "sport_biru": {"pengemudi": "kevin"},
    "mpv_putih": {"driver": "udin", "front": "ratna", "rear": "bayu"}, "sedan_biru": {"driver": "gondo", "front": "ratna", "rear": "bayu"},
    "sedan_merah": {"driver": "dewi"}, "sedan_perak": {"driver": "bambang", "rear": "wiryo"},
    "pickup_hijau": {"driver": "harjo", "front": "ningsih"}, "pickup_putih": {"driver": "ujang"},
    "angkot_hijau": {"driver": "ujang", "mid": "ningsih", "rear": "tole", "rear2": "sumi"}, "angkot_biru": {"driver": "joko", "mid": "darmi", "rear": "asep"},
}


def _font(sz):
    try:
        return ImageFont.truetype(str(FONT_BOLD), sz)
    except Exception:  # noqa
        return ImageFont.load_default()


def prep():
    V.ojol_look("joko")
    V.install()


def export_assets(log=print):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "interiors").mkdir(exist_ok=True)
    man = dict(version=1, scale="1 cm = 1 drawing unit; 100 rig units = 170 cm; side views face RIGHT (mirror for left)", vehicles={}, interiors={}, acts={})
    for vid, spec in V.VEHICLES.items():
        fam = spec["family"]
        ent = dict(spec, files={}, seats={}, wheel_radius_cm=V.wheel_radius(vid) if spec["kind"] in ("sepeda", "motor", "mobil") else None)
        ppc = {"kereta": 0.42, "pesawat": 0.48}.get(fam, 2.0 if spec["kind"] != "mobil" else 1.6)
        back, front, org = V._draw(vid, 0.0, ppc)
        side = Image.alpha_composite(back, front)
        p = OUT / f"{vid}_side.png"
        side.save(p, optimize=True)
        ent["files"]["side"] = p.name
        ent["origin_px"] = [round(org[0], 1), round(org[1], 1)]
        ent["px_per_cm"] = ppc
        if spec["kind"] == "mobil":
            fim, fo = A.draw_car_front(vid, 1.6)
            fim.save(OUT / f"{vid}_front.png", optimize=True)
            ent["files"]["front"] = f"{vid}_front.png"
        if fam == "kereta":
            fim, fo = A.draw_train_front(0.8)
            fim.save(OUT / f"{vid}_front.png", optimize=True)
            ent["files"]["front"] = f"{vid}_front.png"
        if fam == "pesawat":
            fim, fo = A.draw_plane_front(0.6)
            fim.save(OUT / f"{vid}_front.png", optimize=True)
            ent["files"]["front"] = f"{vid}_front.png"
        if vid in RIDERS and spec["kind"] in ("sepeda", "motor", "mobil"):
            try:
                rim, _ = V.sprite_rgba(vid, RIDERS[vid], 20.0, ppc if spec["kind"] != "mobil" else 1.6)
                rim.save(OUT / f"{vid}_ride.png", optimize=True)
                ent["files"]["ride_example"] = f"{vid}_ride.png"
                ent["ride_example_riders"] = RIDERS[vid]
            except Exception as e:  # noqa
                log(f"  ride sprite {vid} failed: {e}")
        if spec["kind"] in ("sepeda", "motor", "mobil"):
            for seat, S in V.SEATS[fam].items():
                ent["seats"][seat] = dict(hip_cm=list(S["hip"]), legs=S["legs"], grip_cm=list(S["grip"]) if S.get("grip") else None,
                                          lean_deg=S.get("lean", 0.0))
        man["vehicles"][vid] = ent
        log(f"  {vid}: {list(ent['files'])}")
    for sid, fam in V.ALL_VEHICLE_SETS.items():
        if sid in V.EXISTING_SETS and sid != "angkot_dalam":
            man["interiors"][sid] = dict(family=fam, existing=True, note="already in drama_sets_places2 (Nicol's MPV)")
            continue
        if sid == "angkot_dalam":
            man["interiors"][sid] = dict(family="angkot", existing=True, note="already in drama_sets_angkot (Lamborgini angkot)")
            continue
        ent = dict(family=fam, existing=False, cabin=sid in VI.CAB, note=VI.NOTES.get(sid, ""), files={})
        for night in (False, True):
            im = V.interior_frame(sid, [], 0.0, night=night)
            nm = f"interiors/{sid}_{'night' if night else 'day'}.jpg"
            im.convert("RGB").save(OUT / nm, quality=84)
            ent["files"]["night" if night else "day"] = nm
        if sid in VI.CAB:
            ent["seats_x"] = {k: v for k, v in VI.CAB[sid]["seats"].items()}
            ent["seated_y"] = VI.CAB[sid]["seated_y"]
        man["interiors"][sid] = ent
    for k, v in V.ACT_MAP.items():
        man["acts"][k] = dict(judge_label=v[0], keywords=v[1], default_vehicle=v[2], default_seat=v[3])
    man["acts"]["nyetir"] = dict(note="existing act: both hands on the wheel (cabins mobil_depan/mobil_belakang/mobil_sedan_depan/mobil_pickup_depan/angkot_dalam)")
    man["script_contract"] = {
        "ride": {"vehicle": "<vehicle id>", "riders": {"<seat>": "<cast id>"}},
        "example_motor": {"set": "jalan", "cast": ["bayu", "udin"], "ride": {"vehicle": "bebek_merah", "riders": {"pengemudi": "bayu", "boncengan": "udin"}}},
        "example_cabin": {"set": "kereta_krl_dalam", "cast": ["bayu", "udin"], "action": "naik kereta ke kota"},
        "rules": ["every rider on a real seat; one rider per seat", "driver seat occupied in cars / bikes", "no wheels on water sets", "people count <= seats"],
    }
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False))
    return man


def contact_sheet(path, log=print):
    cols = 4
    cw, ch = 760, 470
    items = []
    for vid in V.VEHICLES:
        items.append(("v", vid))
    for sid in ("mobil_sedan_depan", "mobil_pickup_depan", "kereta_krl_dalam", "kereta_eksekutif_dalam", "pesawat_kabin", "pesawat_kabin_lorong", "kereta_lorong"):
        items.append(("i", sid))
    rows = math.ceil(len(items) / cols)
    sheet = Image.new("RGB", (cols * cw, rows * ch + 90), (236, 240, 246))
    d = ImageDraw.Draw(sheet)
    d.text((24, 18), "VEHICLE LIBRARY - drama channel (BT-56)   |   sepeda - motor - mobil - kereta - pesawat + interior", fill=(30, 30, 50), font=_font(34))
    for i, (kind, key) in enumerate(items):
        x, y = (i % cols) * cw, 90 + (i // cols) * ch
        d.rectangle([x + 6, y + 6, x + cw - 6, y + ch - 6], fill=(255, 255, 255), outline=(190, 196, 210), width=3)
        if kind == "v":
            spec = V.VEHICLES[key]
            fam = spec["family"]
            ppc = {"kereta": 0.42, "pesawat": 0.48}.get(fam, 2.2 if spec["kind"] != "mobil" else 1.7)
            sky = Image.new("RGB", (4800, 1400), (196, 222, 246))
            r = RIDERS.get(key) if spec["kind"] != "kereta" else None
            im, info = V.compose(key, r, 25.0, ppc, bg=None)
            if spec["kind"] in ("kereta", "pesawat"):      # long vehicles: crop to the drawing
                bk, fr_, _o = V._draw_c(key, 24.0, ppc, False)
                al = Image.alpha_composite(bk, fr_)
                bb = al.getbbox()
                im = Image.new("RGB", (bb[2] - bb[0] + 40, bb[3] - bb[1] + 40), (196, 222, 246))
                im.paste(al.crop(bb), (20, 20), al.crop(bb))
            sc = min((cw - 40) / im.width, (ch - 90) / im.height, 1.0)
            im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
            # crop empty sky above
            sheet.paste(im, (x + (cw - im.width) // 2, y + 20 + (ch - 90 - im.height)))
            d.text((x + 20, y + ch - 52), spec["label"], fill=(30, 30, 50), font=_font(24))
        else:
            im = V.interior_frame(key, ["bayu", "udin", "dewi"] if key != "pesawat_kabin_lorong" else ["dewi"], 1.0, scale=0.38)
            sheet.paste(im, (x + (cw - im.width) // 2, y + 16))
            d.text((x + 20, y + ch - 52), "INTERIOR: " + key, fill=(30, 30, 50), font=_font(24))
    sheet.save(path, quality=88)
    log(f"sheet -> {path} {sheet.size}")


# ------------------------------------------------------------------ demo
def _plane_frame(t, size=(1920, 1080)):
    """Takeoff roll: wheels spin on the runway, nose rotates, lift-off, gear still turning."""
    W_, H_ = size
    ppc = 0.48
    gyf = int(H_ * 0.80)
    speed = 1500.0 * min(1.0, 0.25 + t / 2.0) if t < 3.0 else 2600.0
    dist = 0.5 * 1500 * 0.25 * t + 0.5 * 750 * t * t if t < 3.0 else 0
    ang = V.wheel_angle_for("pesawat_nusa", dist * (1.0 if t < 3 else 1.0)) if t < 3.0 else 0
    ang = (t * 1500 / 52.0 * 57.3) % 360
    sky = Image.new("RGB", size, (150, 205, 240))
    d = ImageDraw.Draw(sky)
    d.rectangle([0, gyf, W_, H_], fill=(84, 84, 92))
    dist_px = (t * 1100 + t * t * 250) * ppc
    for i in range(-2, 12):
        x0 = i * 300 - dist_px % 300
        d.rectangle([x0, gyf + 60, x0 + 150, gyf + 70], fill=(240, 230, 150))
    for i in range(10):
        bx = (i * 400 - dist_px * 0.2) % 3000 - 200
        d.rectangle([bx, gyf - 90 - (i * 37) % 80, bx + 120, gyf], fill=(120, 150, 130))
    back, front, org = V._draw_c("pesawat_nusa", round(ang / 2) * 2.0, ppc, False)
    im = Image.alpha_composite(back, front)
    lift = max(0.0, (t - 2.6)) * 160 if t > 2.6 else 0.0
    pitch = min(9.0, max(0.0, (t - 2.2) * 10.0)) if t > 2.2 else 0.0
    pivot = (org[0] + 2900 * ppc, org[1])   # main gear contact point (near centre of rotation)
    im = im.rotate(pitch, resample=Image.BICUBIC, center=(org[0] + 1700 * ppc, org[1]))
    sky.paste(im, (int((W_ - im.width) / 2), int(gyf - org[1] - lift)), im)
    return sky


def demo(path, fps=20, log=print):
    prep()
    S = (1920, 1080)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(fps), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "veryfast", str(path)], stdin=subprocess.PIPE)
    font = _font(54)
    n = [0]

    def put(im, title):
        im = im.convert("RGB")
        d = ImageDraw.Draw(im)
        tw = d.textlength(title, font=font)
        d.rounded_rectangle([40, 36, 40 + tw + 40, 118], radius=18, fill=(255, 255, 255), outline=(30, 30, 50), width=4)
        d.text((60, 48), title, fill=(30, 30, 50), font=font)
        ff.stdin.write(im.resize((1280, 720), Image.LANCZOS).tobytes())
        n[0] += 1

    # 1) rides: wheels roll with the road, background scrolls, riders seated, pedals turn
    seq = [("ontel_hitam", {"pengendara": "bayu", "boncengan": "udin"}, 3.0, 3.0, 330, "Sepeda ontel + boncengan"),
           ("biasa_merah", {"pengendara": "kevin"}, 3.0, 3.0, 380, "Sepeda biasa"),
           ("bebek_merah", {"pengemudi": "bayu", "boncengan": "ucup"}, 3.0, 3.0, 640, "Motor bebek (bonceng)"),
           ("matic_ojol", {"pengemudi": "joko_ojol"}, 3.0, 3.0, 700, "Motor ojol (jaket hijau + box)"),
           ("sport_biru", {"pengemudi": "kevin"}, 2.5, 3.0, 900, "Motor sport"),
           ("sedan_biru", {"driver": "gondo", "front": "ratna", "rear": "bayu"}, 2.5, 2.2, 800, "Mobil sedan"),
           ("mpv_putih", {"driver": "udin", "front": "ratna"}, 2.5, 2.2, 800, "MPV putih sewaan"),
           ("pickup_hijau", {"driver": "harjo", "front": "ningsih"}, 2.5, 2.1, 700, "Pickup"),
           ("angkot_hijau", {"driver": "ujang", "mid": "ningsih", "rear": "tole"}, 2.5, 2.2, 700, "Angkot")]
    for vid, riders, secs, ppc, sp, title in seq:
        log(f"  demo {vid}")
        for f in range(int(secs * fps)):
            t = f / fps
            fr, info = V.ride_frame(vid, riders, t, speed_cm_s=sp, size=S, ppc=ppc)
            put(fr, title)
    # 2) train (exterior, rails, bogies spin)
    log("  demo train")
    for f in range(int(3.0 * fps)):
        t = f / fps
        ppc = 0.42
        gy = int(S[1] * 0.70)
        bg = V.road_bg(S, t, 1800.0, ppc, horizon=0.67, kind="rel")
        ang = V.wheel_angle_for("kereta_krl", t * 2200.0)
        back, front, org = V._draw_c("kereta_krl", round(ang / 2) * 2.0, ppc, False)
        im = Image.alpha_composite(back, front)
        bg.paste(im, (int((S[0] - im.width) / 2), int(gy - org[1])), im)
        put(bg, "Kereta KRL (roda + latar bergerak)")
    log("  demo plane")
    for f in range(int(4.5 * fps)):
        put(_plane_frame(f / fps), "Pesawat: lepas landas")
    # 3) interiors
    for sid, cast, title in (("mobil_sedan_depan", ["dewi", "joko"], "Dalam sedan (sopir pegang setir)"),
                             ("kereta_krl_dalam", ["bayu", "udin", "dewi"], "Dalam gerbong KRL"),
                             ("kereta_eksekutif_dalam", ["harjo", "ningsih"], "Gerbong eksekutif"),
                             ("pesawat_kabin", ["bayu", "udin", "dewi"], "Kabin pesawat")):
        log(f"  demo {sid}")
        for f in range(int(2.5 * fps)):
            put(V.interior_frame(sid, cast, f / fps), title)
    ff.stdin.close()
    ff.wait()
    log(f"demo -> {path} ({n[0]} frames, {n[0] / fps:.1f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet")
    ap.add_argument("--demo")
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args()
    prep()
    if not a.no_export:
        export_assets()
    if a.sheet:
        contact_sheet(a.sheet)
    if a.demo:
        demo(a.demo)
