#!/usr/bin/env python3
"""t859u arc 'Rumah Sakit': three NEW original funkot loops for Mas Suzuki's angkot (he now blasts a RANDOM track at
full volume every ride) + one original hospital-horror underscore. Same rules as drama_music_synth.py: oscillators and
noise only, melodies/progressions written here, no samples, no existing songs -> nothing for Content ID to match.
Run: python drama_music_rs.py  (deterministic; writes drama_assets/music/<name>.mp3)."""
from __future__ import annotations

import numpy as np

import drama_music_synth as M
from drama_music_synth import SR, t_, osc, lp, hp, put, hard_kick, hat, bass, clap, stab, vox, snare, slide_whistle, cowbell, air_horn

TRACKS = {
    "dj_funkot_jedag": "DJ JEDAG-JEDUG GANG KENARI (Funkot 185 BPM)",
    "dj_funkot_kentongan": "FUNKOT KENTONGAN RONDA (Full Bass Mentok)",
    "dj_funkot_sirene": "DJ SIRENE NGEBUT (Funkot Mabok Remix)",
    "rs_horor_lorong": "",   # hospital-horror underscore (no label)
}
# every Suzuki DJ cue that may be picked at random (old + new; all original, see LICENSE_dj_tracks.txt)
SUZUKI_POOL = ["dj_funkot_ugal", "dj_kazoo_kocak", "dj_cicit_bebek", "dj_koplo_mabuk", "dj_drop_dulu", "dj_kendang_kesandung",
               "dj_terompet_goyang", "dj_nanana_ngaco", "dj_funkot_jedag", "dj_funkot_kentongan", "dj_funkot_sirene"]
SUZUKI_LABELS = dict(M.TRACKS, **{k: v for k, v in TRACKS.items() if v})


def _funkot(dur, bpm, roots, tet, mel, vowels, extra=None, seed=1):
    b = 60 / bpm
    buf = np.zeros(int(SR * dur))
    bars = int(dur / (4 * b))
    for bar in range(bars):
        s = bar * 4 * b
        r = roots[bar % len(roots)]
        fill = bar % 8 == 7
        for k in range(4):
            put(buf, hard_kick(), s + k * b, 1.0)
            put(buf, hat(open_=True), s + k * b + b / 2, 0.42)
            put(buf, hat(), s + k * b + b * 0.25, 0.22)
            put(buf, hat(), s + k * b + b * 0.75, 0.22)
            put(buf, bass(r + 12, b * 0.45, "saw"), s + k * b + b / 2, 0.75)
            if k in (1, 3):
                put(buf, clap(), s + k * b, 0.5)
        if bar >= 2 and not fill:
            for i, on in enumerate(tet):
                m = mel[i % len(mel)] + (r - roots[0])
                if on and m > 0:
                    put(buf, stab(m, b * 0.2), s + i * b / 4, 0.42)
        if bar % 4 in (1, 3):
            for off, m, v in vowels:
                put(buf, vox(m + (r - roots[0]), b * 0.3, v), s + off * b, 0.33)
        if extra:
            extra(buf, s, b, bar, r)
        if fill:
            for i in range(16):
                put(buf, snare(0.08), s + i * b / 4, 0.25 + 0.5 * i / 16)
    return buf


def track_jedag(dur=48):
    return _funkot(dur, 185, [43, 43, 46, 41, 43, 48, 46, 41], [1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1],
                   [67, 0, 70, 67, 0, 72, 74, 0, 72, 0, 70, 67, 0, 70, 72, 74],
                   ((0.0, 74, "e"), (1.0, 74, "a"), (2.0, 77, "o"), (3.5, 72, "i")),
                   extra=lambda buf, s, b, bar, r: put(buf, cowbell(), s + 1.5 * b, 0.5) if bar % 2 == 0 else None)


def _kentongan(d=0.22):
    tt = t_(d)
    return 0.5 * lp(osc(720, d, "sine") + 0.4 * osc(1110, d, "sine"), 3000) * np.exp(-tt / 0.06)


def track_kentongan(dur=48):
    def ex(buf, s, b, bar, r):
        for k in (0, 0.75, 1.5, 2.5, 3.25):     # ronda 'tong-tong' woodblock rhythm on top of the 4/4
            put(buf, _kentongan(), s + k * b, 0.55)
    return _funkot(dur, 178, [40, 40, 43, 45, 40, 38, 43, 40], [1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0],
                   [64, 64, 0, 67, 0, 69, 67, 0, 64, 62, 0, 64, 67, 0, 69, 0],
                   ((0.5, 71, "o"), (1.5, 71, "o"), (3.0, 74, "e")), extra=ex)


def _siren(d=1.6):
    tt = t_(d)
    f = 700 + 260 * np.sin(2 * np.pi * 1.4 * tt)
    return 0.22 * osc(f, d, "square") * np.minimum(1, tt / 0.05) * np.exp(-tt / 1.4)


def track_sirene(dur=48):
    def ex(buf, s, b, bar, r):
        if bar % 4 == 0:
            put(buf, _siren(), s, 0.6)
        if bar % 8 == 4:
            put(buf, air_horn(0.6), s + 2 * b, 0.45)
            put(buf, slide_whistle(0.4, up=False), s + 3 * b, 0.35)
    return _funkot(dur, 190, [45, 45, 48, 43, 45, 50, 48, 43], [1, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 0],
                   [69, 72, 69, 0, 76, 74, 0, 72, 69, 0, 67, 69, 72, 0, 74, 0],
                   ((0.0, 76, "a"), (0.5, 76, "a"), (2.0, 79, "e"), (3.0, 74, "o")), extra=ex)


def track_rs_horor(dur=40):
    """Hospital horror bed: low detuned drone, slow heartbeat, a flat-line monitor tone that bends, distant metal
    scrapes and a detuned 3-note 'music box' figure. Very sparse so dialogue stays clear."""
    n = int(SR * dur)
    tt = np.arange(n) / SR
    buf = 0.16 * (np.sin(2 * np.pi * 55 * tt) + 0.7 * np.sin(2 * np.pi * 55.7 * tt) + 0.4 * np.sin(2 * np.pi * 82.6 * tt))
    buf *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * tt)
    for k in np.arange(0.5, dur - 1, 1.6):                       # heartbeat lub-dub
        for off, g in ((0, 0.5), (0.22, 0.35)):
            d = 0.18
            x = osc(48, d, "sine") * np.exp(-t_(d) / 0.05)
            put(buf, x, k + off, g)
    for k in (7.0, 23.0):                                          # monitor beep that turns into a bent flat line
        for i in range(4):
            put(buf, 0.18 * osc(1000, 0.08, "sine"), k + i * 0.8, 1.0)
        d = 3.0
        x = 0.12 * osc(1000 - 40 * t_(d), d, "sine") * np.exp(-t_(d) / 2.5)
        put(buf, x, k + 3.2, 1.0)
    rng = np.random.default_rng(59)
    for k in (13.0, 31.0):                                         # metal trolley scrape far away
        d = 1.4
        x = hp(lp(rng.standard_normal(int(SR * d)), 2600), 900) * 0.08 * np.sin(np.linspace(0, np.pi, int(SR * d)))
        put(buf, x, k, 1.0)
    box = [83, 82, 78]                                             # detuned music-box figure (original, 3 notes)
    for j, k in enumerate(np.arange(4.0, dur - 2, 6.0)):
        m = box[j % 3]
        f = 440 * 2 ** ((m - 69) / 12) * (1 - 0.012 * j % 0.05)
        d = 1.2
        put(buf, 0.09 * osc(f, d, "sine") * np.exp(-t_(d) / 0.5), k, 1.0)
    return buf


def main():
    M.save("dj_funkot_jedag", track_jedag())
    M.save("dj_funkot_kentongan", track_kentongan())
    M.save("dj_funkot_sirene", track_sirene())
    M.save("rs_horor_lorong", track_rs_horor())
    lic = M.OUT / "LICENSE_dj_tracks.txt"
    txt = lic.read_text() if lic.is_file() else ""
    add = ("dj_funkot_jedag.mp3, dj_funkot_kentongan.mp3, dj_funkot_sirene.mp3, rs_horor_lorong.mp3: original tracks synthesized "
           "by drama_music_rs.py (oscillators + noise, no samples, no existing melodies). Owned by the channel; safe for YouTube.\n")
    if add not in txt:
        lic.write_text(txt + add)


if __name__ == "__main__":
    main()
