#!/usr/bin/env python3
"""Original instrumental educational underscore loops; no external samples."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io.wavfile import write

RATE = 32000
TWOPI = 2 * math.pi
TRACKS = [
    dict(id="bengkel-kecil", mood="praktis", tempo=100, pulse="work", flavor="mallet", low="rubber", beat="tick", chord="felt",
         chords=[[48,60,64,67,69],[45,57,60,64,67],[41,57,60,65,69],[43,55,59,62,67]],
         tune=[(0,67),(1.5,64),(2.25,69),(3,72)], tweak=[0,2,-2,0]),
    dict(id="kaca-pembesar", mood="penemuan", tempo=108, pulse="steps", flavor="glass", low="pluck", beat="shaker", chord="marimba",
         chords=[[50,57,60,65,69],[46,57,62,65,69],[53,60,64,67,69],[48,55,60,62,65]],
         tune=[(.5,69),(1,72),(2.5,76),(3.25,74)], tweak=[0,-2,1,-5]),
    dict(id="embun-daun", mood="alam-tenang", tempo=78, pulse="drift", flavor="kalimba", low="round", beat="brush", chord="breath",
         chords=[[45,57,61,64,68],[49,56,59,64,68],[42,57,61,64,69],[47,54,57,62,64]],
         tune=[(.5,76),(2.25,73),(3.25,81)], tweak=[0,-5,-3,-7]),
    dict(id="jejak-hutan", mood="satwa", tempo=93, pulse="wood", flavor="reed", low="rubber", beat="wood", chord="soft",
         chords=[[48,55,60,63,67],[46,53,58,62,65],[43,55,58,62,67],[45,52,57,60,65]],
         tune=[(.25,67),(1.75,63),(2.5,70),(3.5,65)], tweak=[0,-2,-7,-5]),
    dict(id="bawah-permukaan", mood="laut", tempo=68, pulse="waves", flavor="bubble", low="round", beat="foam", chord="haze",
         chords=[[38,53,57,60,65],[41,53,57,60,67],[43,55,58,62,65],[36,52,55,60,62]],
         tune=[(.75,72),(2.5,69),(3.0,65)], tweak=[0,-3,-2,-5]),
    dict(id="bayang-di-arsip", mood="misteri-ringan", tempo=84, pulse="spy", flavor="felt", low="pluck", beat="paper", chord="string",
         chords=[[43,55,58,62,65],[44,56,60,63,67],[46,53,58,61,65],[41,53,57,60,63]],
         tune=[(.75,70),(1.5,66),(3.25,67)], tweak=[0,-2,2,-4]),
    dict(id="orbit-jauh", mood="luar-angkasa", tempo=74, pulse="orbit", flavor="sine", low="round", beat="spark", chord="space",
         chords=[[48,55,59,64,67],[45,52,55,60,64],[41,53,57,60,64],[43,50,57,62,67]],
         tune=[(.0,76),(1.75,79),(3.0,71)], tweak=[0,-4,-7,-2]),
    dict(id="arus-digital", mood="teknologi", tempo=112, pulse="digital", flavor="fm", low="rubber", beat="click", chord="pulse",
         chords=[[40,55,59,62,66],[43,55,59,62,67],[38,57,62,64,69],[45,55,60,64,67]],
         tune=[(.25,71),(1.25,74),(2,66),(3.5,69)], tweak=[0,-2,3,1]),
    dict(id="halaman-lama", mood="sejarah", tempo=87, pulse="story", flavor="guitar", low="pluck", beat="paper", chord="felt",
         chords=[[47,54,59,62,66],[43,55,59,62,67],[50,54,57,62,64],[45,57,61,64,66]],
         tune=[(.0,66),(1.25,62),(2.75,69),(3.5,71)], tweak=[0,1,-2,-5]),
    dict(id="ide-menyala", mood="optimistis", tempo=103, pulse="bounce", flavor="marimba", low="rubber", beat="shaker", chord="soft",
         chords=[[53,60,65,69,72],[50,57,62,65,69],[46,58,62,65,69],[48,55,60,64,67]],
         tune=[(.0,72),(.75,76),(2.25,77),(3.5,74)], tweak=[0,-3,-5,-2]),
]
PATTERNS = {
    "work": ([0, 2, 3.25], [1, 2.5, 3.5], [.5,1.5,2.25,3.75]),
    "steps": ([0, 1.5, 3], [.75,1.75,2.75,3.75], [.5,1.25,2.0,3.25]),
    "drift": ([0,2.5], [1.75,3.5], [1,3]),
    "wood": ([0,1.5,2.75], [.75,1.75,3.25], [.25,1.5,2.5,3.75]),
    "waves": ([0, 2.25], [1.75,3.5], [.75,2.75]),
    "spy": ([0,2.25,3], [.75,1.5,3.5], [.5,2,3.5]),
    "orbit": ([0,2.75], [1.25,3.75], [.5,2,3]),
    "digital": ([0,1.25,2.75,3.5], [.5,1.75,2.25,3.25], [.5,1,2.5,3]),
    "story": ([0,2.25], [1,2.75,3.5], [.75,2.75]),
    "bounce": ([0,1.75,2.5], [.75,2,3.25], [.5,1.5,2.75,3.75]),
}


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def partial(phase, multipliers):
    return sum(gain * np.sin(mult * phase) for mult, gain in multipliers)


def env(t, attack, release, decay=0.0):
    return np.minimum(1, t / attack) * np.minimum(1, (len(t) / RATE - t) / release) * np.exp(-t * decay)


def sound(kind, hz, dur, rng):
    t = np.arange(max(2, int(dur * RATE))) / RATE
    phase = TWOPI * hz * t
    if kind in {"felt", "guitar", "marimba", "mallet", "kalimba", "glass", "pluck", "reed", "bubble", "fm", "sine"}:
        tables = {
            "felt": ([(1,1),(2,.19),(3,.07),(5,.025)], .014, .11, 4.5),
            "guitar": ([(1,1),(2,.28),(3,.18),(4,.09),(6,.025)], .008, .10, 5.6),
            "marimba": ([(1,1),(3.99,.12),(9.08,.022)], .006, .08, 5.3),
            "mallet": ([(1,1),(2,.22),(4.012,.13),(6.41,.041)], .008, .12, 6.2),
            "kalimba": ([(1,1),(2.76,.19),(5.12,.055)], .006, .12, 4.8),
            "glass": ([(1,1),(2.12,.14),(3.01,.10),(5.39,.024)], .012, .12, 4.8),
            "pluck": ([(1,1),(2,.30),(3,.07)], .012, .12, 6.0),
            "reed": ([(1,1),(2,.06),(3,.13),(5,.035)], .061, .11, 1.9),
            "bubble": ([(1,1),(1.502,.18),(2.01,.07)], .023, .16, 3.1),
            "fm": ([(1,1),(2,.08)], .010, .11, 4.0),
            "sine": ([(1,1),(2.002,.13),(3.01,.06)], .055, .12, 3.2),
        }
        h, attack, release, decay = tables[kind]
        if kind == "reed":
            phase = phase + 0.19 * np.sin(TWOPI * 4.4 * t)
        elif kind == "bubble":
            phase = phase + 4 * (1 - np.exp(-10 * t))
        elif kind == "fm":
            phase = phase + .72 * np.sin(2 * phase) * np.exp(-6 * t)
        sample = partial(phase, h) * env(t, attack, release, decay)
    elif kind in {"breath", "soft", "haze", "string", "space", "pulse"}:
        tables = {
            "breath": [(1,1),(.998,.28),(2,.11)],
            "soft": [(1,1),(1.002,.2),(2,.13),(3,.07)],
            "haze": [(1,1),(.997,.2),(1.5,.15),(2.004,.15)],
            "string": [(1,1),(1.003,.34),(2,.23),(3,.18),(4,.08)],
            "space": [(1,1),(.996,.23),(2.006,.14),(3,.05)],
            "pulse": [(1,1),(2,.17),(3,.13)],
        }
        movement = (.77 + .23 * np.sin(TWOPI * (2.6 if kind == "pulse" else .46) * t + .3))
        sample = partial(phase, tables[kind]) * env(t, min(.34, dur * .2), min(.45, dur * .25), .13) * movement
    elif kind in {"round", "rubber"}:
        phase = phase + (.16 if kind == "rubber" else .08) * np.sin(TWOPI * 1.7 * t)
        sample = partial(phase, [(1,1),(2,.19 if kind == "rubber" else .08),(3,.05)]) * env(t, .026, .13, 2.7)
    else:
        noise = rng.normal(0, 1, len(t))
        settings = {
            "tick": (750, 3400, 39, .30),
            "shaker": (1500, 5600, 29, .28),
            "brush": (440, 2500, 16, .14),
            "wood": (390, 2800, 24, .29),
            "foam": (420, 2200, 12, .12),
            "paper": (600, 3300, 23, .21),
            "spark": (1400, 4200, 22, .15),
            "click": (980, 4200, 43, .32),
        }
        lo, hi, decay, mix = settings[kind]
        filt = sosfilt(butter(2, [lo, hi], fs=RATE, btype="bandpass", output="sos"), noise)
        tone = np.sin(TWOPI * (lo * .64) * t + 5 * (1 - np.exp(-13 * t)))
        sample = (filt + mix * tone) * env(t, .005, .024, decay)
    return sample


def render(track, index, bars=8):
    rng = np.random.default_rng(16462 + index * 6151)
    beat_len = 60 / track["tempo"]
    beats = bars * 4
    size = round(beats * beat_len * RATE)
    pcm = np.zeros((size, 2), dtype=float)

    def put(start, tone, label, length, gain, pan=0.0):
        data = sound(label, midi(tone), beat_len * length, rng) * gain
        indices = (np.arange(len(data)) + round(start * beat_len * RATE)) % size
        angles = (pan + 1.0) * math.pi / 4
        pcm[indices, 0] += data * math.cos(angles)
        pcm[indices, 1] += data * math.sin(angles)

    low, comp, drums = PATTERNS[track["pulse"]]
    for bar in range(bars):
        index = bar % 4
        b = bar * 4
        c = track["chords"][index]
        for j, hit in enumerate(low):
            interval = 0 if j == 0 else (7 if j % 2 and track["pulse"] in {"steps", "digital", "wood", "bounce"} else (12 if j % 2 else 0))
            put(b + hit, c[0] + interval, track["low"], 1.25 if j == 0 else .68, .078 if j == 0 else .043)
        for j, note in enumerate(c[1:]):
            amp = .024 + .006 * (j == 1)
            if track["chord"] in {"felt", "marimba"}:
                for pos in comp[::2]:
                    put(b + pos + j * .065, note, track["chord"], .95, amp, [-.38,.29,-.2,.34][j])
            else:
                put(b + .30 + j * .15, note, track["chord"], 3.15, amp, [-.44,.30,-.2,.36][j])
        for n, hit in enumerate(comp):
            note = (c[1:] + [c[-1] + 12])[(n + 2 * bar) % 5]
            label = "kalimba" if track["flavor"] in {"bubble", "sine", "reed"} else "felt"
            put(b + hit, note, label, .75, .035, .27 if n % 2 else -.34)
        for i, (hit, note) in enumerate(track["tune"]):
            if bar >= 4 and ((i + bar) % 4 == 1 or (track["pulse"] == "waves" and i % 2)):
                continue
            shift = track["tweak"][index] if bar < 4 else (track["tweak"][index] - (12 if (i + bar) % 3 == 0 else 0))
            put(b + hit, note + shift, track["flavor"], 1.21 if track["flavor"] in {"reed", "bubble", "sine"} else .83,
                .072 if (i == 0 and bar % 2 == 0) else .052, [-.12,.17,.12,-.17][i % 4])
        for i, hit in enumerate(drums):
            put(b + hit, 43, track["beat"], .20 + (.06 if i % 3 else 0), .020 if i % 3 else .034, [-.54,.37,.10][i % 3])

    # Circular reflections do not truncate at the loop seam.
    direct = pcm.copy()
    for delay, left, right in ((.069,.086,.028),(.113,.029,.078),(.193,.051,.034),(.289,.023,.046)):
        shift = round(delay * RATE)
        pcm[:,0] += np.roll(direct[:,1], shift) * left
        pcm[:,1] += np.roll(direct[:,0], shift) * right
    # Keep music clear of rumble and soften the brightest transients under speech.
    sos = butter(2, [76, 5400], fs=RATE, btype="bandpass", output="sos")
    doubled = np.tile(pcm, (2, 1))
    pcm = sosfilt(sos, doubled, axis=0)[size:]
    ramp = np.sin(np.linspace(0, np.pi / 2, round(RATE * .012))) ** 2
    pcm[:len(ramp)] *= ramp[:, None]
    pcm[-len(ramp):] *= ramp[::-1, None]
    return pcm


def produce(track, index, folder):
    pcm = render(track, index)
    stem = f"rosa-bed-{index:02d}-{track['id']}"
    audio = folder / f"{stem}.mp3"
    with tempfile.TemporaryDirectory() as work:
        wave = Path(work) / "mix.wav"
        peak = np.max(np.abs(pcm))
        write(wave, RATE, np.int16(np.clip(pcm / max(.6, peak) * .66, -.99, .99) * 32767))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wave),
                        "-af", "loudnorm=I=-24:TP=-5:LRA=7", "-ar", "32000",
                        "-c:a", "libmp3lame", "-b:a", "80k",
                        "-metadata", "title=" + track["id"].replace("-", " ").title(),
                        "-metadata", "comment=Original instrumental underscore; no external samples",
                        str(audio)], check=True)
    boundary = abs(pcm[0] - pcm[-1]).max()
    size = len(pcm)
    return {"file": audio.name, "mood": track["mood"], "bpm": track["tempo"], "seconds": round(size / RATE, 3),
            "meter": "4/4", "bars": 8, "seam_jump_dbfs_before_normalize": round(20 * math.log10(max(float(boundary), 1e-9)), 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", type=int, help="render a single 1-based track number")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    selected = [(i, t) for i, t in enumerate(TRACKS, start=1) if not args.only or i == args.only]
    tracks = [produce(track, index, folder) for index, track in selected]
    if not args.only:
        (folder / "tracks.json").write_text(json.dumps(tracks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(tracks, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
