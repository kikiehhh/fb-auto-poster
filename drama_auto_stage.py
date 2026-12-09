"""Silent staging for Bayu Vlog episodes: reaction shots, walks, ghost gags, captions and b-roll scenes.
These add screen time (4-8 min episodes) WITHOUT extra TTS requests. Pure data -> renderer beats."""
from __future__ import annotations

SFX_OK = {"ghost_reveal", "boing", "sting", "sad_trombone", "ding", "giggle", "gulp", "thump", "crickets", "pop", "creak", "token_beep",
          "whoosh", "rattle", "hum", "horn", "engine", "brake", "record_scratch", "phone_off", "phone_on", "snore",
          "scream_f", "heartbeat", "run_steps", "skid"}
DOS = ("react", "walk", "run", "ghost", "caption", "wait", "fx", "music", "sit", "stand", "board", "board_card")
FX_OK = {"ghost_shadow", "zzz", "angkot_pass", "angkot_window", "angkot_ride", "now_playing", "live_hud", "phone_dead", "shake", "exclaim",
         "speed", "punch", "chase", "heart_count", "spray", "floor_label", "angkot_door", "angkot_drift", "flicker"}
MIN_GAP = 330.0   # px: two characters never stand closer than this (wide shot, ~1 body width + margin)
POS_NAMES = ("left", "center", "right", "off_left", "off_right")
# BT-40: named walk targets on the stair sets (x in world px; y follows the treads automatically)
SET_X = {
    "gedung_tangga": {"lantai1": 260, "tangga_bawah": 520, "tangga_tengah": 920, "tangga_atas": 1290, "lantai2_dekat": 1380, "lantai2": 1720},
    "tangga": {"gang_bawah": 220, "tangga_tengah": 900, "teras_atas": 1700},
    "jalan_angkot": {"pintu_geser": 1040, "pintu_supir": 1560, "depan_angkot": 330},
    "gedung_lantai1": {"tangga": 1700},
    "gedung_lantai2": {"tangga": 160},
}
CUR_SET = [None]
POS_NAMES = set(POS_NAMES) | {n for d in SET_X.values() for n in d}
EMOS = ["normal", "happy", "shock", "angry", "sad", "smug", "worried", "talk", "scared", "strain"]
GHOST_MOODS = ("spooky", "cute", "shy", "angry")


CAPTION_MAX = 40


def clamp(v, lo, hi, default):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def resolve_x(to, pos, who=None, occ=None):
    """Target x for a walk. With an occupancy map {cid: x} the target is never on top of another
    character: if the named spot is taken, the walker goes to its own slot, else to the free spot
    farthest from everybody (BT-40: silent 'walk' steps used to stack characters at x=960)."""
    xs = sorted(pos.values()) or [960]
    sx_ = SET_X.get(CUR_SET[0], {})
    if to in sx_:
        return float(sx_[to])
    x = {"left": xs[0], "right": xs[-1], "center": 960, "mid": 960, "off_left": -260, "off_right": 2180}.get(to, 960)
    if occ is None or to in ("off_left", "off_right"):
        return x
    others = [v for c, v in occ.items() if c != who and -100 < v < 2020]

    def free(v):
        return all(abs(v - o) >= MIN_GAP for o in others)
    if free(x):
        return x
    if who in pos and free(pos[who]):
        return pos[who]
    cands = [v for v in range(260, 1661, 50)]
    return max(cands, key=lambda v: (min([abs(v - o) for o in others] or [9999]), -abs(v - x)))


def sanitize_steps(steps, valid_ids, emos, gestures, max_total=12.0):
    """Keep only well-formed steps; clamp durations. Returns a clean list."""
    out, total = [], 0.0
    for st in steps or []:
        if not isinstance(st, dict) or st.get("do") not in DOS:
            continue
        do = st["do"]
        who = st.get("who")
        if do in ("react", "walk", "run", "sit", "stand", "board") and who not in valid_ids:
            continue
        d = dict(do=do, dur=clamp(st.get("dur", 1.5), 0.6, 7.0, 1.5))
        if who in valid_ids:
            d["who"] = who
        d["emo"] = st.get("emo") if st.get("emo") in emos else "normal"
        if st.get("gesture") in gestures:
            d["gesture"] = st["gesture"]
        if st.get("sfx") in SFX_OK:
            d["sfx"] = st["sfx"]
        if st.get("inner"):
            d["inner"] = True
        if st.get("beat"):   # t861u: explicit funny/happy beat (may smile even in a scary scene)
            d["beat"] = str(st["beat"])[:12]
        if do in ("walk", "board"):
            d["to"] = st.get("to") if st.get("to") in POS_NAMES else "center"
            d["dur"] = clamp(st.get("dur", 2.0), 1.0, 5.0, 2.0)
        if do == "run":
            if st.get("direction") not in ("left", "right"):
                continue
            d["direction"] = st["direction"]
            d["distance"] = clamp(st.get("distance"), 350, 1920, 1050)
            d["dur"] = clamp(st.get("dur"), 1, 3, 1.8)
            partners = st.get("with")
            d["with"] = sorted({c for c in partners if isinstance(c, str) and c in valid_ids and c != who}) if isinstance(partners, list) else []
        if do == "ghost":
            d["at"] = st.get("at") if st.get("at") in ("left", "center", "right") else "center"
            d["mood"] = st.get("mood") if st.get("mood") in GHOST_MOODS else "spooky"
            d["size"] = clamp(st.get("size", 1.3), 0.6, 2.2, 1.3)
            d["reactors"] = [r for r in (st.get("reactors") or []) if r in valid_ids][:3]
        if do == "caption":
            t = " ".join(str(st.get("text", "")).split())
            if len(t) > CAPTION_MAX:   # cut at a word boundary, never mid-word ("belas ka")
                t = t[:CAPTION_MAX].rsplit(" ", 1)[0].rstrip(",.;:-") + "..."
            if not t:
                continue
            d["text"] = t
            d["dur"] = clamp(st.get("dur", 2.4), 2.0, 5.0, 2.4)
        if do == "fx":
            if st.get("kind") not in FX_OK:
                continue
            d["kind"] = st["kind"]
            long_fx = st["kind"] in ("angkot_ride", "live_hud", "chase")
            d["dur"] = clamp(st.get("dur", 2.0), 0.4, 120.0 if long_fx else 9.0, 2.0)
            for k in ("text", "track", "x0", "x1", "y", "viewers", "subs", "wait", "label", "scale", "ease", "mode", "side", "sfx", "ghost"):
                if k in st:
                    d[k] = st[k]
        if do == "music":
            d["track"] = st.get("track")   # None/"" = stop the cue
            d["gain"] = clamp(st.get("gain", 0.9), 0.0, 1.2, 0.9)
            d["mode"] = st.get("mode") if st.get("mode") in ("loop", "pass", "once") else "loop"
            d["dur"] = clamp(st.get("dur", 0.0), 0.0, 30.0, 0.0)
            d["label"] = str(st.get("label", ""))[:48]
            d["wait"] = bool(st.get("wait", False))
            d["offset"] = clamp(st.get("offset", 0.0), 0.0, 60.0, 0.0)
        if do in ("sit", "stand"):
            d["dur"] = clamp(st.get("dur", 0.0), 0.0, 3.0, 0.0)
        if do == "board_card":
            t = " ".join(str(st.get("text") or "Naik angkot menuju lokasi...").split())
            d["text"] = t[:90]
            d["dur"] = clamp(st.get("dur", 3.4), 2.4, 6.0, 3.4)
            d["who"] = who if who in valid_ids else None
        cost = 0.0 if (do == "fx" and st.get("wait") is False) or (do == "music" and not d.get("wait")) else d["dur"]
        if total + cost > max_total:
            break
        total += cost
        out.append(d)
    return out


def steps_to_beats(steps, pos, rest_of, prop_for, occ=None, max_total=12.0):
    """pos: {cid: x} slots of the cast in this scene. rest_of(cid) -> resting gesture. prop_for(cid, gesture).
    occ: shared {cid: x} occupancy for the scene (updated by walks) so no two characters end at the same x."""
    import drama_rig as R
    steps = sanitize_steps(steps, set(pos), EMOS, set(R.GESTURES), max_total=max_total)
    beats = []
    i = 0
    while i < len(steps):
        st = steps[i]
        do, who, dur = st["do"], st.get("who"), st["dur"]
        emo = st.get("emo", "normal")
        if do == "board" and who in pos:
            group = [st]
            j = i + 1
            _door = lambda g: "supir" if "supir" in str(g.get("to") or "") else "geser"  # noqa: E731
            while j < len(steps) and steps[j]["do"] == "board" and steps[j].get("who") in pos \
                    and _door(steps[j]) not in {_door(g) for g in group}:
                group.append(steps[j]); j += 1   # same door -> next cycle: riders board one by one, never stacked
            beats += [("cam", "wide")]
            md = 0.0
            riders, doors = [], []
            for g in group:
                x = resolve_x(g.get("to") or "pintu_geser", pos, g["who"], occ)
                if occ is not None:
                    occ[g["who"]] = x
                beats.append(("walk", g["who"], x, g["dur"], False))
                md = max(md, g["dur"])
                key = "supir" if "supir" in str(g.get("to") or "") else "geser"
                if key not in doors:
                    doors.append(key)
                riders.append(g["who"])
            if md:
                beats.append(("wait", md))
            door = "both" if len(doors) > 1 else (doors[0] if doors else "geser")
            beats += [("sfx", "creak"),
                      ("fx", "angkot_door", None, 1.55, {"door": door, "riders": riders}),
                      ("wait", 0.45), ("sfx", "thump"), ("wait", 0.50)]
            for r in riders:
                beats.append(("set", r, dict(vis=False)))
            beats.append(("wait", 0.42))   # door finishes closing; hard cut follows immediately
            i = j
            continue
        if do == "board_card":
            beats.append(("travel_card", st.get("text") or "Naik angkot menuju lokasi...", dur))
            i += 1
            continue
        if do == "walk" and who in pos:
            x = resolve_x(st["to"], pos, who, occ)
            if occ is not None:
                occ[who] = x
            if emo not in ("normal", "talk"):   # t861u: the walker's face follows the step (worried in a scary scene)
                beats.append(("set", who, dict(expr=emo)))
            beats += [("cam", "wide"), ("walk", who, x, dur)]
        elif do == "run" and who in pos:
            current = occ if occ is not None else dict(pos)
            runners = [who] + [c for c in st["with"] if c in current]
            shift = st["distance"] * (-1 if st["direction"] == "left" else 1)
            if shift < 0:
                shift = max(shift, -260 - min(current[c] for c in runners))
            else:
                shift = min(shift, 2180 - max(current[c] for c in runners))
            for runner in runners:
                start = current[runner]
                for c, x in current.items():
                    if c in runners or x < -150 or x > 2070:
                        continue
                    if shift > 0 and x > start:
                        shift = min(shift, max(0, x - start - MIN_GAP))
                    if shift < 0 and x < start:
                        shift = max(shift, min(0, x - start + MIN_GAP))
            if abs(shift) >= 350 and all(abs(current[a] - current[b]) >= MIN_GAP
                                         for i, a in enumerate(runners) for b in runners[i + 1:]):
                beats.append(("cam", "wide"))
                face = emo if emo in ("scared", "strain") else "strain"   # t861u: running = effort/panic, never a smile
                for c in runners:
                    beats.append(("set", c, dict(expr=face)))
                for c in runners:
                    current[c] += shift
                    beats.append(("run", c, current[c], dur, False))
                beats.append(("wait", dur))
            i += 1
            continue
        elif do == "fx":
            p = {k: st[k] for k in ("text", "x0", "x1", "y", "viewers", "subs", "label", "scale", "ease", "mode", "side", "ghost") if k in st}
            if who:
                p["who"] = who
            beats.append(("fx", st["kind"], who, dur, p))
            if st.get("sfx"):
                beats.append(("sfx", st["sfx"]))
            if st.get("wait", True):
                beats.append(("wait", dur))
            i += 1
            continue
        elif do == "music":
            beats.append(("music", st.get("track"), st["gain"], st["mode"], st["dur"], st.get("label", ""), st.get("offset", 0.0)))
            if st.get("label"):
                beats.append(("fx", "now_playing", None, 3.2, {"text": st["label"]}))
            if st.get("wait"):
                beats.append(("wait", max(st["dur"], 0.4)))
            i += 1
            continue
        elif do in ("sit", "stand") and who in pos:
            beats.append(("set", who, dict(pose="sit" if do == "sit" else "stand")))
            if dur:
                beats.append(("wait", dur))
            i += 1
            continue
        elif do == "react" and who in pos:
            g = st.get("gesture") or {"shock": "shock", "angry": "point_r", "sad": "clasp", "worried": "scratch_r",
                                      "happy": "both_out", "smug": "akimbo"}.get(emo, rest_of(who))
            cam = ("close", who) if emo in ("shock", "angry") else ("med", who)
            beats.append(("cam", cam))
            beats.append(("set", who, dict(expr=emo, gesture=g, prop=prop_for(who, g))))
            if st.get("sfx"):
                beats.append(("sfx", st["sfx"]))
            if emo == "shock":
                beats.append(("fx", "exclaim", None, min(dur, 1.2), {}))
            elif emo == "worried":
                beats.append(("fx", "sweat", who, dur, {}))
            elif emo == "angry":
                beats.append(("fx", "anger", who, dur, {}))
            beats.append(("wait", dur))
            r = rest_of(who)
            beats.append(("set", who, dict(expr="normal", gesture=r, prop=prop_for(who, r))))
        elif do == "ghost":
            x = resolve_x(st["at"], pos, "__ghost__", occ)
            beats += [("cam", "wide"), ("sfx", st.get("sfx", "creak")),
                      ("fx", "ghost", None, dur, dict(x=x, y=560, y1=520, size=st["size"], mood=st["mood"],
                                                      flip=x > 960, look=-1.0 if x > 960 else 1.0))]
            for r in st.get("reactors", []):
                if r in pos:
                    beats.append(("set", r, dict(expr="shock", gesture="shock", prop=prop_for(r, "shock"))))
            beats.append(("wait", dur))
            for r in st.get("reactors", []):
                if r in pos:
                    g = rest_of(r)
                    beats.append(("set", r, dict(expr="normal", gesture=g, prop=prop_for(r, g))))
        elif do == "caption":
            beats += [("cam", "wide"), ("fx", "text", None, dur, {"text": st["text"]}), ("wait", dur)]
        else:
            beats += [("cam", "wide"), ("wait", dur)]
        if st.get("sfx") and do not in ("react", "ghost"):
            beats.insert(len(beats) - 1, ("sfx", st["sfx"]))
        i += 1
    return beats


def auto_reactions(lines, cast, every=3):
    """Programmatic listener reactions after punchy lines when the writer gave none. Returns {line_idx: step}."""
    out = {}
    for li, l in enumerate(lines):
        if li % every != every - 1 or li + 1 >= len(lines):
            continue
        others = [c for c in cast if c != l["who"]]
        if not others:
            continue
        who = others[li % len(others)]
        emo = {"angry": "worried", "shock": "shock", "happy": "smug", "sad": "worried", "worried": "worried"}.get(l.get("emo"), "smug")
        out[li] = dict(do="react", who=who, emo=emo, dur=1.4)
    return out

SILENT_SCENE_MAX = 12.0
SILENT_SCENE_MIN = 6.0


def prepare_silent_scene(sc, emos, gestures, max_total=None):
    """Cap a silent/b-roll scene to ~8-12s and guarantee a readable caption + some SFX.

    Music-only stretches without a card/caption confuse viewers (Ep.3 jemuran).
    """
    if not (sc.get("card") or "").strip():
        sc["card"] = "MALAM ITU..." if sc.get("time") == "night" else "SEMENTARA ITU..."
    sc["card"] = sc["card"].strip()[:60]
    steps = list(sc.get("steps") or [])
    if not any(isinstance(s, dict) and s.get("do") == "caption" and str(s.get("text", "")).strip() for s in steps):
        steps.insert(0, dict(do="caption", text=sc["card"][:34], dur=2.4))
    if not any(isinstance(s, dict) and s.get("sfx") for s in steps):
        if steps and isinstance(steps[0], dict):
            steps[0] = dict(steps[0])
            steps[0]["sfx"] = "whoosh"
    sc["steps"] = sanitize_steps(steps, set(sc.get("cast") or []), emos, gestures, max_total=max_total or SILENT_SCENE_MAX)
    return sc


# ------------------------------------------------------------------ BT-40 (t705u): every SFX is acted out
def stage_sfx(beats, cast, bg=""):
    """Insert a matching visible action right at every sound effect of a scene (the satpam (e) check
    fails otherwise): impact -> screen shake + shocked face, vehicle -> the angkot drives past, phone ->
    phone in hand / 'live mati' screen, snore -> zzz, ghost scream -> shake + fearful faces, running ->
    chase lines, door/creak or accent sounds -> the nearest character reacts ('!' pop)."""
    import drama_satpam as SP
    out = []
    has = lambda kinds: any(b[0] == "fx" and b[1] in kinds for b in beats)  # noqa: E731
    for i, b in enumerate(beats):
        out.append(b)
        if b[0] != "sfx" or b[1] in SP.SFX_EXEMPT:
            continue
        if has({"angkot_door", "angkot_drift"}) and SP._sfx_class(b[1]) in ("door", "impact", "accent"):
            continue
        who = None
        for nb in beats[i + 1:i + 5]:
            if nb[0] in ("say", "set", "walk", "run") and nb[1] in cast:
                who = nb[1]
                break
        if who is None:
            for pb in reversed(beats[:i]):
                if pb[0] in ("say", "set", "walk", "run") and pb[1] in cast:
                    who = pb[1]
                    break
        who = who or (cast[0] if cast else None)
        cls = SP._sfx_class(b[1])
        add = []
        if cls == "impact":
            add = [("fx", "shake", None, 0.7, {})]
            if who:
                add.append(("fx", "exclaim", who, 1.0, {}))
        elif cls == "vehicle":
            if bg != "angkot_dalam" and not has(SP.VEHICLE_FX):
                add = [("fx", "angkot_pass", None, 3.0, {"x0": -800, "x1": 2800, "y": 1040})]
        elif cls == "phone":
            if who:
                add = [("set", who, {"prop": "phone_rec" if b[1] == "phone_on" else "phone"})]
            if b[1] == "phone_off":
                add.append(("fx", "phone_dead", None, 2.0, {"text": "LIVE TERPUTUS"}))
        elif cls == "snore":
            # the sleeper already has Z's in this scene -> the snore belongs to them, never Z's on the speaker
            if who and not has({"zzz"}):
                add = [("fx", "zzz", who, 1.8, {"who": who})]
        elif cls == "ghost":
            add = [("fx", "shake", None, 0.5, {})]
            add += [("fx", "exclaim", c, 1.0, {}) for c in cast if c not in SP.GHOSTS][:2]
        elif cls == "run":
            add = [("fx", "chase", None, 2.0, {})]
        elif cls == "water":
            if who:
                add = [("fx", "spray", who, 1.4, {"who": who})]
        elif cls in ("door", "accent"):
            if who:
                add = [("fx", "exclaim", who, 1.0, {})]
        out += add
    return out
