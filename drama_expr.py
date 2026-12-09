"""Scene-logic expressions for every film (owner t859u + t861u, Dec 2026).

The rig's default faces SMILE ("normal"/"talk" = soft smile, "happy" = grin, "smug" = smirk). That is wrong whenever a
character is running, a ghost is on screen or the scene is scary. This module is the single rule-book:

  1. infer_episode(ep)   - BEFORE voice/render. Infers a face for every line and silent step from the action, the
                           set mood, ghost presence and the line's sentiment, and overrides default smiles:
                             * running            -> "strain" (effort: squint, clenched teeth, sweat) or "scared"
                                                     when a ghost / chase / scary scene is involved. Never a smile.
                             * ghost present / scary scene -> "scared" (fear words, ghost on screen) or "worried"
                             * sad words          -> "sad"
                             * smiles stay ONLY on funny / happy beats: a line or step marked beat "joke"/"joy"
                               (or a scene with face_mode "fun", e.g. a friendly ghost being cute)
                           Also writes sc["face_rest"]: the resting face of the humans in that scene ("worried" in
                           scary scenes instead of the default smile) and a panicked delivery note for the voice.
  2. apply_beats(...)    - in build_module: resting resets / walk / run beats get the scene's face, never the smile.
  3. check_episode(ep)   - static gate (script level).
     check_module(path)  - producer gate on the COMPILED timeline: any human with a smiling face while running or
                           while a ghost/chase is on screen = HOLD (drama_producer.post_render).

Pure data; no I/O except check_module (imports the renderer).
"""
from __future__ import annotations

import re

GHOSTS = {"kunti", "suster_ngesot", "hantu_dokter"}
SMILE = {"happy", "smug", "normal", "talk"}          # rig faces whose mouth reads as a smile/smirk
FEAR = {"scared", "shock", "worried"}
NEGATIVE = FEAR | {"angry", "sad", "strain"}
JOY_BEATS = {"joke", "joy", "fun", "lucu", "happy"}
SCARY_SETS = {"gedung_tua", "gedung_lantai1", "gedung_lantai2", "gedung_tangga", "kuburan", "rumah_angker",
              "rs_lorong", "rs_bangsal", "rs_kamar_mayat"}
NIGHT_SCARY_SETS = {"rs_lobi", "rs_parkir", "rumah_sakit", "depan_gedung_tua", "pohon_besar", "gudang"}
SCARY_MUSIC = {"chase_ngeri", "rs_horor_lorong"}
GHOST_FX = {"ghost_shadow", "chase", "ghost", "ghost_glitch"}

_W = r"(?:^|[^a-z])"
FEAR_RX = re.compile(_W + r"(panik|takut|ketakutan|tolong|dikejar|kejar|ngos-?ngosan|merinding|kabur|lari+\b|terengah|ngeri|"
                     r"seram|serem|hantu|setan|suster|dokter hantu|jangan dekat|mati aku|astaga|ya allah|aaa+|huaa+|hiii+|"
                     r"gemetar|deg-?degan|jerit|teriak ketakutan|darah)", re.I)
SAD_RX = re.compile(_W + r"(sedih|nangis|menangis|terisak|kecewa|patah hati)", re.I)
LAUGH_RX = re.compile(_W + r"(haha|hehe|wkwk|lucu|ngakak|hore|asik|asyik|mantap|keren|yes+\b|rekor|subscriber|bangga)", re.I)
PANIC_DIR = "panik ketakutan, napas terengah-engah, suara gemetar"
RUN_DIR = "ngos-ngosan sambil lari, napas tersengal, berteriak"


def _steps(sc):
    out = list(sc.get("steps") or []) + list(sc.get("intro") or [])
    for l in sc.get("lines") or []:
        out += list(l.get("before") or []) + list(l.get("after") or [])
    return out


def scene_context(sc):
    """What the faces in this scene have to obey."""
    st = _steps(sc)
    cast = set(sc.get("cast") or []) | {l.get("who") for l in sc.get("lines") or []}
    ghost = bool(cast & GHOSTS) or any(x.get("do") == "ghost" for x in st) or \
        any(x.get("do") == "fx" and x.get("kind") in GHOST_FX for x in st)
    chase = any(x.get("do") == "fx" and x.get("kind") == "chase" for x in st) or \
        any(x.get("do") == "music" and x.get("track") in SCARY_MUSIC for x in st) or sc.get("music") in SCARY_MUSIC
    night = sc.get("time") == "night"
    scary = ghost or chase or sc.get("mood") == "spooky" or sc.get("set") in SCARY_SETS or \
        (night and sc.get("set") in NIGHT_SCARY_SETS)
    runners = set()
    for x in st:
        if x.get("do") == "run":
            runners.add(x.get("who"))
            runners |= set(x.get("with") or [])
    mode = sc.get("face_mode") or "auto"
    if mode == "fun":
        scary = False
    elif mode == "scary":
        scary = True
    return dict(ghost=ghost, chase=chase, scary=scary, runners=runners, run=bool(runners), mode=mode)


def _joy(x):
    return str(x.get("beat") or "").lower() in JOY_BEATS


def _line_face(l, ctx, run_now=False):
    """New emo for a spoken line (or None = keep)."""
    if l.get("who") in GHOSTS:
        return None
    emo = l.get("emo") or "talk"
    blob = f"{l.get('text', '')} {l.get('dir', '')}"
    if run_now:
        return None if emo in ("scared", "strain") else ("scared" if ctx["scary"] else "strain")
    if _joy(l):
        return None                       # an explicitly written funny/happy beat may smile, even in a ghost scene
    if ctx["scary"]:
        if emo in SMILE:
            return "scared" if (ctx["ghost"] or ctx["chase"] or FEAR_RX.search(blob)) else "worried"
        return None
    if FEAR_RX.search(blob) and emo in SMILE and not LAUGH_RX.search(blob):
        return "worried"
    if SAD_RX.search(blob) and emo in ("happy", "smug"):
        return "sad"
    return None


def infer_episode(ep):
    """Mutates ep in place. Returns a list of human-readable fixes."""
    fixes = []
    for si, sc in enumerate(ep.get("scenes") or []):
        ctx = scene_context(sc)
        if ctx["scary"]:
            sc["face_rest"] = "scared" if (ctx["ghost"] or ctx["chase"]) else "worried"
        else:
            sc.pop("face_rest", None)
        # lines: a line spoken right after a run step (in its 'before') is delivered while running
        for li, l in enumerate(sc.get("lines") or []):
            run_now = any(x.get("do") == "run" and (x.get("who") == l.get("who") or l.get("who") in (x.get("with") or []))
                          for x in (l.get("before") or []))
            new = _line_face(l, ctx, run_now)
            run_next = any(x.get("do") == "run" and (x.get("who") == l.get("who") or l.get("who") in (x.get("with") or []))
                           for x in (l.get("after") or []))
            if run_next and not new and l.get("who") not in GHOSTS and not _joy(l) and (l.get("emo") or "talk") in SMILE:
                new = "scared" if ctx["scary"] else "strain"   # the line that launches a run is already effort/panic
            if new and new != l.get("emo"):
                fixes.append(f"(face) scene {si} line {li} {l.get('who')}: {l.get('emo')} -> {new}")
                l["emo"] = new
            if l.get("who") not in GHOSTS and (new in ("scared",) or run_now):
                d = l.get("dir") or ""
                if "terengah" not in d and "panik" not in d and "ngos" not in d:
                    l["dir"] = ((RUN_DIR if run_now else PANIC_DIR) + (", " + d if d else ""))[:160]
        for x in _steps(sc):
            do, who = x.get("do"), x.get("who")
            if who in GHOSTS:
                continue
            emo = x.get("emo") or "normal"
            new = None
            if do == "run":
                if emo not in ("scared", "strain", "shock", "worried") or (ctx["scary"] and emo != "scared"):
                    new = "scared" if ctx["scary"] else "strain"
            elif do in ("react", "walk", "board", "sit", "stand") and who:
                if _joy(x):
                    continue
                if ctx["scary"] and emo in SMILE:
                    new = "scared" if (ctx["ghost"] or ctx["chase"]) and do == "react" else "worried"
            if new and new != emo:
                fixes.append(f"(face) scene {si} {do} {who}: {emo} -> {new}")
                x["emo"] = new
    return fixes


def run_face(emo, scary=False):
    if emo in ("scared", "strain"):
        return emo
    return "scared" if scary else "strain"


def apply_beats(beats, rest=None, ghosts=GHOSTS):
    """build_module post-pass: a reset to the smiling 'normal' face becomes the scene's resting face (scary scenes),
    and every run beat is preceded by an effort/panic face for that runner (renderer safety net for any path)."""
    out = []
    for b in beats:
        if b[0] == "set" and isinstance(b[2], dict) and b[1] not in ghosts and rest and b[2].get("expr") in SMILE \
                and not b[2].get("joy"):
            b = ("set", b[1], dict(b[2], expr=rest))   # also listener reactions (smug / happy) in a scary scene
        if b[0] == "run" and b[1] not in ghosts:
            out.append(("set", b[1], dict(expr=run_face(None, scary=bool(rest)))))
        if b[0] == "say" and b[1] not in ghosts and rest and isinstance(b[3], dict) and b[3].get("expr") in SMILE \
                and not b[3].get("joy"):
            b = ("say", b[1], b[2], dict(b[3], expr=rest))
        out.append(b)
        if b[0] == "say" and b[1] not in ghosts and rest and isinstance(b[3], dict) and b[3].get("joy") \
                and b[3].get("expr") in SMILE:
            out.append(("set", b[1], dict(expr=rest)))   # the joke is over: back to the scared resting face
    return out


# ------------------------------------------------------------------ gates
def check_episode(ep):
    """Script-level problems (empty list = OK)."""
    probs = []
    for si, sc in enumerate(ep.get("scenes") or []):
        ctx = scene_context(sc)
        for li, l in enumerate(sc.get("lines") or []):
            if l.get("who") in GHOSTS or _joy(l):
                continue
            if ctx["scary"] and (l.get("emo") or "talk") in SMILE:
                probs.append(f"(face) scene {si} line {li} {l.get('who')}: smiling '{l.get('emo')}' in a scary/ghost scene")
        for x in _steps(sc):
            if x.get("who") in GHOSTS:
                continue
            if x.get("do") == "run" and (x.get("emo") or "normal") in SMILE:
                probs.append(f"(face) scene {si} run {x.get('who')}: smiling face while running")
            elif ctx["scary"] and x.get("do") == "react" and (x.get("emo") or "normal") in SMILE and not _joy(x):
                probs.append(f"(face) scene {si} react {x.get('who')}: smiling in a scary/ghost scene")
    return probs


def check_compiled(epc, Y, joy_lines=(), fps=4.0):
    """Walk the compiled timeline (drama_yt.compile_episode). A human on screen with a smiling face while (a) running
    or (b) a ghost / ghost shadow / chase is on screen is a problem, unless they are speaking an explicit joy line."""
    probs, seen = [], set()
    joy = set(joy_lines)
    for S in epc["scenes"]:
        if S.get("kind", "scene") != "scene" or not S.get("actors"):
            continue
        ghosts = [c for c in S["actors"] if c in GHOSTS]
        runs = S.get("runs") or {}
        speak_joy = [(a, b, c) for (a, b, c, tx, off) in S.get("subs") or [] if (c, tx) in joy]
        t = S["t0"]
        while t < S["t1"]:
            g_on = any(S["actors"][g]["vis"].at(t) and 60 < Y.actor_x(S, g, t) < 1860 for g in ghosts) or \
                any(f["kind"] in GHOST_FX and f["t0"] <= t < f["t1"] for f in S.get("fx") or [])
            for c, A in S["actors"].items():
                if c in GHOSTS or not A["vis"].at(t):
                    continue
                x = Y.actor_x(S, c, t)
                if not (-60 < x < 1980):
                    continue
                running = any(k[0] == c and k[1] <= t < t1 for k, t1 in runs.items())
                scary = bool(S.get("face_scary"))
                if not (running or g_on or scary):
                    continue
                if any(f["kind"] == "zzz" and ((f.get("p") or {}).get("who") or f.get("target")) == c and f["t0"] <= t < f["t1"]
                       for f in S.get("fx") or []):
                    continue          # asleep: eyes shut, not a smile
                if any(a <= t <= b + 0.4 and cc == c for a, b, cc in speak_joy):
                    continue
                try:
                    _st, _x = Y.actor_state(S, c, t)
                    expr = _st.get("expr")
                except Exception:  # noqa
                    expr = A["expr"].at(t)
                if expr in SMILE:
                    why = "running" if running else ("ghost on screen" if g_on else "scary scene")
                    key = (S["idx"], c, why)
                    if key not in seen:
                        seen.add(key)
                        probs.append(f"scene {S['idx']} {c} smiles ('{expr}') while {why} at {t:.1f}s")
            t += 1.0 / fps
    return probs


def joy_lines(ep):
    return [(l.get("who"), l.get("text")) for sc in ep.get("scenes") or [] for l in sc.get("lines") or [] if _joy(l)]


def check_module(module_path, ep=None):
    import importlib.util
    import drama_yt as Y
    spec = importlib.util.spec_from_file_location("_prod_faces", module_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    Y.VOICE_ENGINE = getattr(m, "VOICE_ENGINE", "gemini")
    if hasattr(Y, "MISSING_LINES"):
        Y.MISSING_LINES.clear()
    epc = Y.compile_episode(m.EPISODE)
    return check_compiled(epc, Y, joy_lines(ep or {}))
