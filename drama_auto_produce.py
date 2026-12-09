#!/usr/bin/env python3
"""Automatic producer for "Bayu Vlog" episodes (runs in GitHub Actions, no bot needed).

Per run, until the ready-buffer target is met (or quota/time runs out):
  1. continue the oldest unfinished episode in drama_auto/episodes/, else write a new script (LLM)
  2. generate MISSING voice lines with fixed per-character Gemini voices (cached + committed, so
     work resumes across days when the free TTS quota runs out; never a robotic fallback)
  3. when every line exists: build the episode, render (strict: aborts if any line is missing),
     QA, thumbnail, metadata -> push video+thumb to the "drama-queue" release, mark ready.
Upload is done separately by drama_auto_publish.py at the publish slots.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pathlib import Path as _P_
import drama_auto_number as EN
import human_outro
import drama_satpam as SP  # noqa: E402
import title_pool

ROOT = Path(__file__).resolve().parent
A = ROOT / "drama_auto"
EPS = A / "episodes"
OUT = ROOT / "drama_out"
AUDIO = ROOT / "drama_assets" / "v3" / "audio"
WITA = timezone(timedelta(hours=8))
QUEUE_TAG = "drama-queue"
T_START = time.time()



def _keep_take(p):
    """Owner rule (t831u): NEVER delete generated voice audio. Rejected takes are moved to <dir>/rejected/."""
    import shutil, time as _tm
    p = _P_(p)
    if not p.exists():
        return
    rej = p.parent / "rejected"
    rej.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), str(rej / f"{p.stem}.{int(_tm.time() * 1000)}{p.suffix}"))


def log(*a):
    print(*a, flush=True)


def jload(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def jsave(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def gh(*args, check=True):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"gh {args[0]} {args[1] if len(args) > 1 else ''} failed: {r.stderr[:300]}")
    return r.stdout


def queue_assets(offline=False) -> set[str]:
    if offline:
        return set()
    try:
        return {a["name"] for a in json.loads(gh("release", "view", QUEUE_TAG, "--json", "assets")).get("assets", [])}
    except Exception as e:  # noqa
        log("WARN cannot list queue:", e)
        return set()


# ------------------------------------------------------------------ episode -> renderer format
REST = {"bayu": "phone_low"}
DAY_MUSIC = ["managing-mischief", "silly-boy", "happy-whistling-ukulele", "busybody"]
NIGHT_MUSIC = ["fright-night-twist", "monsters-in-hotel"]
# BT-40: max 3 characters on screen, slots wide enough that a med shot never shows half of a neighbour
SLOTS = {0: [], 1: [960], 2: [620, 1300], 3: [380, 960, 1540]}
MAX_ON_SCREEN = 3


def _prop_for(cid, gesture):
    if gesture in ("sip", "cup_low", "cup_explain", "cup_shrug"):
        return "cup"
    if gesture == "eat_pop":
        return "eslilin"
    if gesture.startswith("phone"):
        return "phone_rec" if gesture == "phone_r" and cid == "bayu" else "phone"
    if cid == "cindy":
        return "cat"
    return "phone" if cid == "bayu" else None


def _title_cast(allc):
    """Opening line-up (max 5): humans only - the ghost is removed from the row entirely."""
    return [c for c in allc if c not in SP.GHOSTS][:5]


try:
    import drama_sets_komplek as _SKM
    SK_SCALED = dict(_SKM.SCALED_SETS)
except Exception:   # noqa
    SK_SCALED = {}


def _public_num(ep, num):
    """In-video 'EPISODE N' must be the PUBLIC number (withdrawn ep10/ep11 shift ep12 -> Eps. 10)."""
    try:
        import drama_auto_number as EN
        return EN.public_eps_number(ep.get("id") or f"ep{int(num):02d}", num)
    except Exception:  # noqa
        return num


try:   # BT-49: MPV cabin sets (seated, fixed camera, street scrolls past the windows)
    import drama_sets as _DS  # noqa: F401  (set registry first: the extra/diamond modules import each other)
    import drama_sets_extra as _DSX  # noqa: F401
    import drama_sets_places2 as _P2
    CABIN_SETS = dict(_P2.CABINS)
except Exception:   # noqa
    CABIN_SETS = {}


def apply_acts_scene(sc):
    """BT-49: {cid: act} for the start of a scene: explicit sc["acts"], else an activity keyword in the
    scene card/action or in the character's FIRST stage direction (dir) of the scene."""
    import drama_acts as _ACT
    out = {k: v for k, v in (sc.get("acts") or {}).items() if v in _ACT.ACTS}
    for l in sc.get("lines", []):
        c = l.get("who")
        if c in out or "act" in l:
            out.setdefault(c, None)
            continue
        a = _ACT.detect(l.get("dir", ""))
        out.setdefault(c, a)
    if sc.get("action"):
        a = _ACT.detect(sc["action"])
        for c in sc.get("cast", [])[:1]:
            if a and not out.get(c):
                out[c] = a
    return {k: v for k, v in out.items() if v}


def build_module(ep: dict, num: int, roster: dict, path: Path, cfg=None, epid=None, commit_bgm=None):
    """Turn the writer JSON into a drama_yt episode module (auto staging, camera, props, silent beats)."""
    import drama_auto_stage as ST
    import drama_bgm as BGM
    import drama_expr as EX
    EX.infer_episode(ep)   # t861u: faces follow the scene logic (run / ghost / scary / sentiment) for every film
    try:   # t859u: Mas Suzuki always blasts a random track at full volume when he drives passengers
        import drama_suzuki as SZ
        SZ.apply(ep)
    except Exception:  # noqa
        pass
    scenes = []
    first = ep["scenes"][0]
    ch = BGM.channel_id(cfg)
    _epid = epid or ep.get("id") or f"ep{int(num):02d}"
    if commit_bgm is None:
        commit_bgm = cfg is not None
    default_mood = "chill" if ch == "diamond" else "comedy"
    BGM.assign_episode(ep, channel=ch, epid=_epid, default=default_mood, commit=commit_bgm)
    first_track = (ep["scenes"][0].get("music") if ep.get("scenes") else None) or BGM.pick(default_mood, ch, epid=_epid)
    cold = bool(ep.get("cold_open"))   # t859u Tekotok style: the first line plays within 3 s, title card after scene 0
    if ep.get("recap") and not cold:
        scenes.append(dict(kind="card", bg=first["set"], grade="night" if first.get("time") == "night" else None, dur=3.6,
                           text=ep["recap"].upper()[:60], music=first_track or None))
    for si, sc in enumerate(ep["scenes"]):
        silent = sc.get("kind") == "silent"
        if silent:
            import drama_rig as R
            ST.prepare_silent_scene(sc, ST.EMOS, set(R.GESTURES), max_total=30.0 if sc.get("long") else None)
        night = sc.get("time") == "night" or sc.get("mood") == "spooky"
        grade = "night" if night else None
        music = sc.get("music") or None   # BT-49: mood picker + no-repeat rotation (explicit sc["music"] respected)
        if si == 0 and not cold:
            scenes.append(dict(kind="title", bg=sc["set"], grade=grade, dur=2.3, music=music))
        if sc.get("card") and not sc.get("run_continuation") and not (cold and si == 0):
            scenes.append(dict(kind="card", bg=sc["set"], grade=grade, dur=2.2, text=sc["card"].upper()[:60],
                               sfx="crickets" if night else None, music=music))
        ST.CUR_SET[0] = sc["set"]
        cast = list(sc["cast"])[:MAX_ON_SCREEN]
        xs = SLOTS[len(cast)]
        pos = {c: xs[i] for i, c in enumerate(cast)}
        if isinstance(sc.get("pos"), dict):   # explicit staging (e.g. angkot seats); kept >= MIN_GAP apart
            for c, v in sc["pos"].items():
                if c in pos and isinstance(v, (int, float)):
                    pos[c] = float(v)
        sitting = set(sc.get("sit") or [])
        entering = {l["who"] for l in sc.get("lines", []) if l.get("enter")}
        sil_tgt = {}   # silent scenes: first walk target of each entering character (in step order)
        if silent:
            seen = set()
            for st in sc.get("steps", []):
                w = st.get("who")
                if w in pos and w not in seen:
                    seen.add(w)
                    if st.get("do") == "walk":
                        entering.add(w)
                        if st.get("to") not in ("off_left", "off_right"):
                            sil_tgt[w] = ST.resolve_x(st.get("to"), pos)
        order_in = [l["who"] for l in sc.get("lines", []) if l.get("enter") and l["who"] in pos]
        if not silent and not isinstance(sc.get("pos"), dict) and order_in and len(cast) > 1:
            # BT-40: entering characters must never walk THROUGH someone. Stayers keep the middle slots; the
            # earliest entrant takes the innermost free slot on its side, later ones the outer slots.
            stay = [c for c in cast if c not in order_in]
            L_, R_ = order_in[0::2], order_in[1::2]
            if not stay and len(order_in) == len(cast) and len(cast) == 2:
                L_, R_ = order_in[:1], order_in[1:]
            xs_ = sorted(xs)
            for c, x_ in zip(stay, xs_[len(L_):len(L_) + len(stay)]):
                pos[c] = x_
            for i, c in enumerate(L_):
                pos[c] = xs_[len(L_) - 1 - i]
            for i, c in enumerate(R_):
                pos[c] = xs_[len(L_) + len(stay) + i]
        if sc["set"] == "angkot_dalam":
            import drama_sets_angkot as SA
            drive = [c for c in cast if c in set(sc.get("drive") or [])] or [c for c in cast if c == "suzuki"][:1]
            others = [c for c in cast if c not in drive]
            if drive:
                pos[drive[0]] = SA.POV_SLOTS["driver"]
                sc.setdefault("drive", list(drive))
            if others:
                pos[others[0]] = SA.POV_SLOTS["front"]
            if len(others) > 1:
                pos[others[1]] = SA.POV_SLOTS["rear"]
        import drama_zones as Z
        if not Z.is_cabin(sc["set"]):
            packed = Z.pack_xs(sc["set"], [pos[c] for c in cast])
            for c, x_ in zip(cast, packed):
                pos[c] = x_
        _drv = (sc.get("drive") or ([c for c in cast if c == "nicol"] or list(cast)[:1]) or [None])[0]
        _seat_plan = Z.assign_seats(sc["set"], _drv, [o for o in cast if o != _drv]) if Z.is_cabin(sc["set"]) else {}
        actors = {}
        first_in = {c: i for i, c in enumerate(order_in)}
        for c in cast:
            x = pos[c]
            if c in entering:
                x = Z.entry_x(sc["set"], sil_tgt.get(c, pos[c]))
                if c in first_in:   # pick the side whose path crosses nobody already standing there
                    block = [pos[o] for o in cast if o != c and (o not in entering or first_in.get(o, 99) < first_in[c])]
                    lb = sum(1 for v in block if v < pos[c])
                    rb = sum(1 for v in block if v > pos[c])
                    if lb != rb:
                        cand = -220 if lb < rb else 2140
                        if cand == x or cand == Z.entry_x(sc["set"], sil_tgt.get(c, pos[c])):
                            x = cand
                elif c in sil_tgt:
                    order_s = list(sil_tgt)
                    tx_ = sil_tgt[c]
                    block = [pos[o] for o in cast if o != c and o not in entering] + \
                            [sil_tgt[o] for o in order_s[:order_s.index(c)]]
                    lb = sum(1 for v in block if v < tx_)
                    rb = sum(1 for v in block if v > tx_)
                    if lb != rb:
                        cand = -220 if lb < rb else 2140
                        if cand == x or cand == Z.entry_x(sc["set"], sil_tgt.get(c, pos[c])):
                            x = cand
            rest = REST.get(c, "idle")
            actors[c] = dict(x=x, gesture=rest, prop=_prop_for(c, rest),
                             expr=(sc.get("face_rest") or "normal") if c not in EX.GHOSTS else "normal")
            _acts = apply_acts_scene(sc)          # BT-49: real activity animation for this character
            if _acts.get(c):
                actors[c]["act"] = _acts[c]
            if c in _seat_plan:   # BT-49 / t847u: driver = front seat at the wheel; passengers = front or rear
                Z.apply_seat(actors[c], _seat_plan[c])
            elif sc["set"] in CABIN_SETS:
                actors[c]["y"] = float(CABIN_SETS[sc["set"]].get("seated_y", 1000))
                actors[c]["pose"] = "sit"
            if actors[c].get("act") == "mancing":
                actors[c]["act_side"] = Z.face_water(sc["set"], actors[c]["x"], actors[c].get("y") or 1000)
            if sc["set"] in SK_SCALED:       # cutaway stairwell: smaller characters so both floors fit
                actors[c]["scale"] = SK_SCALED[sc["set"]]
                actors[c]["y"] = 1000
            if sc["set"] == "angkot_dalam" and c not in set(sc.get("drive") or []):
                sitting.add(c)
            if c in sitting:
                actors[c]["pose"] = "sit"
            if c in set(sc.get("drive") or []):
                actors[c]["pose"] = "drive"
            if sc["set"] == "angkot_dalam":
                import drama_sets_angkot as SA
                actors[c]["view"] = "back"          # rear-seat POV: seen from behind / 3-4
                actors[c]["look"] = "auto"
                actors[c]["turn"] = "auto"
                actors[c]["y"] = 1000
                # rear-bench passenger sits closer to camera (slightly larger, lower in the frame)
                drive = set(sc.get("drive") or [])
                others = [o for o in cast if o not in drive]
                if others and c == others[-1] and len(others) > 1:
                    actors[c]["y"] = 1088
                    actors[c]["scale"] = 1.22
        occ = {c: a["x"] for c, a in actors.items()}   # where everybody actually is (entering = off screen)
        rest_of = lambda c: REST.get(c, "idle")  # noqa: E731
        beats = [("cam", "wide")]
        if not sc.get("run_continuation"):
            beats.append(("wait", 0.4))
        _fl = {"gedung_lantai1": "LANTAI 1", "gedung_lantai2": "LANTAI 2"}.get(sc["set"])
        if _fl:       # BT-40 t749u: every floor announces itself (lift plate) so the viewer knows where we are
            beats.append(("fx", "floor_label", None, 2.2, {"text": _fl, "wait": False}))
        safe = bool(ep.get("_safe_staging"))
        if safe:   # satpam re-render: every walk ends on the walker's own slot (slots never overlap)
            for lst in [sc.get("steps") or [], sc.get("intro") or []] + [l.get("after") or [] for l in sc.get("lines", [])] + \
                       [l.get("before") or [] for l in sc.get("lines", [])]:
                for st_ in lst:
                    if isinstance(st_, dict) and st_.get("do") == "walk" and st_.get("to") not in ("off_left", "off_right"):
                        order = sorted(pos, key=pos.get)
                        nm = {1: ("center",), 2: ("left", "right"), 3: ("left", "center", "right")}[len(order)]
                        if st_.get("who") in order:
                            st_["to"] = nm[order.index(st_["who"])]
        if silent:
            beats += ST.steps_to_beats(sc.get("steps", []), pos, rest_of, _prop_for, occ, max_total=30.0 if sc.get("long") else 12.0)
        else:
            beats += ST.steps_to_beats(sc.get("intro", []), pos, rest_of, _prop_for, occ, max_total=16.0)
        auto = {} if (silent or any(l.get("after") for l in sc.get("lines", []))) else ST.auto_reactions(sc.get("lines", []), cast)
        prev = None
        for li, l in enumerate(sc.get("lines", [])):
            c = l["who"]
            if c not in pos:
                continue
            if l.get("enter") and not (-100 < occ.get(c, -999) < 2020):
                others = [v for k, v in occ.items() if k != c and -100 < v < 2020]
                tx = pos[c] if all(abs(pos[c] - v) >= ST.MIN_GAP for v in others) else ST.resolve_x("center", pos, c, occ)
                occ[c] = tx
                beats += [("cam", "wide"), ("walk", c, tx, 1.5)]
            if l.get("before"):
                beats += ST.steps_to_beats(l["before"], pos, rest_of, _prop_for, occ, max_total=10.0)
            if l.get("sfx"):
                beats.append(("sfx", l["sfx"]))
            emo, g = l["emo"], l["gesture"]
            if sc["set"] == "angkot_dalam" or l.get("cam") == "wide" or (sc.get("drive") and li % 3 == 1):
                cam = "wide"
            elif l.get("cam") == "two" and prev and prev != c:
                cam = ("two", c, prev)
            elif li % 6 == 5 and prev and prev != c:
                cam = ("two", c, prev)
            elif emo == "shock" or (emo == "angry" and li % 2 == 0):
                cam = ("close", c)
            else:
                cam = ("med", c)
            if safe and isinstance(cam, tuple) and cam[0] == "med":
                cam = "wide"
            o = dict(expr=emo if emo != "talk" else "normal", gesture=g, prop=_prop_for(c, g), cam=cam, dir=l["dir"])
            if str(l.get("beat") or "").lower() in EX.JOY_BEATS:
                o["joy"] = True   # explicit funny/happy beat: allowed to smile
            if l.get("inner"):   # t859u Tekotok-style inner voice / daydream: lips closed, '(dalam hati)' subtitle
                o["inner"] = True
                if l["gesture"] in ("explain", "talk_r", "talk_l", "both_out"):
                    o["gesture"] = "think_r"
                    o["prop"] = _prop_for(c, "think_r")
            if emo == "angry" and li % 3 == 0:
                beats.append(("fx", "anger", c, 2.6, {}))
            if emo == "worried" and li % 3 == 1:
                beats.append(("fx", "sweat", c, 2.6, {}))
            if "act" in l and sc["set"] not in CABIN_SETS:   # BT-49: activity starts/stops with this line
                beats.append(("set", c, {"act": l["act"] or None}))
            beats.append(("say", c, l["text"], o))
            rest = REST.get(c, "idle")
            beats.append(("set", c, dict(gesture=rest, prop=_prop_for(c, rest))))
            extra = l.get("after") or ([auto[li]] if li in auto else [])
            if extra:
                beats += ST.steps_to_beats(extra, pos, rest_of, _prop_for, occ, max_total=10.0)
            if l.get("exit"):
                off = -260 if pos[c] < 960 else 2180
                occ[c] = off
                beats += [("cam", "wide"), ("walk", c, off, 1.6, False)]
            prev = c
        travel = [b for b in beats if b[0] == "travel_card"]
        beats = [b for b in beats if b[0] != "travel_card"]
        boarded = any(b[0] == "fx" and b[1] == "angkot_door" for b in beats)
        if si == len(ep["scenes"]) - 1 and not travel:
            beats += [("sfx", "whoosh"), ("wait", 0.3), ("fx", "bersambung", None, 3.0, {}), ("wait", 2.2)]
        elif not boarded and not travel and not ep["scenes"][si + 1].get("run_continuation"):
            beats += [("sfx", "whoosh"), ("wait", 0.25)]
        # else: hard cut (door closed -> interior) or a black travel card is the transition; no linger
        beats = ST.stage_sfx(beats, cast, sc["set"])   # BT-40: every SFX gets its visible action
        beats = EX.apply_beats(beats, sc.get("face_rest"))   # t861u: no default smile in scary scenes / while running
        if sc["set"] in CABIN_SETS:        # BT-49: fixed camera inside the MPV (windows + dashboard line up)
            beats = [("cam", "wide") if b[0] == "cam" else b for b in beats]
        if sc["set"] in SK_SCALED:         # fixed wide cam on the cutaway (the whole stairwell stays in frame)
            beats = [("cam", "wide") if b[0] == "cam" else b for b in beats]
        scn = dict(bg=sc["set"], grade=grade, music=music, actors=actors, beats=beats)
        if sc.get("face_rest"):
            scn["face_scary"] = True   # t861u: producer face gate checks the whole scene, not only ghost / run moments
        if (cfg or {}).get("props_gate", True):   # BT-62 (t875u): referenced objects really next to the character
            try:
                import drama_props_auto as PA
                PA.stage_scene(sc, scn, log=log)
            except Exception as _e:  # noqa
                sc.setdefault("_prop_needs", [])
                log(f"  props staging error scene {si + 1}: {type(_e).__name__}: {str(_e)[:80]}")
        if sc.get("ride"):
            scn["ride"] = sc["ride"]
            scn["beats"] = [("cam", "wide") if b[0] == "cam" else b for b in beats]
        if boarded and not travel:
            scn["hard_cut"] = True
        scenes.append(scn)
        for tr in travel:
            scenes.append(dict(kind="card", style="black", bg=sc["set"], dur=tr[2], text=tr[1], music=music or None))
        if si == 0 and cold:
            scenes.append(dict(kind="title", bg=sc["set"], grade=grade, dur=2.3, music=music))
    last = ep["scenes"][-1]
    allc = list(dict.fromkeys(["bayu"] + [l["who"] for s in ep["scenes"] for l in s.get("lines", [])]))
    scenes.append(dict(kind="end", bg=last["set"], dur=5.0, music=(last.get("music") or first_track)))
    voices = {c: (roster[c]["voice"], roster[c]["voice_style"]) for c in allc}
    end = dict(title=ep["end_question"], sub="Tulis jawabanmu di kolom komentar!",
               cast=[(c, ("happy", "smug", "worried", "shock")[i % 4]) for i, c in enumerate(allc[:4])])
    nxt = "TAMAT! Cerita baru segera dimulai!" if ep.get("final") else "Nantikan episode berikutnya!"
    src = (
        "# AUTO-GENERATED by drama_auto_produce.py from drama_auto/episodes/ep%02d.json - do not edit by hand\n" % num
        + f"SERIES = {json.dumps(os.environ.get('DRAMA_SERIES','Bayu Vlog'))}\nTITLE = {json.dumps(ep['title'], ensure_ascii=False)}\n"
        + f"PART = {json.dumps(f'EPISODE {_public_num(ep, num)}')}\nCONT = {('TAMAT' if ep.get('final') else 'BERSAMBUNG...')!r}\nLOGO = {os.environ.get('DRAMA_LOGO','BAYU VLOG')!r}\nVOICE_ENGINE = 'gemini'\nNEXT = {nxt!r}\n"
        + f"TITLE_CAST = {_title_cast(allc)!r}\nVOICES = {voices!r}\nEND = {end!r}\nEPISODE = {scenes!r}\n")
    path.write_text(src, encoding="utf-8")
    return path


def lines_by_char(ep):
    out = {}
    for sc in ep["scenes"]:
        for l in sc.get("lines", []):
            out.setdefault(l["who"], [])
            if (l["text"], l["dir"]) not in out[l["who"]]:
                out[l["who"]].append((l["text"], l["dir"]))
    return out


# ------------------------------------------------------------------ voices
def asr_check(epid, by, dest, G, log=print):
    """Re-ASR every cached/archived line wav of the episode and delete mismatches (they are regenerated
    one per request). Results are cached by wav hash in <audio>/asr_verified.json so each take is
    transcribed once. Returns the list of rejected (cid, text, reason)."""
    import hashlib
    vfile = dest / "asr_verified.json"
    seen = jload(vfile, {}) or {}
    rejected = []
    for cid, items in by.items():
        texts = [t for t, _ in items]
        for t in texts:
            p = G.line_path(cid, t)
            if not p.exists():
                continue
            h = hashlib.sha1(p.read_bytes()).hexdigest()[:16]
            rec = seen.get(p.name)
            if rec and rec.get("sha") == h and rec.get("ok"):
                continue
            try:
                ok, sc, why = G.verify_line(G._read(p), t, texts)
            except Exception as e:  # noqa  (whisper missing/broken must not delete good audio)
                log(f"  ASR check skipped ({type(e).__name__})")
                return rejected
            seen[p.name] = dict(sha=h, ok=ok, score=round(sc, 2), cid=cid)
            if not ok:
                log(f"  ASR check: {cid} line rejected ({why}) -> regenerate alone: {t[:40]!r}")
                rejected.append((cid, t, why))
                _keep_take(p)
                _keep_take(dest / p.name)
    jsave(vfile, seen)
    return rejected


def voices_stage(epid, ep, roster, cfg, budget):
    import drama_v3_tts as G
    import drama_keys
    keys = drama_keys.gemini_key_names(cfg.get("tts_keys", []), cfg.get("tts_keys_disabled", []))
    log(f"  Gemini keys available: {len(keys)} ({', '.join(keys)})")
    dest = AUDIO / epid
    dest.mkdir(parents=True, exist_ok=True)
    by = lines_by_char(ep)
    import drama_voice_bank as VB
    bank = VB.load_manifest()
    # restore archived lines into the working cache
    for cid, items in by.items():
        for t, direction in items:
            p = G.line_path(cid, t)
            archived = dest / p.name
            if not p.exists() and archived.is_file():
                G.CACHE.mkdir(parents=True, exist_ok=True)
                shutil.copy2(archived, p)
            elif not p.exists():
                try:
                    if VB.restore(cid, roster[cid]["voice"], t, direction, p,
                                  audio=AUDIO, manifest=bank, exclude_ep=epid):
                        log(f"  voice bank: reused {cid}")
                except OSError as exc:
                    log(f"  voice bank unavailable: {type(exc).__name__}")
    # ASR re-check of every finished line (BT-40): the wav must say ITS line, not a neighbour's.
    alone = {c for c, _, _ in asr_check(epid, by, dest, G, log)}
    # Voice QA on lines already on disk: reject whisper-bleed, hiss, or too-long takes (never keep bad audio)
    import drama_audio_qa as QA
    for cid, items in by.items():
        for t, d in items:
            p = G.line_path(cid, t)
            if not p.exists():
                continue
            x = G._read(p)
            drop = False
            if not G.delivery_ok(d, x):
                log(f"  QA: {cid} line is whispered but not marked whisper -> discard and regenerate: {t[:40]!r}")
                drop = True
            else:
                probs, dur, db = QA.line_audio_problems(t, x, G.SR_G)
                if probs:
                    log(f"  QA: {cid} reject cached line ({'; '.join(probs)}): {t[:40]!r}")
                    drop = True
            if drop:
                _keep_take(p)
                _keep_take(dest / p.name)
    report = {}
    for cid, items in by.items():
        missing = [(t, d) for t, d in items if not G.line_path(cid, t).exists()]
        if not missing:
            continue
        left = budget - len(G.REQUESTS)
        if left <= 0 or len(G.DEAD_KEYS) >= len(keys):
            log(f"  quota/budget exhausted; {cid}: {len(missing)} lines wait for the next run")
            break
        take = missing[: left * 7]
        voice, persona = roster[cid]["voice"], roster[cid]["voice_style"]
        log(f"  {cid} ({voice}): generating {len(take)} of {len(missing)} missing lines")
        res = G.gen_lines(cid, voice, persona, take, keyvars=tuple(keys), max_per_req=1 if cid in alone else int(cfg.get("tts_lines_per_request", 7)), log=log)
        report[cid] = res
    # archive (committed) + count missing
    missing_total, low = 0, []
    for cid, items in by.items():
        for t, _ in items:
            p = G.line_path(cid, t)
            if p.exists():
                if not (dest / p.name).exists():
                    shutil.copy2(p, dest / p.name)
            else:
                missing_total += 1
        for t, st, sc in report.get(cid, []):
            if sc is not None and sc < 0.35:
                low.append(dict(cid=cid, text=t, asr_score=sc))
    # verify the takes made in this run too (gen-time gate already ran; this records asr_verified.json)
    late = asr_check(epid, by, dest, G, log)
    missing_total += len(late)
    bad = sum(1 for cid, items in by.items() for t, d in items
              if G.line_path(cid, t).exists() and not G.delivery_ok(d, G._read(G.line_path(cid, t))))
    nwh = sum(1 for items in by.values() for t, d in items if G.delivery_class(d) == "whisper")
    log(f"  delivery QA: {nwh} lines marked whisper, {bad} unmarked lines whispered (must be 0)")
    if bad:
        missing_total += bad
    return missing_total, low, len(G.REQUESTS)


# ------------------------------------------------------------------ render + QA + thumbnail
def ffprobe_dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout.strip() or 0)


def loudness(p):
    r = subprocess.run(["ffmpeg", "-i", str(p), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    for ln in reversed(r.stderr.splitlines()):
        if ln.strip().startswith("I:"):
            return float(ln.split()[1])
    return None


def thumbnail(ep, num, out):
    _LEAD = os.environ.get("DRAMA_LEAD", "bayu")
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    import drama_rig as R
    import drama_sets as S
    import drama_sets_extra  # noqa: F401  (registers extra sets)
    W, H = 1920, 1080
    layout = title_pool.choose_layout(f"{num}:{ep.get('yt_title') or ep.get('title') or ''}", n=3)
    ep["thumb_layout"] = layout
    sc = max(ep["scenes"], key=lambda s: len(s.get("lines", [])))
    bg = S.plate(sc["set"], 1.0).copy().resize((W, H)).filter(ImageFilter.GaussianBlur(3))
    d = ImageDraw.Draw(bg, "RGBA")
    d.rectangle([0, 0, W, H], fill=(20, 10, 30, 50 if sc.get("time") != "night" else 120))
    for r, a in ((900, 40), (650, 50), (420, 60)):
        cy = H * (0.55 if layout == 2 else 0.62)
        d.ellipse([W * 0.5 - r, cy - r * 0.7, W * 0.5 + r, cy + r * 0.7], fill=(255, 200, 80, a))
    cnt = {}
    for s in ep["scenes"]:
        for l in s.get("lines", []):
            cnt[l["who"]] = cnt.get(l["who"], 0) + 1
    import drama_satpam as SP
    import drama_fx_extra as FXX
    ghosts = [c for c in cnt if c in SP.GHOSTS]
    # t713u: the ghost is never drawn on a thumbnail - she only appears as a shadow with '??'.
    other = [c for c in sorted(cnt, key=cnt.get, reverse=True) if c != _LEAD and c not in SP.GHOSTS][:2 - bool(ghosts)]
    ppu = 11.5
    poses = [("angry", "point_r", 1.0), ("worried", "scratch_r", -1.0)]
    # Shift characters slightly per layout so thumbs don't share one pose frame.
    bayu_x = {0: 450, 1: 520, 2: 1280}[layout]
    other_xs = {0: (1440, 980), 1: (1500, 1100), 2: (480, 820)}[layout]
    bayu_y = 1190 if layout != 2 else 1180
    for i, c in enumerate(other):
        ex, g, lk = poses[i]
        x = other_xs[i]
        st = dict(expr=ex, hands=R.GESTURES[g], look=-1.0, turn=-0.35)
        if g == "scratch_r":
            st["arm_front"] = (True, False)
        R.draw_character(bg, c, ppu * (0.95 if i == 0 else 0.8), x, 1200, st)
    if ghosts:
        gx = other_xs[1] if other else other_xs[0]
        FXX.ghost_silhouette(bg, ghosts[0], ppu * 0.9, gx, 1200, blur=10)
    R.draw_character(bg, _LEAD, ppu * 0.92, bayu_x, bayu_y, dict(expr="scared" if ghosts else ("shock" if _LEAD == "bayu" else "smug"), hands=R.GESTURES["phone_r" if _LEAD == "bayu" else "cross"], prop=("phone_rec" if _LEAD == "bayu" else None),
                                                              look=1.0 if layout != 2 else -1.0, turn=0.35 if layout != 2 else -0.25))
    d = ImageDraw.Draw(bg, "RGBA")
    fonts = [
        str(S.FONT_SIGN),
        str(Path(S.FONT_SIGN).parent / "Poppins-ExtraBold.ttf"),
        str(Path(S.FONT_SIGN).parent / "Poppins-Bold.ttf"),
    ]
    F = fonts[layout] if Path(fonts[layout]).is_file() else str(S.FONT_SIGN)
    fills = [(255, 220, 60), (255, 255, 255), (255, 214, 170)]
    fill = fills[layout]

    def txt(xy, s, size, col, stroke=14, anchor="mm"):
        fnt = ImageFont.truetype(F, size)
        while d.textlength(s, font=fnt) > W - 120 and size > 60:
            size -= 6
            fnt = ImageFont.truetype(F, size)
        d.text(xy, s, font=fnt, fill=col, anchor=anchor, stroke_width=stroke, stroke_fill=(20, 14, 18))

    label = os.environ.get("DRAMA_THUMB_LABEL") or f"BAYU VLOG EPS. {num}"
    if layout == 0:
        txt((W / 2, 125), ep["thumb_text"], 140, fill)
        d.rounded_rectangle([40, 950, 640, 1050], radius=26, fill=(255, 214, 70), outline=(20, 14, 18), width=7)
        txt((340, 1000), label, 50, (200, 40, 50), 5)
    elif layout == 1:
        # Bottom title bar, badge top-left, different type.
        d.rectangle([0, 820, W, H], fill=(12, 10, 18, 200))
        txt((W / 2, 920), ep["thumb_text"], 120, fill)
        d.rounded_rectangle([40, 40, 640, 140], radius=26, fill=(255, 214, 70), outline=(20, 14, 18), width=7)
        txt((340, 90), label, 50, (200, 40, 50), 5)
    else:
        # Left-stacked title, characters on the right.
        d.rectangle([0, 0, 820, H], fill=(12, 10, 18, 140))
        txt((60, 200), ep["thumb_text"], 110, fill, anchor="lt")
        d.rounded_rectangle([40, 950, 700, 1050], radius=26, fill=(20, 14, 18), outline=(255, 214, 70), width=7)
        txt((370, 1000), label, 50, (255, 214, 70), 5)
    bg = bg.convert("RGB")
    bg.resize((1280, 720), Image.LANCZOS).save(out)
    return out



class SatpamHold(RuntimeError):
    """The satpam QA gate refused the episode: it is NOT queued/uploaded; reasons are logged + alerted."""
    def __init__(self, epid, reasons):
        super().__init__(f"satpam hold {epid}: {reasons[:4]}")
        self.reasons = reasons


def finish_episode(epid, num, ep, roster, cfg, offline, release_name=None, write_meta=True, make_short=True):
    import importlib
    import drama_audio_qa as QA
    import drama_v3_tts as G
    out_id = release_name or epid
    build = ROOT / "drama_auto_build"
    build.mkdir(exist_ok=True)
    (build / "__init__.py").write_text("")
    OUT.mkdir(exist_ok=True)
    # ---- SATPAM gate, part 1 (script + audio): auto-fix staging/continuity, then (a)(c)(d) must pass
    import drama_satpam as SP
    names = {c: roster[c]["name"] for c in roster}
    try:
        import drama_world as Wd
        places = {p_["id"]: p_["name"] for p_ in Wd.bible().get("places", [])}
    except Exception:  # noqa
        places = {}
    # ---- BT-49 PRODUCER gate, part 1 (before render): robot-sounding voices are regenerated (bounded),
    # script activities (mancing/makan/nyetir/...) are assigned to the rig. Unresolved -> HOLD, never queued.
    prod = None
    if cfg.get("producer_enabled", True):
        import drama_producer as PRD
        prod = PRD.pre_render(out_id, ep, AUDIO / epid, G, roster, cfg, names, log=log,
                              judge=bool(cfg.get("producer_judge", True)), budget=cfg.get("producer_tts_budget"))
        if prod.get("voice_regen"):
            asr_check(epid, lines_by_char(ep), AUDIO / epid, G, log)   # record the new takes for satpam (c)
        jsave(OUT / f"{out_id}_producer.json", prod)
        log(f"  PRODUCER pre-render {out_id}: voice fail={len(prod['voice']['failing'])}/{prod['voice']['total']} "
            f"judged={prod['voice'].get('judged')} regen={prod.get('voice_regen')} act_fixes={len(prod.get('action_fixes') or [])}")
        if not prod["voice"].get("judge_available"):
            import drama_auto_review as _RV
            raise _RV.ReviewDeferred(out_id, "penilai suara produser (Gemini audio) tidak tersedia")
    # ---- BT-62 PROPS gate (t875u): every object a character touches / points at must exist (set, rig, vehicle,
    # or the prop library - missing ones are generated) and is staged next to that character in build_module.
    prop_rep = None
    if cfg.get("props_gate", True):
        try:
            import drama_props_auto as PA
            prop_rep = PA.gate_episode(ep, use_ai=not offline, generate=True, names=names, log=log,
                                       judge=bool(cfg.get("props_judge", True)) and not offline)
            jsave(OUT / f"{out_id}_props.json", prop_rep)
            log(f"  PROPS {out_id}: generated={prop_rep['generated']} reused={prop_rep['reused']} "
                f"hold={len(prop_rep['hold_reasons'])} flags={len(prop_rep['flags'])}")
        except Exception as _e:  # noqa  (the gate itself failing never blocks production; it is logged)
            log(f"  PROPS gate error: {type(_e).__name__}: {str(_e)[:120]}")
    fixes = SP.auto_fix(ep, names, places)
    sp = dict(episode=out_id, fixes=fixes)
    sp["script_problems"] = SP.check_script(ep, names)
    asr_probs, sp["asr"] = SP.check_asr(ep, AUDIO / epid, G)
    sp["asr_problems"] = asr_probs
    for f_ in fixes:
        log(f"  satpam auto-fix: {f_}")
    mp4 = OUT / f"{out_id}.mp4"
    workers = str(int(os.environ.get("DRAMA_WORKERS") or max(2, os.cpu_count() or 2)))
    held = sp["script_problems"] + asr_probs
    if prod:
        held += [f"(produser) {r}" for r in prod["hold_reasons"]]
    if prop_rep and cfg.get("props_gate_mode", "hold") == "hold":
        held += [f"(produser) {r}" for r in prop_rep["hold_reasons"]]
    if prod is not None and prop_rep is not None:
        prod["props"] = dict(generated=prop_rep["generated"], reused=prop_rep["reused"], flags=prop_rep["flags"][:8],
                             hold=prop_rep["hold_reasons"][:8])
    rc = None
    if not held:
        # ---- part 2 (geometry on the compiled timeline); one auto-fix re-render with safe staging
        for attempt, safe in enumerate((False, True)):
            ep["_safe_staging"] = safe
            build_module(ep, num, roster, build / f"auto_{out_id}.py", cfg=cfg, epid=out_id)
            log(f"  rendering {out_id} with {workers} workers{' (satpam safe staging)' if safe else ''} ...")
            env = os.environ.copy()
            env["DRAMA_AMBIENT_COMMIT"] = "1"
            env["DRAMA_AMBIENT_EPID"] = str(out_id)
            r = subprocess.run([sys.executable, "drama_yt.py", "--episode", f"drama_auto_build.auto_{out_id}", "--strict",
                                "--out", str(mp4), "--workers", workers, "--marks", str(OUT / f"{out_id}_marks.json"),
                                "--satpam", str(OUT / f"{out_id}_satpam_geo.json"),
                                "--commit-ambient"], cwd=ROOT, env=env)
            rc = r.returncode
            geo = jload(OUT / f"{out_id}_satpam_geo.json", {}) or {}
            sp["geometry" if not safe else "geometry_safe"] = geo
            if rc != 3:
                break
            log(f"  satpam: geometry failed {geo.get('problems', [])[:3]} -> re-render with safe staging")
        ep.pop("_safe_staging", None)
        if prop_rep is not None and cfg.get("props_gate_mode", "hold") == "hold":
            import drama_props_auto as PA
            held += [f"(produser) {r}" for r in PA.staging_problems(ep)]
        for _s in ep.get("scenes") or []:     # the staging plan is per-run; never persisted into the episode JSON
            _s.pop("_prop_needs", None)
        if rc == 3:
            held.append("(b) " + "; ".join((sp.get("geometry_safe") or {}).get("problems", [])[:4]))
    sp["ok"] = not held
    sp["held_reasons"] = held
    jsave(OUT / f"{out_id}_satpam.json", sp)
    log(f"  SATPAM {out_id}: {'PASS' if not held else 'HOLD'} fixes={len(fixes)} asr={sp['asr']} "
        f"geo={(sp.get('geometry_safe') or sp.get('geometry') or {}).get('stats')} reasons={held[:4]}")
    if held:
        raise SatpamHold(out_id, held)
    if rc or not mp4.exists():
        raise RuntimeError(f"render failed for {out_id}")
    dur, lufs = ffprobe_dur(mp4), loudness(mp4)
    qa = dict(episode=out_id, source=epid, duration_s=round(dur, 1), loudness_lufs=lufs, ok=True, problems=[],
              satpam=dict(ok=True, fixes=len(sp["fixes"]), asr=sp["asr"],
                          geometry=(sp.get("geometry_safe") or sp.get("geometry") or {}).get("stats")))
    if not 150 <= dur <= 600:
        qa["problems"].append(f"duration {dur:.0f}s out of range")
    if lufs is None or not -20 <= lufs <= -11:
        qa["problems"].append(f"loudness {lufs} LUFS out of range")
    voice_probs = QA.check_episode_voices(ep, AUDIO / epid, G.line_path, G.SR_G, G._read)
    qa["problems"].extend(voice_probs)
    gaps = QA.silence_scan(mp4, min_gap=QA.SILENCE_MAX_GAP)
    qa["silence_gaps"] = gaps
    # t859u owner: loosen QA. Gaps 3s..qa_silence_hold_s are warnings (tense pauses, action beats);
    # only longer dead air holds the episode.
    hold_s = float(cfg.get("qa_silence_hold_s", 6.0))
    long_gaps = [g for g in gaps if g.get("duration") is None or g["duration"] > hold_s]
    if gaps and not long_gaps:
        qa.setdefault("warnings", []).append("silence/hiss gaps >3s (allowed): " + QA.format_gaps(gaps))
    if long_gaps:
        qa["problems"].append(f"silence/hiss gaps >{hold_s:g}s: " + QA.format_gaps(long_gaps))
    qa["ok"] = not qa["problems"]
    import drama_auto_number as EN
    pub_n = EN.public_eps_number(epid if write_meta else out_id, num)
    thumb = thumbnail(ep, pub_n, OUT / f"{out_id}_thumb.png")
    jsave(OUT / f"{out_id}_qa.json", qa)
    log(f"  QA {out_id}: {qa}")
    if not qa["ok"]:
        raise RuntimeError(f"QA failed: {qa['problems']}")
    # ---- t790u vision reviewer (after satpam, before outro / queue / upload)
    import drama_auto_review as RV
    marks_path = OUT / f"{out_id}_marks.json"
    rev = RV.gate_after_satpam(out_id, mp4, ep, marks_path, cfg, names, log=log, allow_fix=True)
    qa["review"] = dict(status=rev.get("status"), ok=rev.get("ok"), issues=len(rev.get("issues") or []),
                        calls=rev.get("calls"), cached=rev.get("cached"), fixes=rev.get("fixes") or [])
    if rev.get("needs_rerender"):
        log(f"  review auto-fix {rev.get('fixes')}: re-rendering once ...")
        ep["_safe_staging"] = False
        build_module(ep, num, roster, build / f"auto_{out_id}.py", cfg=cfg, epid=out_id)
        env = os.environ.copy()
        env["DRAMA_AMBIENT_COMMIT"] = "1"
        env["DRAMA_AMBIENT_EPID"] = str(out_id)
        r = subprocess.run([sys.executable, "drama_yt.py", "--episode", f"drama_auto_build.auto_{out_id}",
                            "--strict", "--out", str(mp4), "--workers", workers,
                            "--marks", str(marks_path),
                            "--satpam", str(OUT / f"{out_id}_satpam_geo.json"),
                            "--commit-ambient"], cwd=ROOT, env=env)
        ep.pop("_safe_staging", None)
        if r.returncode:
            raise RuntimeError(f"review re-render failed for {out_id} (exit {r.returncode})")
        rev = RV.gate_after_satpam(out_id, mp4, ep, marks_path, cfg, names, log=log, allow_fix=False)
        qa["review"] = dict(status=rev.get("status"), ok=rev.get("ok"), issues=len(rev.get("issues") or []),
                            calls=rev.get("calls"), cached=rev.get("cached"), fixes=rev.get("fixes") or [],
                            rerendered=True)
    jsave(OUT / f"{out_id}_review.json", rev)
    if prod is not None:   # ---- BT-49 PRODUCER gate, part 2: is every scripted activity visible on screen?
        prod = PRD.post_render(prod, mp4, build / f"auto_{out_id}.py", names, log=log,
                               vision=bool(cfg.get("producer_vision", True)) and not offline)
        PRD.save(prod, OUT / f"{out_id}_producer.json")
        log(prod["summary"])
        qa["producer"] = dict(verdict=prod["verdict"], reasons=prod["hold_reasons"][:4])
        if prod["verdict"] != "ACCEPT":
            raise SatpamHold(out_id, [f"(produser) {r}" for r in prod["hold_reasons"]])
    # After the in-video end card: owner's real handheld outro. Never on Shorts.
    human_outro.append_outro(mp4, mp4, base=ROOT)
    dur = ffprobe_dur(mp4)
    qa["duration_s"] = round(dur, 1)
    qa["loudness_lufs"] = loudness(mp4)
    if dur > 600 + human_outro.reserved_seconds(ROOT) + 1:
        raise RuntimeError(f"duration {dur:.0f}s after human outro is too long")
    log(f"  human outro appended, now {dur:.1f}s")
    meta = dict(episode_id=epid,
                title=f"{ep['yt_title'][:70]} | Bayu Vlog Eps. {pub_n}",
                description=(ep["description"] + "\n\n" + ep["end_question"].capitalize() + " Tulis di kolom komentar!\n\n"
                             "Bayu Vlog adalah serial kartun komedi orisinal tentang Bayu, vlogger anak kos, bersama ibu kos "
                             "galak Bu Darmi, Pak Karto, Mbak Dewi dan warga sekitar. Episode baru tiap hari di Pararel Story.\n\n"
                             "Cerita, karakter dan gambar orisinal. Suara karakter dibuat dengan AI text-to-speech (suara bawaan, "
                             "bukan tiruan suara orang).\n\n#BayuVlog #KosBuDarmi #kartunlucu #komediindonesia #animasiindonesia"),
                tags=list(dict.fromkeys(["Bayu Vlog", "Kos Bu Darmi", "kartun lucu", "animasi indonesia", "komedi indonesia",
                                         "Pararel Story"] + [t for t in ep.get("tags", []) if isinstance(t, str)]))[:20],
                playlist=cfg.get("playlist", "Bayu Vlog"))
    if write_meta:
        jsave(A / "meta" / f"{epid}.json", meta)
    else:
        jsave(A / "meta" / f"{out_id}.json", dict(meta, episode_id=out_id, source_episode=epid, kind="fixed"))
    short_file = None
    try:   # Short/Reel cut from the funny moment (no TTS); failure must never block the episode
        if not make_short:
            raise RuntimeError("short skipped for repair render")
        import drama_auto_short as SH
        sp = OUT / f"short_{out_id}.mp4"
        info = SH.make_short(ep, pub_n, mp4, OUT / f"{out_id}_marks.json", sp, log=log)
        hook = info["hook"].title()
        sid = f"short_{out_id}"
        smeta = dict(episode_id=sid, source_episode=epid if write_meta else out_id, kind="short",
                     title=f"{hook} | Bayu Vlog Eps. {pub_n} #Shorts"[:100],
                     description=(f"{ep['description']}\n\nEpisode lengkap: {{FULL_URL}}\n\n"
                                  "Bayu Vlog: serial kartun komedi orisinal di Pararel Story. Episode baru tiap hari!\n"
                                  "#Shorts #BayuVlog #KosBuDarmi #kartunlucu"),
                     tags=list(dict.fromkeys(["Shorts", "Bayu Vlog", "kartun lucu", "komedi indonesia"]
                                             + [t for t in ep.get("tags", []) if isinstance(t, str)]))[:15],
                     playlist="Bayu Vlog Shorts", window=info)
        jsave(A / "meta" / f"{sid}.json", smeta)
        short_file = sp
    except Exception as e:  # noqa
        log(f"  WARN short not made: {type(e).__name__}: {e}")
    if not offline:
        dest = OUT / f"{out_id}_thumb.png"
        if Path(thumb).resolve() != dest.resolve():
            shutil.copy2(thumb, dest)
        gh("release", "upload", QUEUE_TAG, str(mp4), str(dest), "--clobber")
        if (OUT / f"{out_id}_marks.json").exists():   # for the publish-time vision gate
            gh("release", "upload", QUEUE_TAG, str(OUT / f"{out_id}_marks.json"), "--clobber", check=False)
        if short_file and write_meta:
            gh("release", "upload", QUEUE_TAG, str(short_file), "--clobber", check=False)
        elif short_file:
            gh("release", "upload", QUEUE_TAG, str(short_file), "--clobber", check=False)
        log(f"  {out_id} queued in release {QUEUE_TAG}")
    return qa


def selftest():
    OUT.mkdir(exist_ok=True)
    res = {}
    r = subprocess.run([sys.executable, "drama_yt.py", "--episode", "drama_episode_kos1_full", "--strict", "--start", "0",
                        "--end", "20", "--out", str(OUT / "selftest_ep02_20s.mp4"), "--workers", str(max(2, os.cpu_count() or 2))],
                       cwd=ROOT)
    res["render_ok"] = r.returncode == 0 and (OUT / "selftest_ep02_20s.mp4").exists()
    if res["render_ok"]:
        res["duration_s"] = round(ffprobe_dur(OUT / "selftest_ep02_20s.mp4"), 1)
        res["loudness_lufs"] = loudness(OUT / "selftest_ep02_20s.mp4")
    pend = sorted(p for p in EPS.glob("ep*.json") if jload(p).get("status") != "ready")
    if pend:
        ep = jload(pend[0])
        roster = {c["id"]: c for c in jload(A / "roster.json")["cast"]}
        build = ROOT / "drama_auto_build"
        build.mkdir(exist_ok=True)
        (build / "__init__.py").write_text("")
        build_module(ep, int(pend[0].stem[2:]), roster, build / f"auto_{pend[0].stem}.py", cfg=cfg, epid=pend[0].stem, commit_bgm=False)
        thumbnail(ep, int(pend[0].stem[2:]), OUT / f"selftest_{pend[0].stem}_thumb.png")
        by = lines_by_char(ep)
        res["next_episode"] = dict(id=pend[0].stem, title=ep["title"], lines=sum(len(v) for v in by.values()),
                                   cast=list(by), tts_requests_needed=sum(math.ceil(len(v) / 7) for v in by.values()))
    import drama_v3_tts  # noqa: F401  (imports whisper helpers)
    import faster_whisper  # noqa: F401
    res["whisper_import_ok"] = True
    jsave(OUT / "selftest.json", res)
    log(json.dumps(res, ensure_ascii=False))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("### Bayu Vlog selftest\n```\n" + json.dumps(res, indent=1, ensure_ascii=False) + "\n```\n")
    return 0 if res["render_ok"] else 1


def repair_episode(epid, output_id, roster, cfg, offline, budget):
    """Re-voice bad lines and re-render a published episode to {output_id}.mp4 (does not touch the live YouTube video)."""
    src = EPS / f"{epid}.json"
    if not src.exists():
        log(f"repair: {epid} script missing"); return dict(episode=output_id, status="skipped")
    ep = jload(src)
    num = int(epid[2:])
    log(f"repair {epid} -> {output_id}")
    missing, low, used = voices_stage(epid, ep, roster, cfg, budget)
    if missing:
        log(f"  repair {epid}: {missing} lines still missing after voice QA / regen")
        return dict(episode=output_id, status="voices_pending", missing=missing, tts_requests=used)
    qa = finish_episode(epid, num, ep, roster, cfg, offline,
                        release_name=output_id, write_meta=False, make_short=False)
    return dict(episode=output_id, status="ready", qa=qa, tts_requests=used)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="no gh/release (local test)")
    ap.add_argument("--max-episodes", type=int, default=2)
    ap.add_argument("--no-render", action="store_true", help="script + voices only")
    ap.add_argument("--plan-only", action="store_true", help="write script, count TTS requests, spend no TTS quota")
    ap.add_argument("--selftest", action="store_true",
                    help="CI check without TTS quota: plan the next episode + render a 20 s excerpt of Eps.2 from archived voices + QA")
    ap.add_argument("--rerender", default="", help="existing episode id to re-voice/re-render (e.g. ep03)")
    ap.add_argument("--output-id", default="", help="release/file id for --rerender (e.g. ep03_fixed)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cfg, roster = jload(A / "config.json"), {c["id"]: c for c in jload(A / "roster.json")["cast"]}
    if not cfg.get("enabled", True):
        log("config.enabled=false -> nothing to do"); return 0
    pub = jload(A / "published.json", {"videos": []})
    next_episode = EN.next_full_episode(pub, cfg)
    assets = queue_assets(a.offline)
    elog = jload(A / "episodes_log.json")
    budget = int(cfg.get("tts_max_requests_per_run", 18))
    summary = []
    rerender = (a.rerender or "").strip()
    if rerender and not a.plan_only:
        out_id = (a.output_id or "").strip() or f"{rerender}_fixed"
        rec = repair_episode(rerender, out_id, roster, cfg, a.offline, budget)
        summary.append(rec)
        if rec.get("status") == "ready":
            assets.add(f"{out_id}.mp4")
    for _ in range(min(a.max_episodes, 1)):
        EPS.mkdir(parents=True, exist_ok=True)
        path = EPS / f"{next_episode}.json"
        if f"{next_episode}.mp4" in assets and (A / "meta" / path.name).is_file() and not a.plan_only:
            log(f"{next_episode}: ready, waiting for YouTube publication before producing the next episode.")
            summary.append(dict(episode=next_episode, status="awaiting_publication"))
            break
        if path.is_file():
            ep = jload(path)
            log(f"continuing {path.stem} ({ep.get('status')})")
        else:
            num = EN.internal_eps_number(next_episode)
            import drama_auto_writer as Wr
            import drama_world as Wd
            arc, aidx, atotal, alast, astate = Wd.next_arc_slot(num, cfg, log=log, llm_fn=Wr.llm)
            log(f"writing ep{num:02d}: arc '{arc['title']}' part {aidx}/{atotal}{' (FINALE)' if alast else ''}")
            try:
                ep = Wr.write_episode(num, None, log=log, arc_ctx=dict(arc=arc, index=aidx, total=atotal, is_last=alast))
            except Exception as e:  # noqa  (LLM overloaded / invalid scripts): keep what is already produced, report, retry next run
                log(f"script for ep{num:02d} failed: {type(e).__name__}: {str(e)[:200]}")
                summary.append(dict(episode=f"ep{num:02d}", status="script_failed", error=type(e).__name__))
                if cfg.get("alert_on_failure", True) and not a.offline:
                    try:
                        import drama_auto_alert
                        drama_auto_alert.alert("Penulis naskah gagal (Gemini)", f"Naskah ep{num:02d} gagal dibuat: {type(e).__name__}. "
                                               "Mungkin kuota/overload Gemini atau naskah tidak lolos validasi. Run berikutnya mencoba lagi.")
                    except Exception:  # noqa
                        pass
                break
            ep.update(id=f"ep{num:02d}", status="script", arc=dict(id=arc["id"], title=arc["title"], index=aidx, total=atotal),
                      final=alast, written_wita=datetime.now(WITA).strftime("%Y-%m-%d %H:%M"))
            path = EPS / f"ep{num:02d}.json"
            jsave(path, ep)
            Wd.commit_slot(astate, f"ep{num:02d}")
        epid, num = path.stem, int(path.stem[2:])
        try:   # t861u: infer faces + panicked delivery notes BEFORE the voices are made
            import drama_expr as EX
            _ff = EX.infer_episode(ep)
            import drama_suzuki as SZ
            _ff += SZ.apply(ep)
            if _ff:
                log(f"  faces: {len(_ff)} expression fix(es) from scene logic")
                jsave(path, ep)
        except Exception as e:  # noqa
            log(f"  faces: inference failed ({type(e).__name__}: {e})")
        nlines = sum(len(s.get("lines", [])) for s in ep["scenes"])
        by = lines_by_char(ep)
        need = sum(math.ceil(len(v) / 7) for v in by.values())
        log(f"{epid}: '{ep['title']}' {len(ep['scenes'])} scenes, {nlines} lines, cast {list(by)}; ~{need} TTS requests")
        if a.plan_only:
            summary.append(dict(episode=epid, status="planned", lines=nlines, tts_requests_needed=need))
            break
        missing, low, used = voices_stage(epid, ep, roster, cfg, budget)
        ep["voice_missing"], ep["voice_low_asr"] = missing, low
        if missing:
            ep["status"] = "voices_pending"
            jsave(path, ep)
            log(f"{epid}: {missing} lines still missing -> resume next run (TTS quota resets 16:00 WITA)")
            summary.append(dict(episode=epid, status="voices_pending", missing=missing, tts_requests=used))
            break
        ep["status"] = "voiced"
        jsave(path, ep)
        if a.no_render:
            summary.append(dict(episode=epid, status="voiced")); break
        if time.time() - T_START > 3.3 * 3600:
            log("time budget used -> render next run"); break
        try:
            import drama_auto_review
            qa = finish_episode(epid, num, ep, roster, cfg, a.offline)
        except SatpamHold as e:
            ep["status"] = "held"
            ep["held_reasons"] = e.reasons[:12]
            jsave(path, ep)
            log(f"{epid}: HELD by satpam QA (not queued, never uploaded): {e.reasons[:6]}")
            summary.append(dict(episode=epid, status="held", reasons=e.reasons[:6]))
            if cfg.get("alert_on_failure", True) and not a.offline:
                try:
                    import drama_auto_alert
                    drama_auto_alert.alert(f"Satpam QA menahan {epid}", "Episode tidak di-upload karena gagal pemeriksaan satpam:\n- "
                                           + "\n- ".join(e.reasons[:12]))
                except Exception:  # noqa
                    pass
            break
        except drama_auto_review.ReviewHold as e:
            ep["status"] = "held"
            ep["held_reasons"] = e.reasons[:12]
            jsave(path, ep)
            log(f"{epid}: HELD by vision reviewer (not queued, never uploaded): {e.reasons[:6]}")
            summary.append(dict(episode=epid, status="held_review", reasons=e.reasons[:6]))
            if cfg.get("alert_on_failure", True) and not a.offline:
                try:
                    import drama_auto_alert
                    drama_auto_alert.alert(f"Peninjau video menahan {epid}",
                                           "Episode tidak di-upload karena peninjau AI (setelah satpam) menemukan masalah:\n- "
                                           + "\n- ".join(e.reasons[:12]))
                except Exception:  # noqa
                    pass
            break
        except drama_auto_review.ReviewDeferred as e:
            ep["status"] = "review_deferred"
            ep["held_reasons"] = e.reasons[:8]
            jsave(path, ep)
            log(f"{epid}: vision reviewer unavailable -> deferred (will not upload blind): {e.detail}")
            summary.append(dict(episode=epid, status="review_deferred", reasons=e.reasons[:4]))
            if cfg.get("alert_on_failure", True) and not a.offline:
                try:
                    import drama_auto_alert
                    drama_auto_alert.alert(f"Peninjau video menunda {epid}",
                                           "API peninjau video (Gemini vision) sedang down/kuota. Episode TIDAK di-upload buta; coba lagi nanti. "
                                           + (e.detail or "")[:400])
                except Exception:  # noqa
                    pass
            break
        ep["status"] = "ready"
        ep.pop("held_reasons", None)
        jsave(path, ep)
        elog["episodes"] = [row for row in elog["episodes"] if row["id"] != epid]
        elog["episodes"].append(dict(id=epid, title=ep["yt_title"], status="ready",
                                     cast=list(by), sets=[s["set"] for s in ep["scenes"]], summary=ep["summary"],
                                     cliffhanger=ep.get("cliffhanger", ""), facts=ep.get("facts", [])[:6],
                                     arc=ep.get("arc")))
        jsave(A / "episodes_log.json", elog)
        try:
            import drama_world as Wd
            Wd.update_after_episode(epid, ep)
        except Exception as e:  # noqa  (memory update must never block a finished episode)
            log("WARN world update failed:", type(e).__name__, e)
        assets.add(f"{epid}.mp4")
        summary.append(dict(episode=epid, status="ready", qa=qa))
    jsave(OUT / "produce_summary.json", summary)
    try:    # stall detector: 2+ runs in a row without a single ready episode -> GitHub issue
        stt = jload(A / "state.json", {"premises_used": []})
        ready_now = any(x.get("status") == "ready" for x in summary)
        stalled = any(x.get("status") == "voices_pending" for x in summary) and not ready_now
        stt["stall_runs"] = stt.get("stall_runs", 0) + 1 if stalled else 0
        jsave(A / "state.json", stt)
        if stt["stall_runs"] >= 2 and cfg.get("alert_on_failure", True) and not a.offline:
            import drama_auto_alert
            drama_auto_alert.alert("Produksi macet (kuota suara / kunci Gemini)",
                                   f"{stt['stall_runs']} run produksi berturut-turut belum menghasilkan episode siap. "
                                   "Biasanya kuota gratis TTS Gemini habis. Tambah secret GEMINI_API_KEY_N (kunci akun lain) "
                                   "atau tunggu reset 16:00 WITA.\n\n```\n" + json.dumps(summary, ensure_ascii=False)[:1500] + "\n```")
    except Exception as e:  # noqa
        log("WARN stall check failed:", type(e).__name__)
    log(json.dumps(summary, ensure_ascii=False))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("### Bayu Vlog produce\n```\n" + json.dumps(summary, indent=1, ensure_ascii=False) + "\n```\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
