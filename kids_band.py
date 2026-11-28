"""Original kids-song backing band: numpy-only instruments, no samples.

Every song gets a deterministic arrangement (palette + groove + progression)
seeded by song id and cycle. Palettes and grooves are built from short
additive / Karplus-Strong tones — CC0-equivalent original synthesis, no
soundfonts, nothing copyrighted. Safe to run on GitHub-hosted runners.
"""
from __future__ import annotations

import hashlib
from typing import Callable

import numpy as np

SR = 44100

# ------------------------------------------------------------------ theory

CH: dict[str, list[int]] = {
    "I": [0, 4, 7],
    "ii": [2, 5, 9],
    "iii": [4, 7, 11],
    "IV": [5, 9, 12],
    "V": [7, 11, 14],
    "V7": [7, 11, 14, 17],
    "vi": [9, 12, 16],
    "bVII": [10, 14, 17],
}

# (name, verse 4x(bar,bar), chorus 4x(bar,bar)) — all go beyond a lone I-IV-V loop
PROGS: list[tuple[str, list[tuple[str, str]], list[tuple[str, str]]]] = [
    ("I-V-vi-IV", [("I", "V"), ("vi", "IV"), ("I", "V"), ("vi", "IV")],
     [("I", "IV"), ("vi", "V"), ("I", "IV"), ("V", "I")]),
    ("I-vi-IV-V", [("I", "vi"), ("IV", "V"), ("I", "vi"), ("V", "I")],
     [("I", "IV"), ("V", "vi"), ("I", "IV"), ("V", "I")]),
    ("I-IV-vi-V", [("I", "IV"), ("vi", "V"), ("I", "IV"), ("vi", "V")],
     [("I", "vi"), ("IV", "V"), ("I", "IV"), ("V", "I")]),
    ("vi-IV-I-V", [("vi", "IV"), ("I", "V"), ("vi", "IV"), ("I", "V")],
     [("vi", "IV"), ("I", "V"), ("IV", "I"), ("V", "I")]),
    ("I-ii-IV-V", [("I", "ii"), ("IV", "V"), ("I", "ii"), ("V", "I")],
     [("I", "IV"), ("ii", "V"), ("I", "IV"), ("V", "I")]),
    ("I-V-IV-I", [("I", "V"), ("IV", "I"), ("I", "V"), ("IV", "I")],
     [("I", "IV"), ("V", "I"), ("IV", "V"), ("I", "I")]),
    ("I-vi-ii-V", [("I", "vi"), ("ii", "V"), ("I", "vi"), ("ii", "V")],
     [("I", "vi"), ("IV", "V"), ("ii", "V"), ("I", "I")]),
    ("I-iii-IV-V", [("I", "iii"), ("IV", "V"), ("I", "iii"), ("V", "I")],
     [("I", "IV"), ("iii", "V"), ("I", "IV"), ("V", "I")]),
    ("I-bVII-IV", [("I", "bVII"), ("IV", "I"), ("I", "bVII"), ("IV", "V")],
     [("I", "bVII"), ("IV", "I"), ("bVII", "IV"), ("V", "I")]),
    ("ii-V-I-IV", [("ii", "V"), ("I", "IV"), ("ii", "V"), ("I", "V")],
     [("I", "ii"), ("V", "I"), ("IV", "ii"), ("V", "I")]),
]

PALETTES = (
    "ukulele", "piano", "xylophone", "glockenspiel",
    "flute", "brass", "pad", "accordion", "steel",
)
STYLES = (
    "pop", "march", "reggae", "waltz", "shuffle",
    "lullaby", "funk", "latin", "rock",
)
# Tempo multipliers stay modest so long-video length stays in the 12–15 min band.
STYLE_TEMPO = {
    "pop": 1.00, "march": 1.04, "reggae": 0.97, "waltz": 0.94,
    "shuffle": 1.00, "lullaby": 0.88, "funk": 1.02, "latin": 1.00, "rock": 1.05,
}
INTROS = ("arp", "count", "padswell", "riff", "bells")
OUTROS = ("hold", "tag", "fade")

# Theme only nudges the starting style index; every style still appears.
THEME_STYLE_SHIFT = {
    "sunrise": 0, "bubbles": 1, "rainbow": 3, "night": 5, "meadow": 4,
    "garden": 7, "city": 1, "room": 2, "sea": 2, "party": 6,
}

PALETTE_SPEC = {
    "ukulele": {"comp": "uke", "ornament": "glock", "bass": "round", "lead": "uke"},
    "piano": {"comp": "piano", "ornament": "flute", "bass": "round", "lead": "piano"},
    "xylophone": {"comp": "marimba", "ornament": "xylophone", "bass": "soft", "lead": "xylophone"},
    "glockenspiel": {"comp": "piano", "ornament": "glock", "bass": "soft", "lead": "glock"},
    "flute": {"comp": "piano", "ornament": "flute", "bass": "round", "lead": "flute"},
    "brass": {"comp": "uke", "ornament": "brass", "bass": "punch", "lead": "brass"},
    "pad": {"comp": "pad", "ornament": "glock", "bass": "soft", "lead": "piano"},
    "accordion": {"comp": "accordion", "ornament": "accordion", "bass": "round", "lead": "accordion"},
    "steel": {"comp": "steel", "ornament": "steel", "bass": "round", "lead": "steel"},
}


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _seed_int(*parts: object) -> int:
    s = "|".join(str(p) for p in parts)
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


def arrangement_for(song_id: str, cycle: int = 0, prev: dict | None = None,
                    theme: str | None = None, salt: int = 0) -> dict:
    """Deterministic arrangement; rotate palette/style if it collides with prev.

    Style rotations stay in the same tempo-multiplier group so song_duration
    computed at pick time still matches assemble.
    """
    arr = _arrangement(song_id, cycle, theme, salt)
    if prev is None:
        return arr
    if arr["palette"] != prev["palette"] and arr["style"] != prev["style"]:
        return arr
    # Rotate freely. pick_long/assemble both use the resolved arr for duration,
    # so a tempo_mul change stays consistent.
    for k in range(1, 40):
        cand = _arrangement(song_id, cycle, theme, salt + k)
        if cand["palette"] != prev["palette"] and cand["style"] != prev["style"]:
            return cand
    return arr


def _arrangement(song_id: str, cycle: int, theme: str | None, salt: int) -> dict:
    seed = _seed_int(song_id, cycle, salt)
    shift = THEME_STYLE_SHIFT.get(theme or "", 0)
    pal_i = (seed + salt) % len(PALETTES)
    sty_i = (seed // 9 + shift + cycle + salt) % len(STYLES)
    prog_i = (seed // 81 + cycle) % len(PROGS)
    intro_i = (seed // 3) % len(INTROS)
    outro_i = (seed // 7) % len(OUTROS)
    key_shift = (-2, 0, 0, 2, 0, 1, -1)[(seed // 11) % 7]
    pal = PALETTES[pal_i]
    sty = STYLES[sty_i]
    pname, verse_ch, chorus_ch = PROGS[prog_i]
    return {
        "palette": pal,
        "style": sty,
        "prog": pname,
        "verse_ch": verse_ch,
        "chorus_ch": chorus_ch,
        "intro": INTROS[intro_i],
        "outro": OUTROS[outro_i],
        "tempo_mul": STYLE_TEMPO[sty],
        "key_shift": key_shift,
        "spec": PALETTE_SPEC[pal],
        "pal_i": pal_i,
        "sty_i": sty_i,
        "seed": seed,
        "label": f"{sty}/{pal}/{pname}",
    }


# ------------------------------------------------------------------ tones

def _fade(sig: np.ndarray, ms: float = 15.0) -> np.ndarray:
    n = min(int(SR * ms / 1000), max(1, len(sig) // 2))
    if n > 0:
        sig = sig.copy()
        sig[:n] *= np.linspace(0, 1, n)
        sig[-n:] *= np.linspace(1, 0, n)
    return sig


def _env(n: int, attack_ms: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    att = max(1, int(SR * attack_ms / 1000))
    e = np.exp(-decay * t)
    e[:att] *= np.linspace(0, 1, att)
    return e


def tone(freq: float, dur: float, partials: list[tuple[float, float, float]],
         decay: float, attack_ms: float = 8.0, vib_hz: float = 0.0,
         vib_cents: float = 0.0, noise: float = 0.0, seed: int = 0) -> np.ndarray:
    n = max(2, int(dur * SR))
    t = np.arange(n) / SR
    if vib_hz and vib_cents:
        inst = freq * (2 ** ((vib_cents / 1200.0) * np.sin(2 * np.pi * vib_hz * t)))
        phase = 2 * np.pi * np.cumsum(inst) / SR
        base = phase / (2 * np.pi)  # cycles; multiply by ratio below
        sig = np.zeros(n)
        for ratio, amp, dm in partials:
            sig += amp * np.sin(phase * ratio) * np.exp(-decay * dm * t)
    else:
        sig = np.zeros(n)
        for ratio, amp, dm in partials:
            sig += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-decay * dm * t)
    if noise:
        rng = np.random.default_rng((seed ^ int(freq * 10)) & 0xFFFFFFFF)
        nz = rng.uniform(-1, 1, n)
        sig += noise * nz * np.exp(-decay * 2.4 * t)
    att = min(n, max(1, int(SR * attack_ms / 1000)))  # short notes: attack must not exceed the note
    sig[:att] *= np.linspace(0, 1, att)
    return _fade(sig, min(18, dur * 250))


def pluck(freq: float, dur: float, rng: np.random.Generator, decay: float = 0.988,
          bright: float = 0.5) -> np.ndarray:
    n = int(dur * SR)
    L = max(2, int(round(SR / max(freq, 40.0))))
    out = np.zeros(n + L * 2)
    seed = rng.uniform(-1, 1, L)
    # Blend white + decayed harmonics so uke is brighter than a dull guitar.
    k = np.arange(L)
    seed = (1 - bright) * seed + bright * np.sin(2 * np.pi * k / L)
    seed = np.convolve(seed, [0.25, 0.5, 0.25], mode="same")
    out[:L] = seed
    pos = L
    while pos < n:
        a = out[pos - L:pos]
        b = np.concatenate([[out[pos - L - 1] if pos - L - 1 >= 0 else 0.0], a[:-1]])
        out[pos:pos + L] = decay * 0.5 * (a + b)
        pos += L
    return _fade(out[:n] * 0.85, 18)


def piano(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1, 1.0, 1.0), (2, 0.45, 1.4), (3, 0.22, 2.0), (4, 0.12, 2.6),
             (5, 0.07, 3.2), (6, 0.04, 4.0)]
    return tone(freq, dur, parts, decay=3.1, attack_ms=4, noise=0.04, seed=seed) * 0.7


def xylophone(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    # Inharmonic bar modes, short woody ring.
    parts = [(1.0, 1.0, 1.0), (2.76, 0.35, 1.8), (5.4, 0.12, 2.8)]
    return tone(freq, min(dur, 0.7), parts, decay=9.0, attack_ms=2, noise=0.03, seed=seed) * 0.75


def marimba(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1.0, 1.0, 1.0), (3.95, 0.28, 1.7), (9.5, 0.08, 2.6)]
    return tone(freq, min(dur, 1.1), parts, decay=5.2, attack_ms=3, noise=0.02, seed=seed) * 0.7


def glock(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1.0, 1.0, 1.0), (2.0, 0.4, 1.3), (2.7, 0.22, 1.8), (4.0, 0.1, 2.4)]
    return tone(freq, max(dur, 0.9), parts, decay=3.6, attack_ms=2, noise=0.01, seed=seed) * 0.55


def flute(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1, 1.0, 1.0), (2, 0.18, 1.3), (3, 0.08, 1.8), (4, 0.03, 2.2)]
    return tone(freq, dur, parts, decay=1.3, attack_ms=28, vib_hz=5.0,
                vib_cents=8, noise=0.025, seed=seed) * 0.55


def brass(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1, 0.7, 1.0), (2, 0.9, 1.1), (3, 0.7, 1.3), (4, 0.45, 1.6),
             (5, 0.28, 2.0), (6, 0.16, 2.4), (7, 0.1, 2.8)]
    # Short stab with a slight upward scoop in the first 30 ms.
    sig = tone(freq, min(dur, 0.55), parts, decay=6.5, attack_ms=8, noise=0.02, seed=seed)
    n = min(int(0.03 * SR), len(sig))
    if n:
        sig[:n] *= np.linspace(0.4, 1.0, n)
    return sig * 0.5


def pad(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    parts = [(1, 0.7, 1.0), (2, 0.25, 1.1), (3, 0.12, 1.3)]
    a = tone(freq * 0.997, dur, parts, decay=0.7, attack_ms=180, seed=seed)
    b = tone(freq * 1.003, dur, parts, decay=0.7, attack_ms=180, seed=seed + 1)
    return (a + b) * 0.35


def accordion(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    # Two reeds slightly detuned, mid-heavy.
    parts = [(1, 1.0, 1.0), (2, 0.55, 1.15), (3, 0.3, 1.4), (4, 0.12, 1.8)]
    a = tone(freq * 0.996, dur, parts, decay=1.1, attack_ms=18, vib_hz=5.5,
             vib_cents=4, seed=seed)
    b = tone(freq * 1.005, dur, parts, decay=1.1, attack_ms=18, seed=seed + 3)
    return (a * 0.55 + b * 0.45) * 0.55


def steel(freq: float, dur: float, seed: int = 0) -> np.ndarray:
    # Caribbean steel-pan-ish inharmonic partials.
    parts = [(1.0, 1.0, 1.0), (1.20, 0.45, 1.4), (1.50, 0.28, 1.8),
             (2.00, 0.22, 2.0), (2.85, 0.1, 2.6)]
    return tone(freq, min(dur, 1.3), parts, decay=4.4, attack_ms=4, noise=0.02, seed=seed) * 0.65


def uke_note(freq: float, dur: float, rng: np.random.Generator) -> np.ndarray:
    return pluck(freq, dur, rng, decay=0.986, bright=0.65)


def bass_note(freq: float, dur: float, kind: str = "round") -> np.ndarray:
    t = np.arange(int(max(dur, 0.05) * SR)) / SR
    if kind == "soft":
        sig = np.sin(2 * np.pi * freq * t) * np.exp(-2.4 * t)
        return _fade(sig * 0.55, 12)
    if kind == "punch":
        click = np.exp(-t * 80) * np.sin(2 * np.pi * freq * 3 * t)
        sig = (np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(4 * np.pi * freq * t)) * np.exp(-4.0 * t)
        return _fade((sig + 0.25 * click) * 0.75, 8)
    sig = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)) * np.exp(-3.2 * t)
    return _fade(sig * 0.7, 10)


INSTR: dict[str, Callable] = {
    "uke": lambda f, d, rng, seed=0: uke_note(f, d, rng),
    "piano": lambda f, d, rng, seed=0: piano(f, d, seed),
    "xylophone": lambda f, d, rng, seed=0: xylophone(f, d, seed),
    "marimba": lambda f, d, rng, seed=0: marimba(f, d, seed),
    "glock": lambda f, d, rng, seed=0: glock(f, d, seed),
    "flute": lambda f, d, rng, seed=0: flute(f, d, seed),
    "brass": lambda f, d, rng, seed=0: brass(f, d, seed),
    "pad": lambda f, d, rng, seed=0: pad(f, d, seed),
    "accordion": lambda f, d, rng, seed=0: accordion(f, d, seed),
    "steel": lambda f, d, rng, seed=0: steel(f, d, seed),
}


# ------------------------------------------------------------------ drums

def _kick(hard: bool = False) -> np.ndarray:
    t = np.arange(int(0.2 * SR)) / SR
    f0, drop, amp = (48, 32, 1.05) if hard else (45, 28, 0.9)
    f = f0 + 90 * np.exp(-t * drop)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * (16 if hard else 18)) * amp


def _snare(rng: np.random.Generator, tight: bool = False) -> np.ndarray:
    dur = 0.11 if tight else 0.16
    t = np.arange(int(dur * SR)) / SR
    nz = rng.uniform(-1, 1, len(t))
    nz = nz - np.convolve(nz, np.ones(5) / 5, mode="same")
    tone_s = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 28)
    dec = 40 if tight else 26
    return _fade((0.75 * nz + 0.35 * tone_s) * np.exp(-t * dec) * 0.7, 6)


def _hat(rng: np.random.Generator, open_: bool = False) -> np.ndarray:
    dur = 0.18 if open_ else 0.045
    t = np.arange(int(dur * SR)) / SR
    nz = np.diff(rng.uniform(-1, 1, len(t) + 1))
    dec = 18 if open_ else 70
    return nz * np.exp(-t * dec) * (0.28 if open_ else 0.22)


def _clap(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.14 * SR)) / SR
    nz = rng.uniform(-1, 1, len(t))
    nz = nz - np.convolve(nz, np.ones(6) / 6, mode="same")
    return nz * np.exp(-t * 32) * 0.55


def _shaker(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.05 * SR)) / SR
    nz = np.diff(rng.uniform(-1, 1, len(t) + 1))
    return nz * np.exp(-t * 70) * 0.28


def _rim(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.05 * SR)) / SR
    click = np.sin(2 * np.pi * 900 * t) * np.exp(-t * 90)
    nz = rng.uniform(-1, 1, len(t)) * np.exp(-t * 80)
    return (0.7 * click + 0.3 * nz) * 0.45


def _tom(freq: float = 130.0) -> np.ndarray:
    t = np.arange(int(0.22 * SR)) / SR
    f = freq + 40 * np.exp(-t * 20)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 12) * 0.7


def _stick(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.04 * SR)) / SR
    return rng.uniform(-1, 1, len(t)) * np.exp(-t * 120) * 0.4


def _conga(rng: np.random.Generator, high: bool = False) -> np.ndarray:
    t = np.arange(int(0.16 * SR)) / SR
    f = (320 if high else 210) + 50 * np.exp(-t * 25)
    tone_s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)
    return (tone_s + 0.15 * rng.uniform(-1, 1, len(t)) * np.exp(-t * 40)) * 0.5


def _add(buf: np.ndarray, start: float, sig: np.ndarray, gain: float = 1.0) -> None:
    i = int(start * SR)
    if i >= len(buf) or sig is None or len(sig) == 0:
        return
    n = min(len(sig), len(buf) - i)
    if n > 0:
        buf[i:i + n] += sig[:n] * gain


def _swing(t: float, beat: float, style: str) -> float:
    """Delay off-eighths for shuffle; leave other styles straight."""
    if style != "shuffle":
        return t
    # Position within the beat, as a fraction of an eighth (beat/2).
    eighth = beat / 2
    # How far into the current eighth?
    q = t / eighth
    k = int(np.floor(q + 1e-9))
    if k % 2 == 1:
        return t + eighth * 0.30  # triplet-ish late even eighth
    return t


# Groove: list of (offset_in_beats, drum_name, gain) for one 4/4 bar.
# "fill" bars replace the last two eighths with toms/snares.

def _groove_hits(style: str, is_c: bool, is_intro: bool, is_outro: bool) -> list[tuple[float, str, float]]:
    hits: list[tuple[float, str, float]] = []
    if is_outro:
        if style == "lullaby":
            return [(0, "shaker", 0.3)]
        hits += [(0, "kick", 0.5), (2, "kick", 0.35)]
        return hits
    if style == "lullaby":
        hits += [(0, "shaker", 0.35), (2, "shaker", 0.25)]
        return hits
    if style == "pop":
        hits += [(0, "kick", 0.7), (2, "kick", 0.65)]
        hits += [(1, "clap" if is_c else "snare", 0.5), (3, "clap" if is_c else "snare", 0.5)]
        for k in range(8):
            hits.append((k * 0.5, "hat", 0.55 if k % 2 == 0 else 0.35))
    elif style == "march":
        hits += [(0, "kick", 0.75), (2, "kick", 0.7)]
        for k in range(4):
            hits.append((k, "snare", 0.55 if k % 2 else 0.35))
        hits += [(1.5, "stick", 0.4), (3.5, "stick", 0.4)]
    elif style == "reggae":
        hits += [(0, "kick", 0.45), (2, "kick" if not is_c else "snare", 0.55)]
        hits += [(1, "rim", 0.5), (3, "rim", 0.5)]
        for k in (1, 3, 5, 7):
            hits.append((k * 0.5, "hat", 0.4))
    elif style == "waltz":
        # 3-eighth pulse over a 4/4 bar (12/16 feel) — vocals stay on the 4/4 grid.
        for k in range(3):
            hits.append((k * (8 / 3) / 2, "kick" if k == 0 else "hat", 0.55 if k == 0 else 0.35))
        hits += [(0, "shaker", 0.3), (8 / 3, "shaker", 0.25)]  # two-bar-ish; second may wrap visually
        hits += [((8 / 3) / 2, "hat", 0.3), ((8 / 3) + (8 / 3) / 2, "hat", 0.28)]
    elif style == "shuffle":
        hits += [(0, "kick", 0.7), (2, "kick", 0.6)]
        hits += [(1, "snare", 0.55), (3, "snare", 0.55)]
        for k in range(8):
            hits.append((k * 0.5, "hat", 0.5 if k % 2 == 0 else 0.32))
    elif style == "funk":
        hits += [(0, "kick", 0.75), (1.5, "kick", 0.45), (2.5, "kick", 0.4)]
        hits += [(1, "snare", 0.5), (3, "snare", 0.55), (3.75, "snare", 0.25)]  # ghost
        for k in range(16):
            hits.append((k * 0.25, "hat", 0.42 if k % 2 == 0 else 0.22))
    elif style == "latin":
        hits += [(0, "kick", 0.6), (2.5, "kick", 0.4), (3.5, "kick", 0.35)]  # tumbao-ish
        hits += [(1, "conga", 0.5), (2, "conga_h", 0.4), (3, "conga", 0.45), (3.5, "conga_h", 0.35)]
        for k in (0, 2, 3, 5, 6):  # cascara-ish
            hits.append((k * 0.5, "stick", 0.35 if k in (0, 3, 6) else 0.25))
    elif style == "rock":
        hits += [(0, "kick", 0.85), (2, "kick", 0.8)]
        hits += [(1, "snare", 0.7), (3, "snare", 0.7)]
        for k in range(8):
            hits.append((k * 0.5, "hat" if k < 7 else "hat_open", 0.5 if k % 2 == 0 else 0.3))
    if is_intro and style not in ("lullaby",):
        # Lighter first-bar drums
        hits = [(b, n, g * 0.6) for b, n, g in hits if n not in ("snare", "clap") or b >= 2]
    return hits


def _bass_hits(style: str, is_c: bool) -> list[tuple[float, int]]:
    """(offset_beats, interval_semitones_from_chord_root) per bar."""
    if style == "lullaby":
        return [(0, 0)]
    if style == "march":
        return [(0, 0), (1, 0), (2, 0), (3, 7 if is_c else 0)]
    if style == "reggae":
        return [(0, 0), (2, 0), (3, 7)]
    if style == "waltz":
        return [(0, 0), (8 / 3, 0)]
    if style == "shuffle":
        return [(0, 0), (2, 0), (3.5, 7 if is_c else 0)]
    if style == "funk":
        return [(0, 0), (1.5, 0), (2.5, 7), (3.5, 0)]
    if style == "latin":
        return [(0, 0), (2.5, 0), (3.5, 7)]
    if style == "rock":
        return [(0, 0), (1, 0), (2, 7 if is_c else 0), (3, 0)]
    # pop
    return [(0, 0), (2, 7 if is_c else 0)]


def _comp_times(style: str) -> list[float]:
    """When to play chord stabs / strums, in beats."""
    if style == "reggae":
        return [1.0, 3.0]  # skank
    if style == "waltz":
        return [8 / 3 / 2, 8 / 3 + (8 / 3) / 2]
    if style == "lullaby":
        return [0.0]
    if style == "funk":
        return [0.5, 1.5, 2.5, 3.5]
    if style == "latin":
        return [0.0, 1.5, 3.0]
    if style == "march":
        return [0.0, 1.0, 2.0, 3.0]
    if style == "rock":
        return [0.0, 1.0, 2.0, 3.0]
    if style == "shuffle":
        return [0.0, 1.0, 2.0, 3.0]
    return [0.0, 1.0, 2.0, 3.0]  # pop


# ------------------------------------------------------------------ render

def render_instrumental(plan: dict, melody_gain: float = 0.20) -> np.ndarray:
    arr = plan.get("arr") or arrangement_for(plan["song"]["id"], plan.get("cycle", 0),
                                            theme=plan["song"].get("theme"))
    style = arr["style"]
    spec = arr["spec"]
    rng = np.random.default_rng(arr["seed"] & 0xFFFFFFFF)
    n = int((plan["dur"] + 2.5) * SR)
    mix = np.zeros(n)
    root, beat, bar = plan["root"], plan["beat"], plan["bar"]

    kit = {
        "kick": _kick(hard=style in ("rock", "funk", "march")),
        "snare": _snare(rng, tight=(style == "funk")),
        "hat": _hat(rng, False),
        "hat_open": _hat(rng, True),
        "clap": _clap(rng),
        "shaker": _shaker(rng),
        "rim": _rim(rng),
        "stick": _stick(rng),
        "conga": _conga(rng, False),
        "conga_h": _conga(rng, True),
        "tom_l": _tom(110),
        "tom_m": _tom(150),
        "tom_h": _tom(200),
    }

    bars = plan["bars"]
    play = INSTR[spec["comp"]]
    orn = INSTR[spec["ornament"]]
    lead = INSTR[spec["lead"]]
    bass_kind = spec["bass"]

    for bi, b in enumerate(bars):
        sec = b["sec"]
        is_c = sec == "C"
        is_intro = sec.startswith("intro")
        is_outro = sec.startswith("outro")
        offs = CH[b["chord"]]
        t0 = b["t"]
        next_sec = bars[bi + 1]["sec"] if bi + 1 < len(bars) else sec
        fill = (not is_outro) and (next_sec != sec) and style not in ("lullaby",)

        # --- bass
        broot = root + offs[0] - 24
        for off_b, iv in _bass_hits(style, is_c):
            tt = _swing(t0 + off_b * beat, beat, style)
            _add(mix, tt, bass_note(hz(broot + iv), beat * (1.1 if style != "funk" else 0.7), bass_kind),
                 0.95 if not is_outro else 0.7)

        # --- harmonic bed / strums / stabs
        if spec["comp"] == "pad" or style == "lullaby":
            for j, o in enumerate(offs[:3]):
                _add(mix, t0, pad(hz(root + o), bar * (1.05 if not is_outro else 1.4), arr["seed"] + j),
                     0.22 if j else 0.28)
        times = _comp_times(style)
        if not (spec["comp"] == "pad" and style == "lullaby"):
            for ti, tb in enumerate(times):
                tt = _swing(t0 + tb * beat, beat, style)
                if is_outro and ti > 0 and arr["outro"] == "hold":
                    continue
                for j, o in enumerate(offs[:3] if style != "rock" else offs[:2]):
                    midi = root + o - (12 if spec["comp"] in ("uke", "piano", "accordion") else 0)
                    dur = beat * (1.5 if spec["comp"] in ("piano", "accordion", "marimba") else 0.9)
                    g = 0.28 if spec["comp"] != "uke" else 0.32
                    if style == "reggae":
                        g *= 1.15
                        dur = beat * 0.55
                    if style == "funk":
                        dur = beat * 0.35
                        g *= 0.85
                    _add(mix, tt + j * 0.010, play(hz(midi), dur, rng, seed=arr["seed"] + j + ti), g)

        # --- ornaments / arpeggios
        do_arp = is_intro or is_c or is_outro or style in ("lullaby", "waltz") or spec["ornament"] in ("glock", "xylophone", "steel")
        if do_arp and not (is_intro and arr["intro"] == "count" and bi == 0):
            arp = [offs[0], offs[1], offs[2], offs[1], offs[0] + 12, offs[2], offs[1], offs[0] + 12]
            step = beat / 2
            for k, o in enumerate(arp):
                if style == "reggae" and k % 2 == 0:
                    continue
                tt = _swing(t0 + k * step, beat, style)
                g = 0.14 if not is_c else 0.18
                if style == "lullaby":
                    g = 0.16
                inst_name = spec["ornament"]
                _add(mix, tt, orn(hz(root + o + 12), step * 1.8, rng, seed=arr["seed"] + k), g)

        # --- drums
        for off_b, name, g in _groove_hits(style, is_c, is_intro, is_outro):
            tt = _swing(t0 + off_b * beat, beat, style)
            if fill and off_b >= 3.0:
                continue
            _add(mix, tt, kit[name], g)
        if fill:
            _add(mix, t0 + 3.0 * beat, kit["tom_l"], 0.55)
            _add(mix, t0 + 3.5 * beat, kit["tom_m"], 0.5)
            _add(mix, t0 + 3.75 * beat, kit["tom_h"], 0.45)
            if style in ("rock", "pop", "funk"):
                _add(mix, t0 + 3.75 * beat, kit["snare"], 0.3)

        # --- intro specials (first intro bar only)
        if is_intro and bi == 0:
            if arr["intro"] == "count":
                for k in range(4):
                    _add(mix, t0 + k * beat, kit["stick"], 0.7)
            elif arr["intro"] == "padswell":
                for j, o in enumerate(offs[:3]):
                    _add(mix, t0, pad(hz(root + o), bar * 1.5, arr["seed"] + 20 + j), 0.3)
            elif arr["intro"] == "bells":
                for k, o in enumerate(reversed(offs[:3])):
                    _add(mix, t0 + k * beat, glock(hz(root + o + 24), 1.2, arr["seed"] + k), 0.28)
            elif arr["intro"] == "riff":
                riff = [offs[0], offs[1], offs[2], offs[0] + 12]
                for k, o in enumerate(riff):
                    _add(mix, t0 + k * beat, lead(hz(root + o + 12), beat * 0.9, rng, seed=arr["seed"] + 30 + k), 0.28)

        # --- brass stabs on chorus downbeats when that's the ornament
        if is_c and spec["ornament"] == "brass":
            _add(mix, t0, brass(hz(root + offs[0] + 12), 0.4, arr["seed"] + bi), 0.28)
            _add(mix, t0, brass(hz(root + offs[2] + 12), 0.4, arr["seed"] + bi + 1), 0.2)

    # Melody double in the palette's lead voice (under Chiaki, not over it).
    for ln in plan["lines"]:
        g0 = melody_gain * (1.15 if ln.get("chorus") else 0.9)
        if style == "lullaby":
            g0 *= 0.85
        if spec["lead"] == "brass":
            g0 *= 0.7  # stabs already cover chorus color
        for nt in ln["notes"]:
            d = min(1.15, (nt["t1"] - nt["t0"]) + 0.2)
            _add(mix, nt["t0"], lead(hz(nt["midi"]), d + 0.15, rng, seed=arr["seed"] + int(nt["t0"] * 10)), g0)

    # Outro hold: ring a final tonic triad.
    if bars and arr["outro"] in ("hold", "tag"):
        last = bars[-1]
        offs = CH.get("I", [0, 4, 7])
        for j, o in enumerate(offs[:3]):
            _add(mix, last["t"], pad(hz(plan["root"] + o), 2.0, arr["seed"] + 99 + j), 0.22)
            _add(mix, last["t"], lead(hz(plan["root"] + o + 12), 1.6, rng, seed=arr["seed"] + 80 + j), 0.16)
    if arr["outro"] == "fade":
        fade_n = int(min(2.5, plan["dur"] * 0.2) * SR)
        if fade_n > 10 and fade_n < len(mix):
            mix[-fade_n:] *= np.linspace(1, 0, fade_n)

    # Soft limiter so stacked palettes don't clip before the final mix tanh.
    peak = np.max(np.abs(mix)) if mix.size else 0.0
    if peak > 1.15:
        mix *= 1.15 / peak
    return mix
