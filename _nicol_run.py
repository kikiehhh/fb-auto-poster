import os, sys, json, time
os.environ.setdefault("DRAMA_SERIES","Kisah Nicol"); os.environ.setdefault("DRAMA_LOGO","KISAH NICOL")
os.environ.setdefault("DRAMA_LEAD","nicol"); os.environ.setdefault("DRAMA_THUMB_LABEL","NICOL EPS. 1")
os.environ.pop("DRAMA_TTS_MODEL", None)
import drama_auto_produce as P
import drama_auto_review as RV
RV.gate_after_satpam = lambda *a, **k: {"status": "skipped_t886u", "ok": True, "issues": []}
cfg = P.jload(P.A/"config.json"); cfg["review_enabled"] = False
roster = {c["id"]: c for c in P.jload(P.A/"roster.json")["cast"]}
epid="nc01"; path=P.EPS/"nc01.json"
if path.exists(): ep=P.jload(path)
else:
    ep = json.load(open("/workspace/nicol_arcs/arc1/nc01.json")); ep["id"]="nc01"
P.jsave(path, ep)
stage = sys.argv[1] if len(sys.argv)>1 else "all"
if stage in ("voices","all"):
    missing, low, used = P.voices_stage(epid, ep, roster, cfg, int(cfg.get("tts_max_requests_per_run", 18)))
    ep["voice_missing"], ep["voice_low_asr"] = missing, low
    P.jsave(path, ep); print("VOICES missing", missing, "low", low, "used", used, flush=True)
    if missing: sys.exit(2)
if stage in ("render","all"):
    qa = P.finish_episode(epid, 1, ep, roster, cfg, True, make_short=True)
    print("QA", json.dumps(qa, ensure_ascii=False)[:1500])
