"""BT-49 producer: cheap prosody metrics for one TTS line (numpy only, no network).
Robotic / flat TTS = narrow pitch movement + flat loudness + metronomic syllable rhythm."""
from __future__ import annotations

import math

import numpy as np


def _frames(x, sr, win=0.04, hop=0.01):
    n, h = int(sr * win), int(sr * hop)
    if len(x) < n:
        return np.zeros((0, n))
    idx = np.arange(0, len(x) - n, h)
    return np.stack([x[i:i + n] for i in idx])


def f0_track(x, sr=24000, fmin=70.0, fmax=420.0):
    """Autocorrelation pitch per 10 ms frame (Hz, 0 = unvoiced) + frame dB."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if np.abs(x).max() > 1.5:
        x = x / 32768.0
    if sr > 12000:                       # 12 kHz is plenty for F0
        k = sr // 12000
        x = x[: len(x) // k * k].reshape(-1, k).mean(axis=1)
        sr = sr // k
    fr = _frames(x, sr)
    if not len(fr):
        return np.zeros(0), np.zeros(0)
    fr = fr - fr.mean(axis=1, keepdims=True)
    db = 10 * np.log10((fr ** 2).mean(axis=1) + 1e-10)
    w = np.hanning(fr.shape[1])
    spec = np.fft.rfft(fr * w, n=2 * fr.shape[1])
    ac = np.fft.irfft(np.abs(spec) ** 2)[:, : fr.shape[1]]
    ac0 = ac[:, :1] + 1e-12
    ac = ac / ac0
    lo, hi = int(sr / fmax), int(sr / fmin)
    seg = ac[:, lo:hi]
    lag = seg.argmax(axis=1) + lo
    peak = seg.max(axis=1)
    f0 = sr / lag
    top = db.max() if len(db) else -99
    voiced = (peak > 0.45) & (db > max(-45.0, top - 30.0))
    f0 = np.where(voiced, f0, 0.0)
    return f0, db


def prosody(x, sr=24000):
    f0, db = f0_track(x, sr)
    dur = len(x) / float(sr)
    v = f0[f0 > 0]
    out = dict(dur=round(dur, 2), voiced=round(float((f0 > 0).mean()) if len(f0) else 0.0, 2))
    if len(v) < 12:
        out.update(st_std=0.0, st_range=0.0, db_std=0.0, rhythm_cv=0.0, f0_med=0.0, ok_measure=False)
        return out
    med = float(np.median(v))
    v = v[(v > med * 0.62) & (v < med * 1.6)]          # drop octave errors
    st = 12 * np.log2(v / med)
    # smooth tiny jitter (3-frame median) so the metric measures intonation, not noise
    if len(st) > 3:
        st = np.array([np.median(st[max(0, i - 1): i + 2]) for i in range(len(st))])
    vdb = db[f0 > 0]
    # syllable rhythm: intervals between loudness peaks; TTS reading a list ticks like a metronome
    env = np.convolve(db, np.ones(5) / 5, mode="same")
    pk = [i for i in range(2, len(env) - 2) if env[i] > env[i - 1] and env[i] >= env[i + 1] and env[i] > env.max() - 18
          and env[i] - min(env[max(0, i - 12):i + 12]) > 4]
    iv = np.diff(pk) if len(pk) > 3 else np.array([1.0])
    out.update(f0_med=round(med, 1), st_std=round(float(st.std()), 2),
               st_range=round(float(np.percentile(st, 92) - np.percentile(st, 8)), 2),
               db_std=round(float(vdb.std()), 2) if len(vdb) else 0.0,
               rhythm_cv=round(float(iv.std() / (iv.mean() + 1e-9)), 2), ok_measure=True)
    return out


# Thresholds (calibrated on Pararel/Diamond Gemini takes vs the Ep1 placeholder voices, see BT-49 notes)
ST_STD_FAIL = 1.1        # semitones: flatter than this = monotone
ST_RANGE_FAIL = 3.0      # p8..p92 pitch range in semitones
DB_STD_FAIL = 3.0        # loudness movement over voiced frames
EXPRESSIVE = {"angry", "shock", "happy", "scared", "smug", "strain"}


def robot_score(m, emo="normal"):
    """0 (natural) .. 1 (robotic) + reasons. Short lines (<1.2 s) are never judged on prosody alone."""
    if not m.get("ok_measure") or m["dur"] < 1.2:
        return 0.0, []
    r, why = 0.0, []
    if m["st_std"] < ST_STD_FAIL:
        r += 0.4; why.append(f"nada datar (pitch std {m['st_std']} st < {ST_STD_FAIL})")
    if m["st_range"] < ST_RANGE_FAIL:
        r += 0.3; why.append(f"rentang nada sempit ({m['st_range']} st < {ST_RANGE_FAIL})")
    if m["db_std"] < DB_STD_FAIL:
        r += 0.15; why.append(f"volume datar ({m['db_std']} dB)")
    if m["rhythm_cv"] < 0.22 and m["dur"] > 2.0:
        r += 0.15; why.append(f"ritme seperti metronom (cv {m['rhythm_cv']})")
    if emo in EXPRESSIVE and m["st_std"] < ST_STD_FAIL * 1.45:
        r += 0.25; why.append(f"emosi '{emo}' tapi nada kurang hidup (std {m['st_std']})")
    return min(1.0, r), why
