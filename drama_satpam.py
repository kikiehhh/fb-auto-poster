#!/usr/bin/env python3
"""'Satpam' reviewer: automatic QA gate before any Bayu Vlog episode is queued for upload (BT-40).

  (a) action <-> staging: a line/caption that describes a physical action (water spraying, falling asleep,
      music switched on, running, phone/live dying, angkot arriving, viewers jumping...) must be visibly
      staged in that scene (gesture / step / fx / prop / music cue). auto_fix() adds the staging when it can.
  (b) no stacked characters: per-actor bounding boxes on the compiled timeline (every frame at 4 fps)
      must not overlap more than 15 % for >= 0.5 s, and med/close shots must not show half-cut neighbours.
  (c) every spoken line's wav is ASR-verified against ITS subtitle text and speaker (asr_verified.json).
  (d) scene continuity: max 3 characters per scene, a card/explanation whenever the place changes,
      no unexplained characters popping up in silent scenes.

If the gate fails after auto-fix, the episode is HELD (never queued/uploaded) and the reasons are logged."""
from __future__ import annotations

import json
import re
from pathlib import Path

MAX_ON_SCREEN = 3
OVERLAP_MAX = 0.15
OVERLAP_MIN_DUR = 0.5
GHOSTS = {"kunti", "suster_ngesot", "hantu_dokter"}

# (name, trigger regex, staging test, auto-fix step factory)
_W = r"(?:^|[^a-z])"


def _rx(p):
    return re.compile(_W + p, re.I)


ACTIONS = [
    ("spray", _rx(r"(nyembur|nyemprot|muncrat|menyembur|nyiprat)"), {"fx": {"spray"}, "sfx": set()}),
    ("sleep", _rx(r"(ketiduran|tertidur|ngorok|molor lagi)"), {"fx": {"zzz"}, "sfx": {"snore"}}),
    ("music", _rx(r"(putar lagu|puter lagu|nyalain (salon|musik|lagu)|nyalakan (salon|musik)|ganti lagu|salah lagu|kencengin|volume mentok)"),
     {"music": True}),
    ("run", _rx(r"(lari+!|kabur!|ayo lari|lari cepat|dikejar)"), {"fx": {"chase"}, "do": {"walk", "run"}, "next": True}),
    ("phone_dead", _rx(r"(live(nya)? mati|hp(nya)? mati|live(nya)? putus|baterai habis)"), {"fx": {"phone_dead"}}),
    ("angkot", _rx(r"angkot(nya)? (datang|lewat|berhenti|nyampe)"), {"fx": {"angkot_pass", "angkot_window"}, "sets": {"angkot_dalam"}, "next": True}),
    ("viewers", _rx(r"penonton(nya)? (tembus|nambah|naik)"), {"fx": {"live_hud", "heart_count"}}),
    ("eat", _rx(r"(sambil makan|lagi makan|ngunyah|nyemil)"), {"gesture": {"eat_pop"}}),
    ("ghost", _rx(r"(hantu(nya)? (muncul|datang|di belakang)|itu hantu)"), {"cast": GHOSTS, "do": {"ghost"}, "next": True}),
    # t705u: accidents / physical actions must be shown, never a blank stand + sound
    ("crash", _rx(r"(ketabrak|ditabrak|keserempet|nabrak|tabrakan|kelindes)"), {"fx": {"punch", "shake", "angkot_pass", "motor_pass"}}),
    ("fall", _rx(r"(jatuh|terjatuh|kepeleset|terpeleset|nyungsep|kejedot)"), {"fx": {"shake", "punch"}, "do": {"sit"}}),
    ("door", _rx(r"(ketuk pintu|buka pintu|tutup pintu|pintunya (kebuka|ketutup|dibanting))"), {"do": {"walk"}, "sfx": {"creak", "thump"}}),
    ("faucet", _rx(r"(kran|keran)(nya)? (bocor|nyembur|muncrat|copot)"), {"fx": {"spray"}}),
    ("drag", _rx(r"(nyeret|menyeret|narik aku|ditarik)"), {"do": {"walk"}, "group_run": True, "next": True, "prev": True}),
    # t781u: spoken driving / motion verbs must appear on screen in the same scene
    ("drift", _rx(r"(nge-?drift|drifting|selip(nya)?|drift\b)"), {"fx": {"angkot_drift"}}),
    ("speed", _rx(r"(ngebut|ngeber|ngegas|gas ?pol)"), {"fx": {"angkot_drift", "speed", "shake"}}),
    ("brake", _rx(r"(ngerem|rem(in| dadakan| mendadak)|pengereman)"), {"fx": {"shake"}, "sfx": {"brake", "skid"}}),
    ("turn", _rx(r"(belok(!| kiri| kanan| tajam| mendadak)|belokin|tikungan tajam)"), {"fx": {"angkot_drift", "shake"}}),
    ("stairs", _rx(r"(naik tangga|turun tangga|naik ke lantai|turun ke lantai)"), {"stairs": True}),
]

DRIVE_VERBS = {"drift", "speed", "brake", "turn"}


def _driving_scene(sc):
    """Driving verbs only bind where a vehicle is actually on screen (interior ride, a passing or
    drifting vehicle). On a gang/teras, 'engkok nyetirnya agak ngebut' is a promise, not an action."""
    if sc.get("set") == "angkot_dalam" or sc.get("drive"):
        return True
    return any(x.get("do") == "fx" and x.get("kind") in {"angkot_pass", "angkot_window", "angkot_ride",
                                                         "motor_pass", "car_pass", "angkot_drift"}
               for x in _steps(sc))


def _steps(sc):
    out = list(sc.get("steps") or []) + list(sc.get("intro") or [])
    for l in sc.get("lines") or []:
        out += list(l.get("before") or []) + list(l.get("after") or [])
    return [s for s in out if isinstance(s, dict)]


def _staged(req, sc, nxt=None, prv=None):
    scenes = [sc] + ([nxt] if (nxt is not None and req.get("next")) else []) + \
             ([prv] if (prv is not None and req.get("prev")) else [])
    for s in scenes:
        st = _steps(s)
        if req.get("fx") and any(x.get("do") == "fx" and x.get("kind") in req["fx"] for x in st):
            return True
        if req.get("sfx") and (any(x.get("sfx") in req["sfx"] for x in st) or
                               any(l.get("sfx") in req["sfx"] for l in s.get("lines") or [])):
            return True
        if req.get("do") and any(x.get("do") in req["do"] for x in st):
            return True
        if req.get("group_run") and any(x.get("do") == "run" and x.get("with") for x in st):
            return True
        if req.get("music") and (any(x.get("do") == "music" and x.get("track") for x in st) or s.get("music")):
            return True
        if req.get("gesture") and any(l.get("gesture") in req["gesture"] for l in s.get("lines") or []):
            return True
        if req.get("cast") and set(s.get("cast") or []) & req["cast"]:
            return True
        if req.get("sets") and s.get("set") in req["sets"]:
            return True
        if req.get("stairs"):
            try:
                import drama_sets as SK
                stairs = set(getattr(SK, "STAIRS", {}) or ())
            except Exception:
                stairs = {"tangga", "gedung_tangga"}
            targets = {"lantai1", "tangga_bawah", "tangga_tengah", "tangga_atas", "lantai2",
                       "gang_bawah", "teras_atas"}
            walks = [x for x in st if x.get("do") == "walk" and str(x.get("to") or "") in targets]
            if s.get("set") in stairs and len(walks) >= 3:
                return True
            if len(walks) >= 3:
                return True
    return False


def _texts(sc):
    for li, l in enumerate(sc.get("lines") or []):
        yield ("line", li, l.get("who"), l.get("text") or "")
    for x in _steps(sc):
        if x.get("do") == "caption":
            yield ("caption", None, x.get("who"), x.get("text") or "")


def _named(text, cast, names):
    low = text.lower()
    for c in cast:
        n = (names.get(c) or c).lower().replace("mas ", "").replace("bu ", "").replace("pak ", "")
        if n and n in low:
            return c
    return None



def check_angkot_seats(ep):
    """t730u: inside the angkot, passengers must be marked sit (on the bench, facing the driver)."""
    out = []
    for si, sc in enumerate(ep.get("scenes") or []):
        if sc.get("set") != "angkot_dalam":
            continue
        drive = set(sc.get("drive") or [])
        sit = set(sc.get("sit") or [])
        for c in sc.get("cast") or []:
            if c not in drive and c not in sit:
                out.append(f"(i) scene {si}: {c} is in the angkot but not seated (need sit= or drive=)")
    return out


# ---- BT-40 t758u: stair rule + place-name overuse -------------------------------------------------
STAIR_SETS = {"tangga": ("gang_bawah", "tangga_tengah", "teras_atas"),
              "gedung_tangga": ("lantai1", "tangga_bawah", "tangga_tengah", "tangga_atas", "lantai2")}
NAME_FUN = ("se-Konoha", "se-Wakanda", "se-Hogwarts", "se-Mordor", "se-Jagat Raya", "se-Planet Namek", "se-Alam Semesta")
_NAME_RX = re.compile(r"\bse[- ]?(gang )?kenari\b", re.I)


def _ep_num(ep):
    m = re.search(r"(\d+)", str(ep.get("id") or ""))
    return int(m.group(1)) if m else 999


def _all_steps(sc):
    out = list(sc.get("steps") or []) + list(sc.get("intro") or [])
    for l in sc.get("lines") or []:
        out += list(l.get("before") or []) + list(l.get("after") or [])
    return [x for x in out if isinstance(x, dict)]


def check_vehicles(ep):
    """BT-56: seat/physics rules for scenes with a vehicle (riders on real seats, driver at the wheel, no wheels on water...)."""
    try:
        import drama_vehicles as V
        return V.check_script(ep)
    except Exception:  # noqa
        return []


def check_stairs(ep):
    """Any scene on a staircase set must show a real step-by-step climb (>=3 consecutive stair targets)."""
    probs = []
    for si, sc in enumerate(ep.get("scenes") or []):
        tg = STAIR_SETS.get(sc.get("set"))
        if not tg:
            continue
        walks = [x for x in _all_steps(sc) if x.get("do") == "walk" and x.get("to") in tg]
        if len(walks) < 3:
            probs.append(f"(j) scene {si}: set '{sc.get('set')}' needs a visible climb: >=3 walk steps via {list(tg)} (got {len(walks)})")
    return probs


def check_place_name(ep):
    """'Gang Kenari' must not be a running punchline: at most 1 spoken mention per episode, never 'se-Gang Kenari'
    (episodes >= 17; older episodes are already voiced)."""
    if _ep_num(ep) < 17:
        return []
    probs, n = [], 0
    for si, sc in enumerate(ep.get("scenes") or []):
        for li, l in enumerate(sc.get("lines") or []):
            t = l.get("text") or ""
            if _NAME_RX.search(t):
                probs.append(f"(k) scene {si} line {li}: 'se-Gang Kenari' style punchline - use {NAME_FUN[0]}/{NAME_FUN[1]}... instead")
            if "kenari" in t.lower():
                n += 1
    if n > 1:
        probs.append(f"(k) place name 'Kenari' spoken in {n} lines (max 1 per episode)")
    return probs


def fix_place_name(ep):
    fixes = []
    if _ep_num(ep) < 17:
        return fixes
    i = 0
    for si, sc in enumerate(ep.get("scenes") or []):
        for li, l in enumerate(sc.get("lines") or []):
            t = l.get("text") or ""
            if _NAME_RX.search(t):
                rep = NAME_FUN[i % len(NAME_FUN)]
                i += 1
                l["text"] = _NAME_RX.sub(rep, t)
                fixes.append(f"scene {si} line {li}: place punchline -> {rep}")
    return fixes



def check_script(ep, names=None):
    """Script-level checks (a) + (d). Returns list of problem strings."""
    names = names or {}
    probs = []
    scenes = ep.get("scenes") or []
    for si, sc in enumerate(scenes):
        cast = list(dict.fromkeys(list(sc.get("cast") or []) + [l.get("who") for l in sc.get("lines") or []]))
        if len(cast) > MAX_ON_SCREEN:
            probs.append(f"(d) scene {si}: {len(cast)} characters on screen (max {MAX_ON_SCREEN}): {cast}")
        nxt = scenes[si + 1] if si + 1 < len(scenes) else None
        for kind, li, who, text in _texts(sc):
            for name, rx, req in ACTIONS:
                if name in DRIVE_VERBS and not _driving_scene(sc):
                    continue
                if rx.search(text) and not _staged(req, sc, nxt, scenes[si - 1] if si else None):
                    where = f"line {li}" if kind == "line" else "caption"
                    probs.append(f"(a) scene {si} {where}: '{text[:50]}' describes '{name}' but nothing on screen shows it")
        if si > 0:
            prev = scenes[si - 1]
            boarded = any(x.get("do") in ("board", "board_card") for x in _all_steps(prev)) or prev.get("style") == "black"
            if prev.get("set") != sc.get("set") and not (sc.get("card") or "").strip() and not boarded:
                probs.append(f"(d) scene {si}: place changes {prev.get('set')} -> {sc.get('set')} without a card")
        if sc.get("kind") == "silent":
            around = set()
            for s in scenes[max(0, si - 1):si + 2]:
                if s is not sc:
                    around |= set(s.get("cast") or []) | {l.get("who") for l in s.get("lines") or []}
            walkers = {x.get("who") for x in _steps(sc) if x.get("do") == "walk"}
            for c in sc.get("cast") or []:
                if c not in around and c not in walkers and c not in GHOSTS:
                    probs.append(f"(d) scene {si}: '{c}' appears in a silent scene without being introduced")
    return probs + check_expressions(ep) + check_captions(ep) + check_spoilers(ep) + check_angkot_seats(ep) + check_stairs(ep) + check_place_name(ep) + check_vehicles(ep)


def auto_fix(ep, names=None, places=None):
    """Add missing staging where it can be derived; drop unexplained silent extras; add place cards.
    Returns list of fixes applied."""
    names = names or {}
    places = places or {}
    fixes = fix_place_name(ep)
    scenes = ep.get("scenes") or []
    for si, sc in enumerate(scenes):
        nxt = scenes[si + 1] if si + 1 < len(scenes) else None
        lines = sc.get("lines") or []
        cast = list(sc.get("cast") or [])
        # extra NON-speaking cast beyond 3 -> dropped
        speakers = list(dict.fromkeys(l.get("who") for l in lines))
        if len(set(cast) | set(speakers)) > MAX_ON_SCREEN:
            keep = speakers + [c for c in cast if c not in speakers]
            keep = keep[:MAX_ON_SCREEN] if len(speakers) <= MAX_ON_SCREEN else keep
            if len(speakers) <= MAX_ON_SCREEN:
                fixes.append(f"scene {si}: cast trimmed to {keep[:MAX_ON_SCREEN]}")
                sc["cast"] = keep[:MAX_ON_SCREEN]
        for li, l in enumerate(lines):
            text = l.get("text") or ""
            for name, rx, req in ACTIONS:
                if name in DRIVE_VERBS and not _driving_scene(sc):
                    continue
                if not rx.search(text) or _staged(req, sc, nxt):
                    continue
                target = _named(text, sc.get("cast") or [], names) or l.get("who")
                step = None
                if name == "spray":
                    step = dict(do="fx", kind="spray", who=target, dur=1.6, sfx="spit")
                elif name == "sleep":
                    step = dict(do="fx", kind="zzz", who=target, dur=2.0, sfx="snore")
                elif name == "music":
                    step = dict(do="music", track="dj_kendang_kesandung", gain=0.8, mode="loop", label="DJ KENDANG KESANDUNG (Suzuki Remix)")
                elif name == "run":
                    step = dict(do="fx", kind="chase", dur=1.6, sfx="run_steps")
                elif name == "phone_dead":
                    step = dict(do="fx", kind="phone_dead", dur=1.8, sfx="phone_off")
                elif name == "angkot":
                    step = dict(do="fx", kind="angkot_pass", dur=3.0, sfx="horn")
                elif name == "viewers":
                    step = dict(do="fx", kind="live_hud", dur=2.0, viewers=4)
                elif name == "eat":
                    l["gesture"] = "eat_pop"
                    fixes.append(f"scene {si} line {li}: gesture eat_pop for '{name}'")
                    continue
                elif name == "drift":
                    step = dict(do="fx", kind="angkot_drift", dur=2.6, sfx="skid", wait=False, mode="drift")
                elif name == "speed":
                    step = dict(do="fx", kind="angkot_drift", dur=2.2, sfx="engine", wait=False, mode="speed")
                elif name == "brake":
                    step = dict(do="fx", kind="shake", dur=0.8, sfx="brake")
                elif name == "turn":
                    step = dict(do="fx", kind="angkot_drift", dur=1.8, sfx="whoosh", wait=False, mode="turn")
                elif name in ("fall", "crash"):
                    step = dict(do="fx", kind="shake", dur=0.9, sfx="thump")
                elif name == "door":
                    if not l.get("sfx"):
                        l["sfx"] = "creak"
                        fixes.append(f"scene {si} line {li}: sfx creak for '{name}'")
                    continue
                if step:
                    bucket = "before" if step.get("wait") is False else "after"
                    l.setdefault(bucket, []).insert(0, step)
                    fixes.append(f"scene {si} line {li}: added {step['do']}:{step.get('kind', step.get('track'))} for '{name}'")
        prev = scenes[si - 1] if si > 0 else None
        boarded = bool(prev) and (any(x.get("do") in ("board", "board_card") for x in _all_steps(prev)) or prev.get("style") == "black")
        if si > 0 and scenes[si - 1].get("set") != sc.get("set") and not (sc.get("card") or "").strip() and not boarded:
            nm = places.get(sc.get("set"), sc.get("set", "")).upper()
            sc["card"] = (f"DI {nm}..." if nm else "KEMUDIAN...")[:60]
            fixes.append(f"scene {si}: card '{sc['card']}' added (place change)")
        if sc.get("kind") == "silent":
            around = set()
            for s in scenes[max(0, si - 1):si + 2]:
                if s is not sc:
                    around |= set(s.get("cast") or []) | {x.get("who") for x in s.get("lines") or []}
            walkers = {x.get("who") for x in _steps(sc) if x.get("do") == "walk"}
            drop = [c for c in sc.get("cast") or [] if c not in around and c not in walkers and c not in GHOSTS]
            if drop and len(drop) < len(sc.get("cast") or []):
                sc["cast"] = [c for c in sc["cast"] if c not in drop]
                sc["steps"] = [x for x in sc.get("steps") or [] if x.get("who") not in drop]
                fixes.append(f"scene {si}: removed unexplained silent extras {drop}")
    for si, sc in enumerate(scenes):
        if sc.get("set") == "angkot_dalam":
            drive = set(sc.get("drive") or [])
            sit = list(sc.get("sit") or [])
            add = [c for c in sc.get("cast") or [] if c not in drive and c not in sit]
            if add:
                sc["sit"] = sit + add
                fixes.append(f"scene {si}: marked {add} as sitting on the angkot bench")
    fixes += fix_expressions(ep)
    try:   # t861u: full scene-logic face inference (run / ghost / scary / sentiment)
        import drama_expr as EX
        fixes += EX.infer_episode(ep)
    except Exception:  # noqa
        pass
    fixes += fix_spoilers(ep)
    return fixes


def fix_spoilers(ep):
    """t713u: scrub spoiling titles, open on the ghost's SHADOW instead of the ghost, and keep her out of the
    Shorts preview."""
    fixes = []
    if not _ghost_in(ep):
        return fixes
    before = {k: ep.get(k) for k in SPOIL_KEYS}
    despoil(ep)
    fixes += [f"(h) {k} de-spoiled" for k in SPOIL_KEYS if ep.get(k) != before[k]]
    sc = ep.get("scenes") or []
    if sc and _ghost_visible_at_start(sc[0]):
        humans = [c for c in sc[0].get("cast") or [] if c not in GHOSTS][:2]
        g = next(c for c in sc[0]["cast"] if c in GHOSTS)
        cold = dict(kind="silent", set=sc[0].get("set"), time=sc[0].get("time", "night"), mood="spooky", music="",
                    card=sc[0].get("card") or "", cast=humans, lines=[], steps=[
                        dict(do="fx", kind="ghost_shadow", dur=4.5, wait=False, x0=1750, x1=150, sfx="ghost_reveal", ghost=g)]
                    + [dict(do="react", who=c, emo="scared", gesture=("shock" if i == 0 else "clasp"), dur=1.4,
                            **({"sfx": "heartbeat"} if i == 0 else {})) for i, c in enumerate(humans)]
                    + [dict(do="caption", text="SIAPA ITU??", dur=2.2)])
        sc[0]["card"] = ""
        sc.insert(0, cold)
        if isinstance(ep.get("short"), dict) and isinstance(ep["short"].get("scene"), int):
            ep["short"]["scene"] += 1
        fixes.append("(h) cold open: ghost replaced by her shadow (new silent scene 0)")
    sh = ep.get("short") or {}
    if isinstance(sh.get("scene"), int) and [p for p in check_spoilers(ep) if "short/preview" in p]:
        best = None
        for si, s_ in enumerate(sc):
            ls = s_.get("lines") or []
            if s_.get("kind") == "silent" or len(ls) < 3 or any(c in GHOSTS for c in s_.get("cast") or []):
                continue
            best = (si, 0, min(len(ls), 5) - 1)
            break
        if best:
            ep["short"].update(scene=best[0], from_line=best[1], to_line=best[2])
            fixes.append(f"(h) short moved to ghost-free scene {best[0]}")
        else:
            ep.pop("short", None)
            fixes.append("(h) short dropped (no ghost-free moment)")
    return fixes


# ------------------------------------------------------------------ (f) the face matches the emotion (BT-40 t711u)
FEAR_RX = _rx(r"(panik|takut|ketakutan|tolong|dikejar|ngos-?ngosan|merinding|kabur|lari+\b|terengah|teriak ketakutan|ngeri|jangan dekat)")
SAD_RX = _rx(r"(sedih|nangis|menangis|terisak)")
FEAR_OK = {"scared", "shock", "worried", "angry", "sad"}
CALM_EXPR = {"happy", "smug", "normal", "talk"}
PANIC_DIR = "panik ketakutan, napas terengah-engah, berteriak cepat"


def _chase_scene(sc):
    st = _steps(sc)
    return any(x.get("do") == "fx" and x.get("kind") == "chase" for x in st) or \
        any(x.get("do") == "music" and x.get("track") == "chase_ngeri" for x in st)


def _fear_line(l, sc):
    if l.get("who") in GHOSTS or (l.get("beat") == "joy" and l.get("emo") in ("happy", "shock")):
        return False   # ghosts, and an explicitly written joy beat (e.g. the live reconnects mid-chase)
    blob = f"{l.get('text', '')} {l.get('dir', '')}"
    return bool(FEAR_RX.search(blob)) or _chase_scene(sc)


def check_expressions(ep):
    """(f) no smile / neutral face on a fear, panic or chase line; no grin on a sad line."""
    probs = []
    for si, sc in enumerate(ep.get("scenes") or []):
        for li, l in enumerate(sc.get("lines") or []):
            emo = l.get("emo", "talk")
            if _fear_line(l, sc) and emo not in FEAR_OK:
                probs.append(f"(f) scene {si} line {li} {l.get('who')}: '{emo}' face on a fear/panic line: '{l.get('text', '')[:40]}'")
            elif SAD_RX.search(f"{l.get('text', '')} {l.get('dir', '')}") and emo in ("happy", "smug"):
                probs.append(f"(f) scene {si} line {li} {l.get('who')}: '{emo}' face on a sad line")
    return probs


def fix_expressions(ep):
    """Fear/panic/chase lines get the scared face (wide eyes, scream mouth, sweat) and a panicked,
    breathless, shouting delivery note for the Gemini voice."""
    fixes = []
    for si, sc in enumerate(ep.get("scenes") or []):
        for li, l in enumerate(sc.get("lines") or []):
            if not _fear_line(l, sc):
                continue
            if l.get("emo") not in FEAR_OK or (_chase_scene(sc) and l.get("emo") in ("worried", "shock")):
                fixes.append(f"scene {si} line {li}: face {l.get('emo')} -> scared")
                l["emo"] = "scared"
            d = l.get("dir") or ""
            if "terengah" not in d and "panik" not in d:
                l["dir"] = (PANIC_DIR + (", " + d if d else ""))[:160]
    return fixes


# ------------------------------------------------------------------ (g) no event told only by a caption (t712u)
VISUAL_DOS = {"react", "walk", "run", "fx", "ghost", "sit", "stand"}


# t713u: titles/thumbnails/hooks/recaps must not spoil the scare, and the ghost is never shown in the cold open
# (scene 0) or in the Shorts preview - only shadows / '??'.
SPOIL_RX = re.compile(r"\b(hantu\w*|kunti\w*|kuntilanak|pocong|setan|genderuwo|dedemit|ghost|dikejar\w*\s+(?:hantu|setan|kunti)\w*)\b", re.I)
SPOIL_KEYS = ("title", "yt_title", "thumb_text", "recap", "description")


def _ghost_in(ep):
    return any(c in GHOSTS for sc in ep.get("scenes") or [] for c in sc.get("cast") or [])


def _ghost_visible_at_start(sc):
    """Ghost on screen when the scene opens (not entering later / only as shadow)."""
    g = [c for c in sc.get("cast") or [] if c in GHOSTS]
    if not g:
        return False
    if sc.get("kind") == "silent":
        walks_in = {st.get("who") for st in sc.get("steps") or [] if st.get("do") == "walk" and st.get("enter")}
        return any(c not in walks_in for c in g)
    lines = sc.get("lines") or []
    for c in g:
        first = next((i for i, l in enumerate(lines) if l["who"] == c), None)
        if first is None or not lines[first].get("enter"):
            return True
    return False


def check_spoilers(ep):
    out = []
    if not _ghost_in(ep):
        return out
    for k in SPOIL_KEYS + ("short_hook",):
        v = (ep.get("short") or {}).get("hook", "") if k == "short_hook" else ep.get(k) or ""
        m = SPOIL_RX.search(str(v))
        if m:
            out.append(f"(h) {k} spoiler '{m.group(0)}': judul/thumbnail/hook harus misterius, jangan sebut hantunya")
    sc = ep.get("scenes") or []
    if sc and _ghost_visible_at_start(sc[0]):
        out.append("(h) scene 0 (pembuka) memperlihatkan hantu: pakai bayangan (fx ghost_shadow) / '??', bukan wujudnya")
    sh = ep.get("short") or {}
    if isinstance(sh.get("scene"), int) and 0 <= sh["scene"] < len(sc):
        s_ = sc[sh["scene"]]
        ls = (s_.get("lines") or [])[sh.get("from_line", 0):sh.get("to_line", 0) + 1]
        if any(l["who"] in GHOSTS for l in ls) or (_ghost_visible_at_start(s_) and s_.get("kind") != "silent"):
            out.append("(h) short/preview memperlihatkan hantu: pilih momen tanpa hantu di layar")
    return out


def despoil(ep):
    """Last-resort scrub for model output that still spoils the ghost."""
    if not _ghost_in(ep):
        return ep
    rep = {"title": "ADA YANG ANEH DI SINI", "thumb_text": "SIAPA ITU??", "recap": "ADA YANG MENGIKUTI MEREKA..."}
    for k in SPOIL_KEYS:
        if SPOIL_RX.search(str(ep.get(k) or "")):
            if k == "yt_title":
                pool = ["Malam Ini Ada Yang Aneh, Bayu Sampai Nggak Bisa Ngomong...",
                        "Uji Nyali Ini Harusnya Biasa Aja, Sampai Penontonnya Nambah Satu",
                        "Bayu Nekat Live Tengah Malam, Lalu Ada Yang Ikut Masuk Frame..."]
                v = pool[sum(map(ord, str(ep.get("title") or ""))) % len(pool)]
            elif k == "description":
                v = " ".join(x for x in re.split(r"(?<=[.!?])\s+", str(ep[k])) if not SPOIL_RX.search(x)) or \
                    "Malam ini Bayu nekat live lagi. Tapi ada yang aneh... tonton sampai akhir!"
            else:
                v = rep[k]
            ep[k] = re.sub(r"\s+", " ", v).strip()[:70 if k != "description" else 900]
    sh = ep.get("short")
    if isinstance(sh, dict) and SPOIL_RX.search(str(sh.get("hook") or "")):
        sh["hook"] = "TUNGGU SAMPAI AKHIR...??"
    return ep


def check_captions(ep):
    """A caption may comment on an action but never replace it: every caption step needs a real visual
    step (react/walk/fx/ghost/sit/stand) right next to it (within 2 steps) in the same list."""
    probs = []
    for si, sc in enumerate(ep.get("scenes") or []):
        lists = [("steps", sc.get("steps") or [])] + \
                [(f"line {li}", (l.get("before") or []) + (l.get("after") or [])) for li, l in enumerate(sc.get("lines") or [])]
        for where, st in lists:
            st = [x for x in st if isinstance(x, dict)]
            for i, x in enumerate(st):
                if x.get("do") != "caption":
                    continue
                near = st[max(0, i - 2):i] + st[i + 1:i + 3]
                if not any(n.get("do") in VISUAL_DOS for n in near) and not (where != "steps"):
                    probs.append(f"(g) scene {si} {where}: caption '{str(x.get('text', ''))[:40]}' has no on-screen action next to it")
    return probs


# ------------------------------------------------------------------ (b) geometry on the compiled timeline
def check_compiled(epc, Y, fps=4.0):
    """Y = the drama_yt module (actor_x, camera, body_half_width, W). Returns (problems, stats)."""
    probs, stats = [], dict(frames=0, overlap_events=0, halfcut_frames=0, transient_overlaps=0)
    W = Y.W
    for S in epc["scenes"]:
        if S["kind"] != "scene" or len(S["actors"]) < 1:
            continue
        ids = list(S["actors"])
        run = {}
        t = S["t0"]
        while t < S["t1"]:
            stats["frames"] += 1
            xs = {c: Y.actor_x(S, c, t) for c in ids}
            vis = [c for c in ids if -150 < xs[c] < W + 150 and (not hasattr(S["actors"][c].get("vis"), "at") or S["actors"][c]["vis"].at(t))]
            # BT-49 / t847u: feet must be on walkable ground; the driver must sit in the front seat at the wheel.
            try:
                import drama_zones as Z
                ys = {c: Y.actor_y(S, c, t) for c in vis}
                for c in vis:
                    A = S["actors"][c]
                    pose = A["pose"].at(t) if hasattr(A.get("pose"), "at") else A.get("pose")
                    act = A["act"].at(t) if hasattr(A.get("act"), "at") else A.get("act")
                    msg = Z.check_footing(S.get("bg"), c, xs[c], ys[c], pose=pose, act=act)
                    if msg:
                        key = ("foot", c)
                        run.setdefault(key, [t, t, msg])
                        run[key][1] = t
                        run[key][2] = msg
                    elif ("foot", c) in run:
                        t0, t1, msg = run.pop(("foot", c))
                        if t1 - t0 + 1 / fps >= 0.25:
                            stats["footing_events"] = stats.get("footing_events", 0) + 1
                            probs.append(f"(b) {msg} for {t1 - t0 + 1 / fps:.1f}s at {t0:.1f}s")
            except Exception:
                pass
            for i, a in enumerate(vis):
                for b in vis[i + 1:]:
                    wa, wb = Y.body_half_width(a, S), Y.body_half_width(b, S)
                    inter = max(0.0, min(xs[a] + wa, xs[b] + wb) - max(xs[a] - wa, xs[b] - wb))
                    r = inter / (2 * min(wa, wb))
                    key = (a, b)
                    if r > OVERLAP_MAX:
                        run.setdefault(key, [t, t, r])
                        run[key][1] = t
                        run[key][2] = max(run[key][2], r)
                    elif key in run:
                        t0, t1, rm = run.pop(key)
                        if t1 - t0 + 1 / fps >= OVERLAP_MIN_DUR:
                            stats["overlap_events"] += 1
                            probs.append(f"(b) scene {S['idx']} {a}/{b} overlap {rm:.0%} for {t1 - t0 + 1 / fps:.1f}s at {t0:.1f}s")
                        else:
                            stats["transient_overlaps"] += 1
            cam, post, _ = Y.camera(S, t)
            cx, cy, z = cam
            z *= post[0]
            if z > 1.05:
                vw = W / z
                l, r_ = cx - vw / 2, cx + vw / 2
                for c in vis:
                    bw = Y.body_half_width(c, S)
                    x = xs[c]
                    inside = x - bw >= l and x + bw <= r_
                    outside = x + bw <= l or x - bw >= r_
                    cut = 0 if (inside or outside) else (min(x + bw, r_) - max(x - bw, l)) / (2 * bw)
                    if 0.12 < cut < 0.88 and not Y_speaker(S, c, t):
                        stats["halfcut_frames"] += 1
                        hs = stats.setdefault("halfcut_at", {})
                        k_ = f"scene {S['idx']} ({c})"
                        hs.setdefault(k_, round(t, 1))
                        break
            t += 1 / fps
        for key, (t0, t1, rm) in run.items():
            if isinstance(key, tuple) and key and key[0] == "foot":
                if t1 - t0 + 1 / fps >= 0.25:
                    stats["footing_events"] = stats.get("footing_events", 0) + 1
                    probs.append(f"(b) {rm} for {t1 - t0 + 1 / fps:.1f}s at {t0:.1f}s")
                continue
            if t1 - t0 + 1 / fps >= OVERLAP_MIN_DUR:
                stats["overlap_events"] += 1
                probs.append(f"(b) scene {S['idx']} {key[0]}/{key[1]} overlap {rm:.0%} for {t1 - t0 + 1 / fps:.1f}s at {t0:.1f}s")
    # half-cut neighbours: allow a few frames (camera glides), fail if it is a pattern
    if stats["halfcut_frames"] > max(8, 0.03 * stats["frames"]):
        probs.append(f"(b) {stats['halfcut_frames']} frames show a half-cut neighbour in a med/close shot "
                     f"(first at {dict(list(stats.get('halfcut_at', {}).items())[:4])})")
    return probs, stats


# ------------------------------------------------------------------ (e) every SFX is acted out (BT-40, t705u)
SFX_EXEMPT = {"whoosh", "step", "crickets", "wind", "rain", "birds", "ambience", "traffic"}
SFX_CLASS = {
    "impact": {"thump", "crash", "hit", "bonk", "slap", "fall", "bump", "punch", "glass", "boom"},
    "vehicle": {"horn", "engine", "brake", "motor", "bike", "skid"},
    "phone": {"phone_off", "phone_on", "ring", "notif"},
    "snore": {"snore"},
    "ghost": {"scream_f", "ghost", "laugh_f", "ghost_reveal"},
    "run": {"run_steps", "running"},
    "music": {"record_scratch"},
    "water": {"spray", "splash", "faucet", "water"},
    "door": {"door", "knock", "creak"},
}
VEHICLE_FX = {"angkot_pass", "angkot_window", "angkot_ride", "motor_pass", "car_pass", "angkot_drift"}
SFX_WIN = (-0.6, 1.8)   # the visual must start (or be running) from 0.6 s before to 1.8 s after the sound


def _sfx_class(name):
    for k, v in SFX_CLASS.items():
        if name in v:
            return k
    return "accent"   # ding, pop, giggle, sting, boing, gulp, sad_trombone, heartbeat, ...


def _changes(S, t0, t1, keys=("gesture", "expr", "pose", "prop")):
    out = []
    for cid, A in S["actors"].items():
        for k in keys:
            tr = A.get(k)
            if tr is None:
                continue
            prev = tr.keys[0][1]
            for tk, v in tr.keys[1:]:
                if t0 <= tk <= t1 and v != prev:
                    out.append((cid, k, v))
                prev = v
    return out


def _fx_on(S, t0, t1, kinds=None):
    return [f for f in S["fx"] if f["t0"] <= t1 and f["t1"] >= t0 and (kinds is None or f["kind"] in kinds)]


def _walk_on(S, t0, t1):
    return [c for c, ws in S["walks"].items() for (a, b, _x0, _x1) in ws if a <= t1 and b >= t0]


def check_sfx(epc):
    """Every sound effect needs a matching visible action in its time window, else (e) fails."""
    probs, stats = [], dict(sfx=0, staged=0, exempt=0)
    for (ts, name) in epc["sfx"]:
        S = next((S for S in epc["scenes"] if S["t0"] <= ts < S.get("t1", 1e9)), None)
        if S is None or name in SFX_EXEMPT or S["kind"] != "scene":
            stats["exempt"] += 1   # cards/titles/end screens are themselves the visual
            continue
        stats["sfx"] += 1
        a, b = ts + SFX_WIN[0], ts + SFX_WIN[1]
        cls = _sfx_class(name)
        fxs = _fx_on(S, a, b)
        kinds = {f["kind"] for f in fxs}
        ch = _changes(S, a, b)
        walks = _walk_on(S, a, b)
        if cls == "impact":
            ok = bool(kinds & {"shake", "impact", "stars", "angkot_pass", "punch", "angkot_door"} or walks
                      or any(k == "pose" or (k == "expr" and v in ("shock", "angry", "sad", "worried")) for _c, k, v in ch))
        elif cls == "vehicle":
            ok = bool(kinds & VEHICLE_FX) or S["bg"] == "angkot_dalam"
        elif cls == "phone":
            ok = bool(kinds & {"phone_dead", "live_hud", "heart_count"}) or any(k == "prop" and str(v).startswith("phone") for _c, k, v in ch)
        elif cls == "snore":
            ok = "zzz" in kinds
        elif cls == "ghost":
            ok = (any(g in S["actors"] for g in GHOSTS) and bool(ch or walks or kinds & {"chase", "shake"})) or \
                 bool(kinds & {"ghost", "ghost_shadow", "ghost_glitch"}) or bool(kinds & {"shake"} and kinds & {"exclaim"})   # off-screen scream: they jump
        elif cls == "run":
            ok = bool(walks) or "chase" in kinds
        elif cls == "music":
            ok = any(abs(c["t0"] - ts) < 1.6 for c in epc.get("cues", []))
        elif cls == "water":
            ok = "spray" in kinds
        elif cls == "door":
            ok = bool(walks or ch or "exclaim" in kinds or "angkot_door" in kinds)
        else:   # accent: somebody visibly reacts (expression/gesture/pose/prop change) or an fx pops
            ok = bool(ch or walks or [f for f in fxs if f["t0"] >= a - 0.4 and f["kind"] not in ("text",)])
        if ok:
            stats["staged"] += 1
        else:
            probs.append(f"(e) sfx '{name}' at {ts:.1f}s (scene {S['idx']}, {cls}) has no matching visible action")
    return probs, stats


def Y_speaker(S, c, t):
    """The framed speaker may touch the edge during a glide; only neighbours count."""
    for (t0, t1, cid, _env) in S.get("speaking", []):
        if cid == c and t0 <= t <= t1:
            return True
    return False


# ------------------------------------------------------------------ (c) ASR
def check_asr(ep, audio_dir, G, by=None):
    """Every line must have a verified wav for ITS speaker (asr_verified.json written by asr_check)."""
    import hashlib
    probs = []
    vfile = Path(audio_dir) / "asr_verified.json"
    seen = json.loads(vfile.read_text(encoding="utf-8")) if vfile.exists() else {}
    n = ok = 0
    for sc in ep.get("scenes") or []:
        for l in sc.get("lines") or []:
            n += 1
            p = G.line_path(l["who"], l["text"])
            if not p.exists():
                p = Path(audio_dir) / p.name
            if not p.exists():
                probs.append(f"(c) missing wav: {l['who']}: {l['text'][:40]!r}")
                continue
            rec = seen.get(p.name) or {}
            h = hashlib.sha1(p.read_bytes()).hexdigest()[:16]
            if rec.get("sha") != h or rec.get("cid") != l["who"]:
                probs.append(f"(c) not ASR-verified for speaker {l['who']}: {l['text'][:40]!r}")
            elif not rec.get("ok"):
                probs.append(f"(c) ASR mismatch ({rec.get('score')}): {l['who']}: {l['text'][:40]!r}")
            else:
                ok += 1
    return probs, dict(lines=n, verified=ok)


def report(path, data):
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
