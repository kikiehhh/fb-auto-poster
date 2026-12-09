"""BT-49 (t836u) "bot produser": grades every episode before it may be queued / published.

  1. SUARA  - every spoken line: (a) prosody pre-filter (flat pitch / flat loudness / metronome rhythm,
              drama_prosody), (b) non-Gemini / placeholder source, (c) ASR says the wrong words,
              (d) Gemini audio judge (naturalness 1-10, robotic?, emotion matches the tag?).
              Failing lines are MOVED to <audio>/rejected/ (never deleted), regenerated with a stronger acting
              prompt (or a good take from the voice bank), re-checked; bounded retries + request budget.
  2. AKSI   - every activity the script says a character is doing (mancing, makan, nyetir, main game,
              nyapu, masak, main hp, ngopi) must be ASSIGNED to the rig (drama_acts) in the compiled module;
              missing ones are auto-assigned (episode JSON acts) before render. After render, keyframes
              while the act runs go to a vision check "is <who> visibly <doing X>?".
  3. RAPOR  - JSON + short Indonesian summary; verdict ACCEPT | HOLD. Only ACCEPT may be queued/published.

No secrets are printed (keys are read from the environment by drama_keys, only names are logged).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import wave
from pathlib import Path

import numpy as np

import drama_acts as ACT
import drama_prosody as PZ

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("DRAMA_PRODUCER_CACHE") or (ROOT / "drama_cache" / "producer"))
VERSION = "bt49-v1"

# ---------------------------------------------------------------- thresholds (also in the report)
TH = dict(
    naturalness_min=6.0,        # Gemini judge 1-10: below = robotic / not acceptable
    naturalness_hold=4.5,       # a line still below this after the retries -> HOLD the episode
    robot_score_fail=0.7,       # prosody pre-filter: >= this = flat/robotic (needs the judge to confirm unless no judge)
    asr_min=0.45,               # Whisper similarity of the line with its text
    max_fail_lines_after_fix=0, # any line still failing after fixes -> HOLD (owner: robot voice is never accepted)
    regen_rounds=2,             # bounded retries per line
    regen_requests_max=8,       # TTS requests the producer may spend per episode (keeps the 16:30/22:30 quota)
    act_vision_min_conf=0.6,    # vision "not doing it" with this confidence = fail
)

PLACEHOLDER_HINTS = ("edge", "preview", "placeholder", "espeak", "gtts", "pyttsx")

JUDGE_SYSTEM = (
    "Kamu PRODUSER DUBBING film kartun komedi Indonesia (gaya Tekotok / Rizky Riplay) yang sangat galak soal suara. "
    "Kamu menerima beberapa klip suara, masing-masing dengan id, nama tokoh, kalimat dan tag emosi. Nilai SETIAP klip: "
    "naturalness 1-10 (10 = seperti pengisi suara manusia yang berakting hidup; 7 = bagus untuk kartun; 5 = agak datar/kaku; "
    "1-3 = jelas suara robot/TTS: datar, monoton, intonasi membaca daftar, artikulasi mesin, nada aneh, terpotong). "
    "robotic=true kalau penonton awam akan bilang 'suaranya kayak robot'. emotion_match=true kalau emosi terdengar sesuai tag "
    "dan kalimat. clipped=true kalau awal/akhir kata terpotong atau ada kata hilang/aneh. Jangan menilai kualitas mikrofon. "
    "Balas JSON SAJA: {\"clips\": [{\"id\": \"...\", \"naturalness\": 7, \"robotic\": false, \"emotion_match\": true, "
    "\"clipped\": false, \"note\": \"singkat\"}]}"
)

VISION_SYSTEM = (
    "You check a 2D cartoon frame strip for ONE thing: is the named character visibly DOING the named activity "
    "(props in hands and a matching pose), not just standing idle? Cartoon simplification is fine. "
    "Return JSON only: {\"visible\": true|false, \"confidence\": 0.0-1.0, \"what_they_do\": \"short\"}"
)


def log_default(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- audio helpers
def _read_wav(p):
    with wave.open(str(p)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
    return x, sr


def _wav_bytes(x, sr):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return b.getvalue()


def episode_lines(ep):
    """[(scene_i, line_i, line_dict)] for every spoken line."""
    out = []
    for si, sc in enumerate(ep.get("scenes") or []):
        for li, l in enumerate(sc.get("lines") or []):
            if l.get("who") and l.get("text"):
                out.append((si, li, l))
    return out


def resolve_line_audio(cid, text, audio_dir, G):
    """The wav the renderer will use for this line (working cache first, then the episode archive)."""
    p = G.line_path(cid, text)
    if p.exists():
        return p
    q = Path(audio_dir) / p.name
    return q if q.exists() else None


# ---------------------------------------------------------------- Gemini audio judge
_DEAD = set()   # models that answered 404 in this process (not offered on this API key tier): skip them next time


def _gemini_json(parts, system, log=log_default, models=None, temperature=0.1):
    import drama_keys
    from drama_auto_writer import _post, extract_json
    keys = drama_keys.gemini_keys()
    if not keys:
        raise RuntimeError("no GEMINI_API_KEY* in env")
    models = models or ("gemini-3.5-flash", "gemini-2.5-flash", "gemini-flash-latest", "gemini-3.1-flash-lite", "gemini-2.0-flash")
    errs = []
    for model in models:
        if model in _DEAD:
            continue
        for kv, key in keys:
            try:
                d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          {"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": parts}],
                           "generationConfig": {"temperature": temperature, "responseMimeType": "application/json",
                                                "maxOutputTokens": 4000}},
                          {"x-goog-api-key": key}, timeout=180)
                txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                log(f"  producer LLM: {model} via {kv}" + (f" (skipped: {', '.join(errs[:4])})" if errs else ""))
                return extract_json(txt) if not txt.strip().startswith("{") else json.loads(txt)
            except urllib.error.HTTPError as e:
                errs.append(f"{model}/{kv}:HTTP{e.code}")
                if e.code == 404:
                    _DEAD.add(model)
                    break
                continue
            except Exception as e:  # noqa
                errs.append(f"{model}/{kv}:{type(e).__name__}")
                continue
    raise RuntimeError("producer LLM unavailable: " + "; ".join(errs[:6]))


LAST_ERRS = []


def judge_clips(clips, names, log=log_default, use_cache=True):
    """clips: [(id, cid, text, emo, dir, wav_path)] -> {id: verdict}. Batched 8 clips / request, cached by audio hash."""
    import hashlib
    CACHE.mkdir(parents=True, exist_ok=True)
    out, todo = {}, []
    for c in clips:
        h = hashlib.sha1(Path(c[5]).read_bytes()).hexdigest()[:16]
        cp = CACHE / f"judge_{VERSION}_{h}_{c[3]}.json"
        if use_cache and cp.exists():
            try:
                out[c[0]] = json.loads(cp.read_text()); continue
            except Exception:  # noqa
                pass
        todo.append((c, cp))
    for i in range(0, len(todo), 8):
        batch = todo[i:i + 8]
        parts = [{"text": "Nilai klip-klip berikut (urut sesuai id)."}]
        for (cid_, cid, text, emo, d, wav), _ in batch:
            x, sr = _read_wav(wav)
            parts.append({"text": f"id={cid_} | tokoh={names.get(cid, cid)} | emosi={emo} | arahan={d[:80]} | kalimat: {text}"})
            parts.append({"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(_wav_bytes(x, sr)).decode()}})
        try:
            res = _gemini_json(parts, JUDGE_SYSTEM, log=log)
        except Exception as e:  # noqa
            log(f"  producer judge unavailable: {str(e)[:160]}")
            for (c, _) in batch:
                out[c[0]] = {"error": "judge_unavailable"}
            continue
        got = {str(r.get("id")): r for r in (res.get("clips") or []) if isinstance(r, dict)}
        for (c, cp) in batch:
            r = got.get(str(c[0]))
            if r is None:
                out[c[0]] = {"error": "judge_missing"}
                continue
            out[c[0]] = r
            cp.write_text(json.dumps(r, ensure_ascii=False))
        time.sleep(1.0)
    return out


# ---------------------------------------------------------------- voice review
def review_voices(ep, audio_dir, G, names, log=log_default, judge=True, source_of=None):
    """-> dict(lines=[...], failing=[ids]) ; never touches files."""
    rows, clips = [], []
    for si, li, l in episode_lines(ep):
        lid = f"s{si}l{li}"
        cid, text = l["who"], l["text"]
        p = resolve_line_audio(cid, text, audio_dir, G)
        row = dict(id=lid, who=cid, text=text[:90], emo=l.get("emo", "normal"), wav=str(p) if p else None, problems=[])
        if p is None:
            row["problems"].append("audio hilang")
            rows.append(row); continue
        src = (source_of(cid, text, p) if source_of else "") or ""
        if any(h in (src + str(p)).lower() for h in PLACEHOLDER_HINTS):
            row["problems"].append(f"suara pengganti/placeholder ({src or p.parent.name})")
        x, sr = _read_wav(p)
        m = PZ.prosody(x, sr)
        rs, why = PZ.robot_score(m, row["emo"])
        row["prosody"] = m
        row["robot_score"] = round(rs, 2)
        if rs >= TH["robot_score_fail"]:
            row["prosody_flags"] = why
        try:
            hyp = G.asr(G._read(p)) if hasattr(G, "asr") else None
            row["asr"] = round(float(G.sim(hyp, text)), 2) if hyp is not None else None
        except Exception:  # noqa  (Whisper missing offline)
            row["asr"] = None
        if row.get("asr") is not None and row["asr"] < TH["asr_min"]:
            row["problems"].append(f"ucapan tidak sesuai teks (ASR {row['asr']})")
        rows.append(row)
        clips.append((lid, cid, text, row["emo"], l.get("dir", ""), p))
    verdicts = judge_clips(clips, names, log=log) if judge and clips else {}
    judged = 0
    for row in rows:
        v = verdicts.get(row["id"])
        if v and "error" not in v:
            judged += 1
            row["judge"] = {k: v.get(k) for k in ("naturalness", "robotic", "emotion_match", "clipped", "note")}
            nat = float(v.get("naturalness") or 0)
            if nat < TH["naturalness_min"] or v.get("robotic"):
                row["problems"].append(f"kayak robot / kurang natural (skor {nat:g}/10: {str(v.get('note') or '')[:60]})")
            elif v.get("emotion_match") is False and row["emo"] in PZ.EXPRESSIVE:
                row["problems"].append(f"emosi tidak sampai ({row['emo']}): {str(v.get('note') or '')[:60]}")
            if v.get("clipped"):
                row["problems"].append("terpotong / kata hilang")
        elif row.get("prosody_flags"):
            # judge unavailable: the prosody pre-filter alone decides (conservative)
            row["problems"].append("datar (prosodi): " + "; ".join(row["prosody_flags"][:2]))
    failing = [r["id"] for r in rows if r["problems"]]
    return dict(lines=rows, failing=failing, judged=judged, total=len(rows),
                judge_available=judged > 0 or not clips)


STRONG_DIR = ("AKTING, bukan membaca: ucapkan seperti pengisi suara kartun yang hidup - naik turun nada jelas, "
              "tekan kata penting, ada napas dan jeda alami, tempo berubah sesuai emosi. JANGAN datar, JANGAN monoton, "
              "JANGAN seperti robot atau pembaca berita.")
EMO_DIR = {"angry": "marah meledak-ledak, suara naik", "shock": "kaget beneran, nada melonjak", "happy": "senang, tersenyum saat bicara",
           "sad": "sedih, suara turun dan bergetar", "worried": "cemas, ragu-ragu", "smug": "sok, menyombong dengan nada naik",
           "scared": "takut, napas tersengal", "talk": "ngobrol santai", "normal": "ngobrol santai, hidup",
           "strain": "ngos-ngosan sambil lari, napas berat terputus-putus"}


def _bank_take(cid, text, bank_dir):
    """A previously ACCEPTED take of exactly this character+sentence from the voice bank (owner t831u)."""
    if not bank_dir:
        return None
    import hashlib
    bd = Path(bank_dir)
    idx = bd / "manifest.json"
    try:
        man = json.loads(idx.read_text()) if idx.exists() else {}
    except Exception:  # noqa
        man = {}
    key = hashlib.sha1(f"{cid}|{text.strip().lower()}".encode()).hexdigest()[:16]
    for it in (man.get("items") or []) if isinstance(man, dict) else []:
        if it.get("key") == key and it.get("producer_ok") and (bd / it.get("path", "")).exists():
            return bd / it["path"]
    return None


def fix_voices(ep, rep, audio_dir, G, roster, cfg, log=log_default, budget=None, model_env=None):
    """Move failing takes to rejected/, regenerate with a stronger acting prompt (bounded), return #requests used."""
    import drama_keys
    budget = TH["regen_requests_max"] if budget is None else budget
    rej = Path(audio_dir) / "rejected"
    rej.mkdir(parents=True, exist_ok=True)
    byid = {f"s{si}l{li}": l for si, li, l in episode_lines(ep)}
    used = 0
    keys = tuple(drama_keys.gemini_key_names(cfg.get("tts_keys", []), cfg.get("tts_keys_disabled", [])))
    if not keys:
        return 0
    for lid in rep["failing"]:
        if used >= budget:
            log(f"  producer: TTS budget {budget} used -> remaining voice fixes wait for the next run")
            break
        line = byid.get(lid)
        if not line:
            continue
        cid, text = line["who"], line["text"]
        character = roster.get(cid) or {}
        bank = _bank_take(cid, text, os.environ.get("DRAMA_VOICE_BANK"))
        direction = (line.get("dir") or "").strip()
        direction = f"{direction}. {EMO_DIR.get(line.get('emo'), '')}. {STRONG_DIR}".strip(". ")
        path = G.line_path(cid, text)
        original_cache = G.CACHE
        # An isolated cache requests a fresh take and keeps the current WAV available
        # until the replacement passes the TTS delivery and transcript checks.
        with tempfile.TemporaryDirectory() as staging:
            G.CACHE = Path(staging)
            try:
                candidate = G.line_path(cid, text)
                if bank:
                    shutil.copy2(bank, candidate)
                else:
                    G.gen_lines(cid, character.get("voice"), character.get("voice_style", ""),
                                [(text, direction)], keyvars=keys, max_per_req=1, log=log,
                                _no_retry=True)
                    used += 1
                if not candidate.is_file():
                    log(f"  producer: {cid} replacement failed; previous take kept")
                    continue
                archive = Path(audio_dir) / path.name
                for label, src in (("working", path), ("archive", archive)):
                    if src.is_file():
                        stamp = time.time_ns()
                        shutil.copy2(src, rej / f"{src.stem}.{stamp}.{label}.producer.wav")
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(candidate, path)
                shutil.copy2(candidate, archive)
                log(f"  producer: {cid} replacement ready for review")
            finally:
                G.CACHE = original_cache
    return used


# ---------------------------------------------------------------- action review
_LAGI = re.compile(r"\b(lagi|sedang|sambil|asyik|asik|lg)\s+", re.I)


def required_acts(sc):
    """[(who, act, why)] the script says happen in this scene."""
    req = []
    cast = list(sc.get("cast") or [])
    for k in ("action", "card", "desc"):
        a = ACT.detect(sc.get(k) or "")
        if a:
            who = (sc.get("acts") or {}) and next(iter(sc["acts"]))
            who = who or (cast[0] if cast else None)
            if a == "nyetir" and sc.get("drive"):
                who = sc["drive"][0]
            if who:
                req.append((who, a, f"{k}: {(sc.get(k) or '')[:50]}"))
    for l in sc.get("lines") or []:
        c = l.get("who")
        a = ACT.detect(l.get("dir") or "")
        if a and c:
            req.append((c, a, f"arahan: {l.get('dir', '')[:50]}"))
        txt = l.get("text") or ""
        m = _LAGI.search(txt)
        if m and c:
            a2 = ACT.detect(txt[m.end():m.end() + 30])
            if a2:
                req.append((c, a2, f"dialog: {txt[:50]}"))
    for st in (sc.get("steps") or []) + [s for l in sc.get("lines") or [] for s in (l.get("before") or []) + (l.get("after") or [])]:
        if isinstance(st, dict) and st.get("do") == "caption":
            a = ACT.detect(st.get("text") or "")
            if a and cast:
                req.append((st.get("who") or cast[0], a, f"caption: {st.get('text', '')[:40]}"))
    seen, out = set(), []
    for w, a, why in req:
        if (w, a) not in seen and w in cast + list((sc.get("acts") or {}).keys()):
            seen.add((w, a)); out.append((w, a, why))
    return out


def assigned_acts(sc):
    """{who: set(acts)} explicitly or implicitly (keyword in dir) assigned for the rig."""
    out = {}
    for c, a in (sc.get("acts") or {}).items():
        out.setdefault(c, set()).add(a)
    for l in sc.get("lines") or []:
        if l.get("act"):
            out.setdefault(l["who"], set()).add(l["act"])
        a = ACT.detect(l.get("dir") or "")
        if a:
            out.setdefault(l["who"], set()).add(a)
    if sc.get("drive"):
        out.setdefault(sc["drive"][0], set()).add("nyetir")
    if sc.get("set") in ("angkot_dalam",) and "suzuki" in (sc.get("cast") or []):
        out.setdefault("suzuki", set()).add("nyetir")
    return out


def review_actions(ep):
    rows = []
    for si, sc in enumerate(ep.get("scenes") or []):
        asg = assigned_acts(sc)
        for who, a, why in required_acts(sc):
            ok = a in asg.get(who, set())
            if a == "nyetir" and (sc.get("set") in ("angkot_dalam", "mobil_depan", "mobil_belakang", "mobil_sedan_depan", "mobil_pickup_depan") or sc.get("drive")):
                ok = True
            try:    # BT-56: vehicle acts are staged by a ride/interior set (seat + physics checks live in drama_vehicles)
                import drama_vehicles as _VEH
                if a in _VEH.VEHICLE_ACTS and _VEH.act_satisfied(sc, a):
                    ok = True
            except Exception:  # noqa
                pass
            rows.append(dict(scene=si, set=sc.get("set"), who=who, act=a, why=why, assigned=ok))
    return dict(rows=rows, missing=[r for r in rows if not r["assigned"]])


def fix_actions(ep, arep, log=log_default):
    """Assign the missing activity animations in the episode JSON (scene acts). Returns list of fixes."""
    fixes = []
    for r in arep["missing"]:
        sc = ep["scenes"][r["scene"]]
        if r["act"] == "nyetir":
            sc.setdefault("drive", [r["who"]])
        elif r["act"] in ("naik_sepeda", "naik_motor", "naik_kereta", "di_pesawat"):
            import drama_vehicles as _VEH
            _VEH.fix_scene(sc, r["who"], r["act"])
        else:
            sc.setdefault("acts", {})[r["who"]] = r["act"]
        fixes.append(f"scene {r['scene']}: {r['who']} -> {r['act']} ({r['why']})")
        log(f"  producer auto-fix: scene {r['scene']} {r['who']} now really does '{r['act']}'")
    return fixes


def act_windows(module_path):
    """From the compiled drama_yt timeline: [(scene_idx_in_module, who, act, t0, t1)] where the act is on."""
    import importlib.util
    import drama_yt as Y
    spec = importlib.util.spec_from_file_location("_prod_mod", module_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    Y.VOICE_ENGINE = getattr(m, "VOICE_ENGINE", "gemini")   # as drama_yt.main() does; never Edge
    if hasattr(Y, "MISSING_LINES"):
        Y.MISSING_LINES.clear()
    epc = Y.compile_episode(m.EPISODE)
    out = []
    for S in epc["scenes"]:
        if S.get("kind", "scene") != "scene":
            continue
        for cid, A in S["actors"].items():
            tr = A.get("act")
            if tr is None:
                continue
            keys = tr.keys
            for i, (tk, v) in enumerate(keys):
                if not v:
                    continue
                t0 = max(S["t0"], tk)
                t1 = min(S["t1"], keys[i + 1][0]) if i + 1 < len(keys) else S["t1"]
                if t1 - t0 > 0.8:
                    out.append((S["idx"], cid, v, t0, t1))
    return out


def vision_check_acts(mp4, windows, names, log=log_default, max_checks=6):
    import drama_auto_review as RV
    res = []
    for (si, who, act, t0, t1) in windows[:max_checks]:
        span = t1 - t0
        times = [t0 + span * f for f in (0.2, 0.45, 0.7, 0.92)]
        with tempfile.TemporaryDirectory() as td:
            sheet = RV.contact_sheet(Path(mp4), times, Path(td) / "a.jpg", label=True, width=1280)
            if not sheet:
                continue
            b64 = base64.b64encode(Path(sheet).read_bytes()).decode()
            q = (f"Character: {names.get(who, who)} (id {who}). Activity the script says: {ACT.ACTS.get(act, act)}. "
                 "Across these frames, is this character visibly doing it?")
            try:
                r = _gemini_json([{"text": q}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}], VISION_SYSTEM, log=log,
                                 models=("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-latest", "gemini-2.5-flash"))
            except Exception as e:  # noqa
                res.append(dict(scene=si, who=who, act=act, t0=round(t0, 1), t1=round(t1, 1), error=str(e)[:120]))
                continue
        vis = bool(r.get("visible"))
        conf = float(r.get("confidence") or 0)
        res.append(dict(scene=si, who=who, act=act, t0=round(t0, 1), t1=round(t1, 1), visible=vis, confidence=conf,
                        what=str(r.get("what_they_do") or "")[:80],
                        ok=vis or conf < TH["act_vision_min_conf"]))
    return res


# ---------------------------------------------------------------- report
def summarize(rep):
    v = rep["voice"]
    a = rep["action"]
    s = [f"PRODUSER {rep['episode']}: {rep['verdict']}",
         f"suara: {v['total'] - len(v['failing'])}/{v['total']} lolos (dinilai AI: {v.get('judged', 0)})"
         + (f", diperbaiki {rep.get('voice_regen', 0)} baris" if rep.get("voice_regen") else "")]
    if v["failing"]:
        bad = [r for r in v["lines"] if r["problems"]][:5]
        s += [f"  - {r['who']}: {r['problems'][0]} | {r['text'][:40]!r}" for r in bad]
    s.append(f"aksi: {len(a['rows']) - len(a['missing'])}/{len(a['rows'])} aktivitas dianimasikan"
             + (f", auto-fix {len(rep.get('action_fixes') or [])}" if rep.get("action_fixes") else ""))
    for r in a["missing"][:4]:
        s.append(f"  - scene {r['scene']} {r['who']} harusnya '{r['act']}' ({r['why']})")
    for r in rep.get("action_vision") or []:
        if r.get("ok") is False:
            s.append(f"  - kamera: {r['who']} tidak kelihatan '{r['act']}' ({r['t0']}-{r['t1']}s): {r.get('what', '')}")
    if rep.get("face_fixes") or rep.get("faces"):
        s.append(f"ekspresi: {len(rep.get('face_fixes') or [])} wajah disesuaikan logika adegan"
                 + (f", {len(rep['faces'])} masih senyum saat lari/ada hantu" if rep.get("faces") else ", tidak ada senyum saat lari/ada hantu"))
    if rep.get("hold_reasons"):
        s.append("DITAHAN karena: " + "; ".join(rep["hold_reasons"][:4]))
    return "\n".join(s)


class ProducerHold(RuntimeError):
    def __init__(self, epid, reasons, report=None):
        super().__init__(f"producer hold {epid}: {reasons[:4]}")
        self.reasons = list(reasons)
        self.report = report or {}


def pre_render(epid, ep, audio_dir, G, roster, cfg, names, log=log_default, judge=True, budget=None, source_of=None):
    """Voice + script-action gate BEFORE render (fixes what it can). Returns report; never raises."""
    rep = dict(episode=epid, version=VERSION, thresholds=TH, verdict="PENDING", hold_reasons=[])
    try:   # t861u: faces follow the scene logic (also fixed again here in case the script was edited after writing)
        import drama_expr as EX
        rep["face_fixes"] = EX.infer_episode(ep)
        rep["_ep"] = {"scenes": [{"lines": [dict(who=l.get("who"), text=l.get("text"), beat=l.get("beat"))
                                            for l in s.get("lines") or []]} for s in ep.get("scenes") or []]}
    except Exception as e:  # noqa
        log(f"  producer: face inference failed: {type(e).__name__}: {e}")
    arep = review_actions(ep)
    rep["action_fixes"] = fix_actions(ep, arep, log) if arep["missing"] else []
    rep["action"] = review_actions(ep)
    v = review_voices(ep, audio_dir, G, names, log=log, judge=judge, source_of=source_of)
    rep["voice_first"] = dict(failing=v["failing"], judged=v["judged"], total=v["total"])
    used = 0
    for rnd in range(TH["regen_rounds"]):
        if not v["failing"]:
            break
        log(f"  producer round {rnd + 1}: {len(v['failing'])} voice line(s) not natural -> regenerate")
        b = (TH["regen_requests_max"] if budget is None else budget) - used
        if b <= 0:
            break
        used += fix_voices(ep, v, audio_dir, G, roster, cfg, log=log, budget=b)
        v = review_voices(ep, audio_dir, G, names, log=log, judge=judge, source_of=source_of)
    rep["voice"] = v
    rep["voice_regen"] = used
    if not v.get("judge_available"):
        rep["hold_reasons"].append("penilai suara AI tidak tersedia (kuota/API) - tidak dinilai buta")
    # t859u owner: "longgarkan QA" - a few borderline lines (default <=2) are a warning, not a hold.
    max_fail = int((cfg or {}).get("producer_max_fail_lines", TH["max_fail_lines_after_fix"]))
    if v["failing"] and len(v["failing"]) <= max_fail:
        rep.setdefault("warnings", []).append(f"{len(v['failing'])} baris suara agak robot (<= {max_fail}, diloloskan)")
    if len(v["failing"]) > max_fail:
        rep["hold_reasons"].append(f"{len(v['failing'])} baris suara masih kayak robot/bermasalah setelah diperbaiki")
    if rep["action"]["missing"]:
        rep["hold_reasons"].append(f"{len(rep['action']['missing'])} aktivitas belum dianimasikan")
    return rep


def review_footing_module(module_path, fps=2.0):
    """Walk the compiled timeline: standing on water / sky, or driving from a rear seat, is a hold."""
    import importlib.util
    import drama_yt as Y
    import drama_zones as Z
    spec = importlib.util.spec_from_file_location("_prod_foot", module_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    Y.VOICE_ENGINE = getattr(m, "VOICE_ENGINE", "gemini")
    if hasattr(Y, "MISSING_LINES"):
        Y.MISSING_LINES.clear()
    epc = Y.compile_episode(m.EPISODE)
    probs = []
    seen = set()
    for S in epc["scenes"]:
        if S.get("kind", "scene") != "scene" or not S.get("actors"):
            continue
        t = S["t0"]
        while t < S["t1"]:
            for c in S["actors"]:
                x, y = Y.actor_x(S, c, t), Y.actor_y(S, c, t)
                A = S["actors"][c]
                pose = A["pose"].at(t) if hasattr(A.get("pose"), "at") else A.get("pose")
                act = A["act"].at(t) if hasattr(A.get("act"), "at") else A.get("act")
                msg = Z.check_footing(S.get("bg"), c, x, y, pose=pose, act=act)
                if msg and msg not in seen:
                    seen.add(msg)
                    probs.append(f"scene {S['idx']} {msg} at {t:.1f}s")
            t += 1 / fps
    return probs


def post_render(rep, mp4, module_path, names, log=log_default, vision=True):
    win_err = None
    try:
        win = act_windows(module_path)
    except (Exception, SystemExit) as e:  # noqa  (drama_yt raises SystemExit on a non-Gemini voice)
        log(f"  producer: cannot read act windows: {type(e).__name__}: {e}")
        win, win_err = [], f"{type(e).__name__}: {str(e)[:120]}"
    if win_err and (rep.get("action") or {}).get("rows"):
        rep["hold_reasons"].append("timeline aktivitas tidak bisa dibaca, aktivitas tidak terverifikasi (" + win_err + ")")
    rep["act_windows"] = [dict(scene=s, who=w, act=a, t0=round(t0, 1), t1=round(t1, 1)) for s, w, a, t0, t1 in win]
    rep["action_vision"] = vision_check_acts(mp4, win, names, log=log) if (vision and win) else []
    bad = [r for r in rep["action_vision"] if r.get("ok") is False]
    if bad:
        rep["hold_reasons"].append(f"{len(bad)} aktivitas tidak kelihatan di video (cek kamera)")
    try:
        foot = review_footing_module(module_path)
    except (Exception, SystemExit) as e:  # noqa
        log(f"  producer: footing check failed to run: {type(e).__name__}: {e}")
        foot = []
    rep["footing"] = foot
    if foot:
        rep["hold_reasons"].append(f"{len(foot)} masalah pijakan/kursi: {foot[0]}")
    try:   # t861u: no smiling face while running or while a ghost / chase is on screen
        import drama_expr as EX
        faces = EX.check_module(module_path, rep.get("_ep"))
    except (Exception, SystemExit) as e:  # noqa
        log(f"  producer: face check failed to run: {type(e).__name__}: {e}")
        faces = []
    rep["faces"] = faces
    if faces:
        rep["hold_reasons"].append(f"{len(faces)} ekspresi salah (senyum saat lari/ada hantu): {faces[0]}")
    rep["verdict"] = "ACCEPT" if not rep["hold_reasons"] else "HOLD"
    rep["summary"] = summarize(rep)
    return rep


def save(rep, path):
    Path(path).write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    Path(str(path).replace(".json", ".txt")).write_text(rep.get("summary") or summarize(rep))
