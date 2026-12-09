#!/usr/bin/env python3
"""BT-62 (owner t875u): PROP CONSISTENCY GATE + AUTO PROP LIBRARY.

Problem: ep14 had Bayu "knocking the ghost piano" while no piano was in the shot. Rule now: every physical
object a character touches / uses / points at must really be on screen, next to that character.

  1. EXTRACT  every scene's lines, stage directions (dir), captions, cards and action text -> objects with a
              relation: interact (ketuk/pegang/duduk/buka/bawa...), point (itu/ini/lihat...), mention (ignored).
              Gemini (flash-lite, key rotation) + a deterministic Indonesian keyword pass (always runs; union).
  2. RESOLVE  each object against what the renderer really draws: set inventory (set docstrings + known
              coordinates), rig hand props (phone/cup/eslilin/senter/box/cat), vehicle rigs, ambient
              creatures, and the PROP LIBRARY (drama_assets/props/<slug>/, alias lookup, id+en).
  3. GENERATE a missing prop into the library: procedural recipe in the films' exact vector style (same INK,
              stroke and palette as drama_sets) -> else Gemini image -> else Pollinations, then stylise
              (bg removal, palette, INK contour) + QA (deterministic alpha/edge checks + Gemini vision judge).
              Each new prop is copied to Drive "Prop Library" in a background thread (never blocks).
  4. STAGE    (build_module hook) put the object next to the character: walk the actor to a set object
              that is too far, or place a library prop beside the actor on walkable floor (never in water,
              never floating; small items go on an auto-placed table; held items go into the hand via the
              rig "lib:<slug>" prop). The line's camera frames actor + object.
  5. VERDICT  unresolved interact objects -> HOLD reason for the producer gate; pointed-at / vehicle /
              creature gaps -> flags.

CLI (Loki v1 can call it):  python drama_props_auto.py make "kursi kayu jati" --style pararel
                            python drama_props_auto.py find piano | list | check drama_auto/episodes/ep14.json
Secrets: only env var NAMES are ever logged.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent
LIB = Path(os.environ.get("DRAMA_PROPS_LIB") or (ROOT / "drama_assets" / "props"))
CACHE = Path(os.environ.get("DRAMA_PROPS_CACHE") or (ROOT / "drama_cache" / "props"))
DRIVE_ROOT = os.environ.get("DRAMA_PROPS_DRIVE_ROOT") or "1iQsya1gm8SFU2J8XYW7_f-gZVfO1lPkX"
DRIVE_FOLDER_NAME = "Prop Library"
VERSION = "bt62-v1"
WITA = timezone(timedelta(hours=8))
INK = (38, 28, 30)
WORLD_PER_RIG = 6.4          # drama_yt.PPU: world px per rig unit
NEAR = 150.0                 # px gap (actor edge -> object edge) that still counts as "touching distance"
BODY_HALF = 110.0            # half body width of a standing character (world px)
MIN_GAP = 330.0              # drama_zones.MIN_GAP
TEXT_MODELS = ("gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest")
IMAGE_MODELS = ("gemini-2.5-flash-image", "gemini-3.1-flash-image")


def log_default(*a):
    print("[props]", *a, flush=True)


def now_wita():
    return datetime.now(WITA).strftime("%Y-%m-%d %H:%M WITA")


# =================================================================== lexicon
# slug: (aliases id, aliases en, anchor, height_world, scale)
# anchor: floor (stands on the floor) | table (small; sits on a table/counter) | held (in a hand) | flat (decal)
LEX = {
    "piano": (["piano", "piano tua", "piano hantu", "organ"], ["piano", "upright piano"], "floor", 420, "large"),
    "kursi": (["kursi", "kursi kayu", "kursi jati", "bangku kayu"], ["chair", "wooden chair"], "floor", 330, "medium"),
    "kursi_plastik": (["kursi plastik"], ["plastic chair"], "floor", 300, "medium"),
    "meja": (["meja", "meja kayu", "meja makan", "meja belajar"], ["table", "desk"], "floor", 270, "medium"),
    "ranjang": (["ranjang", "kasur", "tempat tidur", "dipan"], ["bed"], "floor", 330, "large"),
    "ranjang_rs": (["ranjang rumah sakit", "ranjang pasien", "brankar", "bed pasien"], ["hospital bed", "gurney"], "floor", 340, "large"),
    "kursi_roda": (["kursi roda"], ["wheelchair"], "floor", 330, "medium"),
    "tiang_infus": (["infus", "tiang infus", "kantong infus"], ["iv stand", "drip"], "floor", 470, "medium"),
    "lemari": (["lemari", "lemari baju"], ["wardrobe", "cupboard"], "floor", 660, "large"),
    "pintu": (["pintu"], ["door"], "floor", 620, "large"),
    "lilin": (["lilin"], ["candle"], "table", 120, "small"),
    "panci": (["panci", "panci stainless", "wajan", "kuali"], ["pot", "pan", "wok"], "held", 100, "small"),
    "kompor": (["kompor"], ["stove"], "table", 75, "small"),
    "galon": (["galon", "galon air"], ["water jug"], "floor", 175, "small"),
    "ember": (["ember"], ["bucket"], "floor", 115, "small"),
    "sapu": (["sapu"], ["broom"], "held", 360, "medium"),
    "tv": (["tv", "televisi"], ["television"], "table", 195, "small"),
    "kipas": (["kipas angin"], ["electric fan"], "floor", 370, "medium"),
    "gitar": (["gitar"], ["guitar"], "held", 330, "medium"),
    "cermin": (["cermin", "kaca rias"], ["mirror"], "floor", 400, "medium"),
    "peti": (["peti", "peti kayu"], ["chest", "trunk"], "floor", 185, "medium"),
    "sofa": (["sofa", "kursi tamu"], ["sofa", "couch"], "floor", 260, "large"),
    # t876u: Nicol arcs nc01-nc07 + RS ep17-21 (PROPS_MISSING.md)
    "pas_foto": (["pas foto", "foto 4x6", "foto ktp", "pasfoto"], ["passport photo", "id photo"], "held", 60, "tiny"),
    "berkas_folder": (["berkas", "map berkas", "map skck", "map plastik", "folder"], ["document folder", "file folder"], "held", 95, "small"),
    "peta": (["peta", "peta kertas"], ["paper map", "map"], "held", 110, "small"),
    "amplop": (["amplop", "amplop arisan"], ["envelope"], "held", 55, "tiny"),
    "botol_minyak": (["botol minyak", "minyak goreng", "botol minyak goreng"], ["cooking oil bottle"], "held", 110, "small"),
    "karung_beras": (["karung beras", "karung", "beras sekarung"], ["rice sack"], "floor", 220, "medium"),
    "termos_jamu": (["termos jamu", "termos", "jamu"], ["herbal drink thermos"], "held", 130, "small"),
    "rempeyek": (["rempeyek", "toples rempeyek", "peyek"], ["peanut cracker jar"], "held", 100, "small"),
    "nasi_uduk": (["nasi uduk", "nasi bungkus", "nasi uduk bungkus"], ["wrapped rice"], "held", 60, "tiny"),
    "gerobak": (["gerobak", "gerobak warkop", "gerobak jualan"], ["food cart"], "floor", 470, "large"),
    "genangan_oli": (["genangan oli", "tumpahan minyak", "minyak tumpah", "oli tumpah"], ["oil puddle"], "flat", 26, "flat"),
    "rantai_putus": (["rantai putus", "rantai motor"], ["broken chain"], "flat", 50, "small"),
    "helm_fullface": (["helm full face", "helm fullface", "helm"], ["full-face helmet", "helmet"], "held", 120, "small"),
    "jaket_ojol": (["jaket ojol", "jaket hijau"], ["ojol jacket", "green jacket"], "held", 260, "medium"),
    "motor_parkir": (["motor parkir", "motor nicol", "revo", "motor revo", "motor bebek"], ["parked motorbike", "revo"], "floor", 400, "large"),
}
# t876u: mention-only, never generated (rumour / sound gag / off-screen)
NOT_PROPS = {"sinyal", "komentar", "chat", "pesan", "notifikasi", "foto", "video", "live", "lantai", "tangga", "dinding",
             "tembok", "langit", "jalan", "atap", "plafon", "suara", "lagu", "musik", "angin", "air", "api", "cahaya",
             "lampu", "bayangan", "uang", "duit", "nomor", "aplikasi", "akun", "status", "layar", "rambut", "mohawk",
             "kepala", "tangan", "kaki", "muka", "wajah", "mata", "badan", "perut", "jidat"}
CAMERA_WORDS = {"kamera", "camera", "kamera hp", "kamera vlog"}
MENTION_ONLY = {"golok", "kulkas", "kantong plastik", "plat nomor", "setrika", "sirene", "sayur asem", "rekening", "bintang", "stetoskop"}

# what the rig draws in a hand already (drama_rig.prop_sprite kinds)
RIG_HELD = {"phone": ["hp", "handphone", "ponsel", "hape", "telepon", "kamera hp"], "cup": ["gelas", "cangkir", "kopi", "teh"],
            "eslilin": ["es lilin"], "senter": ["senter"], "box": ["kardus", "dus", "kotak"], "cat": ["kucing cindy"]}
VEHICLE_WORDS = ["motor", "mobil", "angkot", "sepeda", "ontel", "kereta", "krl", "pesawat", "bus", "ambulans", "truk"]
AMBIENT_WORDS = ["kucing", "tikus", "kecoa", "burung", "ikan", "tupai", "ayam", "bebek", "bunga", "anjing", "cicak", "kupu-kupu", "nyamuk"]

# set objects whose position is known (world px span at the floor line). Other set objects come from docstrings.
SET_POS = {
    ("gedung_tua", "piano"): (1240, 1560),
}

INTERACT_WORDS = (
    "ketuk mengetuk diketuk ngetuk ketok ngetok diketok pegang memegang megang dipegang sentuh menyentuh disentuh nyentuh "
    "duduk menduduki diduduki tidur tiduran rebahan berbaring baring buka membuka dibuka bukain tutup menutup ditutup "
    "main mainin memainkan dimainkan pencet memencet dipencet tekan menekan ditekan pukul memukul dipukul mukul gebuk "
    "tendang menendang ditendang nendang angkat mengangkat diangkat ngangkat dorong mendorong didorong ngedorong tarik "
    "menarik ditarik narik naik menaiki dinaiki ambil mengambil diambil ngambil taruh menaruh ditaruh naruh letakkan "
    "meletakkan diletakkan sembunyi bersembunyi ngumpet umpet lompat melompat loncat goyang menggoyang digoyang "
    "sandar bersandar nyender elus mengelus lap ngelap bersihin membersihkan intip ngintip mengintip tabrak menabrak "
    "nabrak jatuh setel nyetel geser menggeser digeser cuci nyuci peluk memeluk gebrak injak menginjak diinjak "
    "siram menyiram gotong menggotong digotong bawa membawa dibawa bawain kasih ngasih memberikan acungkan mengacungkan "
    "angkat-angkat pakai memakai dipakai pake masak memasak aduk mengaduk nyalain menyalakan matiin mematikan "
    "foto difoto potret bayar sodorkan menyodorkan serahkan menyerahkan pungut memungut lempar melempar dilempar "
    "pikul memikul dipikul tuang menuang dituang tumpah menumpahkan terpeleset kepeleset licin dorongin mendorongnya "
    "mainkan dentingkan mencet dikunci kunci sapu nyapu menyapu"
).split()
POINT_WORDS = "itu ini tuh nih sana situ lihat liat lihatin tunjuk menunjuk nunjuk ditunjuk ngeliat melihat kelihatan noh".split()
NEG_WORDS = "nggak gak tidak tak tanpa bukan enggak ga".split()
_INTERACT = set(INTERACT_WORDS)
_POINT = set(POINT_WORDS)


def norm(s):
    s = (s or "").lower().replace("_", " ")
    s = re.sub(r"[^a-z0-9\- ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def slugify(s):
    s = norm(s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:40] or "prop"


# =================================================================== library
def _meta_path(slug):
    return LIB / slug / "meta.json"


def library():
    out = {}
    if LIB.exists():
        for m in sorted(LIB.glob("*/meta.json")):
            try:
                out[m.parent.name] = json.loads(m.read_text(encoding="utf-8"))
            except Exception:  # noqa
                continue
    return out


def alias_index(lib=None):
    """alias -> slug over the library AND the built-in lexicon (library wins)."""
    idx = {}
    for slug, (ids, ens, *_r) in LEX.items():
        for a in [slug.replace("_", " ")] + ids + ens:
            idx.setdefault(norm(a), slug)
    for slug, m in (lib if lib is not None else library()).items():
        for a in [slug.replace("_", " "), m.get("name", "")] + list(m.get("aliases") or []) + list(m.get("aliases_en") or []):
            if a:
                idx[norm(a)] = slug
    return idx


def find(name, lib=None):
    """Best library/lexicon slug for a free-text name ('kursi kayu jati' -> 'kursi'). None if unknown."""
    lib = library() if lib is None else lib
    idx = alias_index(lib)
    n = norm(name)
    if n in idx:
        return idx[n]
    toks = n.split()
    for k in range(len(toks), 0, -1):                 # longest contained alias wins
        for i in range(0, len(toks) - k + 1):
            sub = " ".join(toks[i:i + k])
            if sub in idx:
                return idx[sub]
    return None


# =================================================================== extraction
def scene_texts(sc):
    """[(who, text, kind)] for everything that describes what happens on screen."""
    out = []
    cast = list(sc.get("cast") or [])
    for k in ("action", "card", "desc", "note"):
        if isinstance(sc.get(k), str) and sc[k].strip():
            out.append((None, sc[k], "action"))

    def steps(lst, default_who=None):
        for st in lst or []:
            if not isinstance(st, dict):
                continue
            for k in ("text", "caption", "label", "desc"):
                if isinstance(st.get(k), str) and st[k].strip():
                    out.append((st.get("who") or default_who, st[k], "caption"))
    steps(sc.get("intro"))
    steps(sc.get("steps"))
    for l in sc.get("lines") or []:
        w = l.get("who")
        steps(l.get("before"), w)
        if l.get("text"):
            out.append((w, l["text"], "line"))
        if l.get("dir"):
            out.append((w, l["dir"], "dir"))
        steps(l.get("after"), w)
    return [(w if (w in cast or w is None) else w, t, k) for w, t, k in out]


def _aliases_sorted(lib):
    idx = alias_index(lib)
    extra = {norm(a): ("rig:" + k) for k, v in RIG_HELD.items() for a in v}
    extra.update({w: "vehicle:" + w for w in VEHICLE_WORDS})
    extra.update({w: "ambient:" + w for w in AMBIENT_WORDS})
    for k, v in extra.items():
        idx.setdefault(k, v)
    return sorted(idx.items(), key=lambda kv: -len(kv[0]))


def keyword_extract(sc, lib=None, names=None):
    """Deterministic pass. Returns [{obj, slug, who, relation, quote, src}]."""
    lib = library() if lib is None else lib
    als = _aliases_sorted(lib)
    cast = list(sc.get("cast") or [])
    name_map = {norm(c): c for c in cast}
    for c, n in (names or {}).items():
        if c in cast and n:
            name_map[norm(n)] = c
            name_map[norm(n).split()[-1]] = c
    out = []
    for who, text, kind in scene_texts(sc):
        for seg in re.split(r"[.!?;,\n]+", text or ""):
            s = " " + norm(seg) + " "
            if len(s) < 4:
                continue
            taken = []
            for alias, slug in als:
                m = re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", s)
                if not m or any(a <= m.start() < b for a, b in taken):
                    continue
                if alias in MENTION_ONLY:
                    continue
                taken.append((m.start(), m.end()))
                toks = s.split()
                pre = s[:m.start()].split()[-5:]
                post = s[m.end():].split()[:3]
                if any(t in NEG_WORDS for t in pre[-2:]):
                    continue
                if any(t in _INTERACT for t in pre + post[:1]):
                    rel = "interact"
                elif any(t in _POINT for t in pre[-3:] + post[:2]):
                    rel = "point"
                elif kind in ("caption", "action") and any(t in _INTERACT for t in toks):
                    rel = "interact"
                else:
                    rel = "mention"
                actor = who
                for nm, cid in name_map.items():
                    if nm and re.search(r"(?<![a-z])" + re.escape(nm) + r"(?![a-z])", " ".join(pre + toks[:2])):
                        actor = cid
                        break
                if actor not in cast:
                    actor = cast[0] if cast else None
                out.append(dict(obj=alias, slug=slug, who=actor, relation=rel, quote=seg.strip()[:120], src=kind,
                                line_text=text if kind == "line" else None, by="keyword"))
    return out


EXTRACT_SYSTEM = (
    "You read one scene of an Indonesian 2D cartoon drama (dialogue, stage directions, captions). List every PHYSICAL "
    "OBJECT a character touches, uses, holds, sits/lies on, opens, plays, hides behind, carries, or points at / shows "
    "on screen. relation: 'interact' (touch/use/hold/sit/carry/hide behind), 'point' (pointed at or shown, must be "
    "visible), 'mention' (only talked about, rumour, memory, off-screen, sound only, negated). Ignore body parts, "
    "people, ghosts, places, abstract things, anything only shown ON a phone screen (photos, comments, chat, signal "
    "bars), the vlog camera (that is the phone), and the location's own architecture (floor, wall, stairs, ceiling, "
    "road, sky). Return JSON {\"objects\":[{\"object\":\"<Indonesian noun as written>\","
    "\"english\":\"<english noun>\",\"who\":\"<cast id or null>\",\"relation\":\"interact|point|mention\","
    "\"quote\":\"<short quote>\"}]}")


def _keys():
    try:
        import drama_keys
        return drama_keys.gemini_keys()
    except Exception:  # noqa
        pat = re.compile(r"^GEMINI_API_KEY(?:_\d+)?$")
        return [(k, v.strip()) for k, v in sorted(os.environ.items()) if pat.match(k) and v.strip()]


_DEAD = set()


def gemini_json(parts, system, models=TEXT_MODELS, log=log_default, timeout=45, budget_s=150):
    keys = _keys()
    t_end = time.time() + budget_s
    if not keys:
        raise RuntimeError("no GEMINI_API_KEY* in env")
    errs = []
    for model in models:
        if model in _DEAD:
            continue
        for kn, key in keys:
            if time.time() > t_end:
                errs.append("time budget")
                raise RuntimeError("gemini unavailable: " + "; ".join(errs[:6]))
            body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json", "maxOutputTokens": 3000}}
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                                   "x-goog-api-key": key})
            try:
                d = json.load(urllib.request.urlopen(req, timeout=timeout))
                txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                m = re.search(r"\{.*\}", txt, re.S)
                return json.loads(m.group(0) if m else txt), f"{model}/{kn}"
            except urllib.error.HTTPError as e:
                errs.append(f"{model}/{kn}:HTTP{e.code}")
                if e.code == 404:
                    _DEAD.add(model)
                    break
            except Exception as e:  # noqa
                errs.append(f"{model}/{kn}:{type(e).__name__}")
    raise RuntimeError("gemini unavailable: " + "; ".join(errs[:6]))


def ai_extract(sc, log=log_default, use_cache=True):
    payload = dict(set=sc.get("set"), cast=sc.get("cast"), texts=[dict(who=w, kind=k, text=t) for w, t, k in scene_texts(sc)])
    h = hashlib.sha1((VERSION + EXTRACT_SYSTEM + json.dumps(payload, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16]
    cp = CACHE / "extract" / f"{h}.json"
    if use_cache and cp.exists():
        return json.loads(cp.read_text())
    res, via = gemini_json([{"text": json.dumps(payload, ensure_ascii=False)}], EXTRACT_SYSTEM, log=log)
    out = []
    for o in (res.get("objects") or []):
        if not isinstance(o, dict) or not o.get("object"):
            continue
        rel = o.get("relation") if o.get("relation") in ("interact", "point", "mention") else "mention"
        obj = norm(o["object"])
        if obj in MENTION_ONLY or any(w in obj for w in MENTION_ONLY):
            rel = "mention"
        head = obj.split()[0] if obj else ""
        if obj in NOT_PROPS or head in NOT_PROPS:
            continue
        if obj in CAMERA_WORDS or head == "kamera":
            obj = "hp"
        out.append(dict(obj=obj, english=o.get("english") or "", who=o.get("who"), relation=rel,
                        quote=str(o.get("quote") or "")[:120], by="gemini"))
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(out, ensure_ascii=False))
    log(f"extract via {via}: {len(out)} objects")
    return out


def extract(sc, use_ai=True, lib=None, names=None, log=log_default):
    """Union of the keyword pass and (if available) the Gemini pass, one entry per (slug, who)."""
    lib = library() if lib is None else lib
    kw = keyword_extract(sc, lib, names)
    items = list(kw)
    if use_ai:
        try:
            for o in ai_extract(sc, log=log):
                slug = find(o["obj"], lib) or find(o.get("english", ""), lib)
                if not slug:
                    for alias, s2 in _aliases_sorted(lib):
                        if alias == o["obj"] or alias == norm(o.get("english", "")):
                            slug = s2
                            break
                o["slug"] = slug or ("new:" + slugify(o["obj"]))
                if o.get("who") not in (sc.get("cast") or []):
                    o["who"] = (sc.get("cast") or [None])[0]
                items.append(o)
        except Exception as e:  # noqa
            log(f"gemini extraction unavailable ({str(e)[:90]}) -> keyword pass only")
    rank = {"interact": 2, "point": 1, "mention": 0}
    best = {}
    for o in items:
        k = (o["slug"], o.get("who"))
        if k not in best or rank[o["relation"]] > rank[best[k]["relation"]]:
            if k in best and not o.get("line_text"):
                o["line_text"] = best[k].get("line_text")
            best[k] = o
        elif not best[k].get("line_text") and o.get("line_text"):
            best[k]["line_text"] = o["line_text"]
    return list(best.values())


# =================================================================== what the scene already draws
_SET_DOCS = {}


def set_inventory(bg):
    """Lower-case description of what the set's plate draws (docstring of its painter), cached."""
    if bg in _SET_DOCS:
        return _SET_DOCS[bg]
    doc = ""
    try:
        import drama_sets as S
        for mod in ("drama_sets_extra", "drama_sets_more", "drama_sets_places2", "drama_sets_komplek", "drama_sets_angkot"):
            try:
                __import__(mod)
            except Exception:  # noqa
                pass
        fn = S.SETS.get(bg)
        doc = norm((getattr(fn, "__doc__", "") or ""))
    except Exception:  # noqa
        pass
    _SET_DOCS[bg] = doc
    return doc


def in_set(bg, slug, obj, english=None):
    """(present, span) - span (x0,x1) if the set draws the object at a known place."""
    if (bg, slug) in SET_POS:
        return True, SET_POS[(bg, slug)]
    doc = set_inventory(bg)
    if not doc:
        return False, None
    names = [obj, english or ""] + list(LEX.get(slug, ([], []))[0]) + list(LEX.get(slug, ([], []))[1])
    for n in names:
        n = norm(n)
        if n and re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", doc):
            return True, None
    return False, None


def resolve(need, sc, lib=None):
    """status: set | set_far | rig | vehicle | ambient | library | missing (needs generation)."""
    lib = library() if lib is None else lib
    slug, bg = need["slug"], sc.get("set")
    if slug.startswith("rig:"):
        return "rig"
    if slug.startswith("vehicle:"):
        ride = sc.get("ride") or {}
        if ride or "mobil" in (bg or "") or "angkot" in (bg or "") or in_set(bg, slug, slug.split(":")[1])[0]:
            return "vehicle"
        if slug == "vehicle:motor" and "motor_parkir" in lib:     # a parked bike (bebek_biru rig) beside the rider
            need["slug"] = "motor_parkir"
            return "library"
        return "vehicle_missing"
    if slug.startswith("ambient:"):
        return "ambient"
    ok, span = in_set(bg, slug, need["obj"], need.get("english"))
    if ok:
        need["set_span"] = span
        return "set" if span is None else "set_pos"
    if slug in lib:
        return "library"
    return "missing"


# =================================================================== generation
STYLE_PROMPT = (
    "{what}. Flat 2D cartoon vector prop for an Indonesian comedy cartoon: thick dark brown-black outline (#261C1E) "
    "around the silhouette and main parts, flat muted colours with at most one darker shade per surface, no gradients, "
    "no text, no logo, straight front/side orthographic view, single object centred and fully visible, plain pure "
    "white background, no floor, no shadow.")


def _gemini_image(prompt, log=log_default):
    keys = _keys()
    last = None
    for model in IMAGE_MODELS:
        if model in _DEAD:
            continue
        for kn, key in keys:
            body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                                   "x-goog-api-key": key})
            try:
                d = json.load(urllib.request.urlopen(req, timeout=120))
                for p in d["candidates"][0]["content"]["parts"]:
                    if "inlineData" in p:
                        log(f"image via {model}/{kn}")
                        return Image.open(io.BytesIO(base64.b64decode(p["inlineData"]["data"]))).convert("RGB"), model
                last = f"{model}:no image"
            except urllib.error.HTTPError as e:
                last = f"{model}/{kn}:HTTP{e.code}"
                if e.code == 404:
                    _DEAD.add(model)
                    break
            except Exception as e:  # noqa
                last = f"{model}/{kn}:{type(e).__name__}"
    raise RuntimeError(f"gemini image unavailable ({last})")


def _pollinations(prompt, seed=7, tries=4, log=log_default):
    url = (f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt[:900])}?width=768&height=768&nologo=true"
           f"&seed={seed}")
    last = None
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=150)
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
            log("image via pollinations")
            return im.crop((0, 0, im.width, int(im.height * 0.94))), "pollinations"   # drop the corner mark
        except Exception as e:  # noqa
            last = e
            time.sleep(12 + 8 * i)
    raise RuntimeError(f"pollinations unavailable ({str(last)[:80]})")


def stylise(im):
    """AI picture on a light background -> transparent cutout in the house style (palette + INK contour)."""
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    h, w, _ = a.shape
    corners = np.concatenate([a[:8, :8].reshape(-1, 3), a[:8, -8:].reshape(-1, 3), a[-8:, :8].reshape(-1, 3), a[-8:, -8:].reshape(-1, 3)])
    bgc = np.median(corners, axis=0)
    diff = np.abs(a - bgc).sum(axis=2)
    cand = diff < 46
    # flood fill the background from the border (only connected near-bg pixels become transparent)
    bgmask = np.zeros((h, w), bool)
    stack = [(y, x) for x in range(w) for y in (0, h - 1)] + [(y, x) for y in range(h) for x in (0, w - 1)]
    while stack:
        y, x = stack.pop()
        if 0 <= y < h and 0 <= x < w and cand[y, x] and not bgmask[y, x]:
            bgmask[y, x] = True
            stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
    alpha = Image.fromarray(np.where(bgmask, 0, 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))
    q = im.convert("RGB").quantize(colors=14, method=Image.Quantize.MEDIANCUT).convert("RGB")
    rgba = q.convert("RGBA")
    rgba.putalpha(alpha)
    # INK contour like drama_rig.Cv.finish
    grow = alpha.filter(ImageFilter.GaussianBlur(max(2, w // 160))).point(lambda v: 0 if v < 3 else (255 if v > 14 else int((v - 3) * 255 / 11)))
    base = Image.new("RGBA", rgba.size, INK + (0,))
    base.putalpha(grow)
    base.alpha_composite(rgba)
    bb = base.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    return base.crop(bb) if bb else base


def qa_deterministic(im, max_cov=0.97):
    """Cheap checks on a cutout: real alpha, not a full rectangle, not touching the canvas edge everywhere,
    outline present, sane colour count. Returns (ok, details)."""
    import numpy as np
    a = np.asarray(im.getchannel("A"))
    rgb = np.asarray(im.convert("RGB")).astype(np.int16)
    op = a > 128
    cov = float(op.mean()) if op.size else 0.0
    semi = float(((a > 10) & (a < 245)).mean())
    ink = float((np.abs(rgb - np.array(INK)).sum(axis=2) < 60)[op].mean()) if op.any() else 0.0
    edge = np.concatenate([op[0], op[-1], op[:, 0], op[:, -1]]).mean()
    d = dict(coverage=round(cov, 3), semi_alpha=round(semi, 3), ink_ratio=round(ink, 3), edge_fill=round(float(edge), 3),
             size=list(im.size))
    ok = 0.08 <= cov <= max_cov and semi < 0.25 and ink >= 0.03 and min(im.size) >= 24
    d["ok"] = bool(ok)
    return ok, d


JUDGE_SYSTEM = (
    "You are the art director of a flat-vector 2D Indonesian cartoon. You get a candidate PROP cutout (PNG on a grey "
    "checker) and the name it should depict. Score strictly. Return JSON {\"recognisable\":true|false,\"seen\":\"what "
    "you see\",\"style_match\":1-10,\"clean_cutout\":1-10,\"notes\":\"short\"}. style_match: thick dark outline, flat "
    "colours, simple shapes, no photo texture, no gradients. clean_cutout: no leftover background, no halo, whole object.")


def qa_judge(im, name, log=log_default):
    bg = Image.new("RGBA", (im.width + 40, im.height + 40), (150, 150, 150, 255))
    for y in range(0, bg.height, 20):
        for x in range(0, bg.width, 20):
            if (x // 20 + y // 20) % 2:
                bg.paste((175, 175, 175, 255), (x, y, x + 20, y + 20))
    bg.alpha_composite(im, (20, 20))
    bg = bg.convert("RGB")
    bg.thumbnail((640, 640))
    buf = io.BytesIO()
    bg.save(buf, "JPEG", quality=88)
    res, via = gemini_json([{"text": f"Prop name: {name}"},
                            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}],
                           JUDGE_SYSTEM, log=log)
    res["via"] = via.split("/")[0]
    res["ok"] = bool(res.get("recognisable")) and int(res.get("style_match") or 0) >= 6 and int(res.get("clean_cutout") or 0) >= 6
    return res


def _vehicle_sprite(vid="bebek_biru"):
    import drama_vehicles as V
    im, _info = V.sprite_rgba(vid, None, 0.0, 3.0)
    bb = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop(bb)
    return im, (im.width / 2, im.height)


def make(name, style="pararel", prefer_ai=False, judge=True, force=False, drive=True, log=log_default, aliases=(),
         english=None, anchor=None, height=None):
    """Reuse-or-create a library prop. Returns meta dict (meta['path'] = PNG). Raises RuntimeError if every
    generator failed QA (caller decides HOLD)."""
    lib = library()
    slug = find(name, lib)
    if slug and slug in lib and not force:
        m = dict(lib[slug], path=str(LIB / slug / "prop.png"), reused=True)
        log(f"reuse library prop '{slug}' for '{name}'")
        return m
    slug = slug or slugify(name)
    lex = LEX.get(slug)
    ids, ens, anc, hw, scale = lex if lex else ([norm(name)], [english] if english else [], anchor or "floor",
                                                 height or 250, "medium")
    anc, hw = anchor or anc, height or hw
    from drama_props import recipes as RC
    tried, img, source, judge_res = [], None, None, None
    order = ["recipe", "gemini", "pollinations"] if not prefer_ai else ["gemini", "pollinations", "recipe"]
    if slug == "motor_parkir":
        order = ["vehicle"] + order
    for gen in order:
        try:
            if gen == "vehicle":
                img, anchor_px = _vehicle_sprite("bebek_biru")
            elif gen == "recipe":
                if slug not in RC.RECIPES:
                    continue
                img, anchor_px = RC.render(slug, seed_text=norm(name))
            else:
                what = english or (ens[0] if ens else name)
                prompt = STYLE_PROMPT.format(what=f"{what} ({name})")
                raw, _m = _gemini_image(prompt, log=log) if gen == "gemini" else _pollinations(prompt, log=log)
                img = stylise(raw)
                anchor_px = (img.width / 2, img.height)
            ok, det = qa_deterministic(img, max_cov=1.0 if gen in ("recipe", "vehicle") else 0.97)
            if not ok:
                tried.append(f"{gen}:qa {det}")
                img = None
                continue
            judge_res = None
            if judge:
                try:
                    judge_res = qa_judge(img, f"{name} ({ens[0] if ens else ''})", log=log)
                except Exception as e:  # noqa
                    judge_res = dict(ok=None, error=str(e)[:80])
                if judge_res.get("ok") is False and gen not in ("recipe", "vehicle"):
                    tried.append(f"{gen}:judge {judge_res}")
                    img = None
                    continue
            source = gen
            break
        except Exception as e:  # noqa
            tried.append(f"{gen}:{str(e)[:90]}")
            img = None
    if img is None:
        raise RuntimeError(f"no generator produced a usable '{name}': " + " | ".join(tried))
    d = LIB / slug
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / "prop.png", optimize=True)
    px_per_world = img.height / float(hw)
    meta = dict(name=name if not lex else slug.replace("_", " "), slug=slug,
                aliases=sorted(set([norm(a) for a in ids] + ([norm(name)] if norm(name) not in ids else []) + [norm(a) for a in aliases])),
                aliases_en=list(ens), anchor=anc, height_world=hw, width_world=round(img.width / px_per_world),
                scale=scale, anchor_px=[round(anchor_px[0], 1), round(anchor_px[1], 1)], px_per_world=round(px_per_world, 4),
                grip=[0.5, 0.45] if anc == "held" else None, style=style,
                style_tags=["flat-vector", "ink-outline #261C1E", "muted palette", "pararel-story"],
                source=source, qa=dict(deterministic=qa_deterministic(img)[1], judge=judge_res, tried=tried),
                created=now_wita(), version=VERSION)
    _meta_path(slug).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"new library prop '{slug}' ({source}, {img.width}x{img.height}) judge={None if not judge_res else judge_res.get('ok')}")
    if drive:
        drive_copy_async(d / "prop.png", f"{slug}.png")
    meta["path"] = str(d / "prop.png")
    meta["reused"] = False
    return meta


# =================================================================== Drive copy (non-blocking, never raises)
_DRIVE_THREADS = []
DRIVE_LOG = []


def _drive_token():
    env = {p: os.environ.get(f"LOKI_GDRIVE_{p}") for p in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")}
    if not all(env.values()):
        raise RuntimeError("LOKI_GDRIVE_* OAuth not in env")
    data = urllib.parse.urlencode(dict(client_id=env["CLIENT_ID"], client_secret=env["CLIENT_SECRET"],
                                       refresh_token=env["REFRESH_TOKEN"], grant_type="refresh_token")).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data, timeout=30))["access_token"]


def _drive_call(tok, method, url, body=None, headers=None):
    h = {"Authorization": f"Bearer {tok}"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    return json.load(urllib.request.urlopen(req, timeout=120))


def _drive_upload(path, name):
    tok = _drive_token()
    q = urllib.parse.quote(f"'{DRIVE_ROOT}' in parents and name='{DRIVE_FOLDER_NAME}' and "
                           "mimeType='application/vnd.google-apps.folder' and trashed=false")
    api = "https://www.googleapis.com/drive/v3/files"
    r = _drive_call(tok, "GET", f"{api}?q={q}&fields=files(id)&supportsAllDrives=true&includeItemsFromAllDrives=true")
    if r.get("files"):
        folder = r["files"][0]["id"]
    else:
        folder = _drive_call(tok, "POST", f"{api}?supportsAllDrives=true", json.dumps(
            dict(name=DRIVE_FOLDER_NAME, mimeType="application/vnd.google-apps.folder", parents=[DRIVE_ROOT])).encode(),
            {"Content-Type": "application/json"})["id"]
    q = urllib.parse.quote(f"'{folder}' in parents and name='{name}' and trashed=false")
    old = _drive_call(tok, "GET", f"{api}?q={q}&fields=files(id)&supportsAllDrives=true").get("files") or []
    data = Path(path).read_bytes()
    bnd = "bt62propboundary"
    meta = {"name": name} if old else {"name": name, "parents": [folder]}
    body = (f"--{bnd}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n--{bnd}\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + data + f"\r\n--{bnd}--".encode()
    up = "https://www.googleapis.com/upload/drive/v3/files"
    hdr = {"Content-Type": f"multipart/related; boundary={bnd}"}
    if old:     # owner rule: replace the old file instead of piling up duplicates
        return _drive_call(tok, "PATCH", f"{up}/{old[0]['id']}?uploadType=multipart&supportsAllDrives=true", body, hdr)["id"]
    return _drive_call(tok, "POST", f"{up}?uploadType=multipart&supportsAllDrives=true", body, hdr)["id"]


def drive_copy_async(path, name):
    """Copy a prop PNG to Drive 'Prop Library' in a daemon thread. Never blocks / raises in production."""
    if os.environ.get("DRAMA_PROPS_DRIVE", "1") == "0":
        return None

    def run():
        try:
            fid = _drive_upload(path, name)
            DRIVE_LOG.append(dict(name=name, ok=True, id=fid))
        except Exception as e:  # noqa
            DRIVE_LOG.append(dict(name=name, ok=False, error=type(e).__name__ + ": " + str(e)[:80]))
    t = threading.Thread(target=run, daemon=True)
    t.start()
    _DRIVE_THREADS.append(t)
    return t


def wait_drive(timeout=60):
    end = time.time() + timeout
    for t in _DRIVE_THREADS:
        t.join(max(0.0, end - time.time()))
    return list(DRIVE_LOG)


# =================================================================== gate (pre-render, episode JSON)
REQUIRED = ("interact", "point")


def gate_episode(ep, use_ai=True, generate=True, names=None, log=log_default, judge=True, drive=True):
    """Find every referenced object, make sure each one exists somewhere drawable (generating library props),
    store the plan on the scenes (sc['_prop_needs']) for the build_module staging hook. Returns the report."""
    lib = library()
    rep = dict(version=VERSION, scenes=[], hold_reasons=[], flags=[], generated=[], reused=[])
    for si, sc in enumerate(ep.get("scenes") or []):
        if not isinstance(sc, dict) or not sc.get("set"):
            continue
        needs = []
        for o in extract(sc, use_ai=use_ai, lib=lib, names=names, log=log):
            if o["relation"] not in REQUIRED:
                continue
            st = resolve(o, sc, lib)
            if st == "missing" and generate:
                try:
                    m = make(o["obj"] if not o["slug"].startswith("new:") else o["obj"], english=o.get("english"),
                             judge=judge, drive=drive, log=log)
                    lib = library()
                    o["slug"] = m["slug"]
                    st = "library"
                    (rep["reused"] if m.get("reused") else rep["generated"]).append(m["slug"])
                except Exception as e:  # noqa
                    o["error"] = str(e)[:200]
            elif st == "library":
                rep["reused"].append(o["slug"])
            o["status"] = st
            needs.append(o)
            tag = f"scene {si + 1} ({sc.get('set')}): {o.get('who')} {o['relation']} '{o['obj']}'"
            confirmed = o.get("by") == "keyword" or o["slug"] in LEX
            o["confirmed"] = confirmed
            if st == "missing":
                (rep["hold_reasons"] if (o["relation"] == "interact" and confirmed) else rep["flags"]).append(
                    f"PROPS {tag} tidak ada di layar dan gagal dibuat")
            elif st in ("vehicle_missing",):
                rep["flags"].append(f"PROPS {tag}: kendaraan tidak ada di adegan (pakai ride / set kendaraan)")
            elif st == "ambient":
                rep["flags"].append(f"PROPS {tag}: hewan/tanaman ambient (cek muncul)")
        sc["_prop_needs"] = needs
        rep["scenes"].append(dict(idx=si, set=sc.get("set"), needs=[{k: v for k, v in n.items() if k != "line_text"} for n in needs]))
    rep["generated"] = sorted(set(rep["generated"]))
    rep["reused"] = sorted(set(rep["reused"]))
    return rep


# =================================================================== staging (build_module hook)
def _say_index(beats, who, text):
    for i, b in enumerate(beats):
        if b[0] == "say" and b[1] == who and (text is None or b[2] == text):
            return i
    for i, b in enumerate(beats):
        if b[0] == "say" and b[1] == who:
            return i
    return None


def _x_at(scn, beats, who, idx):
    x = float(scn["actors"][who]["x"])
    for b in beats[:idx]:
        if b[0] in ("walk", "run") and b[1] == who:
            x = float(b[2])
    return x


def _others_at(scn, beats, who, idx):
    return {c: _x_at(scn, beats, c, idx) for c in scn["actors"] if c != who}


def _floor_ok(bg, x, y, half):
    try:
        import drama_zones as Z
        if Z.is_cabin(bg):
            return False
        for xx in (x - half * 0.8, x, x + half * 0.8):
            if Z.is_water(bg, xx, y) or not Z.is_walkable(bg, xx, y):
                return False
        return True
    except Exception:  # noqa
        return 60 + half <= x <= 1860 - half


def _frame_cam(ax, ox, ow):
    lo, hi = min(ax - BODY_HALF - 40, ox - ow / 2 - 40), max(ax + BODY_HALF + 40, ox + ow / 2 + 40)
    span = max(hi - lo, 500.0)
    z = max(1.0, min(1.6, 1920 * 0.86 / span))
    cy = 1000 - 0.42 * 1080 / z
    return ("pt", round((lo + hi) / 2, 1), round(cy, 1), round(z, 3))


def _place_beside(scn, bg, ax, ay, others, w, side_pref):
    """(x, side, depth) for a floor prop of width w next to an actor at ax, on walkable floor, never over another
    character. Tier 1: clear of the actor. Tier 2: half BEHIND the actor (he stands at its edge, touching it)."""
    for gap in (10.0, 60.0, 120.0):
        for side in (side_pref, -side_pref):
            x = ax + side * (BODY_HALF + gap + w / 2)
            if not (40 + w / 2 <= x <= 1880 - w / 2):
                continue
            if any(abs(x - ox) < w / 2 + BODY_HALF + 10 for ox in others.values()):
                continue
            if _floor_ok(bg, x, ay - 14, w / 2):
                return x, side, 14.0
    for frac in (0.42, 0.3, 0.15):
        for side in (side_pref, -side_pref):
            x = ax + side * w * frac
            x = min(max(x, 40 + w / 2), 1880 - w / 2)
            if any(abs(x - ox) < w / 2 + BODY_HALF * 0.6 for ox in others.values()):
                continue
            if _floor_ok(bg, x, ay - 60, w / 2):
                return x, side, 60.0
    return None, None, None


def stage_scene(sc, scn, log=log_default):
    """Mutates the drama_yt scene dict `scn` so each needed object is visibly next to its character."""
    needs = sc.get("_prop_needs")
    if needs is None:
        try:
            needs = [dict(o, status=resolve(o, sc)) for o in keyword_extract(sc) if o["relation"] in REQUIRED]
        except Exception:  # noqa
            needs = []
    if not needs or scn.get("ride"):
        return scn
    lib = library()
    beats = scn["beats"]
    bg = scn["bg"]
    props = scn.setdefault("props", {})
    for n in needs:
        who = n.get("who") if n.get("who") in scn["actors"] else (next(iter(scn["actors"]), None))
        if who is None or n.get("status") in ("rig", "vehicle", "ambient", "vehicle_missing", "missing", "set"):
            n["staged"] = n.get("status")
            continue
        idx = _say_index(beats, who, n.get("line_text"))
        if idx is None:
            idx = next((i for i, b in enumerate(beats) if b[0] == "say"), len(beats))
        ax = _x_at(scn, beats, who, idx)
        ay = float(scn["actors"][who].get("y") or 1000.0)
        others = _others_at(scn, beats, who, idx)
        say = beats[idx] if idx < len(beats) and beats[idx][0] == "say" else None
        if n["status"] == "set_pos":
            x0, x1 = n["set_span"]
            ow, oc = x1 - x0, (x0 + x1) / 2
            dist = max(0.0, x0 - (ax + BODY_HALF), (ax - BODY_HALF) - x1)
            if n["relation"] == "interact" and dist > NEAR:
                tgt, moves = None, []
                for side in ((-1, 1) if ax < oc else (1, -1)):
                    t = (x0 - 30) if side < 0 else (x1 + 30)
                    if 80 <= t <= 1840 and all(abs(t - ox) >= MIN_GAP for ox in others.values()):
                        tgt = t
                        break
                if tgt is None:     # someone stands there: he steps aside (away from the walker, no crossing)
                    t = (x0 - 30) if ax < oc else (x1 + 30)
                    if 80 <= t <= 1840:
                        moves, ok_ = [], True
                        for c, ox in sorted(others.items(), key=lambda kv: abs(kv[1] - t)):
                            if abs(t - ox) >= MIN_GAP:
                                continue
                            s_ = 1 if ox >= t else -1
                            nx = t + s_ * MIN_GAP
                            # stand clear of the object too (never in front of what the walker touches)
                            nx = max(nx, x1 + BODY_HALF + 20) if s_ > 0 else min(nx, x0 - BODY_HALF - 20)
                            crossing = (ax < t and ox < ax) or (ax > t and ox > ax)
                            if not (80 <= nx <= 1840) or crossing or any(abs(nx - v) < MIN_GAP for k_, v in others.items() if k_ != c):
                                ok_ = False
                                break
                            try:
                                import drama_zones as Z
                                if not Z.is_walkable(bg, nx, float(scn["actors"][c].get("y") or 1000.0)):
                                    ok_ = False
                                    break
                            except Exception:  # noqa
                                pass
                            moves.append((c, nx))
                        if ok_:
                            tgt = t
                if tgt is not None:
                    for c, nx in moves:
                        beats.insert(idx, ("walk", c, round(nx, 1), round(max(0.8, min(2.0, abs(nx - others[c]) / 420)), 2), False))
                        idx += 1
                    beats.insert(idx, ("walk", who, round(tgt, 1), round(max(0.8, min(2.2, abs(tgt - ax) / 420)), 2)))
                    beats.insert(idx, ("cam", "wide"))
                    idx += 2
                    ax = tgt
                    n["staged"] = f"walk_to_set_object x={round(tgt)}" + (f" ({', '.join(c for c, _ in moves)} steps aside)" if moves else "")
                else:
                    n["status"] = "library_fallback"
            if n["status"] == "set_pos":
                if say is not None:
                    say[3]["cam"] = _frame_cam(ax, oc, ow)
                n.setdefault("staged", "set_object_in_frame")
                n["near"] = True
                continue
            n["slug"] = find(n["obj"], lib) or n["slug"]
            if n["slug"] not in lib:
                try:
                    make(n["obj"], log=log, judge=False)
                    lib = library()
                except Exception as e:  # noqa
                    n["staged"] = f"failed: {str(e)[:60]}"
                    continue
        m = lib.get(n["slug"])
        if not m:
            n["staged"] = "failed: not in library"
            continue
        kind = f"lib:{n['slug']}"
        if m.get("anchor") == "held" and m.get("height_world", 999) <= 280:
            # in the hand for this line (and the rest pose right after it)
            if say is not None:
                say[3]["prop"] = kind
                for b in beats[idx + 1: idx + 3]:
                    if b[0] == "set" and b[1] == who and "prop" in b[2]:
                        b[2]["prop"] = kind
                        break
                n["staged"] = "held_in_hand"
                n["near"] = True
                continue
        w = float(m.get("width_world") or 200)
        if any(p.get("kind") == kind for p in props.values()):
            n["staged"] = "already_placed"
            n["near"] = True
            continue
        side_pref = 1 if ax < 960 else -1
        x, side, depth = _place_beside(scn, bg, ax, ay, others, w, side_pref)
        if x is None:
            n["staged"] = "failed: no free floor next to the actor"
            continue
        pid = f"auto_{n['slug']}"
        lift = 0.0
        if m.get("anchor") in ("table", "held"):
            tm = lib.get("meja")
            if tm is None:
                try:
                    tm = make("meja", log=log, judge=False)
                except Exception:  # noqa
                    tm = None
            if tm is not None:
                props[f"auto_meja_{n['slug']}"] = dict(kind="lib:meja", x=round(x, 1), y=round(ay - depth - 2, 1))
                lift = float(tm.get("height_world") or 270) - 6
        props[pid] = dict(kind=kind, x=round(x, 1), y=round(ay - (depth if m.get("anchor") != "flat" else -6), 1), lift=lift)
        if say is not None:
            say[3]["cam"] = _frame_cam(ax, x, w)
            if say[3].get("look") in (None, "auto"):
                pass
        n["staged"] = f"placed x={round(x)} side={'right' if side > 0 else 'left'}" + (" on table" if lift else "")
        n["near"] = True
    scn["prop_plan"] = [dict(obj=n["obj"], slug=n["slug"], who=n.get("who"), status=n.get("status"), staged=n.get("staged"))
                        for n in needs]
    return scn


def staging_problems(ep):
    """After build_module: interact objects that could not be put next to the character (-> HOLD)."""
    out = []
    for si, sc in enumerate(ep.get("scenes") or []):
        for n in sc.get("_prop_needs") or []:
            if n["relation"] == "interact" and n.get("confirmed", True) and str(n.get("staged", "")).startswith("failed"):
                out.append(f"PROPS scene {si + 1}: {n.get('who')} '{n['obj']}' {n['staged']}")
    return out


# =================================================================== rendering helpers (drama_yt / drama_rig hooks)
_SPR = {}


def _load(slug):
    if slug not in _SPR:
        p = LIB / slug / "prop.png"
        m = json.loads(_meta_path(slug).read_text(encoding="utf-8"))
        _SPR[slug] = (Image.open(p).convert("RGBA"), m)
    return _SPR[slug]


def sprite(kind, z):
    """('lib:<slug>', camera zoom) -> (RGBA, pivot) scaled to world size, pivot at the floor anchor."""
    slug = kind.split(":", 1)[1]
    key = (slug, round(z, 2))
    hit = _SPR.get(key)
    if hit:
        return hit
    im, m = _load(slug)
    k = z / float(m.get("px_per_world") or 1.5)
    out = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    ax, ay = m.get("anchor_px") or (im.width / 2, im.height)
    _SPR[key] = (out, (ax * k, ay * k))
    if len(_SPR) > 400:
        _SPR.clear()
    return _SPR.get(key) or (out, (ax * k, ay * k))


def held_sprite(kind, kk):
    """Hand-held library prop for drama_rig (kk = px per rig unit). Pivot = grip point."""
    slug = kind.split(":", 1)[1]
    im, m = _load(slug)
    z = kk / WORLD_PER_RIG
    spr, _pv = sprite(kind, z)
    g = m.get("grip") or [0.5, 0.45]
    return spr, (spr.width * g[0], spr.height * g[1])


# =================================================================== CLI
def contact_sheet(slugs=None, out=None, cols=6, cell=300):
    lib = library()
    slugs = slugs or sorted(lib)
    from PIL import ImageDraw, ImageFont
    rows = (len(slugs) + cols - 1) // cols
    sh = Image.new("RGB", (cols * cell, rows * (cell + 40)), (214, 204, 186))
    d = ImageDraw.Draw(sh)
    try:
        f = ImageFont.truetype(str(ROOT / "drama_assets" / "fonts" / "Poppins-Bold.ttf"), 22)
    except Exception:  # noqa
        f = ImageFont.load_default()
    for i, s in enumerate(slugs):
        im = Image.open(LIB / s / "prop.png").convert("RGBA")
        im.thumbnail((cell - 30, cell - 30))
        x, y = (i % cols) * cell, (i // cols) * (cell + 40)
        sh.paste(im, (x + (cell - im.width) // 2, y + cell - 10 - im.height), im)
        d.text((x + cell / 2, y + cell + 16), f"{s} ({lib[s].get('source')})", fill=INK, font=f, anchor="mm")
    if out:
        sh.save(out, quality=90)
    return sh


def main(argv=None):
    ap = argparse.ArgumentParser(description="BT-62 prop library + prop consistency gate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make", help="reuse or create a library prop")
    mk.add_argument("name")
    mk.add_argument("--style", default="pararel")
    mk.add_argument("--english", default=None)
    mk.add_argument("--anchor", choices=["floor", "table", "held", "flat"], default=None)
    mk.add_argument("--height", type=float, default=None, help="world px (character ~640)")
    mk.add_argument("--ai", action="store_true", help="prefer Gemini/Pollinations over the vector recipe")
    mk.add_argument("--force", action="store_true", help="re-create even if the library has it")
    mk.add_argument("--no-judge", action="store_true")
    mk.add_argument("--no-drive", action="store_true")
    fd = sub.add_parser("find")
    fd.add_argument("name")
    sub.add_parser("list")
    ck = sub.add_parser("check", help="run the gate on an episode JSON (no render)")
    ck.add_argument("episode")
    ck.add_argument("--no-ai", action="store_true")
    ck.add_argument("--no-generate", action="store_true")
    ck.add_argument("--out", default=None)
    sh = sub.add_parser("sheet")
    sh.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "make":
        try:
            m = make(a.name, style=a.style, prefer_ai=a.ai, judge=not a.no_judge, force=a.force, drive=not a.no_drive,
                     english=a.english, anchor=a.anchor, height=a.height)
        except RuntimeError as e:
            print(json.dumps(dict(ok=False, error=str(e)), ensure_ascii=False))
            return 2
        dl = wait_drive(90) if not a.no_drive else []
        print(json.dumps(dict(ok=True, slug=m["slug"], path=m["path"], reused=m.get("reused"), source=m.get("source"),
                              qa=(m.get("qa") or {}).get("judge"), drive=dl), ensure_ascii=False))
        return 0
    if a.cmd == "find":
        s = find(a.name)
        print(json.dumps(dict(name=a.name, slug=s, in_library=bool(s and s in library())), ensure_ascii=False))
        return 0
    if a.cmd == "list":
        for s, m in library().items():
            print(f"{s:16s} {m.get('source', ''):12s} {m.get('anchor', ''):6s} h={m.get('height_world')}  {', '.join(m.get('aliases') or [])}")
        return 0
    if a.cmd == "check":
        ep = json.loads(Path(a.episode).read_text(encoding="utf-8"))
        rep = gate_episode(ep, use_ai=not a.no_ai, generate=not a.no_generate)
        txt = json.dumps(rep, ensure_ascii=False, indent=1)
        if a.out:
            Path(a.out).write_text(txt, encoding="utf-8")
        print(txt)
        wait_drive(60)
        return 1 if rep["hold_reasons"] else 0
    if a.cmd == "sheet":
        contact_sheet(out=a.out)
        return 0


if __name__ == "__main__":
    sys.exit(main())
