#!/usr/bin/env python3
"""Drama channel (name TBD): original Indonesian 2D comedy-drama episodes.

Separate module from horror_yt.py (Pararel Story), kids_yt.py and the Rosa
pipelines. It never reads/writes any YouTube/TikTok/Meta tokens and has NO
upload code yet: the channel is undecided. Output is a local MP4.

  python drama_yt.py --out /workspace/drama_sample.mp4 --stills /workspace

Visual rig: drama_rig.py (characters), drama_sets.py (backgrounds).
Voices: free edge-tts (id-ID / jv-ID / su-ID neural voices, distinct pitch and
rate per character, no cloning). Music: CC0 FreePD tracks in drama_assets/music.
SFX: synthesised in numpy here (no third-party samples).
"""
from __future__ import annotations

import argparse
import json
import asyncio
import hashlib
import math
import os
import random
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageEnhance

import drama_rig as R
import drama_sets as SETS
import drama_sets_extra as SETS_X
import drama_voice as V

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "drama_assets"
CACHE = BASE / "drama_cache"
import drama_fx_extra as FXX  # noqa: E402  (BT-40 angkot / live HUD / music cues)
import drama_ambient_spawn as AMB  # noqa: E402  (BT-55 flora/fauna under the characters)
FONT_T = ASSETS / "fonts" / "LuckiestGuy-Regular.ttf"
FONT_B = ASSETS / "fonts" / "Poppins-ExtraBold.ttf"
FONT_M = ASSETS / "fonts" / "Poppins-Bold.ttf"

W, H, FPS = 1920, 1080, 24
SR = 44100
FLOOR = 1000.0
PPU = 6.4  # world px per rig unit (character ~640 px tall in a wide shot)
PLATE_SCALE = 2.0
NARRATOR_VOICE = ("id-ID-ArdiNeural", "-2Hz", "+4%")
NAME_COL = {"harjo": (156, 84, 44), "ningsih": (36, 140, 142), "bayu": (220, 160, 20),
            "ujang": (236, 116, 36), "dewi": (96, 168, 98), "narrator": (90, 90, 110),
            "darmi": (124, 34, 60), "karto": (112, 72, 50),
            "udin": (226, 110, 30), "suzuki": (30, 140, 70), "kunti": (120, 20, 40),
            "iqbal": (40, 150, 220), "nicol": (40, 160, 130), "tari": (190, 90, 60), "suster_ngesot": (150, 20, 30), "hantu_dokter": (90, 110, 130)}
VOICE_ENGINE = "edge"  # set from the episode module (VOICE_ENGINE = "gemini" for v3)


def log(*a):
    print("[drama]", *a, flush=True)


# ------------------------------------------------------------------ TTS

def _run(cmd, **kw):
    return subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **kw)


def voice_base(cid):
    return NARRATOR_VOICE if cid == "narrator" else R.CAST[cid]["voice"]


MISSING_LINES = []


def _gemini_line(text, cid):
    """Pre-generated Gemini line (drama_v3_gen_audio.py), resampled to SR. None if missing."""
    import drama_v3_tts as G
    p = G.line_path(cid, text)
    if not p.exists():  # fall back to the archived copies committed with the episode
        import glob
        hits = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "drama_assets", "v3", "audio", "*", p.name))
        if not hits:
            return None
        p = Path(hits[0])
    x = G._read(p)
    n = int(len(x) * SR / G.SR_G)
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    # gentle level match: RMS of voiced part to about -19 dBFS, peaks kept below -2 dBFS
    v = y[np.abs(y) > 0.02]
    rms = float(np.sqrt(np.mean(v ** 2))) if len(v) else 0.1
    y *= min(0.112 / max(rms, 1e-4), 0.79 / max(1e-4, float(np.max(np.abs(y)))))
    return y


def tts(text, cid, expr="normal", whisper=False):
    if VOICE_ENGINE == "gemini" and cid != "narrator":
        y = _gemini_line(text, cid)
        if y is not None:
            return y
        MISSING_LINES.append((cid, text))
        log(f"MISSING gemini line for {cid}: {text!r} -> 1 s placeholder silence")
        return np.zeros(int(SR * 1.0), np.float32)
    # Owner rule (2026-11-28): the series only ever uses the approved Gemini per-character voices.
    # No Edge / robotic fallback; legacy V2 renders must opt in explicitly with DRAMA_ALLOW_EDGE=1.
    if os.environ.get("DRAMA_ALLOW_EDGE") != "1":
        raise SystemExit(f"refusing non-Gemini voice for {cid!r}: Edge/robotic TTS is disabled in the drama pipeline")
    sm, _ = V.line_audio(text, voice_base(cid), expr, whisper, CACHE / "tts2")
    return sm


def envelope(samples):
    """Mouth-open envelope at FPS (fast attack, slower release, light blur)."""
    hop = SR // FPS
    n = max(1, len(samples) // hop)
    rms = np.array([np.sqrt(np.mean(samples[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(n)])
    peak = np.percentile(rms, 92) + 1e-6
    e = np.clip(rms / peak, 0, 1.2)
    out = np.zeros_like(e)
    acc = 0.0
    for i, v in enumerate(e):
        acc = v if v > acc else acc * 0.62 + v * 0.38
        out[i] = acc
    k = np.array([0.25, 0.5, 0.25])
    return np.convolve(out, k, mode="same")


def emphasis_peaks(env, t0):
    """Times of stressed syllables (local maxima of the envelope)."""
    sm = np.convolve(env, np.ones(5) / 5, mode="same")
    peaks, last = [], -1.0
    for i in range(2, len(sm) - 2):
        if sm[i] >= 0.72 and sm[i] == max(sm[i - 2:i + 3]):
            tp = t0 + i / FPS
            if tp - last >= 0.32:
                peaks.append(tp)
                last = tp
    return peaks


# ------------------------------------------------------------------ easing

def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def ease_io_cubic(u):
    u = max(0.0, min(1.0, u))
    return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def ease_io_back(u, c=1.25):
    """Anticipation (small wind-up) + overshoot/settle (follow-through)."""
    u = max(0.0, min(1.0, u))
    c2 = c * 1.525
    if u < 0.5:
        return ((2 * u) ** 2 * ((c2 + 1) * 2 * u - c2)) / 2
    return ((2 * u - 2) ** 2 * ((c2 + 1) * (u * 2 - 2) + c2) + 2) / 2


def ease_out_back(u, c=1.6):
    u = max(0.0, min(1.0, u))
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def noise1(t, seed=0.0):
    """Cheap smooth noise in [-1, 1] (sum of incommensurate sines)."""
    return (math.sin(t * 1.31 + seed) * 0.5 + math.sin(t * 2.17 + seed * 1.7) * 0.3
            + math.sin(t * 3.73 + seed * 2.3) * 0.2)


# ------------------------------------------------------------------ timeline

class Track:
    """Keyframes: value holds until the next key."""

    def __init__(self, v0):
        self.keys = [(-1e9, v0)]

    def set(self, t, v):
        self.keys.append((t, v))
        self.keys.sort(key=lambda kv: kv[0])

    def index(self, t):
        j = 0
        for i, (tk, _) in enumerate(self.keys):
            if tk <= t:
                j = i
            else:
                break
        return j

    def at(self, t):
        return self.keys[self.index(t)][1]

    def last_change(self, t):
        j = self.index(t)
        return self.keys[j][0], (self.keys[j - 1][1] if j > 0 else self.keys[0][1]), self.keys[j][1]


ROOM = {"kamar": "indoor", "ruang_tamu": "indoor", "warung": "outdoor", "jalan": "outdoor", "kos_teras": "outdoor", "gudang": "indoor"}
ROOM.update(SETS_X.ROOMS)


def _gap_after(text, o, same_next=False):
    if "gap" in o:
        return o["gap"]
    t = text.rstrip()
    g = 0.24
    if t.endswith("?!") or t.endswith("!"):
        g = 0.17
    elif t.endswith("?"):
        g = 0.3
    elif t.endswith(("...", "…")):
        g = 0.42
    return g + random.Random(text).uniform(-0.04, 0.05)


def walk_profile(u, dur):
    """Normalised distance along a walk with eased start/stop (trapezoid speed)."""
    a = min(0.38, 0.32 / max(dur, 0.1))
    u = max(0.0, min(1.0, u))
    vmax = 1 / (1 - a)
    if u < a:
        return vmax * u * u / (2 * a)
    if u < 1 - a:
        return vmax * (u - a / 2)
    return 1 - vmax * (1 - u) ** 2 / (2 * a)


def compile_episode(ep):
    scenes, speech, sfx, cues = [], [], [], []
    t = 0.0
    for si, sc in enumerate(ep):
        kind = sc.get("kind", "scene")
        S = dict(idx=si, kind=kind, bg=sc["bg"], t0=t, music=sc.get("music"), hard_cut=bool(sc.get("hard_cut")), actors={}, props={},
                 cams=[], fx=[], walks={}, runs={}, subs=[], speaking=[], peaks={}, blinks={}, ride=sc.get("ride"),
                 face_scary=bool(sc.get("face_scary")))
        room = ROOM.get(sc["bg"], "indoor")
        if kind == "title":
            S["t1"] = t + sc["dur"]
            sfx += [(t + 0.15, "whoosh"), (t + 0.55, "pop"), (t + 1.1, "pop")]
            t = S["t1"]
            scenes.append(S)
            continue
        S["grade"] = sc.get("grade")
        if kind == "card":
            S["text"] = sc["text"]
            S["style"] = sc.get("style") or ""
            S["t1"] = t + sc["dur"]
            if sc.get("sfx"):
                sfx.append((t + 0.1, sc["sfx"]))
            sfx.append((t + 0.05, "whoosh"))
            t = S["t1"]
            scenes.append(S)
            continue
        if kind == "end" and not sc.get("narration"):
            S["t1"] = t + sc.get("dur", 5.0)
            sfx += [(t + 0.2, "whoosh"), (t + 0.7, "pop"), (t + 1.0, "pop")]
            t = S["t1"]
            scenes.append(S)
            continue
        if kind == "end":
            sm = tts(sc["narration"], "narrator", "happy")
            dur = len(sm) / SR
            speech.append(dict(t0=t + 0.6, t1=t + 0.6 + dur, cid="narrator", sm=sm, room="dry", off=True))
            S["subs"].append((t + 0.6, t + 0.6 + dur, "narrator", sc["narration"], True))
            S["t1"] = t + 0.6 + dur + 1.6
            sfx.append((t + 0.2, "whoosh"))
            t = S["t1"]
            scenes.append(S)
            continue
        for cid, a in sc["actors"].items():
            A = {k: Track(a.get(k, d)) for k, d in (("pose", "stand"), ("gesture", "idle"), ("expr", "normal"),
                                                   ("prop", None), ("box", False), ("look", "auto"),
                                                   ("turn", "auto"), ("vis", True), ("act", None))}
            A["x0"] = a["x"]
            A["y"] = a.get("y", FLOOR)
            A["sit_facing"] = a.get("sit_facing", 0)
            A["view"] = a.get("view") or ""
            A["scale"] = a.get("scale", 1.0)
            A["act_side"] = a.get("act_side", 0)
            S["actors"][cid] = A
            S["walks"][cid] = []
            S["peaks"][cid] = []
        for pid, pa in sc.get("props", {}).items():
            S["props"][pid] = dict(kind=pa["kind"], x=pa["x"], y=pa["y"], vis=Track(pa.get("visible", True)),
                                   lift=float(pa.get("lift") or 0.0))   # BT-62: lift = standing on a table
        for b in sc["beats"]:
            op = b[0]
            if op == "cam":
                S["cams"].append((t, b[1], b[2] if len(b) > 2 else 0.0))
            elif op == "wait":
                t += b[1]
            elif op == "sfx":
                sfx.append((t, b[1]))
            elif op == "set":
                for k, v in b[2].items():
                    S["actors"][b[1]][k].set(t, v)
            elif op == "prop":
                for k, v in b[2].items():
                    if k == "visible":
                        S["props"][b[1]]["vis"].set(t, v)
            elif op == "fx":
                _, kindfx, target, dur, params = b
                S["fx"].append(dict(kind=kindfx, target=target, t0=t, t1=t + dur, p=params))
                zwho = (params or {}).get("who") or target
                if kindfx == "zzz" and zwho in S["actors"] and S.get("bg") != "angkot_dalam":
                    # the sleeper must be on screen while the Z's float (never Z's over the speaker)
                    S["cams"].append((t, ("med", zwho), 0.0))
            elif op == "music":   # ("music", track|None, gain, mode, dur, label): loud on-screen music cue
                _, track, gain, mode, mdur = b[:5]
                offset = b[6] if len(b) > 6 else 0.0
                for c in cues:
                    if c["t1"] is None or (c["t1"] > t and c["mode"] != "pass" and mode != "pass"):
                        c["t1"] = t          # a new cue replaces the running one ("eh, salah lagu!")
                cues.append(dict(t0=t, t1=(t + mdur) if mdur else None, track=track, gain=gain, mode=mode, scene=si,
                                 offset=offset))
            elif op in ("walk", "run"):
                cid, x1, dur = b[1], b[2], b[3]
                advance = b[4] if len(b) > 4 else True   # False: walk in parallel with the next beats
                x0 = actor_x(S, cid, t)
                S["walks"][cid].append((t, t + dur, x0, x1))
                if op == "run":
                    S["runs"][(cid, t)] = t + dur
                stride = STRIDE * PPU * R.CAST[cid]["height"] * (1.0 if S["actors"][cid].get("view") else float(S["actors"][cid].get("scale") or 1.0))
                if op == "run":
                    stride *= RUN_STRIDE_SCALE
                # footstep at each contact (phase crosses 0 / 0.5)
                prev = 0.0
                for i in range(1, int(dur * 100) + 1):
                    tt = t + i / 100
                    u = i / 100 / dur
                    ph = abs(x1 - x0) * (u if op == "run" else walk_profile(u, dur)) / stride
                    if int(ph * 2 + 0.5) != int(prev * 2 + 0.5):
                        sfx.append((tt, "step"))
                    prev = ph
                if advance:
                    t += dur
            elif op == "say":
                _, cid, text, o = b
                if "cam" in o:
                    S["cams"].append((t, o["cam"], o.get("cam_dur", 0.0)))
                expr = o.get("expr", "normal")
                if cid in S["actors"]:
                    A = S["actors"][cid]
                    for k in ("expr", "gesture", "prop", "look", "turn"):
                        if k in o:
                            A[k].set(t, o[k])
                    expr = A["expr"].at(t)
                sm = tts(text, cid, expr, o.get("whisper", False))
                env = envelope(sm)
                dur = len(sm) / SR
                off = o.get("off", False) or cid not in S["actors"]
                inner = bool(o.get("inner"))   # t859u inner voice: no lip-sync, subtitle marked as a thought
                speech.append(dict(t0=t, t1=t + dur, cid=cid, sm=sm, room="offscreen" if (off or inner) else room, off=off or inner))
                if not inner:
                    S["speaking"].append((t, t + dur, cid, env))
                    if cid in S["peaks"]:
                        S["peaks"][cid] += emphasis_peaks(env, t)
                S["subs"].append((t, t + dur, cid, ("(dalam hati) " + text) if inner else text, off))
                t += dur + _gap_after(text, o)
        S["t1"] = t + 0.15
        for c in cues:      # open-ended cues stop at the end of their scene
            if c["t1"] is None and c["scene"] == si:
                c["t1"] = S["t1"]
        # blink schedules
        for cid in S["actors"]:
            rnd = random.Random(int(hashlib.md5(f"{cid}|{si}".encode()).hexdigest()[:6], 16))
            bt, lst = S["t0"] + rnd.uniform(0.3, 2.0), []
            while bt < S["t1"]:
                lst.append(bt)
                if rnd.random() < 0.15:
                    lst.append(bt + 0.28)  # double blink
                bt += rnd.uniform(2.2, 4.8)
            S["blinks"][cid] = lst
        t = S["t1"]
        scenes.append(S)
    for a, b in zip(scenes, scenes[1:]):
        if a["kind"] == "scene" and b["kind"] == "scene":
            sfx.append((b["t0"] - 0.12, "whoosh"))
    for c in cues:
        if c["t1"] is None:
            c["t1"] = t
    sfx += ghost_reveals(scenes)
    ch = AMB.channel_id(series=EPMETA.get("series"), logo=EPMETA.get("logo"))
    epid = EPMETA.get("epid") or os.environ.get("DRAMA_AMBIENT_EPID") or f"{EPMETA.get('series') or 'ep'}-{EPMETA.get('part') or 0}"
    used = AMB.attach_to_scenes(scenes, channel=ch, epid=str(epid), commit=False)
    return dict(scenes=scenes, speech=speech, sfx=sfx, cues=cues, total=t, meta=dict(EPMETA),
                ambient_used=used, ambient_channel=ch, ambient_epid=str(epid))


GHOST_IDS = {"kunti", "suster_ngesot", "hantu_dokter"}


def ghost_reveals(scenes):
    """BT-40 t713u: the moment a ghost first becomes visible in a scene she flickers/glitches in (RGB split,
    jitter, dropped frames) with a creepy reveal sting. Returns extra sfx; adds a 'ghost_glitch' fx."""
    out = []
    for i, S in enumerate(scenes):
        if S.get("kind") != "scene":
            continue
        prev = scenes[i - 1] if i else None
        for g in [c for c in S["actors"] if c in GHOST_IDS]:
            if prev is not None and prev.get("kind") == "scene" and g in prev["actors"]:
                continue   # she was already on screen in the shot before: a cut, not a reveal
            t = S["t0"]
            rev = None
            while t < S.get("t1", S["t0"]) - 0.2:
                try:
                    _st, x = actor_state(S, g, t)
                except Exception:
                    break
                if 80 < x < 1840:
                    rev = t
                    break
                t += 0.1
            if rev is not None:
                S["fx"].append(dict(kind="ghost_glitch", t0=rev, t1=rev + 0.9, who=g))
                out.append((max(S["t0"], rev - 0.05), "ghost_reveal"))
    return out


RUN_STRIDE_SCALE = 1.35
STRIDE = 40.0  # rig units per full walk cycle (two steps)
EPMETA = {}


def actor_x(S, cid, t):
    A = S["actors"][cid]
    x = A["x0"]
    for (t0, t1, x0, x1) in S["walks"][cid]:
        if t >= t1:
            x = x1
        elif t >= t0:
            u = (t - t0) / (t1 - t0)
            return x0 + (x1 - x0) * (u if (cid, t0) in S.get("runs", {}) else walk_profile(u, t1 - t0))
    return x


def walking(S, cid, t):
    for (t0, t1, x0, x1) in S["walks"][cid]:
        if t0 <= t < t1:
            u = (t - t0) / (t1 - t0)
            d = abs(x1 - x0) * (u if (cid, t0) in S.get("runs", {}) else walk_profile(u, t1 - t0))
            return True, d, (1 if x1 > x0 else -1), t - t0, t1 - t
    return False, 0.0, 0, 0.0, 0.0


def since_walk_end(S, cid, t):
    best = None
    for (t0, t1, x0, x1) in S["walks"][cid]:
        if t >= t1:
            best = t - t1
    return best


FAST = {"shock", "fist_up", "point_r", "point_l"}
HEAD_G = {"think_r", "facepalm_r", "sip", "scratch_r", "eat_pop"}
SHOULDER = {0: (12.0, -64.5), 1: (-12.0, -64.5)}


def _arc_lerp(p0, p1, u_ang, u_rad, side):
    sx, sy = SHOULDER[side]
    a0, r0 = math.atan2(p0[1] - sy, p0[0] - sx), math.hypot(p0[0] - sx, p0[1] - sy)
    a1, r1 = math.atan2(p1[1] - sy, p1[0] - sx), math.hypot(p1[0] - sx, p1[1] - sy)
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    if abs(da) > math.radians(120):
        # a big swing (e.g. hand from the hip up to the head): go round the OUTER side of the
        # shoulder instead of sweeping the arm across the face/chest
        alt = da - math.copysign(2 * math.pi, da)
        out_dir = 1.0 if side == 0 else -1.0
        if out_dir * math.cos(a0 + alt / 2) > out_dir * math.cos(a0 + da / 2):
            da = alt
    a = a0 + da * u_ang
    r = r0 + (r1 - r0) * u_rad
    return sx + r * math.cos(a), sy + r * math.sin(a)


def gesture_pose(track, t, j=None):
    """Hands for the gesture track at time t, tweened along arcs from wherever the
    hands actually were when the change happened (no snaps on quick changes)."""
    if j is None:
        j = track.index(t)
    tk, name = track.keys[j]
    target = R.GESTURES.get(name, R.GESTURES["idle"])
    if j == 0:
        return target, name
    start, _ = gesture_pose(track, tk - 1e-4, j - 1)
    prev_name = track.keys[j - 1][1]
    to_head = name in HEAD_G or prev_name in HEAD_G
    dur = 0.3 if name in FAST else (0.5 if to_head else 0.46)
    u = (t - tk) / dur
    if u >= 1:
        return target, name
    # no overshoot when the hand travels to/from the face (it would poke into the head)
    if to_head and "scratch_r" not in (name, prev_name):
        # hand to/from the face (chin, mouth, eyes): travel in front of the chest on a soft
        # curve that dips slightly outward/below, so the elbow stays low the whole way and the
        # forearm never sweeps across the face; eased in/out without overshoot
        e = ease_io_cubic(u)
        out = []
        for i in range(2):
            (x0, y0), (x1, y1) = start[i], target[i]
            sg = 1.0 if i == 0 else -1.0
            cx, cy = (x0 + x1) / 2 + sg * 4.0, (y0 + y1) / 2 + 3.0
            out.append(((1 - e) ** 2 * x0 + 2 * (1 - e) * e * cx + e * e * x1,
                        (1 - e) ** 2 * y0 + 2 * (1 - e) * e * cy + e * e * y1))
        return tuple(out), name
    ua, ur = (ease_io_cubic(u) if to_head else ease_io_back(u, 1.15)), ease_io_cubic(u)
    out = tuple(_arc_lerp(start[i], target[i], ua, ur, i) for i in range(2))
    return out, name


def actor_y(S, cid, t):
    """Foot y; on the komplek stairs this plants on a tread (with a hop when stepping), never a slope-slide."""
    y0 = S["actors"][cid]["y"]
    try:
        import drama_sets_komplek as SK
        if S.get("bg") not in SK.STAIRS:
            return y0
        x = actor_x(S, cid, t)
        isw, _, _, _, _ = walking(S, cid, t)
        return SK.foot_y(S["bg"], x, y0, walking=isw)
    except Exception:
        return y0


def actor_head_world(S, cid, t):
    A = S["actors"][cid]
    k = PPU * R.CAST[cid]["height"] * (1.0 if A.get("view") else float(A.get("scale") or 1.0))
    sit = A["pose"].at(t) in ("sit", "drive")
    if R.CAST[cid].get("ngesot"):   # t859u: the suster ngesot drags herself on the floor (head ~50 units up)
        return actor_x(S, cid, t), actor_y(S, cid, t) - 50.5 * k
    return actor_x(S, cid, t), actor_y(S, cid, t) - (71.5 if sit else 80.5) * k


def cam_for(S, spec, t):
    if spec == "wide":
        if S.get("bg") == "angkot_dalam" and S.get("kind") == "scene":
            # t735u: the cabin is alive — a little bump and sway, still a full rear-POV wide
            return 960.0 + 8 * math.sin(2 * math.pi * t / 2.7), 540.0 + 5 * abs(math.sin(2 * math.pi * 1.7 * t)), 1.0
        return 960.0, 540.0, 1.0
    kind = spec[0]
    if kind == "pt":
        return float(spec[1]), float(spec[2]), float(spec[3])
    if kind == "med":
        hx, hy = actor_head_world(S, spec[1], t)
        z = _no_half_cut(S, spec[1], t, hx, hy, 1.95, 0.40)
        return hx, hy + (0.5 - 0.40) * H / z, z
    if kind == "close":
        hx, hy = actor_head_world(S, spec[1], t)
        z = _no_half_cut(S, spec[1], t, hx, hy, 2.9, 0.47)
        return hx, hy + (0.5 - 0.47) * H / z, z
    if kind == "two":
        a = actor_head_world(S, spec[1], t)
        b = actor_head_world(S, spec[2], t)
        dx = abs(a[0] - b[0])
        z = max(1.0, min(1.75, W * 0.78 / (dx + 420)))
        hy = (a[1] + b[1]) / 2
        return (a[0] + b[0]) / 2, hy + (0.5 - 0.36) * H / z, z
    return 960.0, 540.0, 1.0


def body_half_width(cid, S=None):
    """Half width of a character's body in world px (torso/belly + arms), for framing/overlap checks."""
    ch = R.CAST[cid]
    if S is not None and S.get("actors", {}).get(cid, {}).get("view") == "back":
        # rear POV: only the head and shoulders are drawn (the seat hides the body)
        return PPU * ch["height"] * float(S["actors"][cid].get("scale") or 1.0) * 9.0
    sc_ = float(S["actors"][cid].get("scale") or 1.0) if (S is not None and cid in S.get("actors", {}) and not S["actors"][cid].get("view")) else 1.0
    return PPU * ch["height"] * sc_ * (13.0 * ch["width"] + 8.0)


def _no_half_cut(S, cid, t, hx, hy, z0, fy):
    """BT-40: a med/close shot must not show a neighbour cut in half at the frame edge. Push in (up to
    3.4x) until every other character is either fully outside or fully inside the clamped view."""
    others = [(actor_x(S, c, t), body_half_width(c, S)) for c in S["actors"] if c != cid]
    if not others:
        return z0
    def clean(z):
        cx, cy, _ = clamp_cam(hx, hy + (0.5 - fy) * H / z, z)
        vw = W / z
        l, r = cx - vw / 2, cx + vw / 2
        return all((x + bw <= l or x - bw >= r) or (x - bw >= l and x + bw <= r) for x, bw in others)
    z = z0
    while z <= 3.4:   # push in until the neighbour is fully out ...
        if clean(z):
            return z
        z += 0.1
    z = z0 - 0.1
    while z > 1.05:   # ... or pull back until the neighbour is fully in
        if clean(z):
            return z
        z -= 0.1
    return 1.0


def clamp_cam(cx, cy, z):
    vw, vh = W / z, H / z
    cx = min(max(cx, vw / 2), 1920 - vw / 2)
    cy = min(max(cy, vh / 2), 1080 - vh / 2)
    return cx, cy, z


def _similar_cam(a, b):
    za, zb = a[2], b[2]
    if abs(math.log(za / zb)) > 0.2:
        return False
    return math.hypot(a[0] - b[0], a[1] - b[1]) < 0.22 * W / max(za, zb)


def camera(S, t):
    """(base_cam, post): base_cam is constant during a hold (sprite caches hit);
    post=(zoom, ox, oy) is applied to the composited frame. Eased moves when a
    cam beat has a duration; punch uses ease-out-back; shake is smooth noise."""
    allc = S["cams"]
    idx = [i for i, c in enumerate(allc) if c[0] <= t + 1e-6]
    moving = False
    carry = 1.0
    if not idx:
        ts, base = S["t0"], clamp_cam(*cam_for(S, "wide", S["t0"]))
    else:
        i = idx[-1]
        ts, spec, mdur = allc[i]
        base = clamp_cam(*cam_for(S, spec, ts))
        prev = prev_ts = None
        if i > 0:
            prev_ts, pspec, pdur = allc[i - 1]
            prev = clamp_cam(*cam_for(S, pspec, prev_ts))
            if mdur <= 0 and _similar_cam(prev, base):
                mdur = 0.75  # near-identical framing: glide instead of a jump cut
        if mdur > 0 and t < ts + mdur:
            if prev is None:
                prev = clamp_cam(960, 540, 1.0)
            u = ease_io_cubic((t - ts) / mdur)
            base = tuple(prev[k] + (base[k] - prev[k]) * u for k in range(3))
            moving = True
            if prev_ts is not None:  # keep the previous push-in and release it smoothly
                pd = allc[i - 1][2]
                ph = max(0.0, ts - (prev_ts + pd))
                carry = 1.0 + (0.035 * ease_io_cubic(min(ph / 6.0, 1.0))) * (1 - u)
        ts = ts + mdur
    hold = max(0.0, t - ts)
    pz = 1.0 + 0.035 * ease_io_cubic(min(hold / 6.0, 1.0))  # gentle push-in
    if moving:
        pz = carry
    ox = oy = 0.0
    fast = moving
    for f in S["fx"]:
        if f["t0"] <= t < f["t1"] + 0.3:
            u = (t - f["t0"]) / (f["t1"] - f["t0"])
            if f["kind"] == "punch":
                if u < 0.22:
                    pz *= 1.0 + 0.13 * ease_io_cubic(u / 0.22)
                else:
                    pz *= 1.0 + 0.13 * (1 - ease_out_back(min(1, (u - 0.22) / 0.78), 1.2)) + 0.0
                fast = fast or u < 0.5
            elif f["kind"] == "shake" and u < 1:
                amp = 15 * (1 - u) ** 1.5
                ox += amp * noise1(t * 38, 1.0)
                oy += amp * noise1(t * 41, 4.0)
                fast = True
    ds = FXX.drift_state(S, t)
    if ds["env"] > 0.02:
        ox += 28 * ds["curve"] + 10 * ds["env"] * noise1(t * 9, 2.0)
        oy += 8 * ds["env"] * noise1(t * 11, 5.0)
        pz = max(pz, 1.0 + 0.04 * ds["env"])
        fast = True
    return base, (max(1.0, pz), ox, oy, ds["roll"]), fast


def post_cam(fr, post):
    pz, ox, oy = post[0], post[1], post[2]
    if pz <= 1.0005 and abs(ox) < 0.3 and abs(oy) < 0.3:
        return fr
    vw, vh = W / pz, H / pz
    x0 = min(max(0, (W - vw) / 2 + ox), W - vw)
    y0 = min(max(0, (H - vh) / 2 + oy), H - vh)
    return fr.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + vw, y0 + vh))


# ------------------------------------------------------------------ frame render

_PLATES = {}


def get_plate(name, scale):
    key = (name, scale)
    if key not in _PLATES:
        _PLATES[key] = SETS.plate(name, scale)
    return _PLATES[key]


def bg_view(name, cx, cy, z):
    vw, vh = W / z, H / z
    x0, y0 = cx - vw / 2, cy - vh / 2
    if z < 1.25:
        pl = get_plate(name, 1.0)
        return pl.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + vw, y0 + vh))
    pl = get_plate(name, PLATE_SCALE)
    s = PLATE_SCALE
    return pl.resize((W, H), Image.BICUBIC, box=(x0 * s, y0 * s, (x0 + vw) * s, (y0 + vh) * s))


def _font(path, size):
    return ImageFont.truetype(str(path), int(size))


def speaking_level(S, cid, t):
    for (t0, t1, c, env) in S["speaking"]:
        if c == cid and t0 <= t < t1:
            x = (t - t0) * FPS
            i = int(x)
            f = x - i
            a = float(env[min(i, len(env) - 1)])
            b = float(env[min(i + 1, len(env) - 1)])
            return a + (b - a) * f, True
    return 0.0, False


def talk_activity(S, cid, t, win=0.3):
    """0..1, eased ramp in/out of speaking (for blending talk gestures)."""
    best = 0.0
    for (t0, t1, c, env) in S["speaking"]:
        if c != cid:
            continue
        if t0 - win <= t <= t1 + win:
            a = ease((t - (t0 - win * 0.5)) / win) * ease(((t1 + win * 0.8) - t) / win)
            best = max(best, a)
    return best


def current_speaker(S, t):
    best = None
    for (t0, t1, c, env) in S["speaking"]:
        if t0 - 0.1 <= t <= t1 + 0.5 and c in S["actors"]:
            best = c
    return best


MOUTH_T = (0.08, 0.2, 0.36, 0.54, 0.76)


def mouth_level(v):
    return sum(1 for th in MOUTH_T if v >= th)


def _nod(dt, length=0.42):
    if dt < 0 or dt > length:
        return 0.0
    u = dt / length
    return math.sin(math.pi * u) * (1 - 0.35 * u)


def gaze_raw(S, cid, t):
    A = S["actors"][cid]
    x = actor_x(S, cid, t)
    look = A["look"].at(t)
    isw, _, dirn, _, _ = walking(S, cid, t)
    if isw:
        return float(dirn), float(dirn) * 0.7
    target = None
    if look == "box" and "box" in S["props"]:
        target = S["props"]["box"]["x"]
    elif look == "auto":
        spk = current_speaker(S, t)
        if spk and spk != cid:
            target = actor_x(S, spk, t)
        else:
            others = [actor_x(S, o, t) for o in S["actors"] if o != cid and -150 < actor_x(S, o, t) < 2070]
            if others:
                target = min(others, key=lambda ox: abs(ox - x))
    if isinstance(look, (int, float)):
        lk = float(look)
    elif target is not None:
        lk = max(-1.0, min(1.0, (target - x) / 260.0))
    else:
        lk = 0.0
    turn = A["turn"].at(t)
    tn = 0.45 * lk if turn == "auto" else float(turn)
    return lk, tn


def gaze(S, cid, t):
    """Eyes lead (short smoothing), head follows (longer smoothing)."""
    def avg(win, n, idx):
        tot = wsum = 0.0
        for i in range(n):
            u = i / (n - 1)
            w = 1 - abs(u - 0.5) * 1.6
            tot += gaze_raw(S, cid, t - win * u)[idx] * w
            wsum += w
        return tot / wsum
    return avg(0.14, 4, 0), avg(0.42, 7, 1), avg(0.7, 7, 1)


def blink_level(S, cid, t):
    for bt in S["blinks"].get(cid, []):
        dt = t - bt
        if 0 <= dt < 0.16:
            return 1 if dt < 0.04 or dt >= 0.11 else 2
    # blink on big head turns
    a = gaze_raw(S, cid, t - 0.04)[1]
    b = gaze_raw(S, cid, t - 0.12)[1]
    if abs(a - b) > 0.35:
        return 1
    return 0


def actor_state(S, cid, t):
    A = S["actors"][cid]
    ch = R.CAST[cid]
    seed = (sum(map(ord, cid)) % 17) * 0.7
    st = {}
    pose = A["pose"].at(t)
    isw, dist, dirn, w_in, w_left = walking(S, cid, t)
    hands, gname = gesture_pose(A["gesture"], t)
    st["hand_kind"] = R.HAND_KIND.get(gname, ("fist", "fist"))
    st["expr"] = A["expr"].at(t)
    if st["expr"] in ("normal", "talk", "happy", "smug") and any(k[0] == cid and k[1] <= t < t1 for k, t1 in (S.get("runs") or {}).items()):
        st["expr"] = "strain"   # t861u safety net: nobody smiles while running
    st["prop"] = A["prop"].at(t)
    st["box"] = A["box"].at(t)
    v, talking = speaking_level(S, cid, t)
    st["mouth"] = mouth_level(v) if talking else 0
    st["blink"] = 0 if st["expr"] == "happy" else blink_level(S, cid, t)
    if not talking and any(f["kind"] == "zzz" and ((f.get("p") or {}).get("who") or f.get("target")) == cid
                           and f["t0"] <= t < f["t1"] for f in S["fx"]):
        st["expr"], st["blink"], st["mouth"] = "normal", 2, 0   # asleep: eyes shut while the Z's float

    # --- idle life: breathing, weight shift, head drift
    br = math.sin(2 * math.pi * (t / 3.4) + seed)
    st["bob"] = 0.42 * br
    st["sway"] = 0.0 if pose in ("sit", "drive") else 0.9 * math.sin(2 * math.pi * t / 6.3 + seed)
    st["lean"] = 0.8 * math.sin(2 * math.pi * t / 6.3 + seed + 1.3)
    tilt = 1.3 * noise1(t * 0.55, seed) + st["lean"] * 0.5
    head_dy = 0.22 * math.sin(2 * math.pi * ((t - 0.25) / 3.4) + seed)  # head lags the breath

    # --- talking: head motion scaled by loudness, nods on stressed syllables
    act = talk_activity(S, cid, t)
    if act > 0:
        tilt += act * (1.8 * noise1(t * 1.6, seed + 3) + 1.1 * v)
        st["bob"] += 0.35 * v * act
    nod = 0.0
    for i, tp in enumerate(S["peaks"].get(cid, [])):
        n = _nod(t - tp)
        if n:
            nod = max(nod, n)
            tilt += (2.2 if i % 2 else -2.2) * n
    # listeners nod a little on the speaker's stresses
    spk = current_speaker(S, t)
    if spk and spk != cid and not isw:
        for i, tp in enumerate(S["peaks"].get(spk, [])):
            if i % 3 == 1:
                nod = max(nod, 0.45 * _nod(t - tp - 0.12, 0.5))
    head_dy += 1.25 * nod
    st["bob"] += 0.3 * nod

    # --- auto talk gesture (open-palm beats) when the character has no gesture
    talk_pose = R.GESTURES["talk_r"] if (sum(map(ord, cid)) % 2 == 0) else R.GESTURES["talk_l"]
    if gname == "idle" and act > 0 and not isw:
        u = ease(act)
        hands = tuple((hands[i][0] + (talk_pose[i][0] - hands[i][0]) * u,
                       hands[i][1] + (talk_pose[i][1] - hands[i][1]) * u) for i in range(2))
        if u > 0.5:
            st["hand_kind"] = ("open", "fist") if talk_pose is R.GESTURES["talk_r"] else ("fist", "open")
    beat_ok = gname in ("idle", "explain", "cup_explain", "both_out", "akimbo", "shrug", "cup_shrug", "think_r")
    if beat_ok:
        hb = 0.0
        for tp in S["peaks"].get(cid, []):
            hb = max(hb, _nod(t - tp + 0.06, 0.36))  # hands lead the stress slightly
        amp = 3.2 if gname in ("idle", "explain", "cup_explain", "both_out") else 1.4
        (rx, ry), (lx, ly) = hands
        hands = ((rx + 0.6 * hb, ry - amp * hb), (lx - 0.3 * hb, ly - amp * 0.45 * hb))
    # hands never freeze: slow drift (both hands together when they carry the box)
    (rx, ry), (lx, ly) = hands
    if gname in ("hold_box", "box_offer"):
        hb = 0.0
        if not isw:
            for tp in S["peaks"].get(cid, []):
                hb = max(hb, _nod(t - tp + 0.06, 0.4))
        dx, dy = 0.5 * noise1(t * 0.7, seed + 5), 0.5 * noise1(t * 0.8, seed + 6) - 1.6 * hb
        hands = ((rx + dx, ry + dy), (lx + dx, ly + dy))
    else:
        hands = ((rx + 0.6 * noise1(t * 0.7, seed + 5), ry + 0.6 * noise1(t * 0.8, seed + 6)),
                 (lx + 0.6 * noise1(t * 0.75, seed + 7), ly + 0.6 * noise1(t * 0.65, seed + 8)))
    if gname in ("wave_r", "phone_wave"):
        w = 4.0 * math.sin(2 * math.pi * 2.2 * t)
        (rx, ry), (lx, ly) = hands
        hands = ((rx + w, ry), (lx, ly)) if gname == "wave_r" else ((rx, ry), (lx - w, ly - abs(w) * 0.3))
    st["hands"] = hands
    # elbow side: low-pass the IK preference over a 0.3 s window of the gesture track so
    # elbows glide smoothly instead of flipping when a tween crosses the decision boundary
    ews = []
    for side in (0, 1):
        sxs, sys_ = SHOULDER[side]
        acc = 0.0
        smp = (-0.15, -0.1, -0.05, 0.0, 0.05, 0.1, 0.15)   # centred window: no lag behind the hand
        for dt in smp:
            hp, _ = gesture_pose(A["gesture"], max(S["t0"], t - dt))
            acc += R.elbow_pref(sxs, sys_, hp[side][0], hp[side][1], 15.5, 14.5, 1 if side == 0 else -1)
        ews.append(acc / len(smp))
    st["elbow_w"] = tuple(ews)
    # layering: during a hand-to-face gesture (and its whole tween in/out) the right arm is
    # drawn in front of the head/hijab; the switch happens while the hand is still at its
    # rest pose, so the hand never floats over the face with the arm hidden behind the head
    gtr = A["gesture"]
    jg = gtr.index(t)
    tkg, gcur = gtr.keys[jg]
    gprev = gtr.keys[jg - 1][1] if jg > 0 else gcur
    fr = gcur in HEAD_G or (gprev in HEAD_G and t - tkg < 0.5)
    st["arm_front"] = (fr, False)
    FREE = {"idle": (True, True), "talk_r": (False, True), "talk_l": (True, False), "phone_low": (False, True),
            "cup_low": (False, True), "akimbo": (False, False), "hold_box": (False, False), "box_offer": (False, False)}
    st["arm_free"] = FREE.get(gname, (False, True))

    # --- expression "takes": shock pops up with anticipation, angry leans in
    te, prev_e, cur_e = A["expr"].last_change(t)
    dt = t - te
    hs = 1.0
    if cur_e != prev_e and 0 <= dt < 0.5:
        if cur_e == "shock":
            if dt < 0.07:
                st["bob"] += 1.2 * math.sin(math.pi * dt / 0.07)      # anticipation dip
            else:
                u = (dt - 0.07) / 0.43
                st["bob"] -= 3.0 * math.sin(math.pi * u) * (1 - 0.3 * u)  # hop
                hs = 1 + 0.07 * math.sin(math.pi * min(1, u * 1.4))
                head_dy -= 1.0 * math.sin(math.pi * u)
        elif cur_e == "angry":
            u = dt / 0.5
            st["lean"] += 3.0 * math.sin(math.pi * u) * (1 if gaze_raw(S, cid, t)[0] < 0 else -1)
            hs = 1 + 0.04 * math.sin(math.pi * u)
        elif cur_e in ("happy", "smug"):
            u = dt / 0.5
            head_dy -= 0.8 * math.sin(math.pi * u)
        elif cur_e in ("sad", "worried"):
            u = min(1, dt / 0.5)
            head_dy += 1.0 * ease(u)
    elif cur_e in ("sad", "worried"):
        head_dy += 1.0
    st["head_scale"] = hs

    # --- gaze: eyes lead, head follows; ponytail follows through
    lk, tn, tn_slow = gaze(S, cid, t)
    st["look"], st["turn"] = lk, tn
    st["tail"] = 10.0 * (tn_slow - tn) + 1.5 * math.sin(2 * math.pi * t / 6.3 + seed)
    tilt += 2.5 * (tn - tn_slow)  # head dips into the turn

    x = actor_x(S, cid, t)
    if isw:
        st["pose"] = "walk"
        running = any(actor == cid and start <= t < end for (actor, start), end in S.get("runs", {}).items())
        st["running"] = running
        st["dirn"] = dirn
        st["phase"] = dist / (STRIDE * PPU * ch["height"] * (1.0 if A.get("view") else float(A.get("scale") or 1.0)))
        if running:
            st["phase"] /= RUN_STRIDE_SCALE
        st["sway"] = 0.0
        st["tail"] += -dirn * 6.0
        # ease the walk energy in/out
        en = ease(min(w_in, w_left) / 0.25)
        st["bob"] *= 1.0
        tilt += -dirn * 1.5 * en
    else:
        st["pose"] = pose
        if A.get("sit_facing"):
            st["sit_facing"] = A["sit_facing"]
            if pose == "sit" and gname == "idle" and act <= 0.15:
                face = 1 if A["sit_facing"] >= 0 else -1
                hands = ((face * 14.5, -32.0), (face * 7.5, -31.2))
                st["hands"] = hands
        if A.get("view"):
            st["view"] = A["view"]
            st["scale"] = A.get("scale", 1.0)
            # default: face the road (back of the head). Turn toward whoever is speaking.
            spk = current_speaker(S, t)
            if spk == cid:
                # t758u: the speaker turns his real face toward the others (same face as the standing rig)
                others = [actor_x(S, o, t) for o in S["actors"] if o != cid]
                dirn_ = 1.0 if (not others or sum(others) / len(others) > actor_x(S, cid, t)) else -1.0
                st["turn"] = dirn_ * (0.5 + 0.1 * math.sin(2 * math.pi * t / 1.3 + seed))
            elif not (spk and spk != cid):
                st["look"] = 0.15 * math.sin(2 * math.pi * t / 5.5 + seed)
                st["turn"] = 0.12 * math.sin(2 * math.pi * t / 6.0 + seed + 0.4)
            else:
                st["turn"] = max(-0.75, min(0.75, st["turn"]))
            if any(f["kind"] == "shake" and f["t0"] <= t < f["t1"] for f in S.get("fx", [])) and pose != "drive":
                st["grab"] = True
        if S.get("bg") == "angkot_dalam":   # the angkot is moving: road bumps shake everybody a little
            st["bob"] += 0.55 * abs(math.sin(2 * math.pi * 1.7 * t + 0.4)) + 0.35 * noise1(t * 3.1, 11)
        if pose == "drive":   # BT-40: really driving - wheel turns, body leans into the turns, head bops
            steer = 24.0 * math.sin(2 * math.pi * t / 2.7 + seed) + 12.0 * noise1(t * 0.9, seed + 2)
            st["steer"] = steer
            st["lean"] += -0.09 * steer
            tilt += -0.06 * steer + 2.0 * math.sin(2 * math.pi * 2.1 * t)
            st["drive_free_r"] = gname not in ("idle", "talk_r", "talk_l")
        ds = FXX.drift_state(S, t)
        if ds["env"] > 0.02:
            st["lean"] = st.get("lean", 0.0) + ds["lean"]
            tilt += 0.35 * ds["lean"]
            st["steer"] = st.get("steer", 0.0) + 40.0 * ds["curve"]
        ew = since_walk_end(S, cid, t)
        if ew is not None and ew < 0.4:
            st["bob"] += 1.3 * math.sin(math.pi * ew / 0.4) * (1 - ew / 0.4)  # settle weight
    st["tilt"] = tilt
    st["head_dy"] = head_dy
    _actk = A["act"].at(t) if "act" in A else None
    if _actk and not isw:   # BT-49: the script says this character is DOING something -> real activity motion
        import drama_acts as _ACT
        _t0a = A["act"].last_change(t)[0]
        _ax, _ay = actor_x(S, cid, t), actor_y(S, cid, t)
        try:
            import drama_zones as _Z
            _side = int(A.get("act_side") or _Z.face_water(S.get("bg"), _ax, _ay))
        except Exception:
            _side = int(A.get("act_side") or (1 if _ax < 1200 else -1))
        _ACT.apply(st, _actk, max(0.0, t - max(_t0a, S["t0"])), t, seed, cid,
                   side=_side, talking=bool(talking), bg=S.get("bg"))
        if st.get("rod") and "land" not in st["rod"]:
            try:
                import drama_zones as _Z
                _sc = 1.0 if A.get("view") else float(A.get("scale") or 1.0)
                st["rod"]["land"] = _Z.landing_local(S.get("bg"), _ax, _ay, _side, _sc)
            except Exception:
                pass
        if st.get("pose") == "drive" and pose != "drive":
            st["pose"] = pose
    if S.get("bg") in _CABIN_SETS:
        import drama_cabins as _CB
        st["bob"] = st.get("bob", 0.0) + _CB.bump(t)
    st["board"] = 0.0
    st["board_door"] = None
    st["board_bg"] = S.get("bg")
    for f in S.get("fx") or []:
        if f["kind"] == "angkot_door" and f["t0"] <= t < f["t1"]:
            riders = f.get("p", {}).get("riders") or ([f["target"]] if f.get("target") else [])
            if cid not in riders:
                continue
            u = (t - f["t0"]) / max(0.01, f["t1"] - f["t0"])
            door = f.get("p", {}).get("door") or "geser"
            if door == "both":
                # this rider's own door (supir if they walked to pintu_supir, else geser)
                door = "supir" if actor_x(S, cid, t) > 1400 else "geser"
            st["board_door"] = door
            if u < 0.29:
                st["board"] = 0.0
            elif u < 0.61:
                st["board"] = (u - 0.29) / 0.32
            else:
                st["board"] = 1.0
    return st, x


def draw_prop_world(frame, S, pid, t, cam):
    pr = S["props"][pid]
    if not pr["vis"].at(t):
        return
    cx, cy, z = cam
    x, y = pr["x"], pr["y"]
    ang = 0.0
    for f in S["fx"]:
        if f["target"] == pid and f["t0"] <= t < f["t1"]:
            u = (t - f["t0"]) / (f["t1"] - f["t0"])
            if f["kind"] == "rattle":
                x += 5 * math.sin(t * 70)
                ang = 5 * math.sin(t * 55)
            elif f["kind"] == "hop":
                y -= 90 * math.sin(math.pi * u)
                ang = 8 * math.sin(2 * math.pi * u)
    y -= float(pr.get("lift") or 0.0)
    sx, sy = (x - cx) * z + W / 2, (y - cy) * z + H / 2
    if str(pr["kind"]).startswith("lib:"):     # BT-62: prop library (drama_props_auto), world-scaled sprite
        import drama_props_auto as _PA
        spr = _PA.sprite(pr["kind"], z)
        R._paste_rot(frame, spr[0], spr[1], ang, (sx, sy))
        return
    k = round(PPU * z * 1.25, 2)
    spr = R.prop_sprite(pr["kind"], k)
    R._paste_rot(frame, spr[0], spr[1], ang, (sx, sy))


def _outlined_text(d, xy, text, font, fill, stroke=6, sc=(20, 16, 18), anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=sc)


def draw_subs(frame, S, t):
    d = ImageDraw.Draw(frame)
    for (t0, t1, cid, text, off) in S["subs"]:
        if t0 <= t < t1 + 0.15:
            f = _font(FONT_M, 44)
            words = text.split()
            lines, cur = [], ""
            for wd in words:
                test = (cur + " " + wd).strip()
                if d.textlength(test, font=f) > 1300 and cur:
                    lines.append(cur)
                    cur = wd
                else:
                    cur = test
            lines.append(cur)
            y = H - 70 - 56 * (len(lines) - 1)
            name = "Narator" if cid == "narrator" else R.CAST[cid]["name"]
            if off and cid != "narrator":
                name += " (dari luar)"
            nf = _font(FONT_B, 30)
            nw = d.textlength(name, font=nf)
            col = NAME_COL.get(cid, (80, 80, 80))
            d.rounded_rectangle([W / 2 - nw / 2 - 18, y - 74, W / 2 + nw / 2 + 18, y - 30], radius=20, fill=col,
                                outline=(20, 16, 18), width=3)
            d.text((W / 2, y - 52), name, font=nf, fill=(255, 255, 255), anchor="mm")
            for i, ln in enumerate(lines):
                _outlined_text(d, (W / 2, y + i * 56), ln, f, (255, 255, 255), 5)
            break


def draw_logo(frame):
    d = ImageDraw.Draw(frame)
    f = _font(FONT_T, 34)
    txt = ((_EP or {}).get("meta") or {}).get("logo", "GANG KENARI")
    w = d.textlength(txt, font=f) + 50
    d.rounded_rectangle([28, 24, 28 + w, 76], radius=24, fill=(255, 214, 70), outline=(20, 16, 18), width=4)
    d.text((28 + w / 2, 52), txt, font=f, fill=(220, 50, 50), anchor="mm", stroke_width=2, stroke_fill=(20, 16, 18))


_WM = None


def _channel_wm():
    """Cached small 'Pararel Story' PNG (top-right, semi-transparent)."""
    global _WM
    if _WM is None:
        path = ASSETS / "pararel_story_wm.png"
        _WM = Image.open(path).convert("RGBA") if path.exists() else False
    return _WM or None


def draw_channel_wm(frame):
    """Burn in a tasteful channel mark. Top-right, clear of subtitles (bottom) and the series badge (top-left)."""
    wm = _channel_wm()
    if not wm or frame is None:
        return
    frame.paste(wm, (frame.size[0] - wm.size[0] - 28, 22), wm)


def draw_fx_overlay(frame, S, t, anchors, cam, layer="front"):
    d = ImageDraw.Draw(frame, "RGBA")
    cx, cy, z = cam
    if layer == "back" and S.get("bg") == "angkot_dalam":   # inside the angkot the street always scrolls by
        st = FXX.drift_state(S, t)
        FXX.draw_back(frame, {"kind": "angkot_ride", "p": st}, t, 0.0, cam, S["bg"])
        d = ImageDraw.Draw(frame, "RGBA")
    for f in S["fx"]:
        if not (f["t0"] <= t < f["t1"]):
            continue
        u = (t - f["t0"]) / (f["t1"] - f["t0"])
        k = f["kind"]
        if k == "angkot_door" and layer == "front":
            FXX._parked_blit(frame, cam, S["bg"], doors=FXX._doors_from_fx(f, t), layer="doors")
            continue
        if (k == "speed" or k in FXX.BACK_FX) != (layer == "back"):
            continue
        if k == "angkot_ride" and S.get("bg") == "angkot_dalam":
            continue   # already drawn (always on inside the angkot)
        if k in FXX.BACK_FX:
            FXX.draw_back(frame, f, t, u, cam, S["bg"])
            d = ImageDraw.Draw(frame, "RGBA")
            continue
        if k in FXX.FRONT_FX:
            FXX.draw_front(frame, f, t, u, anchors, (FONT_T, FONT_B, FONT_M))
            d = ImageDraw.Draw(frame, "RGBA")
            continue
        if k == "speed":
            rnd = random.Random(int(t * FPS))
            for i in range(70):
                a = rnd.uniform(0, 2 * math.pi)
                r0 = rnd.uniform(430, 620)
                r1 = 1300
                wdt = rnd.uniform(0.006, 0.016)
                p0 = (W / 2 + math.cos(a) * r0, H / 2 + math.sin(a) * r0 * 0.7)
                p1 = (W / 2 + math.cos(a - wdt) * r1, H / 2 + math.sin(a - wdt) * r1)
                p2 = (W / 2 + math.cos(a + wdt) * r1, H / 2 + math.sin(a + wdt) * r1)
                d.polygon([p0, p1, p2], fill=(255, 255, 255, 200) if i % 3 else (20, 16, 18, 120))
        elif k == "spit" and f["target"] in anchors:
            mx, my = anchors[f["target"]]["mouth"]
            rnd = random.Random(11)
            for i in range(26):
                vx = rnd.uniform(380, 900) * (1 if rnd.random() > 0.25 else -0.6)
                vy = rnd.uniform(-520, -120)
                tt = u * 0.9
                px = mx + vx * tt
                py = my + vy * tt + 900 * tt * tt
                r = rnd.uniform(7, 16) * (1 - u * 0.5)
                d.ellipse([px - r, py - r * 1.2, px + r, py + r * 1.2], fill=(150, 200, 250, 230), outline=(30, 60, 110, 255), width=2)
            pop = min(1.0, u * 6)
            _outlined_text(d, (mx + 330, my - 170), "BRUSSS!", _font(FONT_T, int(96 * pop) + 1), (120, 190, 255), 7)
        elif k == "sweat" and f["target"] in anchors:
            hx, hy = anchors[f["target"]]["head"]
            s = 1.6 * z / 1.95
            px, py = hx + 75 * s, hy - 30 * s + (u * 2 % 1) * 40 * s
            r = 16 * s
            d.polygon([(px, py - r * 2.0), (px + r, py), (px - r, py)], fill=(140, 200, 255, 255))
            d.ellipse([px - r, py - r, px + r, py + r], fill=(140, 200, 255, 255), outline=(30, 60, 110, 255), width=3)
        elif k == "anger" and f["target"] in anchors:
            hx, hy = anchors[f["target"]]["head"]
            s = (1.0 + 0.15 * math.sin(t * 18)) * z / 2.25
            px, py = hx + 100 * s * 1.1, hy - 110 * s
            for ang in (45, 135, 225, 315):
                a = math.radians(ang)
                c1 = (px + math.cos(a) * 12 * s, py + math.sin(a) * 12 * s)
                c2 = (px + math.cos(a) * 38 * s, py + math.sin(a) * 38 * s)
                d.line([c1, c2], fill=(220, 30, 40, 255), width=int(12 * s) + 1)
        elif k == "exclaim":
            for cid, an in anchors.items():
                if f.get("target") and f["target"] in anchors and cid != f["target"]:
                    continue   # BT-40: the '!' pops over the character who reacts, not over everybody
                hx, hy = an["head"]
                pop = min(1.0, u * 5)
                f2 = _font(FONT_T, int(110 * pop * z) + 1)
                _outlined_text(d, (hx, hy - 150 * z), "!", f2, (255, 214, 70), int(6 * z))
        elif k == "meter":
            mx, my = SETS.METER_XY
            pz = S.get("_post", (1.0, 0, 0))[0]
            sx = ((mx - cx) * z) * pz + W / 2
            sy = ((my - cy) * z) * pz + H / 2
            sc = z * pz
            on = (t - f["t0"]) % 0.5 < 0.28
            if on:
                d.rounded_rectangle([sx - 28 * sc, sy - 46 * sc, sx + 28 * sc, sy - 14 * sc], radius=int(4 * sc),
                                    fill=(240, 70, 60, 255), outline=(20, 16, 18, 255), width=max(1, int(3 * sc)))
                d.text((sx, sy - 30 * sc), "0,0", font=_font(FONT_B, int(22 * sc) + 1), fill=(255, 240, 230, 255), anchor="mm")
                n = int((t - f["t0"]) / 0.5)
                pop = min(1.0, ((t - f["t0"]) % 0.5) / 0.08)
                ft = _font(FONT_T, int(64 * sc * (0.7 + 0.3 * pop)) + 1)
                _outlined_text(d, (sx + (90 + 40 * (n % 2)) * sc, sy - (90 + 30 * n) * sc), "TIT!", ft, (255, 90, 70), max(2, int(5 * sc)))
        elif k == "ghost":
            import drama_ghost
            pp = f["p"]
            pz = S.get("_post", (1.0, 0, 0))[0]
            gx = pp.get("x", 960) + (pp.get("x1", pp.get("x", 960)) - pp.get("x", 960)) * u
            gy = pp.get("y", 560) + (pp.get("y1", pp.get("y", 560)) - pp.get("y", 560)) * u
            sx = ((gx - cx) * z) * pz + W / 2
            sy = ((gy - cy) * z) * pz + H / 2
            al = 0.88 * min(1.0, u * 5) * min(1.0, (1 - u) * 5)
            drama_ghost.draw_ghost(frame, sx, sy, pp.get("size", 1.0) * z * pz * 0.9, t, pp.get("mood", "spooky"), al,
                                   pp.get("flip", False), pp.get("look", 0.0))
            d = ImageDraw.Draw(frame, "RGBA")
        elif k == "text":
            txt_, fs_ = f["p"]["text"], 54
            f2 = _font(FONT_B, fs_)
            while fs_ > 30 and d.textlength(txt_, font=f2) > W - 120:
                fs_ -= 4
                f2 = _font(FONT_B, fs_)
            tw_ = d.textlength(txt_, font=f2)
            cx_ = min(W - 380, W - 60 - tw_ / 2)   # never run off the right edge (BT-40)
            a = int(255 * min(1, u * 4) * min(1, (1 - u) * 4))
            d.text((cx_, H - 250), txt_, font=f2, fill=(255, 255, 255, a), anchor="mm",
                   stroke_width=5, stroke_fill=(20, 16, 18, a))


def bersambung(frame, u):
    g = ImageEnhance.Color(frame).enhance(0.35)
    g = ImageEnhance.Brightness(g).enhance(0.75)
    frame.paste(g)
    d = ImageDraw.Draw(frame)
    slide = ease(min(1, u * 3))
    f = _font(FONT_T, 150)
    x = -700 + (W / 2 + 700) * slide
    _outlined_text(d, (x, H / 2 - 40), EPMETA.get("cont") or "BERSAMBUNG...", f, (255, 214, 70), 10)
    if u > 0.35:
        f2 = _font(FONT_B, 54)
        _outlined_text(d, (W / 2, H / 2 + 100), EPMETA.get("next") or "Nantikan Part 2!", f2, (255, 255, 255), 6)


def render_title(t, S):
    u = t - S["t0"]
    cx, cy, z = clamp_cam(960, 540, 1.0 + 0.03 * u)
    fr = bg_view(S["bg"], cx, cy, z)
    d = ImageDraw.Draw(fr, "RGBA")
    d.rectangle([0, 0, W, H], fill=(20, 16, 30, 90))
    p1 = ease(min(1, u / 0.5))
    meta = (_EP or {}).get("meta") or {}
    ttl = meta.get("title", "Paket Misterius").upper()
    fs = 170
    while fs > 60 and ImageDraw.Draw(Image.new("L", (1, 1))).textlength(ttl, font=_font(FONT_T, fs)) > W - 160:
        fs -= 6
    f = _font(FONT_T, int(fs * (0.6 + 0.4 * p1)))
    _outlined_text(d, (W / 2, 380), ttl, f, (255, 214, 70), 12)
    if u > 0.5:
        p2 = ease(min(1, (u - 0.5) / 0.4))
        f2 = _font(FONT_T, int(90 * p2) + 1)
        _outlined_text(d, (W / 2, 540), (meta.get('part') if isinstance(meta.get('part'), str) else f"PART {meta.get('part', 1)}"), f2, (255, 255, 255), 8)
    if u > 1.0:
        # cast pop-in line-up
        order = [c for c in meta.get("cast", ["ujang", "ningsih", "harjo", "bayu", "dewi"]) if c not in GHOST_IDS]   # ghost never in the opening line-up
        for i, cid in enumerate(order):
            pu = ease(min(1, (u - 1.0 - i * 0.12) / 0.3))
            if pu <= 0:
                continue
            x = W / 2 + (i - (len(order) - 1) / 2) * 300
            R.draw_character(fr, cid, PPU * 0.62, x, H - 6 + (1 - pu) * 420,
                             dict(expr="happy" if i % 2 == 0 else "normal", hands=R.GESTURES["wave_r" if i == 3 else "idle"],
                                  hand_kind=("open", "fist") if i == 3 else ("fist", "fist"), turn=0.0,
                                  blink=False))
    f3 = _font(FONT_B, 40)
    _outlined_text(d, (W / 2, 640), f"Animasi Drama Komedi • {meta.get('series', 'Gang Kenari')}", f3, (255, 255, 255), 5)
    return fr


def render_end(t, S):
    u = t - S["t0"]
    fr = bg_view(S["bg"], 960, 540, 1.0).filter(ImageFilter.GaussianBlur(6))
    d = ImageDraw.Draw(fr, "RGBA")
    d.rectangle([0, 0, W, H], fill=(20, 16, 30, 110))
    endm = ((_EP or {}).get("meta") or {}).get("end")
    _et = endm["title"] if endm else "ISI PAKETNYA APA, YA?"
    _sz = 96
    f = _font(FONT_T, _sz)
    while d.textlength(_et, font=f) > W - 160 and _sz > 52:
        _sz -= 4
        f = _font(FONT_T, _sz)
    _outlined_text(d, (W / 2, 200), _et, f, (255, 214, 70), 9)
    f2 = _font(FONT_B, 50)
    _outlined_text(d, (W / 2, 320), endm["sub"] if endm else "Tulis tebakanmu di kolom komentar!", f2, (255, 255, 255), 5)
    # subscribe + like buttons (generic, animated)
    pulse = 1 + 0.06 * math.sin(u * 6)
    bw, bh = 420 * pulse, 110 * pulse
    d.rounded_rectangle([W / 2 - bw - 30, 430, W / 2 - 30, 430 + bh], radius=30, fill=(222, 40, 40), outline=(20, 16, 18), width=6)
    _outlined_text(d, (W / 2 - 30 - bw / 2, 430 + bh / 2), "SUBSCRIBE", _font(FONT_T, 64 * pulse), (255, 255, 255), 4)
    d.rounded_rectangle([W / 2 + 30, 430, W / 2 + 30 + bw * 0.7, 430 + bh], radius=30, fill=(40, 120, 200), outline=(20, 16, 18), width=6)
    _outlined_text(d, (W / 2 + 30 + bw * 0.35, 430 + bh / 2), "LIKE", _font(FONT_T, 64 * pulse), (255, 255, 255), 4)
    # box + cast
    order = endm["cast"] if endm else [("harjo", "worried"), ("ningsih", "smug"), ("bayu", "happy"), ("dewi", "smug"), ("ujang", "normal")]
    for i, (cid, e) in enumerate(order):
        x = W / 2 + (i - (len(order) - 1) / 2) * (330 if len(order) > 4 else 420)
        v = 0.0
        R.draw_character(fr, cid, PPU * (0.92 if endm else 0.7), x, H + (150 if endm else 60), dict(expr=e, hands=R.GESTURES["idle"], turn=0.0,
                                                             bob=0.6 * math.sin(u * 4 + i)))
    if not endm:
        spr = R.prop_sprite("box", round(PPU * 1.6, 2))
        R._paste_rot(fr, spr[0], spr[1], 6 * math.sin(u * 20) if (u % 2) < 0.5 else 0, (W / 2, 850))
        f3 = _font(FONT_T, 90)
        _outlined_text(d, (W / 2 + 120, 700), "?", f3, (255, 214, 70), 7)
    return fr


def render_card(t, S):
    """Time-skip card ("MALAM HARINYA...") over the blurred, graded set.
    style='black': a full black card with the caption (t772u travel / boarding alternative)."""
    u = t - S["t0"]
    dur = S["t1"] - S["t0"]
    if S.get("style") == "black":
        fr = Image.new("RGB", (W, H), (8, 8, 12))
        d = ImageDraw.Draw(fr, "RGBA")
        a = min(1.0, u / 0.30) * min(1.0, (dur - u) / 0.30)
        pop = ease_out_back(min(1.0, u / 0.40))
        txt = S["text"]
        words = txt.split()
        lines = [txt]
        if d.textlength(txt, font=_font(FONT_T, 72)) > W - 200 and len(words) > 4:
            best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
            lines = [" ".join(words[:best]), " ".join(words[best:])]
        size = 72
        while size > 36 and max(d.textlength(l, font=_font(FONT_T, size)) for l in lines) > W - 200:
            size -= 4
        col = (255, 214, 70, int(255 * a))
        for i, l in enumerate(lines):
            _outlined_text(d, (W / 2, H / 2 + (i - (len(lines) - 1) / 2) * (size * 1.25)),
                           l, _font(FONT_T, int(size * (0.7 + 0.3 * pop))), (255, 214, 70), 8)
        return fr
    fr = bg_view(S["bg"], 960, 540, 1.0 + 0.02 * u)
    if S.get("grade"):
        fr = apply_grade(fr, S, (960, 540, 1.0 + 0.02 * u), {}, {})
    fr = fr.filter(ImageFilter.GaussianBlur(5))
    d = ImageDraw.Draw(fr, "RGBA")
    a = min(1.0, u / 0.35) * min(1.0, (dur - u) / 0.35)
    d.rectangle([0, 0, W, H], fill=(10, 8, 20, int(90 * a)))
    pop = ease_out_back(min(1.0, u / 0.45))
    txt = S["text"]
    lines = [txt]
    f = _font(FONT_T, 120)
    if d.textlength(txt, font=f) > W - 200:      # long card (recap): wrap to two lines and shrink to fit
        words = txt.split()
        best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))), default=0)
        lines = [" ".join(words[:best]), " ".join(words[best:])] if best else [txt]
    size = 120
    while size > 44 and max(d.textlength(l, font=_font(FONT_T, size)) for l in lines) > W - 200:
        size -= 6
    size = int(size * (pop if len(lines) == 1 else 1.0)) + 1
    for i, l in enumerate(lines):
        _outlined_text(d, (W / 2, H / 2 + (i - (len(lines) - 1) / 2) * (size * 1.25)), l, _font(FONT_T, size), (255, 214, 70), 10)
    return fr


LAMPS = {"kos_teras": (1000, 212), "gudang": (960, 222)}
LAMPS.update(SETS_X.LAMPS)


def apply_grade(fr, S, cam, states, anchors):
    """Night / dim-room lighting: cool dark grade, warm glow around the set's lamp and a
    flashlight beam from any actor holding the 'senter' (applied in base-camera space)."""
    g = S.get("grade")
    if not g:
        return fr
    cx, cy, z = cam
    a = np.asarray(fr, dtype=np.float32)
    h, w = a.shape[:2]
    mul = np.array((0.38, 0.44, 0.70) if g == "night" else (0.72, 0.70, 0.78), np.float32)
    out = a * mul
    yy, xx = np.mgrid[0:h:4, 0:w:4]
    lx, ly = LAMPS.get(S["bg"], (960, 200))
    sx, sy = (lx - cx) * z + W / 2, (ly - cy) * z + H / 2
    r = (420 if g == "night" else 700) * z
    glow = np.exp(-(((xx - sx) ** 2 + (yy - sy) ** 2) / (r * r)))
    beam = np.zeros_like(glow)
    for cid, st in states.items():
        if st.get("prop") == "senter" and cid in anchors:
            hx, hy = anchors[cid]["hand_r"]
            dirn = 1.0 if st.get("look", 1.0) >= 0 else -1.0
            dx, dy = (xx - hx) * dirn, yy - hy
            ang = np.abs(np.arctan2(dy, np.maximum(dx, 1e-3)))
            L = np.hypot(dx, dy)
            m = (dx > 0) * np.clip((0.26 - ang) / 0.08, 0, 1) * np.clip(1.0 - L / (1500 * z), 0, 1)
            beam = np.maximum(beam, m)
    glow = np.repeat(np.repeat(glow, 4, 0), 4, 1)[:h, :w, None]
    beam = np.repeat(np.repeat(beam, 4, 0), 4, 1)[:h, :w, None]
    warm = np.array((255, 214, 150), np.float32)
    lit = a * (1.0 if g == "night" else 1.02)
    out = out * (1 - glow * 0.55) + lit * glow * 0.55 + warm * glow * (0.10 if g == "night" else 0.05)
    out = out * (1 - beam * 0.75) + (lit * 1.04 + 18) * beam * 0.75
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _draw_glitch(fr, ident, ppu, sx, sy, st, u, t):
    """Flicker/glitch-in: random dropped frames, horizontal jitter, red/cyan channel split and slice tearing."""
    k = int(t * 30)
    rnd = random.Random(k * 7919)
    if u < 0.75 and rnd.random() < 0.35 * (1 - u):        # dropped frames (she blinks in and out)
        return R.draw_character(Image.new("RGBA", fr.size), ident, ppu, sx, sy, st)
    layer = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    an = R.draw_character(layer, ident, ppu, sx + rnd.uniform(-14, 14) * (1 - u), sy, st)
    amp = int(18 * (1 - u)) + 2
    r, g, b, a = layer.split()
    off = lambda ch, dx: ch.transform(ch.size, Image.AFFINE, (1, 0, -dx, 0, 1, 0))
    rg = Image.merge("RGBA", (off(r, amp), g, off(b, -amp), a))
    arr = np.asarray(rg).copy()
    for _ in range(int(5 * (1 - u)) + 1):                # tearing slices
        y0 = rnd.randrange(0, fr.size[1] - 40)
        hh = rnd.randrange(6, 36)
        arr[y0:y0 + hh] = np.roll(arr[y0:y0 + hh], rnd.randrange(-40, 40), axis=1)
    rg = Image.fromarray(arr)
    if rnd.random() < 0.5 * (1 - u):
        rg.putalpha(rg.split()[3].point(lambda v: int(v * 0.55)))
    fr.paste(rg, (0, 0), rg) if fr.mode != "RGBA" else fr.alpha_composite(rg)
    return an


def _draw_boarding(fr, cid, ppu, sx, sy, st, cam, u):
    """t772u: character steps into the open door — clipped to the aperture and faded as they go in."""
    import drama_angkot_art as AA
    layer = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    an = R.draw_character(layer, cid, ppu, sx, sy, st)
    door = st.get("board_door") or "geser"
    box = AA.door_world(st.get("board_bg") or "", door)
    mask = Image.new("L", fr.size, 0)
    if box:
        cx, cy, z = cam
        x0, y0, x1, y1 = box
        # expand the clip early in the step, tighten to the aperture as they go in
        pad = 80 * (1 - u)
        p0 = ((x0 - pad) - cx) * z + W / 2, ((y0 - pad) - cy) * z + H / 2
        p1 = ((x1 + pad) - cx) * z + W / 2, ((y1 + 40) - cy) * z + H / 2
        ImageDraw.Draw(mask).rectangle([p0[0], p0[1], p1[0], p1[1]], fill=int(255 * (1 - 0.55 * u)))
    else:
        mask = Image.new("L", fr.size, int(255 * (1 - 0.55 * u)))
    layer.putalpha(ImageChops.multiply(layer.split()[-1], mask))
    if fr.mode == "RGBA":
        fr.alpha_composite(layer)
    else:
        fr.paste(layer, (0, 0), layer)
    return an


try:
    import drama_sets_places2 as _P2
    _CABIN_SETS = set(_P2.CABINS)
except Exception:   # noqa
    _CABIN_SETS = set()


def _render_ride_scene(t, S, info=None):
    """BT-56: a scene with sc['ride'] is a travelling vehicle (bike/motor/car/train/plane)."""
    import drama_vehicles as V
    r = S.get("ride") or {}
    vid = r.get("vehicle")
    riders = dict(r.get("riders") or {})
    if vid in V.VEHICLES and V.VEHICLES[vid]["family"] == "ojol":
        for seat, cid in list(riders.items()):
            if seat == "pengemudi" and not str(cid).endswith("_ojol"):
                try:
                    riders[seat] = V.ojol_look(cid)
                except Exception:
                    pass
    night = S.get("grade") == "night"
    t_loc = max(0.0, t - S.get("t0", 0.0))
    kind = (V.VEHICLES.get(vid) or {}).get("kind") or "mobil"
    speed = r.get("speed") or {"sepeda": 360, "motor": 720, "mobil": 820, "kereta": 2000, "pesawat": 1600}.get(kind, 700)
    ppc = r.get("ppc") or {"sepeda": 3.0, "motor": 3.0, "mobil": 2.2, "kereta": 0.42, "pesawat": 0.48}.get(kind, 3.0)
    fr, _ = V.ride_frame(vid, riders, t_loc, speed_cm_s=speed, size=(W, H), ppc=ppc, night=night)
    draw_logo(fr)
    draw_subs(fr, S, t)
    if info is not None:
        info["fast"] = True
    return fr


def render_scene(t, S, info=None):
    if S.get("kind") == "scene" and isinstance(S.get("ride"), dict) and S["ride"].get("vehicle"):
        try:
            return _render_ride_scene(t, S, info)
        except Exception:
            pass  # fall back to a normal scene if a vehicle fails to draw

    cam, post, fast = camera(S, t)
    cx, cy, z = cam
    for f in S["fx"]:
        if f["kind"] in ("hop", "spit") and f["t0"] <= t < f["t1"]:
            fast = True
    fr = bg_view(S["bg"], cx, cy, z)
    items = []
    for cid in S["actors"]:
        if not S["actors"][cid]["vis"].at(t):      # t758u/t772u: boarded the angkot (hidden)
            continue
        st, x = actor_state(S, cid, t)
        if float(st.get("board") or 0) >= 0.99:
            continue
        y = actor_y(S, cid, t)
        if st.get("board"):
            y -= 50 * float(st["board"])          # step up onto the running board
        items.append((y, "a", cid, st, x))
    for pid in S["props"]:
        items.append((S["props"][pid]["y"], "p", pid, None, None))
    items.sort(key=lambda it: it[0])
    draw_fx_overlay(fr, S, t, {}, cam, layer="back")
    if S.get("kind") == "scene" and S.get("bg") in _CABIN_SETS:   # BT-49: MPV cabin - street scrolls past the windows
        import drama_cabins as _CB
        _CB.draw_windows(fr, S["bg"], t, cam, night=S.get("grade") == "night")
    amb = S.get("ambient") or []
    if amb:
        ov = AMB.render_overlay(amb, t - S["t0"], size=(W, H), cam=cam)
        if fr.mode != "RGBA":
            fr = fr.convert("RGBA")
        fr.alpha_composite(ov)
        fr = fr.convert("RGB")
    anchors = {}
    states = {}
    for y, typ, ident, st, x in items:
        if typ == "p":
            draw_prop_world(fr, S, ident, t, cam)
            continue
        sx, sy = (x - cx) * z + W / 2, (y - cy) * z + H / 2
        if sx < -600 * z or sx > W + 600 * z:
            continue
        gl = next((f for f in S["fx"] if f["kind"] == "ghost_glitch" and f.get("who") == ident and f["t0"] <= t < f["t1"]), None)
        if gl is not None:
            an = _draw_glitch(fr, ident, round(PPU * z, 2), sx, sy, st, (t - gl["t0"]) / (gl["t1"] - gl["t0"]), t)
        else:
            _as = S["actors"][ident]
            _k = 1.0 if _as.get("view") else float(_as.get("scale") or 1.0)
            bu = float(st.get("board") or 0)
            if bu > 0.02:
                an = _draw_boarding(fr, ident, round(PPU * z * _k * (1 - 0.18 * bu), 2), sx, sy, st, cam, bu)
            else:
                an = R.draw_character(fr, ident, round(PPU * z * _k, 2), sx, sy, st)
        anchors[ident] = an
        states[ident] = st
        if st.get("pose") == "walk" and -200 < sx < W + 200:
            fast = True
    if S.get("grade"):
        fr = apply_grade(fr, S, cam, states, anchors)
    fr = post_cam(fr, post)
    if post[0] > 1.0005:
        pz = post[0]
        anchors = {k: {n: ((x - W / 2) * pz + W / 2, (y - H / 2) * pz + H / 2) for n, (x, y) in v.items()}
                   for k, v in anchors.items()}
    S["_post"] = post
    draw_fx_overlay(fr, S, t, anchors, cam)
    if S.get("bg") == "angkot_dalam" and S.get("kind") == "scene":
        import drama_sets_angkot as SA
        SA.draw_cabin_fg(fr, cam)
    if S.get("kind") == "scene" and S.get("bg") in _CABIN_SETS:
        import drama_cabins as _CB
        _CB.draw_fg(fr, S["bg"], t, cam)
    roll = (post[3] if len(post) > 3 else 0.0) or 0.0
    if abs(roll) > 0.4:
        fr = fr.rotate(-roll, resample=Image.BICUBIC, expand=False, fillcolor=(20, 16, 18))
    for f in S["fx"]:
        if f["kind"] == "bersambung" and f["t0"] <= t:
            # freeze the frame at the start of the cliffhanger card
            return None
    draw_logo(fr)
    draw_subs(fr, S, t)
    if info is not None:
        info["fast"] = fast
    return fr


_EP = None


def _worker_init(ep_compiled):
    global _EP
    _EP = ep_compiled


def scene_at(t):
    for S in _EP["scenes"]:
        if S["t0"] <= t < S["t1"]:
            return S
    return _EP["scenes"][-1]


def render_frame(i):
    t = i / FPS
    S = scene_at(t)
    if S["kind"] == "title":
        fr = render_title(t, S)
    elif S["kind"] == "end":
        fr = render_end(t, S)
    elif S["kind"] == "card":
        fr = render_card(t, S)
    else:
        info = {}
        fr = render_scene(t, S, info)
        if fr is not None and info.get("fast"):
            # motion blur: 180-degree shutter, 3 sub-frames
            acc = np.asarray(fr, dtype=np.float32) * 0.5
            for dt, w in ((-0.25 / FPS, 0.25), (0.25 / FPS, 0.25)):
                sub = render_scene(t + dt, S)
                if sub is None:
                    sub = fr
                acc += np.asarray(sub, dtype=np.float32) * w
            fr = Image.fromarray(np.clip(acc + 0.5, 0, 255).astype(np.uint8))
        if fr is None:
            fb = [f for f in S["fx"] if f["kind"] == "bersambung"][0]
            base = render_scene(fb["t0"] - 0.5 / FPS, S) if fb["t0"] > S["t0"] else None
            if base is None:
                base = Image.new("RGB", (W, H))
            fr = base
            bersambung(fr, (t - fb["t0"]) / (fb["t1"] - fb["t0"]))
    # scene transition wipe
    for a, b in zip(_EP["scenes"], _EP["scenes"][1:]):
        if a["kind"] == "scene" and b["kind"] == "scene" and abs(t - b["t0"]) < 0.22 and not a.get("hard_cut"):
            u = (t - (b["t0"] - 0.22)) / 0.44
            d = ImageDraw.Draw(fr)
            x = -W * 0.3 + u * (W * 1.6)
            d.polygon([(x - 700, 0), (x + 300, 0), (x + 700, H), (x - 300, H)], fill=(255, 214, 70), outline=(20, 16, 18), width=10)
            _outlined_text(d, (x, H / 2), (_EP.get("meta") or {}).get("logo", "GANG KENARI"), _font(FONT_T, 90), (220, 50, 50), 6)
    draw_channel_wm(fr)
    return fr.tobytes()


# ------------------------------------------------------------------ audio

def _tone(freq, dur, kind="sine"):
    tt = np.arange(int(SR * dur)) / SR
    ph = 2 * np.pi * np.cumsum(np.broadcast_to(freq, tt.shape)) / SR
    if kind == "saw":
        return 2 * ((ph / (2 * np.pi)) % 1.0) - 1
    if kind == "square":
        return np.sign(np.sin(ph))
    return np.sin(ph)


def _env(n, a=0.005, r=0.1, sustain=True):
    e = np.ones(n)
    na = max(1, int(a * SR))
    e[:na] = np.linspace(0, 1, na)
    nr = max(1, min(n, int(r * SR)))
    e[-nr:] *= np.linspace(1, 0, nr)
    return e


def _lp_fast(x, cutoff):
    # one-pole low-pass via scipy-free recursion using np.frompyfunc is slow; use FFT brickwall
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def _bp_noise(dur, lo, hi, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(int(SR * dur))
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(X, len(x))
    return y / (np.max(np.abs(y)) + 1e-9)


def make_sfx(name):
    rng = np.random.default_rng(abs(hash(name)) % 1000)
    if name == "pop":
        n = int(SR * 0.12)
        f = np.linspace(500, 1400, n)
        return 0.6 * _tone(f, 0.12) * np.exp(-np.arange(n) / (SR * 0.03))
    if name == "boing":
        d = 0.55
        n = int(SR * d)
        tt = np.arange(n) / SR
        f = 170 + 260 * (tt / d) + 40 * np.sin(2 * np.pi * 16 * tt)
        return 0.6 * _tone(f, d) * np.exp(-tt / 0.25)
    if name == "whoosh":
        d = 0.4
        x = _bp_noise(d, 300, 3500, 3)
        n = len(x)
        e = np.sin(np.linspace(0, np.pi, n)) ** 2
        return 0.35 * x * e
    if name == "step":
        d = 0.09
        x = _bp_noise(d, 80, 900, int(rng.integers(0, 99)))
        return 0.22 * x * np.exp(-np.arange(len(x)) / (SR * 0.02))
    if name == "thump":
        d = 0.35
        tt = np.arange(int(SR * d)) / SR
        f = 120 * np.exp(-tt * 8) + 45
        x = _tone(f, d) * np.exp(-tt / 0.09)
        return 0.9 * x + 0.15 * _bp_noise(d, 60, 600, 5) * np.exp(-tt / 0.03)
    if name == "sting":
        out = np.zeros(int(SR * 1.5))
        for i, (fr, st, du) in enumerate(((146.8, 0.0, 0.22), (138.6, 0.25, 0.22), (110.0, 0.5, 0.95))):
            tone = _tone(fr, du, "saw") + 0.5 * _tone(fr * 2.0, du, "saw")
            tone = _lp_fast(tone, 1400) * _env(len(tone), 0.01, 0.25)
            s0 = int(st * SR)
            out[s0:s0 + len(tone)] += tone * (0.7 if i < 2 else 1.0)
        th = make_sfx("thump")
        out[int(0.5 * SR):int(0.5 * SR) + len(th)] += 0.6 * th
        return 0.5 * out / (np.max(np.abs(out)) + 1e-9)
    if name == "sad_trombone":
        out = np.zeros(int(SR * 2.2))
        notes = ((293.7, 0.0, 0.38), (277.2, 0.42, 0.38), (261.6, 0.84, 0.38), (246.9, 1.26, 0.9))
        for fr, st, du in notes:
            tt = np.arange(int(SR * du)) / SR
            vib = 1 + (0.012 * np.sin(2 * np.pi * 5.5 * tt) if du > 0.5 else 0)
            tone = _tone(fr * vib, du, "saw") + 0.3 * _tone(fr * 2 * vib, du, "saw")
            tone = _lp_fast(tone, 1100) * _env(len(tone), 0.03, 0.12)
            s0 = int(st * SR)
            out[s0:s0 + len(tone)] += tone
        return 0.45 * out / (np.max(np.abs(out)) + 1e-9)
    if name == "crickets":
        d = 1.8
        tt = np.arange(int(SR * d)) / SR
        car = np.sin(2 * np.pi * 4300 * tt)
        gate = ((tt * 3.2) % 1.0 < 0.22).astype(float) * (0.5 + 0.5 * np.sin(2 * np.pi * 42 * tt) > 0.3)
        return 0.12 * car * _lp_fast(gate.astype(float), 300)
    if name == "spit":
        d = 0.6
        x = _bp_noise(d, 900, 7000, 8)
        tt = np.arange(len(x)) / SR
        return 0.5 * x * np.exp(-tt / 0.18) * (1 - np.exp(-tt / 0.01))
    if name == "rattle":
        d = 1.3
        out = np.zeros(int(SR * d))
        t0 = 0.0
        k = 0
        while t0 < d - 0.06:
            c = _bp_noise(0.05, 150, 2200, k) * np.exp(-np.arange(int(SR * 0.05)) / (SR * 0.012))
            s0 = int(t0 * SR)
            out[s0:s0 + len(c)] += c * rng.uniform(0.5, 1.0)
            t0 += rng.uniform(0.045, 0.09)
            k += 1
        return 0.45 * out
    if name == "ding":
        out = np.zeros(int(SR * 1.2))
        for fr, st in ((880.0, 0.0), (698.5, 0.35)):
            tt = np.arange(int(SR * 0.8)) / SR
            tone = (np.sin(2 * np.pi * fr * tt) + 0.3 * np.sin(2 * np.pi * fr * 2.76 * tt)) * np.exp(-tt / 0.3)
            s0 = int(st * SR)
            out[s0:s0 + len(tone)] += tone[: len(out) - s0]
        return 0.35 * out
    if name == "token_beep":  # prepaid meter alarm: four short square beeps
        out = np.zeros(int(SR * 1.8))
        for i in range(4):
            tt = np.arange(int(SR * 0.14)) / SR
            tone = np.sign(np.sin(2 * np.pi * 2350 * tt)) * 0.5 + 0.5 * np.sin(2 * np.pi * 2350 * tt)
            tone = _lp_fast(tone, 5000) * _env(len(tone), 0.004, 0.02)
            s0 = int(i * 0.5 * SR)
            out[s0:s0 + len(tone)] += tone
        return 0.22 * out
    if name == "hum":  # "ngung-ngung": compressor motor of a freezer, two swells
        d = 2.4
        tt = np.arange(int(SR * d)) / SR
        f0 = 98 + 4 * np.sin(2 * np.pi * 0.7 * tt)
        x = sum(_tone(f0 * k, d) / k for k in (1, 2, 3, 5))
        am = 0.35 + 0.65 * (0.5 - 0.5 * np.cos(2 * np.pi * tt / 1.2)) ** 1.5
        return 0.35 * _lp_fast(x, 700) * am * _env(len(x), 0.15, 0.4)
    if name == "creak":  # old door creak
        d = 1.1
        tt = np.arange(int(SR * d)) / SR
        f = 380 + 160 * np.sin(2 * np.pi * 1.3 * tt) + 60 * np.sin(2 * np.pi * 7 * tt)
        pulses = (np.sin(2 * np.pi * np.cumsum(f) / SR) > 0.6).astype(float)
        x = _lp_fast(pulses * _bp_noise(d, 600, 3000, 21)[:len(tt)] * 2 + 0.4 * _tone(f, d, "saw"), 2500)
        return 0.32 * x * _env(len(x), 0.05, 0.25)
    if name == "gulp":
        d = 0.32
        tt = np.arange(int(SR * d)) / SR
        f = 260 - 150 * (tt / d)
        x = _tone(f, d) * np.sin(np.pi * np.clip(tt / d, 0, 1)) ** 2
        return 0.5 * _lp_fast(x, 900)
    if name == "giggle":
        out = np.zeros(int(SR * 0.9))
        for i in range(5):
            tt = np.arange(int(SR * 0.09)) / SR
            fr = 520 - i * 25
            tone = (_tone(fr + 30 * np.sin(2 * np.pi * 30 * tt), 0.09) * np.sin(np.pi * tt / 0.09))
            tone = tone + 0.3 * _bp_noise(0.09, 1500, 5000, i) * np.sin(np.pi * tt / 0.09)
            s0 = int(i * 0.15 * SR)
            out[s0:s0 + len(tone)] += tone
        return 0.18 * out
    y = FXX.make_sfx(name, SR)
    return y if y is not None else np.zeros(10)


def load_music(name):
    p = ASSETS / "music" / f"{name}.mp3"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def build_audio(epc, dest):
    total = epc["total"]
    N = int(total * SR) + SR
    voice = np.zeros(N, np.float32)
    for sp in epc["speech"]:
        s0 = int(sp["t0"] * SR)
        sm = sp["sm"] if sp["room"] == "dry" else V.apply_room(sp["sm"], sp["room"])
        g = 0.85 if sp["off"] and sp["cid"] != "narrator" else 1.0
        voice[s0:s0 + len(sm)] += sm[: N - s0] * g
    fx = np.zeros(N, np.float32)
    cache = {}
    for (t, name) in epc["sfx"]:
        if name not in cache:
            cache[name] = make_sfx(name).astype(np.float32)
        s = cache[name]
        s0 = max(0, int(t * SR))
        fx[s0:s0 + len(s)] += s[: N - s0]
    # music per scene, continuing the same track across consecutive scenes
    music = np.zeros(N, np.float32)
    tracks = {}
    offs = {}
    prev = None
    fade = int(0.5 * SR)
    for S in epc["scenes"]:
        name = S.get("music")
        if not name:
            continue
        if name not in tracks:
            tracks[name] = load_music(name)
            offs[name] = int(2.0 * SR) if name != "busybody" else 0
        m = tracks[name]
        # Peek the next scene that has music so the same track stays continuous
        # (no 0.5s fade-out hole at a cut). Only fade when the cue actually changes.
        nxt_name = None
        seen = False
        for T in epc["scenes"]:
            if not seen:
                if T is S:
                    seen = True
                continue
            if T.get("music"):
                nxt_name = T.get("music")
                break
        same_next = nxt_name == name
        s0 = int(S["t0"] * SR)
        s1 = min(N, int(S["t1"] * SR) + (0 if same_next else fade))
        n = s1 - s0
        o = offs[name]
        seg = np.resize(m[o:], n) if o + n > len(m) else m[o:o + n]
        offs[name] = (o + int((S["t1"] - S["t0"]) * SR)) % max(1, len(m) - SR)
        e = np.ones(n, np.float32)
        if name != prev and n > 0:
            e[:min(fade, n)] = np.linspace(0, 1, min(fade, n))
        if not same_next and n > 0:
            e[-min(fade, n):] *= np.linspace(1, 0, min(fade, n))
        music[s0:s1] += seg * e
        prev = name
    # duck under voice
    hop = 441
    v_env = np.array([np.sqrt(np.mean(voice[i:i + hop] ** 2)) for i in range(0, N, hop)])
    act = (v_env > 0.02).astype(float)
    k = np.ones(30) / 30
    act = np.clip(np.convolve(act, k, mode="same") * 2, 0, 1)
    duck = np.repeat(1.0 - 0.55 * act, hop)[:N]
    # loud on-screen music cues (Suzuki's DJ tracks, passing angkot): played near FULL volume and only
    # lightly ducked under the (shouted) lines so every word stays intelligible; the background score
    # is muted while a cue plays.
    cue, cue_on = FXX.build_cue_layer(epc.get("cues", []), N, SR, load_music)
    light = np.repeat(1.0 - 0.45 * act, hop)[:N]
    mix = voice * 1.0 + fx * 0.9 + music * 0.20 * duck * (1.0 - cue_on) + cue * 0.62 * light
    mix = mix / max(1.0, np.max(np.abs(mix)) / 0.95)
    tmp = dest.with_suffix(".raw.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    _run(["ffmpeg", "-y", "-i", str(tmp), "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ar", str(SR), "-ac", "2", str(dest)])
    tmp.unlink(missing_ok=True)


# ------------------------------------------------------------------ main

def render(epc, out, workers=8, t_start=0.0, t_end=None):
    total = epc["total"]
    t_end = total if t_end is None else min(t_end, total)
    f0, f1 = int(t_start * FPS), int(t_end * FPS)
    CACHE.mkdir(exist_ok=True)
    audio = CACHE / "mix.wav"
    log(f"rendering {t_start:.1f}-{t_end:.1f}s ({f1 - f0} frames @ {FPS} fps); building audio")
    build_audio(epc, audio)
    vid = CACHE / "video.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init, initargs=(epc,)) as ex:
        for i, buf in enumerate(ex.map(render_frame, range(f0, f1), chunksize=10)):
            ff.stdin.write(buf)
            if i % 300 == 0:
                log(f"frame {i}/{f1 - f0}")
    ff.stdin.close()
    ff.wait()
    dur = (f1 - f0) / FPS
    afilt = "anull"
    if t_start > 0 or t_end < total:
        afilt = f"afade=t=in:d=0.25,afade=t=out:st={max(0, dur - 0.5):.2f}:d=0.5"
    _run(["ffmpeg", "-y", "-i", str(vid), "-ss", f"{t_start:.3f}", "-t", f"{dur:.3f}", "-i", str(audio),
          "-map", "0:v", "-map", "1:a", "-af", afilt, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
          "-shortest", "-movflags", "+faststart", str(out)])
    log("wrote", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/workspace/drama_sample.mp4")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--frames", default="", help="comma list of seconds to dump as PNG instead of rendering")
    ap.add_argument("--frame-dir", default="/workspace")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--episode", default="drama_episode1")
    ap.add_argument("--marks", default="", help="write the spoken-line timeline (t0,t1,cid,text) as JSON")
    ap.add_argument("--strict", action="store_true", help="abort if any voice line is missing (no silent/robotic fallback)")
    ap.add_argument("--satpam", default="", help="write the satpam geometry check (overlap / half-cut) JSON; with --strict exit 3 on failure")
    ap.add_argument("--commit-ambient", action="store_true",
                    help="record this episode's ambient variants in drama_auto/ambient_state.json (per channel)")
    args = ap.parse_args()
    import importlib
    global VOICE_ENGINE
    EP1 = importlib.import_module(args.episode)
    VOICE_ENGINE = getattr(EP1, "VOICE_ENGINE", "edge")
    EPMETA.update(title=getattr(EP1, "TITLE", ""), part=getattr(EP1, "PART", 1), series=getattr(EP1, "SERIES", ""),
                  logo=getattr(EP1, "LOGO", "GANG KENARI"), cont=getattr(EP1, "CONT", None), next=getattr(EP1, "NEXT", None), cast=getattr(EP1, "TITLE_CAST", None) or
                  ["ujang", "ningsih", "harjo", "bayu", "dewi"], end=getattr(EP1, "END", None),
                  epid=os.environ.get("DRAMA_AMBIENT_EPID") or getattr(EP1, "EPID", None) or f"{getattr(EP1, 'SERIES', 'ep')}-{getattr(EP1, 'PART', 0)}")
    epc = compile_episode(EP1.EPISODE)
    if MISSING_LINES:
        log(f"WARNING: {len(MISSING_LINES)} voice lines missing (silent placeholders)")
        if args.strict:
            raise SystemExit(f"strict: {len(MISSING_LINES)} voice lines missing -> not rendering")
    log(f"compiled: {epc['total']:.1f}s, {len(epc['speech'])} lines")
    if args.satpam:
        import drama_satpam
        probs, stats = drama_satpam.check_compiled(epc, sys.modules[__name__])
        p2, st2 = drama_satpam.check_sfx(epc)
        probs, stats = probs + p2, dict(stats, sfx=st2)
        drama_satpam.report(args.satpam, dict(ok=not probs, problems=probs, stats=stats))
        log(f"satpam geometry: {'OK' if not probs else 'FAIL'} {stats} {probs[:5]}")
        if probs and args.strict:
            raise SystemExit(3)
    if args.marks:
        marks = [dict(t0=round(a, 2), t1=round(b, 2), cid=c, text=tx) for S in epc["scenes"] for (a, b, c, tx, off) in S["subs"]]
        Path(args.marks).write_text(json.dumps(dict(total=round(epc["total"], 2), lines=marks), ensure_ascii=False), encoding="utf-8")
    for S in epc["scenes"]:
        log(f"  scene {S['idx']} {S['kind']:6s} {S['bg']:11s} {S['t0']:6.1f}-{S['t1']:6.1f}")
        for (t0, t1, cid, text, off) in S["subs"]:
            log(f"      {t0:6.1f} {cid:8s} {text}")
        for f in S["fx"]:
            log(f"      {f['t0']:6.1f} fx {f['kind']}")
    if args.frames:
        _worker_init(epc)
        for s in args.frames.split(","):
            i = int(float(s) * FPS)
            Image.frombytes("RGB", (W, H), render_frame(i)).save(Path(args.frame_dir) / f"dbg_{float(s):06.2f}.png")
        if args.commit_ambient or os.environ.get("DRAMA_AMBIENT_COMMIT"):
            AMB.record(epc["ambient_channel"], epc["ambient_epid"], epc.get("ambient_used") or [])
        return
    render(epc, Path(args.out), args.workers, args.start, args.end)
    if args.commit_ambient or os.environ.get("DRAMA_AMBIENT_COMMIT"):
        AMB.record(epc["ambient_channel"], epc["ambient_epid"], epc.get("ambient_used") or [])


if __name__ == "__main__":
    main()
