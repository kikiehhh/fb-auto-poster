"""Cut-out rig for Kids Family characters: armless soft-3D bodies + 2-segment arms
(IK), held props, and song-matching actions (brushing teeth, eating, bathing,
sleeping, waving, walking, playing ball, counting, dancing, gardening, drumming,
reading, rowing, hugging, feeding, stretching, clapping).

All motion is a pure function of time so video chunks can render in parallel.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).resolve().parent
RIG = BASE / "kids_assets" / "rig"
FONT = BASE / "kids_assets" / "fonts" / "Chewy-Regular.ttf"

# landmarks in body-sprite pixels (kids_assets/rig/<name>_body.png)
CHAR = {
    "bear": {"eyes": [(185, 250, 34, 38), (360, 232, 34, 38)], "mouth": (283, 322, 95), "kind": "muzzle",
             "sh": [(98, 458), (402, 458)], "arm_len": 0.40, "segs": 2, "h": 0.50},
    "bunny": {"eyes": [(107, 372, 30, 32), (243, 370, 29, 32)], "mouth": (177, 428, 70), "kind": "muzzle",
              "sh": [(55, 558), (295, 558)], "arm_len": 0.31, "segs": 2, "h": 0.55},
    "chick": {"eyes": [(100, 240, 34, 39), (258, 252, 37, 38)], "beak": (125, 258, 218, 322), "split": 297,
              "kind": "beak", "sh": [(45, 452), (334, 452)], "arm_len": 0.30, "segs": 1, "h": 0.44},
}
PROP_W = {"toothbrush": 0.25, "spoon": 0.22, "bowl": 0.24, "ball": 0.22, "book": 0.36, "wateringcan": 0.32,
          "drum": 0.38, "sponge": 0.19, "paddle": 0.55, "carrot": 0.24, "pillow": 0.34, "apple": 0.15}
# grip point inside the prop image (fractions) and base rotation so it reads right when held
PROP_GRIP = {"toothbrush": (0.85, 0.62), "spoon": (0.85, 0.5), "carrot": (0.2, 0.5), "sponge": (0.5, 0.5),
             "wateringcan": (0.8, 0.35), "apple": (0.5, 0.6), "ball": (0.5, 0.5), "bowl": (0.5, 0.45)}

ACTION_WORDS = [
    ("brush", r"sikat|gigi|brush|teeth|toothpaste"),
    ("eat", r"makan|sarapan|\beat\b|yummy|snack|munch|lunch|breakfast|nibble|veggies|sayur|wortel|carrot|apel|apple|cookie|kue|roti"),
    ("wash", r"cuci tangan|wash|sabun|soap|scrub"),
    ("bath", r"mandi|bath|\btub\b|busa|splash|byur|keramas|rinse|bilas"),
    ("sleep", r"tidur|sleep|\bbed\b|mimpi|dream|mengantuk|yawn|good night|selamat malam|selimut|pajamas|bobo|lullaby|snore"),
    ("count", r"hitung|count|satu dua|one two|sepuluh|\bten\b|angka|number"),
    ("clap", r"tepuk|clap|prok"),
    ("ball", r"\bbola\b|\bball\b|lempar|throw|catch|tangkap"),
    ("dance", r"menari|dance|dansa|goyang|wiggle|twirl|spin|putar|shake|joget"),
    ("walk", r"jalan|walk|\bnaik\b|ride|\bbus\b|kereta|train|drive|march|langkah"),
    ("garden", r"siram|water it|tanam|plant|seed|biji|kebun|garden|grow|tumbuh|bunga|flower"),
    ("read", r"baca|\bread|book|buku|huruf|letter|cerita|story"),
    ("drum", r"\bdrum|musik|music|band|gitar|flute|seruling|marakas"),
    ("row", r"dayung|\brow\b|paddle|perahu|boat|berlayar|sail|swim|berenang"),
    ("hug", r"peluk|\bhug|sayang|\blove|cinta|kind|gentle|family|keluarga"),
    ("wave", r"\bhalo|hello|dadah|\bbye|sapa|wave|lambai|selamat pagi|good morning|sampai jumpa|see you|terima kasih|thank"),
    ("feed", r"beri makan|\bfeed|sapi|\bcow|kambing|goat|ayam|\bhen|puppy|anjing|kucing|kitty|bebek|duck"),
    ("stretch", r"bangun|wake|stretch|\bpagi\b|morning|stretch"),
]
THEME_ACTION = {"bubbles": "wash", "night": "sleep", "party": "dance", "garden": "garden", "sea": "row", "city": "walk",
                "meadow": "feed", "room": "clap", "rainbow": "dance", "sunrise": "stretch"}
SONG_ACTION = {
    "sikat-gigi": "brush", "brush-brush-teeth": "brush", "cuci-tangan": "wash", "wash-my-hands": "wash",
    "mandi-busa": "bath", "splash-splash": "bath", "kebun-sayur": "garden", "sayur-enak": "eat", "yummy-veggies": "eat",
    "snack-time": "eat", "bus-kecil": "walk", "little-bus": "walk", "kereta-api": "walk", "the-train": "walk",
    "hitung-bintang": "count", "counting-stars": "count", "si-meong": "ball", "playground": "ball", "taman-bermain": "ball",
    "tepuk-gembira": "clap", "pesta-dansa": "dance", "dance-party": "dance", "band-musik": "drum", "music-band": "drum",
    "huruf-abc": "read", "abc-adventure": "read", "perahu-kecil": "row", "little-boat": "row", "ikan-laut-biru": "row",
    "five-little-fish": "row", "tidur-nyenyak": "sleep", "bedtime-hug": "sleep", "selamat-tidur-bulan": "sleep",
    "keluargaku": "hug", "my-family": "hug", "kind-and-gentle": "hug", "hewan-kebun": "feed", "farm-friends": "feed",
    "anak-anjing": "feed", "puppy-love": "feed", "menanam-biji": "garden", "garden-grow": "garden",
    "anggota-tubuh": "count", "my-body": "count", "pagi-ceria": "stretch", "good-morning-sun": "stretch",
    "beres-beres": "clap", "tidy-up": "clap", "gelembung-sabun": "wash", "bubbles-up": "wash",
}


def song_action(song_id: str | None, theme: str) -> str:
    return SONG_ACTION.get(song_id or "", THEME_ACTION.get(theme, "clap"))


def line_action(text: str, default: str) -> str:
    low = text.lower()
    for act, pat in ACTION_WORDS:
        if re.search(pat, low):
            return act
    return default


def _font(size):
    return ImageFont.truetype(str(FONT), size)


@lru_cache(maxsize=None)
def prop_img(name: str) -> Image.Image:
    return Image.open(RIG / "props" / f"{name}.png").convert("RGBA")


def rot_paste(dst: Image.Image, img: Image.Image, pivot: tuple, at: tuple, ang: float) -> None:
    """Paste img rotated by ang (deg, PIL CCW) about its pivot so the pivot lands at `at`."""
    px, py = pivot
    w, h = img.size
    D = int(math.ceil(max(math.hypot(px, py), math.hypot(w - px, py), math.hypot(px, h - py), math.hypot(w - px, h - py)))) + 2
    can = Image.new("RGBA", (2 * D, 2 * D), (0, 0, 0, 0))
    can.paste(img, (int(D - px), int(D - py)))
    if abs(ang) > 0.2:
        can = can.rotate(ang, resample=Image.BICUBIC)
    x, y = int(round(at[0] - D)), int(round(at[1] - D))
    dst.alpha_composite(can, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))


def seg_angle(dx: float, dy: float) -> float:
    """PIL rotation that turns a downward-pointing segment toward (dx, dy)."""
    return math.degrees(math.atan2(dx, dy))


class Rig:
    def __init__(self, name: str, height_px: float):
        self.name = name
        c = CHAR[name]
        self.c = c
        self.body_src = Image.open(RIG / f"{name}_body.png").convert("RGBA")
        self.s = height_px / self.body_src.height
        self.Hb, self.Wb = self.body_src.height, self.body_src.width
        arm = Image.open(RIG / f"{name}_arm.png").convert("RGBA")
        L = c["arm_len"] * self.Hb  # body px
        k = L / arm.height * self.s
        arm = arm.resize((max(2, int(arm.width * k)), max(2, int(arm.height * k))), Image.LANCZOS)
        self.L = L
        h = arm.height
        if c["segs"] == 2:
            # Split at mid-length so the drawn upper/forearm match the IK bones.
            # A tiny overlap seals the elbow; pivots sit on the joints (not mid-limb).
            split, overlap = 0.50, 0.055
            self.l1 = split * L
            self.l2 = (1.0 - split) * L
            up_end = max(2, int(h * (split + overlap)))
            lo_start = min(h - 2, int(h * (split - overlap)))
            up = arm.crop((0, 0, arm.width, up_end))
            lo = arm.crop((0, lo_start, arm.width, h))
            self.segs = {
                "up": (up, (arm.width / 2, max(1.0, h * 0.03))),
                "lo": (lo, (arm.width / 2, max(1.0, h * overlap))),
            }
            self.segs_m = {kk: (ImageOps_mirror(im), (im.width - p[0], p[1])) for kk, (im, p) in self.segs.items()}
        else:
            self.l1, self.l2 = L, 0.0
            self.segs = {"one": (arm, (arm.width / 2, h * 0.06))}
            self.segs_m = {kk: (ImageOps_mirror(im), (im.width - p[0], p[1])) for kk, (im, p) in self.segs.items()}
        self.body_cache: dict = {}
        self.pad = int(L * self.s * 1.25)

    # -- key points (body px)
    @property
    def cx(self):
        return (self.c["sh"][0][0] + self.c["sh"][1][0]) / 2

    @property
    def mouth(self):
        if self.c["kind"] == "beak":
            b = self.c["beak"]
            return ((b[0] + b[2]) / 2, self.c["split"])
        return self.c["mouth"][:2]

    @property
    def chest(self):
        return (self.cx, self.c["sh"][0][1] + 0.10 * self.Hb)

    def body(self, lvl: int, shape: int, blink: bool, face_fn) -> Image.Image:
        key = (lvl, shape if lvl else 0, blink)
        if key not in self.body_cache:
            im = face_fn(self.body_src, self.name, lvl, shape, blink)
            self.body_cache[key] = im.resize((int(im.width * self.s), int(im.height * self.s)), Image.LANCZOS)
        return self.body_cache[key]

    def ik(self, side: int, T: tuple, max_bend: float = 50.0) -> list[tuple]:
        """Return joint chain [S, E, P] in body px for a target T. side 0 = screen-left, 1 = screen-right.

        Elbow flexion is capped (degrees from straight). Hands that would need a
        rubber-hose fold are reached along the same direction with a slight,
        natural elbow instead.
        """
        S = self.c["sh"][side]
        sx = -1 if side == 0 else 1
        dx, dy = T[0] - S[0], T[1] - S[1]
        d = math.hypot(dx, dy) or 1e-3
        if self.c["segs"] == 1:
            return [S, (S[0] + dx / d * self.l1, S[1] + dy / d * self.l1)]
        l1, l2 = self.l1, self.l2
        # Interior elbow angle = 180 - max_bend; this is the shortest allowed reach.
        interior = math.radians(180.0 - max(4.0, min(85.0, max_bend)))
        d_min = math.sqrt(max(0.0, l1 * l1 + l2 * l2 - 2 * l1 * l2 * math.cos(interior)))
        d = min(l1 + l2 - 0.5, max(d, d_min, abs(l1 - l2) + 1))
        a = math.atan2(dy, dx)
        al = math.acos(max(-1, min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
        best = None
        for sgn in (1, -1):
            E = (S[0] + l1 * math.cos(a + sgn * al), S[1] + l1 * math.sin(a + sgn * al))
            # Prefer a slight outward elbow; do not reward a deep downward bow.
            score = sx * (E[0] - S[0]) - 0.15 * abs(E[1] - (S[1] + l1 * math.sin(a)))
            if best is None or score > best[0]:
                best = (score, E)
        E = best[1]
        P = (S[0] + d * math.cos(a), S[1] + d * math.sin(a))
        return [S, E, P]

    def render(self, pose: dict, lvl: int, shape: int, blink: bool, face_fn) -> tuple[Image.Image, tuple]:
        """Compose one character. Returns (canvas, foot anchor in canvas px)."""
        s = self.s
        body = self.body(lvl, shape, blink, face_fn)
        pad = self.pad
        W, H = body.width + 2 * pad, body.height + pad
        can = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ox, oy = pad, pad
        P = lambda p: (ox + p[0] * s, oy + p[1] * s)
        for pr in pose.get("behind", []):
            self._prop(can, pr, P)
        can.alpha_composite(body, (ox, oy))
        for pr in pose.get("body_props", []):
            self._prop(can, pr, P)
        max_bend = float(pose.get("max_bend", 50.0))
        for side in (0, 1):
            chain = self.ik(side, pose["targets"][side], max_bend=max_bend)
            segs = self.segs_m if side == 1 else self.segs
            if len(chain) == 3:
                S, E, Pp = chain
                im, pv = segs["up"]
                rot_paste(can, im, pv, P(S), seg_angle(E[0] - S[0], E[1] - S[1]))
                im, pv = segs["lo"]
                rot_paste(can, im, pv, P(E), seg_angle(Pp[0] - E[0], Pp[1] - E[1]))
                hand, fdir = Pp, (Pp[0] - E[0], Pp[1] - E[1])
            else:
                S, Pp = chain
                im, pv = segs["one"]
                rot_paste(can, im, pv, P(S), seg_angle(Pp[0] - S[0], Pp[1] - S[1]))
                hand, fdir = Pp, (Pp[0] - S[0], Pp[1] - S[1])
            pr = pose.get("hand_props", {}).get(side)
            if pr:
                pr = dict(pr)
                pr["at"] = (hand[0] + pr.get("dx", 0), hand[1] + pr.get("dy", 0))
                self._prop(can, pr, P)
        for pr in pose.get("front", []):
            self._prop(can, pr, P)
        return can, (ox + self.cx * s, oy + self.Hb * s)

    def _prop(self, can, pr, P):
        im = prop_img(pr["name"])
        w = PROP_W[pr["name"]] * self.Hb * self.s * pr.get("scale", 1.0)
        k = w / im.width
        im = im.resize((max(2, int(im.width * k)), max(2, int(im.height * k))), Image.BILINEAR)
        if pr.get("flip"):
            im = ImageOps_mirror(im)
        g = PROP_GRIP.get(pr["name"], (0.5, 0.5))
        if pr.get("flip"):
            g = (1 - g[0], g[1])
        if "grip" in pr:
            g = pr["grip"]
        rot_paste(can, im, (g[0] * im.width, g[1] * im.height), P(pr["at"]), pr.get("ang", 0.0))


def ImageOps_mirror(im):
    return im.transpose(Image.FLIP_LEFT_RIGHT)


def _ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, x)))


def _reach(S, goal, length, frac=0.92):
    """Move a close goal out to `frac * length` from the shoulder so the elbow stays moderate."""
    dx, dy = goal[0] - S[0], goal[1] - S[1]
    d = math.hypot(dx, dy) or 1e-3
    want = frac * length
    if d >= want:
        return goal
    return (S[0] + dx / d * want, S[1] + dy / d * want)


def _hands_meet(SL, SR, length, frac=0.90, down=True):
    """A point both hands can reach with only a moderate elbow (intersection of two reach circles)."""
    r = frac * length
    x1, y1 = SL
    x2, y2 = SR
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy) or 1e-3
    if d > 2 * r or d < 1e-3:
        return ((x1 + x2) / 2, (y1 + y2) / 2 + (r if down else -r * 0.2))
    a = (r * r - r * r + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r * r - a * a))
    mx, my = x1 + a * dx / d, y1 + a * dy / d
    px, py = -dy / d * h, dx / d * h
    p_down = (mx + px, my + py)
    p_up = (mx - px, my - py)
    return p_down if (p_down[1] > p_up[1]) == down else p_up


def pose_for(rig: Rig, action: str, t: float, beat: float, j: int, singing: float) -> dict:
    """Arm targets (body px) + props + body motion for an action at time t."""
    c = rig.c
    SL, SR = c["sh"]
    L, Hb, Wb = rig.L, rig.Hb, rig.Wb
    cx = rig.cx
    M = rig.mouth
    C = rig.chest
    tw = 2 * math.pi
    ph = (t / beat) % 1.0
    beatn = int(t / beat)
    off = j * 0.37

    def rest(side, amp=0.05):
        S = c["sh"][side]
        sx = -1 if side == 0 else 1
        # Almost-straight hang, only a small outward ease so the elbow stays soft.
        return (S[0] + sx * (0.08 + amp * math.sin(tw * t / (2 * beat) + off + side)) * L, S[1] + 0.99 * L)

    p = {"targets": [rest(0), rest(1)], "hop": 0.5, "tilt": 0.0, "eyes_closed": False, "fx": [], "breath": 0.0,
         "walk": False}
    if action == "wave":
        p["targets"][1] = (SR[0] + 0.28 * L + 0.10 * L * math.sin(tw * 1.7 * t + off), SR[1] - 0.94 * L)
        p["tilt"] = 4 * math.sin(tw * t / (2 * beat))
    elif action == "clap":
        k = abs(math.sin(math.pi * t / beat))
        meet = _hands_meet(SL, SR, L, frac=0.90, down=True)
        for side in (0, 1):
            sx = -1 if side == 0 else 1
            goal = (meet[0] + sx * 0.22 * k * Wb, meet[1])
            p["targets"][side] = _reach(c["sh"][side], goal, L, 0.90)
        if k < 0.18:
            p["fx"].append(("sparkle", (cx, C[1] - 0.05 * Hb), 1 - k / 0.18))
        p["hop"] = 0.8
    elif action == "brush":
        # Hand stays at a moderate-elbow reach; the brush head is aimed at the mouth.
        goal = (M[0] + 0.28 * Wb + 0.04 * Wb * math.sin(tw * 4.2 * t + off), M[1] + 0.08 * Hb)
        hand = _reach(SR, goal, L, 0.88)
        p["targets"][1] = hand
        # Sprite points left at ang=0; rotate so the head aims at the mouth (image y-down).
        a_img = math.degrees(math.atan2(M[1] - hand[1], M[0] - hand[0]))
        p["hand_props"] = {1: {"name": "toothbrush", "ang": 180.0 - a_img, "grip": (0.88, 0.6)}}
        p["fx"].append(("foam", (M[0] + 0.02 * Wb, M[1] + 0.02 * Hb), 0.6 + 0.4 * math.sin(tw * 3 * t)))
        p["hop"] = 0.2
    elif action == "eat":
        u = (t / (2 * beat) + off) % 1.0
        s = _ease(min(1.0, u * 2.2)) if u < 0.5 else _ease(min(1.0, (1 - u) * 2.2))
        bowl = (cx - 0.10 * Wb, C[1] + 0.13 * Hb)
        p["targets"][0] = (bowl[0] - 0.02 * Wb, bowl[1] + 0.02 * Hb)
        p["hand_props"] = {0: {"name": "bowl", "dy": -0.03 * Hb, "dx": 0.04 * Wb},
                           1: {"name": "spoon", "grip": (0.9, 0.5), "ang": -10 * s}}
        a = _reach(SR, (bowl[0] + 0.12 * Wb, bowl[1] - 0.04 * Hb), L, 0.88)
        b = _reach(SR, (M[0] + 0.22 * Wb, M[1] + 0.06 * Hb), L, 0.88)
        p["targets"][1] = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
        p["targets"][0] = _reach(SL, p["targets"][0], L, 0.88)
        p["hop"] = 0.2
    elif action in ("wash", "bath"):
        if action == "wash":
            for side in (0, 1):
                sx = -1 if side == 0 else 1
                a = tw * 2.2 * t + (0 if side == 0 else math.pi)
                p["targets"][side] = (cx + sx * 0.06 * Wb + 0.05 * Wb * math.cos(a), C[1] + 0.03 * Hb + 0.04 * Hb * math.sin(a))
            p["fx"].append(("bubbles", (cx, C[1] + 0.02 * Hb), 1.0))
        else:
            a = tw * 2.4 * t + off
            p["targets"][1] = (cx + 0.10 * Wb + 0.09 * Wb * math.sin(a), C[1] + 0.06 * Hb + 0.05 * Hb * math.cos(a))
            p["hand_props"] = {1: {"name": "sponge"}}
            p["fx"].append(("bubbles", (cx, C[1] - 0.1 * Hb), 1.4))
        p["hop"] = 0.3
    elif action == "sleep":
        side_x = M[0] - 0.30 * Wb
        p["targets"][0] = (side_x, M[1] + 0.10 * Hb)
        p["targets"][1] = (side_x + 0.05 * Wb, M[1] + 0.14 * Hb)
        p["behind"] = [{"name": "pillow", "at": (side_x - 0.06 * Wb, M[1] - 0.02 * Hb), "ang": 12, "grip": (0.5, 0.5)}]
        p["tilt"] = 9 + 2 * math.sin(tw * t / 4)
        p["eyes_closed"] = singing < 0.3
        p["breath"] = 0.025 * math.sin(tw * t / 3.0 + off)
        p["fx"].append(("zzz", (M[0] + 0.25 * Wb, c["eyes"][1][1] - 0.18 * Hb), (t * 0.5 + off) % 1.0))
        p["hop"] = 0.0
    elif action == "walk":
        sw = math.sin(math.pi * t / beat + off)
        for side in (0, 1):
            S = c["sh"][side]
            sx = -1 if side == 0 else 1
            k = sw if side == 0 else -sw
            p["targets"][side] = (S[0] + sx * (0.16 + 0.14 * k) * L, S[1] + (0.98 - 0.04 * abs(k)) * L)
        p["tilt"] = 4 * sw
        p["walk"] = True
        p["hop"] = 0.6
    elif action == "ball":
        cyc = (t / (2 * beat)) % 3.0
        holder = int(cyc)
        u = cyc - holder
        recv = (holder + 1) % 3
        hold = (C[1] + 0.01 * Hb)
        if j == holder and u < 0.5:
            p["targets"] = [(cx - 0.12 * Wb, hold), (cx + 0.12 * Wb, hold)]
            p["body_props"] = []
            p["front"] = [{"name": "ball", "at": (cx, hold - 0.02 * Hb)}]
        elif j == holder:
            p["targets"] = [(cx - 0.2 * Wb, C[1] - 0.25 * Hb), (cx + 0.2 * Wb, C[1] - 0.25 * Hb)]
        elif j == recv and u > 0.3:
            p["targets"] = [(cx - 0.16 * Wb, C[1] - 0.22 * Hb), (cx + 0.16 * Wb, C[1] - 0.22 * Hb)]
        p["ball_flight"] = (holder, recv, u)
        p["hop"] = 0.7
    elif action == "count":
        n = beatn % 10 + 1
        bob = 0.04 * L * abs(math.sin(math.pi * t / beat))
        p["targets"][1] = (SR[0] + 0.30 * L, SR[1] - 0.90 * L - bob)
        p["targets"][0] = (SL[0] - 0.22 * L, SL[1] + 0.94 * L)
        p["fx"].append(("number", (SR[0] + 0.35 * L, SR[1] - 1.05 * L), (n, ph)))
        p["hop"] = 0.5
    elif action == "dance":
        k = _ease((ph * 2) % 1.0) if beatn % 2 == 0 else 1 - _ease((ph * 2) % 1.0)
        k = _ease(ph) if beatn % 2 == 0 else 1 - _ease(ph)
        up = lambda S, sx: (S[0] + sx * 0.22 * L, S[1] - 0.96 * L)
        out = lambda S, sx: (S[0] + sx * 0.78 * L, S[1] + 0.58 * L)
        a0, b0 = up(SL, -1), out(SL, -1)
        a1, b1 = out(SR, 1), up(SR, 1)
        p["targets"][0] = _reach(SL, (a0[0] + (b0[0] - a0[0]) * k, a0[1] + (b0[1] - a0[1]) * k), L, 0.96)
        p["targets"][1] = _reach(SR, (a1[0] + (b1[0] - a1[0]) * k, a1[1] + (b1[1] - a1[1]) * k), L, 0.96)
        p["tilt"] = 9 * (k * 2 - 1)
        p["hop"] = 1.0
    elif action == "garden":
        tilt = 18 + 16 * (0.5 + 0.5 * math.sin(tw * t / (2 * beat) + off))
        p["targets"][1] = (SR[0] + 0.5 * L, SR[1] + 0.38 * L)
        p["hand_props"] = {1: {"name": "wateringcan", "ang": -tilt, "grip": (0.82, 0.3), "flip": True}}
        p["fx"].append(("water", (SR[0] + 0.5 * L + 0.24 * Wb, SR[1] + 0.30 * L), tilt))
        p["hop"] = 0.3
    elif action == "drum":
        top = C[1] + 0.16 * Hb
        for side in (0, 1):
            sx = -1 if side == 0 else 1
            hit = (ph * 2 + (0.5 if side else 0)) % 1.0
            lift = 0.12 * Hb * (1 - _ease(min(1, hit * 1.6)))
            p["targets"][side] = (cx + sx * 0.13 * Wb, top - lift)
        p["front"] = [{"name": "drum", "at": (cx, top + 0.11 * Hb)}]
        p["hop"] = 0.6
    elif action == "read":
        y = C[1] + 0.07 * Hb + 0.01 * Hb * math.sin(tw * t / (2 * beat))
        p["targets"] = [(cx - 0.17 * Wb, y), (cx + 0.17 * Wb, y)]
        p["front"] = [{"name": "book", "at": (cx, y - 0.02 * Hb)}]
        p["hop"] = 0.2
    elif action == "row":
        a = tw * t / (2 * beat) + off
        ccx, ccy = cx + 0.06 * Wb * math.cos(a), C[1] + 0.06 * Hb + 0.05 * Hb * math.sin(a)
        p["targets"] = [(ccx - 0.15 * Wb, ccy - 0.05 * Hb), (ccx + 0.15 * Wb, ccy + 0.05 * Hb)]
        ang = -math.degrees(math.atan2(0.10 * Hb, 0.30 * Wb)) - 8 * math.sin(a)
        p["front"] = [{"name": "paddle", "at": (ccx, ccy), "ang": ang + 180, "grip": (0.55, 0.5)}]
        p["tilt"] = 4 * math.sin(a)
        p["hop"] = 0.2
    elif action == "hug":
        y = C[1] + 0.02 * Hb
        p["targets"] = [(cx + 0.12 * Wb, y), (cx - 0.12 * Wb, y + 0.04 * Hb)]
        p["tilt"] = 6 * math.sin(tw * t / (4 * beat) + off)
        p["fx"].append(("hearts", (cx + 0.3 * Wb, c["eyes"][1][1] - 0.22 * Hb), (t * 0.4 + off) % 1.0))
        p["hop"] = 0.2
    elif action == "feed":
        p["targets"][1] = (SR[0] + 0.78 * L, SR[1] + 0.12 * L + 0.05 * L * math.sin(tw * t + off))
        p["hand_props"] = {1: {"name": "carrot" if j != 2 else "apple", "ang": 25}}
        p["hop"] = 0.4
    elif action == "stretch":
        s = _ease(0.5 - 0.5 * math.cos(tw * t / (4 * beat) + off))
        for side in (0, 1):
            S = c["sh"][side]
            sx = -1 if side == 0 else 1
            p["targets"][side] = (S[0] + sx * (0.25 + 0.15 * s) * L, S[1] + (0.9 - 1.75 * s) * L)
        p["hop"] = 0.3
    if action in ("clap", "brush", "eat", "wash", "bath", "sleep", "hug", "drum", "read", "row"):
        # Hands must still reach the face/chest; cap keeps a clear two-bone elbow, not a rubber hose.
        p["max_bend"] = 80.0
    return p


def blend(a: dict, b: dict, w: float) -> dict:
    """Blend arm targets from pose a to pose b (props/fx from b once w>0.5)."""
    if w >= 1:
        return b
    if w <= 0:
        return a
    out = dict(b if w > 0.5 else a)
    out["targets"] = [(a["targets"][i][0] + (b["targets"][i][0] - a["targets"][i][0]) * w,
                       a["targets"][i][1] + (b["targets"][i][1] - a["targets"][i][1]) * w) for i in (0, 1)]
    out["tilt"] = a["tilt"] + (b["tilt"] - a["tilt"]) * w
    return out


# ------------------------------------------------------------------ effects

def draw_fx(f: Image.Image, fx: list, to_screen, scale: float, t: float) -> None:
    d = ImageDraw.Draw(f, "RGBA")
    for kind, pos, val in fx:
        x, y = to_screen(pos)
        if kind == "sparkle":
            r = 26 * scale * (0.6 + val)
            for k in range(8):
                a = k * math.pi / 4 + t * 3
                d.line([(x + math.cos(a) * r * 0.4, y + math.sin(a) * r * 0.4), (x + math.cos(a) * r, y + math.sin(a) * r)],
                       fill=(255, 220, 60, int(230 * val)), width=max(2, int(5 * scale)))
        elif kind in ("bubbles", "foam"):
            n = 10 if kind == "bubbles" else 5
            spread = (90 if kind == "bubbles" else 30) * scale * (val if kind == "bubbles" else 1)
            for k in range(n):
                u = (t * (0.35 + 0.05 * k) + k * 0.137) % 1.0
                bx = x + math.sin(k * 2.3 + t * 1.3) * spread
                by = y - u * (180 if kind == "bubbles" else 40) * scale
                r = (8 + (k * 7) % 14) * scale * (1 if kind == "bubbles" else 0.6)
                a = int(220 * (1 - u))
                d.ellipse((bx - r, by - r, bx + r, by + r), fill=(255, 255, 255, a // 4), outline=(255, 255, 255, a),
                          width=max(1, int(3 * scale)))
                d.ellipse((bx - r * 0.45, by - r * 0.55, bx - r * 0.05, by - r * 0.15), fill=(255, 255, 255, a))
        elif kind == "zzz":
            for k in range(3):
                u = (val + k / 3) % 1.0
                fs = int((26 + 22 * u) * scale)
                d.text((x + u * 50 * scale + k * 6, y - u * 120 * scale), "Z", font=_font(max(8, fs)),
                       fill=(120, 140, 255, int(255 * (1 - u))), stroke_width=max(1, int(3 * scale)), stroke_fill=(255, 255, 255, int(255 * (1 - u))))
        elif kind == "number":
            n, ph = val
            r = int(46 * scale * (1.15 - 0.15 * min(1, ph * 4)))
            cols = [(255, 90, 140), (255, 160, 30), (70, 190, 90), (50, 150, 240), (150, 90, 220)]
            col = cols[n % len(cols)]
            d.ellipse((x - r, y - r, x + r, y + r), fill=col + (255,), outline=(255, 255, 255, 255), width=max(2, int(5 * scale)))
            fnt = _font(int(r * 1.3))
            tw = fnt.getlength(str(n))
            d.text((x - tw / 2, y - r * 0.78), str(n), font=fnt, fill=(255, 255, 255, 255))
        elif kind == "water":
            for k in range(7):
                u = (t * 1.6 + k / 7) % 1.0
                wx = x + 30 * scale * u + math.sin(k) * 8 * scale
                wy = y + u * 150 * scale
                r = 6 * scale
                d.ellipse((wx - r, wy - r * 1.4, wx + r, wy + r), fill=(90, 170, 255, int(230 * (1 - u * 0.6))))
        elif kind == "hearts":
            for k in range(3):
                u = (val + k / 3) % 1.0
                hx = x + math.sin(k * 2 + t) * 40 * scale
                hy = y - u * 130 * scale
                r = (14 + 6 * k) * scale
                a = int(255 * (1 - u))
                d.ellipse((hx - r, hy - r * 0.6, hx, hy + r * 0.3), fill=(255, 90, 140, a))
                d.ellipse((hx, hy - r * 0.6, hx + r, hy + r * 0.3), fill=(255, 90, 140, a))
                d.polygon([(hx - r * 0.95, hy - 0.05 * r), (hx + r * 0.95, hy - 0.05 * r), (hx, hy + r)], fill=(255, 90, 140, a))
