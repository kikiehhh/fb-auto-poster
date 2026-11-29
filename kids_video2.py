"""Kids Family renderer v2: soft-3D characters with lip-sync, blinks, hops and
sway, painted 3D-style scene plates with a slow camera pan, karaoke lyrics,
iris transitions, floating bubbles. Pillow + ffmpeg, rendered in parallel
chunks.
"""
from __future__ import annotations

import math
import os
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "kids_assets"
FONT = ASSETS / "fonts" / "Chewy-Regular.ttf"
CHARS = ("bear", "bunny", "chick")
NAMES = {"id": {"bear": "Loki", "bunny": "Naila", "chick": "Syssi"}, "en": {"bear": "Loki", "bunny": "Naila", "chick": "Syssi"}}
PALETTE = [(255, 90, 140), (255, 160, 30), (250, 205, 20), (70, 190, 90), (50, 150, 240), (150, 90, 220)]

# face landmarks in sprite pixels (kids_assets/<name>3d.png)
from kids_rig import CHAR as FACE  # noqa: E402
import kids_rig as kr  # noqa: E402
VOWEL_SHAPE = {"a": 0, "aa": 0, "ae": 0, "ah": 0, "ay": 0, "aw": 0, "ax": 0, "er": 1,
               "i": 1, "e": 1, "iy": 1, "ih": 1, "eh": 1, "ey": 1,
               "o": 2, "u": 2, "ow": 2, "uw": 2, "uh": 2, "ao": 2, "oy": 2}


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


# ------------------------------------------------------------- face drawing

def _sample(im: Image.Image, x: int, y: int, r: int = 4) -> tuple:
    a = np.asarray(im.crop((x - r, y - r, x + r, y + r)).convert("RGB")).reshape(-1, 3)
    return tuple(int(v) for v in np.median(a, axis=0))


def _soft_ellipse(size, box, ss=4, blur=0.8):
    w, h = size
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).ellipse([v * ss for v in box], fill=255)
    m = m.resize((w, h), Image.LANCZOS)
    return m.filter(ImageFilter.GaussianBlur(blur)) if blur else m


def draw_blink(im: Image.Image, name: str) -> Image.Image:
    im = im.copy()
    for ex, ey, rx, ry in FACE[name]["eyes"]:
        rx, ry = rx + 6, ry + 6
        c1, c2, c3 = _sample(im, ex, ey - ry - 12, 5), _sample(im, ex - rx - 10, ey, 5), _sample(im, ex + rx + 10, ey, 5)
        lid = tuple(int((a * 2 + b + c) / 4) for a, b, c in zip(c1, c2, c3))
        pad = 10
        box = (ex - rx - pad, ey - ry - pad, ex + rx + pad, ey + ry + pad)
        w, h = box[2] - box[0], box[3] - box[1]
        m = _soft_ellipse((w, h), (pad - 4, pad - 4, w - pad + 4, h - pad + 4), blur=3.0)
        # shaded lid: lighter top, slightly darker bottom
        g = np.linspace(1.03, 0.95, h)[:, None, None]
        col = np.clip(np.array(lid)[None, None, :] * g, 0, 255).astype(np.uint8)
        patch = Image.fromarray(np.repeat(col, w, axis=1), "RGB")
        im.paste(patch, box[:2], m)
        # closed-eye lash curve (smile shaped)
        ss = 4
        L = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(L)
        d.arc(((pad + 8) * ss, (h * 0.2) * ss, (w - pad - 8) * ss, (h * 0.74) * ss), 20, 160, fill=(45, 28, 25, 255),
              width=int(max(3, rx * 0.16) * ss))
        L = L.resize((w, h), Image.LANCZOS)
        im.alpha_composite(L, box[:2])
    return im


def draw_mouth(im: Image.Image, name: str, lvl: int, shape: int) -> Image.Image:
    if lvl <= 0:
        return im
    im = im.copy()
    f = FACE[name]
    if f["kind"] == "beak":
        x0, y0, x1, y1 = f["beak"]
        sy = f["split"]
        d = int(lvl * 5.5 * (0.7 if shape == 1 else 1.0))
        reg = im.crop((x0, sy, x1, y1))
        a = np.asarray(reg).astype(int)
        orange = (a[..., 0] > 170) & (a[..., 1] > 60) & (a[..., 1] < 175) & (a[..., 2] < 110)
        alpha = Image.fromarray((orange * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
        lower = reg.copy()
        lower.putalpha(alpha)
        # mouth interior under the upper beak
        cx = (x0 + x1) // 2
        mw = int((x1 - x0) * (0.55 if shape == 2 else 0.7))
        box = (cx - mw // 2, sy - 6, cx + mw // 2, sy + d + 10)
        bw, bh = box[2] - box[0], box[3] - box[1]
        m = _soft_ellipse((bw, bh), (0, 0, bw, bh), blur=0.6)
        im.paste(Image.new("RGB", (bw, bh), (120, 35, 40)), box[:2], m)
        tm = _soft_ellipse((bw, bh), (bw * 0.2, bh * 0.45, bw * 0.8, bh * 1.1), blur=0.8)
        tm = Image.fromarray(np.minimum(np.asarray(tm), np.asarray(m)))
        im.paste(Image.new("RGB", (bw, bh), (235, 105, 115)), box[:2], tm)
        im.alpha_composite(lower, (x0, sy + d))
        # redraw the upper beak edge over the interior
        up = im.crop((x0, f["beak"][1], x1, sy + 2))
        return im
    mx, my, mw0 = f["mouth"]
    wmul, hmul = [(0.62, 0.62), (0.78, 0.34), (0.42, 0.56)][shape]
    mw = int(mw0 * wmul)
    mh = int(mw0 * hmul * (0.35 + 0.65 * lvl / 4))
    pad = 6
    box = (mx - mw // 2 - pad, my - 6 - pad, mx + mw // 2 + pad, my - 6 + mh + pad)
    w, h = box[2] - box[0], box[3] - box[1]
    skin = _sample(im, mx, my + mh + 8 if name == "bear" else my + 2, 3)
    # cover the drawn smile line around the opening
    cov = _soft_ellipse((w, h), (0, 0, w, h), blur=2.5)
    im.paste(Image.new("RGB", (w, h), skin), box[:2], cov)
    inner = (pad, pad, w - pad, h - pad)
    m = _soft_ellipse((w, h), inner, blur=0.6)
    # interior gradient
    g = np.linspace(0.75, 1.15, h)[:, None, None]
    base = np.array((110, 30, 45))[None, None, :] * g
    im.paste(Image.fromarray(np.repeat(np.clip(base, 0, 255).astype(np.uint8), w, axis=1), "RGB"), box[:2], m)
    # tongue
    tm = _soft_ellipse((w, h), (w * 0.22, h * 0.52, w * 0.78, h * 1.05), blur=1.0)
    tm = Image.fromarray(np.minimum(np.asarray(tm), np.asarray(m)))
    im.paste(Image.new("RGB", (w, h), (240, 110, 125)), box[:2], tm)
    # upper teeth hint
    if lvl >= 2 and shape != 2:
        th = _soft_ellipse((w, h), (w * 0.25, pad - 2, w * 0.75, pad + max(4, h * 0.16)), blur=0.6)
        th = Image.fromarray(np.minimum(np.asarray(th), np.asarray(m)))
        im.paste(Image.new("RGB", (w, h), (255, 252, 248)), box[:2], th)
    # lip line
    ss = 4
    L = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    ImageDraw.Draw(L).ellipse([v * ss for v in inner], outline=(80, 35, 30, 230), width=3 * ss)
    im.alpha_composite(L.resize((w, h), Image.LANCZOS), box[:2])
    return im


# --------------------------------------------------------------- props

def _bubble(r: int) -> Image.Image:
    s = r * 2 + 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((2, 2, s - 3, s - 3), fill=(255, 255, 255, 40), outline=(255, 255, 255, 170), width=max(2, r // 10))
    d.ellipse((r * 0.5, r * 0.45, r * 0.95, r * 0.8), fill=(255, 255, 255, 200))
    return im


def _star(r: int, col) -> Image.Image:
    s = r * 2 + 4
    ss = 4
    im = Image.new("RGBA", (s * ss, s * ss), (0, 0, 0, 0))
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = (r if k % 2 == 0 else r * 0.48) * ss
        pts.append((s * ss / 2 + rr * math.cos(a), s * ss / 2 + rr * math.sin(a)))
    ImageDraw.Draw(im).polygon(pts, fill=col + (255,))
    im = im.resize((s, s), Image.LANCZOS)
    hl = Image.new("RGBA", im.size, (255, 255, 255, 0))
    ImageDraw.Draw(hl).ellipse((s * 0.35, s * 0.25, s * 0.55, s * 0.45), fill=(255, 255, 255, 140))
    return Image.alpha_composite(im, Image.fromarray(np.minimum(np.asarray(hl), np.asarray(im)[..., 3:4].repeat(4, 2))))


def circle_logo(size: int) -> Image.Image:
    lg = Image.open(ASSETS / "logo.jpg").convert("RGBA").resize((size, size), Image.LANCZOS)
    m = _soft_ellipse((size, size), (size * 0.012, size * 0.012, size * 0.988, size * 0.988), blur=0.5)
    lg.putalpha(m)
    return lg


# --------------------------------------------------------------- renderer

class Cartoon:
    def __init__(self, W: int, H: int, fps: int = 24, lang: str = "id"):
        self.W, self.H, self.fps, self.lang = W, H, fps, lang
        self.vertical = H > W
        self.bg_cache: dict[str, Image.Image] = {}
        k = 0.68 if self.vertical else 1.12
        self.ground = int(H * (0.79 if self.vertical else 0.965))
        self.rigs = {n: kr.Rig(n, H * FACE[n]["h"] * k) for n in CHARS}
        self.var: dict[tuple, Image.Image] = {}
        xs = (0.22, 0.5, 0.78) if self.vertical else (0.24, 0.5, 0.76)
        self.pos = dict(zip(CHARS, xs))
        self.logo_small = circle_logo(int(min(W, H) * 0.14))
        self.logo_card = circle_logo(int(min(W, H) * (0.3 if not self.vertical else 0.36)))
        self.logo_big = circle_logo(int(min(W, H) * (0.36 if not self.vertical else 0.5)))
        self.font_l = _font(int(W * (0.085 if self.vertical else 0.052)))
        self.font_t = _font(int(W * (0.11 if self.vertical else 0.072)))
        self.font_s = _font(int(W * (0.05 if self.vertical else 0.032)))
        rnd = random.Random(7)
        self.props = []
        for i in range(14):
            if i % 3 == 2:
                spr = _star(int(min(W, H) * rnd.uniform(0.014, 0.024)), PALETTE[i % len(PALETTE)])
            else:
                spr = _bubble(int(min(W, H) * rnd.uniform(0.018, 0.045)))
            self.props.append((spr, rnd.random(), rnd.uniform(0.04, 0.09), rnd.random() * 6.28))
        self.line_key = None
        self.line_cache: dict[int, Image.Image] = {}
        self.blinks = {n: self._blink_times(n) for n in CHARS}

    def _blink_times(self, n):
        r = random.Random("blink" + n)
        t, out = r.uniform(0.5, 2.0), []
        while t < 1200:
            out.append(t)
            t += r.uniform(2.2, 5.0)
        return np.array(out)

    def blinking(self, n, t):
        i = np.searchsorted(self.blinks[n], t) - 1
        return i >= 0 and t - self.blinks[n][i] < 0.14

    # ---- backgrounds with slow pan
    def bg(self, theme: str) -> Image.Image:
        if theme not in self.bg_cache:
            p = ASSETS / "bg" / f"{theme}.jpg"
            im = Image.open(p if p.is_file() else ASSETS / "bg" / "meadow.jpg").convert("RGB")
            over = 1.10
            if self.vertical:
                h = int(self.H * over)
                w = int(im.width * h / im.height)
            else:
                w = int(self.W * over)
                h = int(im.height * w / im.width)
                if h < self.H * over:
                    h = int(self.H * over)
                    w = int(im.width * h / im.height)
            self.bg_cache[theme] = im.resize((w, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2, 40, 2))
        return self.bg_cache[theme]

    # ---- text
    def layout(self, words, font, maxw):
        sp = font.getlength(" ")
        rows, cur, curw = [], [], 0.0
        for i, w in enumerate(words):
            wl = font.getlength(w)
            add = wl if not cur else sp + wl
            if cur and curw + add > maxw:
                rows.append(cur)
                cur, curw, add = [], 0.0, wl
            cur.append(i)
            curw += add
        if cur:
            rows.append(cur)
        return rows, sp

    def line_image(self, line: dict, k: int) -> Image.Image:
        key = id(line)
        if self.line_key != key:
            self.line_key, self.line_cache = key, {}
        if k in self.line_cache:
            return self.line_cache[k]
        words = [w["text"] for w in line["words"]]
        font = self.font_l
        rows, sp = self.layout(words, font, int(self.W * (0.86 if self.vertical else 0.76)))
        lh = int(font.size * 1.22)
        pad = int(font.size * 0.35)
        wid = int(self.W * (0.92 if self.vertical else 0.8))
        hei = lh * len(rows) + pad * 2
        img = Image.new("RGBA", (wid, hei + 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle((4, 8, wid - 1, hei + 7), radius=int(hei * 0.35) if len(rows) == 1 else 40, fill=(0, 0, 0, 40))
        d.rounded_rectangle((0, 0, wid - 5, hei - 1), radius=int(hei * 0.35) if len(rows) == 1 else 40,
                            fill=(255, 255, 255, 215), outline=(255, 190, 220, 255), width=5)
        for ri, row in enumerate(rows):
            tw = sum(font.getlength(words[i]) for i in row) + sp * (len(row) - 1)
            x = (wid - tw) / 2
            y = pad + ri * lh - font.size * 0.06
            for i in row:
                if i < k - 1:
                    col = (235, 70, 130, 255)
                elif i == k - 1:
                    col = (255, 145, 0, 255)
                else:
                    col = (55, 85, 170, 255)
                d.text((x, y), words[i], font=font, fill=col, stroke_width=4, stroke_fill=(255, 255, 255, 255))
                x += font.getlength(words[i]) + sp
        self.line_cache[k] = img
        return img

    def title_image(self, title: str, sub: str | None = None) -> Image.Image:
        words = title.split()
        font = self.font_t
        rows, sp = self.layout(words, font, int(self.W * 0.9))
        lh = int(font.size * 1.15)
        hei = lh * len(rows) + (int(self.font_s.size * 1.6) if sub else 0) + 30
        img = Image.new("RGBA", (self.W, hei), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        ci = 0
        for ri, row in enumerate(rows):
            tw = sum(font.getlength(words[i]) for i in row) + sp * (len(row) - 1)
            x = (self.W - tw) / 2
            for i in row:
                for ch in words[i]:
                    d.text((x + 4, 14 + ri * lh), ch, font=font, fill=(0, 0, 0, 60), stroke_width=9, stroke_fill=(0, 0, 0, 60))
                    d.text((x, 10 + ri * lh), ch, font=font, fill=PALETTE[ci % len(PALETTE)] + (255,), stroke_width=9,
                           stroke_fill=(255, 255, 255, 255))
                    x += font.getlength(ch)
                    ci += 1
                x += sp
        if sub:
            tw = self.font_s.getlength(sub)
            d.text(((self.W - tw) / 2, 14 + lh * len(rows)), sub, font=self.font_s, fill=(60, 80, 150, 255), stroke_width=5,
                   stroke_fill=(255, 255, 255, 255))
        return img

    def center_text(self, text, y, base, font=None, color=(60, 80, 150, 255)):
        font = font or self.font_s
        words = text.split()
        rows, sp = self.layout(words, font, int(self.W * 0.88))
        d = ImageDraw.Draw(base)
        lh = int(font.size * 1.2)
        for ri, row in enumerate(rows):
            line = " ".join(words[i] for i in row)
            tw = font.getlength(line)
            d.text(((self.W - tw) / 2, y + ri * lh), line, font=font, fill=color, stroke_width=6, stroke_fill=(255, 255, 255))

    # ---- one frame
    def frame(self, seg: dict, lt: float, env: float, gt: float) -> Image.Image:
        W, H = self.W, self.H
        theme = seg.get("theme", "meadow")
        bgi = self.bg(theme)
        # camera: slow drift + gentle bounce on chorus beats
        mx, my = bgi.width - W, bgi.height - H
        walking = (seg.get("action") or kr.song_action((seg.get("plan") or {}).get("song", {}).get("id"), theme)) == "walk"
        u = 0.5 + 0.5 * math.sin(gt * (0.22 if walking else 0.07) + len(theme))
        v = 0.5 + 0.35 * math.sin(gt * 0.05 + 1.3)
        f = bgi.crop((int(mx * u), int(my * v), int(mx * u) + W, int(my * v) + H)).convert("RGBA")
        # floating bubbles and stars (behind characters)
        for spr, x0, spd, ph in self.props:
            yy = (1.1 - ((gt * spd + x0 * 3.1) % 1.25)) * H
            xx = (x0 * W + math.sin(gt * 0.9 + ph) * W * 0.02) % W
            f.alpha_composite(spr, (int(xx), int(yy))) if 0 <= int(xx) < W - spr.width and -spr.height < yy < H else None
        kind = seg["type"]
        plan = seg.get("plan")
        beat = plan["beat"] if plan else 0.55
        phase = (lt / beat) % 1.0
        active = {n: 0.0 for n in CHARS}
        mouth = {n: (0, 0) for n in CHARS}
        line, k, chorus = None, 0, False
        if kind == "song":
            lines = plan["lines"]
            for i, ln in enumerate(lines):
                nxt = lines[i + 1]["t0"] if i + 1 < len(lines) else ln["t1"] + 2.0
                if ln["t0"] - 0.45 <= lt < min(nxt - 0.45, ln["t1"] + 1.4):
                    line = ln
                    k = sum(1 for w in ln["words"] if w["t0"] <= lt + 0.02)
                    chorus = ln["chorus"]
                    singers = CHARS if chorus else (CHARS[(i + ln["li"]) % 3],)
                    cur = next((nt for nt in ln["notes"] if nt["t0"] - 0.03 <= lt < nt["t1"] - 0.02), None)
                    for s in singers:
                        active[s] = max(0.35, env) if cur else 0.25
                        if cur:
                            vow = next((p.split("/")[-1] for p in cur.get("ph", []) if p.split("/")[-1] in VOWEL_SHAPE), "a")
                            # open most at the start of the note, relax toward its end
                            prog = (lt - cur["t0"]) / max(0.05, cur["t1"] - cur["t0"])
                            lv = env * (1.15 - 0.45 * prog)
                            mouth[s] = (int(np.clip(round(lv * 4.5), 1, 4)), VOWEL_SHAPE.get(vow, 0))
                    break
        # characters: song-matching actions on the cut-out rig
        sact = seg.get("action") or kr.song_action(plan["song"].get("id") if plan else None, theme)
        act, prev_act, w = sact, sact, 1.0
        if line is not None:
            act = kr.line_action(line["text"], sact)
            li = plan["lines"].index(line)
            prev_act = kr.line_action(plan["lines"][li - 1]["text"], sact) if li > 0 else sact
            w = min(1.0, max(0.0, (lt - (line["t0"] - 0.45)) / 0.4))
        order = sorted(CHARS, key=lambda n: active[n])
        shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow_layer)
        placed, fxs, flights = [], [], []
        for j, n in enumerate(CHARS):
            rig = self.rigs[n]
            a = active[n]
            pz = kr.pose_for(rig, act, lt, beat, j, a)
            if w < 1 and prev_act != act:
                pz = kr.blend(kr.pose_for(rig, prev_act, lt, beat, j, a), pz, w)
            hop_amp = (0.012 + 0.03 * pz["hop"] + (0.015 if chorus else 0.0)) * H * (0.7 if self.vertical else 1.0)
            ph = (phase + 0.17 * j) % 1.0
            hop = abs(math.sin(math.pi * ph)) * hop_amp
            land = math.exp(-((ph if ph < 0.5 else 1 - ph) / 0.08) ** 2) * min(1.0, pz["hop"] + 0.2)
            sx = 1.0 + 0.04 * land - 0.015 * (1 - land) - pz["breath"] * 0.5
            sy = 1.0 - 0.045 * land + 0.02 * (1 - land) + pz["breath"]
            rot = pz["tilt"] + math.sin(2 * math.pi * (lt / (beat * 2)) + j * 1.7) * 1.5
            sc = 1.0 + 0.06 * a
            blink = self.blinking(n, gt) or pz["eyes_closed"]
            lvl, shp = mouth[n]
            can, (ax, ay) = rig.render(pz, lvl, shp, blink, _face)
            w2, h2 = int(can.width * sx * sc), int(can.height * sy * sc)
            can = can.resize((w2, h2), Image.BILINEAR)
            ax, ay = ax * sx * sc, ay * sy * sc
            if abs(rot) > 0.3:
                can = can.rotate(rot, resample=Image.BILINEAR, center=(ax, ay))
            cx = int(self.pos[n] * W)
            yb = self.ground - hop
            placed.append((n, can, int(cx - ax), int(yb - ay)))
            bw = rig.Wb * rig.s * sc
            shw = bw * (0.75 - 0.25 * hop / max(hop_amp, 1))
            sd.ellipse((cx - shw / 2, self.ground - shw * 0.08, cx + shw / 2, self.ground + shw * 0.08), fill=(30, 40, 30, 70))
            k_s = rig.s * sc
            to_screen = (lambda X0, Y0, KS, AX, AY: (lambda p: (X0 + (p[0] + rig.pad / rig.s) * KS - AX + 0 * AY,
                                                                Y0 + (p[1] + rig.pad / rig.s) * KS - AY)))(cx, yb, k_s, ax, ay)
            if pz["fx"]:
                fxs.append((pz["fx"], to_screen, k_s / 0.6))
            if "ball_flight" in pz and j == 0:
                flights.append(pz["ball_flight"])
        f.alpha_composite(shadow_layer)
        for n in order:
            _, can, x, y = next(p for p in placed if p[0] == n)
            if x >= 0 and y >= 0:
                f.alpha_composite(can, (x, y))
            else:
                f.paste(can, (x, y), can)
        for fx, ts, scl in fxs:
            kr.draw_fx(f, fx, ts, min(1.6, scl * (0.8 if self.vertical else 1.0)), gt)
        for holder, recv, u in flights:
            if u >= 0.5:
                q = (u - 0.5) / 0.5
                p0 = (self.pos[CHARS[holder]] * W, self.ground - self.rigs[CHARS[holder]].Hb * self.rigs[CHARS[holder]].s * 0.45)
                p1 = (self.pos[CHARS[recv]] * W, self.ground - self.rigs[CHARS[recv]].Hb * self.rigs[CHARS[recv]].s * 0.62)
                bx = p0[0] + (p1[0] - p0[0]) * q
                by = p0[1] + (p1[1] - p0[1]) * q - math.sin(math.pi * q) * H * 0.28
                bi = kr.prop_img("ball")
                bs = int(min(W, H) * 0.09)
                bimg = bi.resize((bs, int(bi.height * bs / bi.width)), Image.BILINEAR).rotate(-q * 540, resample=Image.BILINEAR)
                f.alpha_composite(bimg, (int(bx - bimg.width / 2), max(0, int(by - bimg.height / 2))))
        # lyrics / titles
        ly = int(H * (0.12 if self.vertical else 0.05))
        if seg.get("card"):
            lg = self.logo_card
            f.alpha_composite(lg, ((W - lg.width) // 2, int(H * (0.27 if self.vertical else 0.19))))
        if kind == "song":
            if line is not None:
                img = self.line_image(line, k)
                f.alpha_composite(img, ((W - img.width) // 2, ly))
            elif lt < plan["lines"][0]["t0"] - 0.45 and seg.get("title"):
                ti = self.title_image(seg["title"], seg.get("subtitle"))
                f.alpha_composite(ti, (0, ly))
            elif lt >= plan["lines"][-1]["t1"] + 0.5 and seg.get("outro_text"):
                self.center_text(seg["outro_text"], ly + int(H * 0.04), f, self.font_l)
        else:
            lg = self.logo_big
            f.alpha_composite(lg, ((W - lg.width) // 2, int(H * (0.03 if not self.vertical else 0.1))))
            self.center_text(seg["text"], int(H * (0.03 if not self.vertical else 0.1)) + lg.height + 6, f, self.font_l,
                             (235, 70, 130, 255))
        lg = self.logo_small
        f.alpha_composite(lg, (W - lg.width - 16, 14) if not self.vertical else (W - lg.width - 16, int(H * 0.035)))
        return f


def _face(src, name, lvl, shape, blink):
    im = draw_mouth(src, name, lvl, shape)
    return draw_blink(im, name) if blink else im


def iris(f: Image.Image, p: float) -> Image.Image:
    """p: 0 = fully open, 1 = closed (solid)."""
    W, H = f.size
    R = math.hypot(W, H) / 2 * (1 - p)
    m = Image.new("L", (W, H), 255)
    ImageDraw.Draw(m).ellipse((W / 2 - R, H / 2 - R, W / 2 + R, H / 2 + R), fill=0)
    solid = Image.new("RGBA", (W, H), (255, 170, 210, 255))
    f.paste(solid, (0, 0), m)
    return f


def _render_chunk(args):
    (W, H, fps, lang, segments, env, i0, i1, out) = args
    cart = Cartoon(W, H, fps, lang)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-threads", "1", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    si = 0
    bounds = [s["t0"] for s in segments[1:]]
    try:
        for i in range(i0, i1):
            t = i / fps
            while si + 1 < len(segments) and t >= segments[si + 1]["t0"]:
                si += 1
            seg = segments[si]
            ei = min(i, len(env) - 1)
            fr = cart.frame(seg, t - seg["t0"], float(env[ei]), t)
            for b in bounds:
                dt = t - b
                if -0.35 < dt < 0.35:
                    fr = iris(fr, 1 - abs(dt) / 0.35)
            p.stdin.write(fr.convert("RGB").tobytes())
    finally:
        p.stdin.close()
        rc = p.wait()
    if rc:
        raise RuntimeError(f"chunk encode failed rc={rc}")
    return out


def render_video(W, H, fps, lang, segments, total, env, audio_wav: Path, out: Path, progress=print, workers=None) -> None:
    n = int(total * fps)
    workers = workers or max(1, len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1))
    step = math.ceil(n / workers)
    tmp = out.parent / (out.stem + "_parts")
    tmp.mkdir(parents=True, exist_ok=True)
    jobs = [(W, H, fps, lang, segments, env, a, min(n, a + step), tmp / f"p{k:02d}.mp4") for k, a in enumerate(range(0, n, step))]
    progress(f"render {n} frames in {len(jobs)} chunks")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        parts = list(ex.map(_render_chunk, jobs))
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio_wav),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)], check=True)
    for p in parts:
        p.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    try:
        tmp.rmdir()
    except OSError:
        pass


def _thumb_font(size: int, layout: int = 0) -> ImageFont.FreeTypeFont:
    if layout == 2:
        for cand in (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
            FONT,
        ):
            if Path(cand).is_file():
                try:
                    return ImageFont.truetype(str(cand), size)
                except OSError:
                    continue
    return _font(size)


def make_thumbnail(theme: str, title: str, lang: str, out: Path, layout: int = 0) -> Path:
    """1280x720 thumbnail: scene, the three friends, rotating layout/font."""
    W, H = 1280, 720
    layout = int(layout) % 3
    cart = Cartoon(W, H, 24, lang)
    bg = cart.bg(theme)
    f = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H)).convert("RGBA")
    f = Image.blend(f, Image.new("RGBA", (W, H), (255, 255, 255, 255)), 0.08)
    big = {"bear": 0.74, "bunny": 0.80, "chick": 0.64}
    if layout == 1:
        xs = {"bear": 0.14, "bunny": 0.38, "chick": 0.26}
        y_base = 1.05
    elif layout == 2:
        xs = {"bear": 0.20, "bunny": 0.50, "chick": 0.80}
        y_base = 0.92
    else:
        xs = {"bear": 0.18, "bunny": 0.5, "chick": 0.82}
        y_base = 1.03
    for j, n in enumerate(("bear", "chick", "bunny")):
        rig = kr.Rig(n, H * big[n] * (0.92 if layout == 1 else 1.0))
        pz = kr.pose_for(rig, "wave" if n != "bunny" else "dance", 0.35 + j * 0.2, 0.6, j, 1.0)
        can, (ax, ay) = rig.render(pz, 4, 0, False, _face)
        can = can.rotate({"bear": 5, "bunny": 0, "chick": -5}[n], resample=Image.BICUBIC, center=(ax, ay))
        sh = Image.new("RGBA", can.size, (0, 0, 0, 0))
        sh.putalpha(can.getchannel("A").point(lambda v: v * 0.35))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        x, y = int(xs[n] * W - ax), int(H * y_base - ay)
        f.paste(sh, (x + 10, y + 12), sh)
        f.paste(can, (x, y), can)

    font = _thumb_font(118 if len(title) <= 14 else 92, layout)
    if layout == 1:
        font = _thumb_font(78 if len(title) <= 18 else 64, layout)
    elif layout == 2:
        font = _thumb_font(86 if len(title) <= 18 else 70, layout)
    words = title.split()
    max_w = int(W * (0.44 if layout == 1 else 0.92))
    rows, sp = cart.layout(words, font, max_w)
    lh = int(font.size * 1.05)
    d = ImageDraw.Draw(f)
    ci = 0
    if layout == 2:
        band = Image.new("RGBA", (W, 220), (20, 20, 30, 150))
        f.alpha_composite(band, (0, H - 220))
        y = H - 200
        x_origin_center = True
    elif layout == 1:
        y = 36
        x_origin_center = False
    else:
        y = 18
        x_origin_center = True
    for row in rows[:2]:
        tw = sum(font.getlength(words[i]) for i in row) + sp * (len(row) - 1)
        x = (W - tw) / 2 if x_origin_center else int(W * 0.50)
        for i in row:
            for ch in words[i]:
                d.text((x + 6, y + 8), ch, font=font, fill=(0, 0, 0, 90), stroke_width=12, stroke_fill=(0, 0, 0, 90))
                d.text((x, y), ch, font=font, fill=PALETTE[ci % len(PALETTE)] + (255,), stroke_width=12, stroke_fill=(255, 255, 255, 255))
                x += font.getlength(ch)
                ci += 1
            x += sp
        y += lh
    lg = circle_logo(150)
    if layout == 1:
        f.alpha_composite(lg, (W - 165, 20))
    elif layout == 2:
        f.alpha_composite(lg, (20, 20))
    else:
        f.alpha_composite(lg, (W - 165, H - 165))
    f.convert("RGB").save(out, quality=90)
    return out

