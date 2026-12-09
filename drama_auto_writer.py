#!/usr/bin/env python3
"""LLM episode writer for "Bayu Vlog" (Kos Bu Darmi universe).

Builds a prompt from drama_auto/config.json (series notes, premise queue), roster.json (cast bios,
catchphrases), the set list and episodes_log.json (continuity), asks an LLM for a JSON episode and
validates it. Keys: GEMINI_API_KEY(_2/_3) -> GROQ_API_KEY -> OPENROUTER_API_KEY. Keys are never printed."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import drama_rig as R
import drama_satpam as SP  # noqa: E402
import title_pool

ROOT = Path(__file__).resolve().parent
A = ROOT / "drama_auto"
EMOS = ["normal", "happy", "shock", "angry", "sad", "smug", "worried", "talk", "scared", "strain"]
GESTURES = sorted(g for g in R.GESTURES if g not in ("hold_box", "box_offer"))
SFX = ["boing", "sting", "sad_trombone", "ding", "giggle", "gulp", "thump", "crickets", "pop", "creak", "token_beep"]
SETS_DESC = {   # fallback descriptions; the live list comes from drama_auto/world/bible.json places
    "warung": "warung sembako Bu Ningsih", "ruang_tamu": "ruang tamu rumah warga", "jalan": "jalan raya depan gang",
    "pasar": "pasar tradisional", "kampus": "halaman kampus", "kelurahan": "kantor RT/kelurahan", "taman": "taman kota",
    "gedung_tua": "gedung bioskop tua terbengkalai (malam, seram-lucu)",
    "kos_teras": "teras depan Kos Darmi (pintu-pintu kamar, meteran token listrik, bangku panjang)",
    "gudang": "gudang belakang kos (freezer es lilin Pak Karto, rak barang bekas, bohlam) - cocok malam",
    "dapur_kos": "dapur bersama kos (kompor, rice cooker, kulkas bersama 'JANGAN DIAMBIL!', jadwal piket)",
    "kamar_bayu": "kamar kos Bayu = studio vlog (ring light, laptop, poster 'TARGET 1 JUTA SUBSCRIBER')",
    "gang_kos": "gang depan Kos Darmi; di seberangnya Kos Gondo milik Pak Gondo ('WIFI GRATIS*')",
    "pos_ronda": "pos ronda RT 05 (kentongan, papan catur, bangku) - cocok malam",
    "jemuran": "atap kos tempat jemuran baju, tandon air, pemandangan atap kota",
    "warung_kopi": "warung kopi gerobak pinggir jalan sore/malam (kopi, gorengan, es teh, bangku panjang)",
}


def load(name):
    return json.loads((A / name).read_text(encoding="utf-8"))


def _post(url, body, headers, timeout=120):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def llm(system: str, user: str, log=print, rounds: int = 4) -> str:
    """Try every model/key; on overload (503/429/timeouts) wait and retry a few rounds."""
    last = None
    for r in range(rounds):
        try:
            return _llm_once(system, user, log)
        except RuntimeError as e:
            last = e
            log(f"  LLM round {r + 1} failed; retrying in {60 * (r + 1)}s")
            time.sleep(60 * (r + 1))
    raise last


def _llm_once(system: str, user: str, log=print) -> str:
    errs = []
    import drama_keys
    keys = drama_keys.gemini_keys()
    for model in ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-flash-latest", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
        for kv, key in keys:
            try:
                d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          {"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": [{"text": user}]}],
                           "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json",
                                                "maxOutputTokens": 12000}},
                          {"x-goog-api-key": key}, timeout=240)
                txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                log(f"  LLM: {model} via {kv}")
                return txt
            except urllib.error.HTTPError as e:
                errs.append(f"{model}/{kv}: HTTP {e.code}")
                log(f"  LLM {model}/{kv}: HTTP {e.code}")
                if e.code == 404:
                    break         # model does not exist -> next model
                continue          # 429/403/401/503/500 can be per-project; try the next key
            except Exception as e:  # noqa
                errs.append(f"{model}/{kv}: {type(e).__name__}")
                log(f"  LLM {model}/{kv}: {type(e).__name__}")
                continue          # try the next key
    for kv, url, model in (("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
                           ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions", "google/gemini-2.5-flash")):
        key = os.environ.get(kv, "").strip()
        if not key:
            continue
        try:
            d = _post(url, {"model": model, "temperature": 0.95, "response_format": {"type": "json_object"},
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
                      {"Authorization": f"Bearer {key}"})
            log(f"  LLM: {model} via {kv}")
            return d["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            errs.append(f"{model}/{kv}: HTTP {e.code}")
        except Exception as e:  # noqa
            errs.append(f"{model}/{kv}: {type(e).__name__}")
    raise RuntimeError("all LLMs failed: " + "; ".join(errs))


def extract_json(txt: str) -> dict:
    txt = txt.strip()
    txt = re.sub(r"^```(?:json)?|```$", "", txt, flags=re.M).strip()
    i, j = txt.find("{"), txt.rfind("}")
    return json.loads(txt[i:j + 1])


def _places(cfg):
    import drama_world as Wd
    out = {}
    for p in Wd.bible().get("places", []):
        out[p["id"]] = f"{p['name']} - {p['desc']}"
    for k, v in SETS_DESC.items():
        out.setdefault(k, v)
    en = set(cfg.get("sets_enabled", out))
    return {k: v for k, v in out.items() if k in en and k in R_SETS()}


def R_SETS():
    import drama_sets
    import drama_sets_extra  # noqa: F401  (registers extra + world sets)
    return set(drama_sets.SETS)


STEPS_DOC = (
    'Langkah SILENT (tanpa suara/dialog, tidak memakai kuota suara): {"do": "react|walk|run|ghost|caption|wait", "who": "id", '
    '"emo": "...", "gesture": "...", "dur": detik 1-5, "sfx": "...", "to": "left|center|right|off_left|off_right|pintu_geser|pintu_supir" (walk/board; di set gedung_tangga: lantai1|tangga_bawah|tangga_tengah|tangga_atas|lantai2), '
    '"at": "left|center|right" (ghost), "mood": "spooky|cute|shy|angry" (ghost), "reactors": ["id"] (ghost), "text": "teks pendek maks 34 huruf" (caption)}. '
    "react = ekspresi/reaksi karakter; walk = berjalan masuk/keluar/pindah; ghost = Hantu Kenari melayang muncul (lucu, tanpa bicara); "
    "caption = teks lucu di layar; wait = jeda suasana; board = buka pintu angkot, tokoh masuk, pintu tutup, cut ke angkot_dalam; board_card = kartu hitam berisi teks lalu cut ke angkot_dalam (tokoh tidak menghilang); angkot_drift = selip/drift (interior goyang + jalan bengkok, atau angkot miring di eksterior)."
)


def est_seconds(ep: dict) -> float:
    """Rough runtime estimate: ~4 s per spoken line + silent steps + cards + fixed parts."""
    t = 2.3 + 5.0 + 3.5 + (3.6 if ep.get("recap") else 0)
    for sc in ep.get("scenes", []):
        t += 2.2 if sc.get("card") else 0
        lines = sc.get("lines") or []
        t += 4.0 * len(lines)
        t += sum(float(x.get("dur", 1.5)) for x in sc.get("steps") or []) + sum(float(x.get("dur", 1.5)) for x in sc.get("intro") or [])
        t += sum(float(x.get("dur", 1.5)) for l in lines for x in l.get("after") or [])
        if not any(l.get("after") for l in lines):
            t += 1.4 * (len(lines) // 3)
        t += 0.8
    return t


def _owner_brief(cfg: dict, ep_num: int) -> str:
    """One-episode owner brief set by Loki: config episode_briefs["epNN"] = {idea, sets, cast, title_idea, notes}."""
    b = (cfg.get("episode_briefs") or {}).get(f"ep{ep_num:02d}")
    if not b:
        return ""
    if isinstance(b, str):
        b = {"idea": b}
    parts = []
    if b.get("idea"):
        parts.append(f"Ide/kejadian: {str(b['idea'])[:800]}")
    if b.get("sets"):
        parts.append("Lokasi syuting WAJIB dipakai (id set): " + ", ".join(map(str, b["sets"]))[:300])
    if b.get("cast"):
        parts.append("Pemeran yang WAJIB tampil (id): " + ", ".join(map(str, b["cast"]))[:300])
    if b.get("title_idea"):
        parts.append(f"Ide judul (boleh diolah, tetap tanpa spoiler): {str(b['title_idea'])[:120]}")
    if b.get("notes"):
        parts.append(f"Catatan: {str(b['notes'])[:600]}")
    return ("PERMINTAAN PEMILIK UNTUK EPISODE INI (prioritas tinggi, tetap patuhi ATURAN SERIAL): " + " | ".join(parts)) if parts else ""


def build_prompt(ep_num: int, premise: str | None, arc_ctx: dict | None = None):
    import drama_auto_number as EN
    import drama_world as Wd
    cfg, roster, log_ = load("config.json"), load("roster.json")["cast"], load("episodes_log.json")
    allowed = set(cfg["main_cast"]) | set(cfg.get("backup_cast_enabled", []))
    cast_txt = "\n".join(
        f"- id={c['id']} | {c['name']} ({c['age']} th) | {c['role']} | {c['bio']} | ciri ucapan: " + " / ".join(c["catchphrases"])
        for c in roster if c["id"] in allowed)
    places = _places(cfg)
    sets_txt = "\n".join(f"- {s}: {d}" for s, d in places.items())
    pub = load("published.json")
    withdrawn = EN.withdrawn_ids(cfg=cfg, pub=pub)
    history = [e for e in log_["episodes"] if e.get("id") not in withdrawn]
    eps = history[-3:]
    public_num = EN.public_eps_number(f"ep{ep_num:02d}", cfg=cfg, pub=pub)
    hist = "\n".join(f"Eps.{EN.public_eps_number(e['id'], cfg=cfg, pub=pub)} \"{e['title']}\": {e['summary']} CLIFFHANGER: {e.get('cliffhanger', '-')}" for e in eps)
    recent_titles = [e.get('title') or '' for e in (eps or [])[-3:]]
    shape_note = ("Pola judul 3 episode terakhir (JANGAN ulang pola yang sama 3 kali): "
                   + ", ".join(f'{t!r} [{title_pool.classify_shape(t)}]' for t in recent_titles if t)
                   + ". Variasikan bentuk judul (pertanyaan, pernyataan, nama tokoh, peristiwa), tetap jujur.")
    facts = sorted({f for e in history[-12:] for f in e.get("facts", [])})
    used_backup = sorted({c for e in history for c in e.get("cast", []) if c in cfg.get("backup_cast_enabled", [])})
    lo, hi = cfg.get("target_lines", [26, 34])
    world = Wd.world_context(set(allowed))
    if arc_ctx:
        a, idx, total, last = arc_ctx["arc"], arc_ctx["index"], arc_ctx["total"], arc_ctx["is_last"]
        beats = a.get("beats", [])
        arc_txt = (f"ARC CERITA: \"{a['title']}\" - {a.get('logline', '')}\n"
                   f"Ini episode {idx} dari {total} untuk arc ini (Eps.{public_num}). RENCANA ARC: " +
                   " || ".join(f"[{i + 1}] {b}" for i, b in enumerate(beats)) +
                   f"\nTULIS HANYA bagian [{idx}]. " +
                   ("INI EPISODE PENUNTAS: selesaikan SEMUA konflik arc, ending hangat dan lucu, JANGAN akhiri dengan cliffhanger; "
                    "boleh teaser ringan untuk cerita baru berbeda di baris akhir." if last else
                    "Akhiri dengan cliffhanger kecil yang menyambung ke bagian berikutnya; JANGAN selesaikan arc."))
        if idx == 1 and ep_num > 2:
            arc_txt += " Karena ini arc BARU, mulai dengan situasi baru (tidak perlu menyambung cliffhanger lama; boleh sebut singkat arc sebelumnya sudah beres)."
        if a.get("ghost"):
            arc_txt += " Arc ini boleh memunculkan Hantu Kenari lewat langkah silent 'ghost'."
    else:
        arc_txt = f"PREMIS EPISODE INI: {premise or 'Bebas, berpusat pada Bayu.'}"
    system = (
        "Kamu penulis naskah serial kartun komedi YouTube berbahasa Indonesia. Tulis naskah ORISINAL, lucu, natural, "
        "dengan dialog sehari-hari yang hidup (bukan bahasa baku/terjemahan). Jangan menjiplak karya/channel lain. "
        "Balas HANYA dengan JSON valid sesuai skema.")
    user = f"""SERIAL: {cfg['series']} (channel {cfg.get('channel_name', '')}). Episode publik ke-{public_num}.
ATURAN SERIAL: {cfg.get('notes_for_writer', '')}
{_owner_brief(cfg, ep_num)}

{world}

PEMERAN (pakai id persis):
{cast_txt}

LATAR yang tersedia (pakai id persis; VARIASIKAN, jangan hanya di kos):
{sets_txt}

EPISODE SEBELUMNYA (kontinuitas, WAJIB nyambung bila masih satu arc; tindak lanjuti cliffhanger terakhir):
{hist}
{shape_note}
FAKTA DUNIA CERITA: {'; '.join(facts[-40:])}
Pemeran cadangan yang sudah pernah muncul: {', '.join(used_backup) or '-'}

{arc_txt}

KETENTUAN:
- Tokoh utama Bayu: dia muncul di setiap scene dialog dan punya dialog terbanyak. Karakter harus ingat kejadian lalu (lihat INGATAN) dan bersikap konsisten.
- Durasi episode 4-7 menit, tapi DIALOG HEMAT: total {lo}-{hi} baris dialog saja (suara mahal). Sisa durasi diisi beberapa adegan SILENT PENDEK (reaksi, jalan, hantu, gag visual) YANG SELALU PUNYA CARD + CAPTION + SFX — jangan ada jeda musik-saja atau hening di pergantian scene.
- Struktur: 2-4 scene dialog + 3-6 scene silent (kind "silent", tiap scene silent 4-8 langkah, TOTAL 8-12 detik, WAJIB "card" seperti "SORE HARINYA..." dan minimal satu langkah caption + sfx) = 6-12 scene. JANGAN membuat satu scene silent/transisi lebih dari 12 detik. Boleh "intro" singkat (maks 8 detik, ada caption) dan "after" singkat (maks 4 detik, ada sfx) setelah baris dialog. Di setiap pindah scene harus ada suara (dialog, sfx, atau kartu caption), bukan musik saja.
- {STEPS_DOC}
- Maksimal {cfg.get('max_cast_per_episode', 5)} karakter BERBICARA per episode, maksimal 3 karakter di layar per scene (lebih dari itu bikin karakter numpuk); maksimal {cfg.get('max_new_backup_per_episode', 2)} pemeran cadangan yang BELUM pernah muncul. Karakter di scene silent boleh siapa saja dari daftar (tanpa bicara).
- BENDA DAN KONTAK: aksi literal perlu benda yang tersedia di set/renderer. Jelaskan pada "action" benda sudah berada di mana atau dari mana dibawa, siapa mendekat, bagian yang disentuh, dan apa reaksinya. Contoh piano: tetapkan letak piano, tampilkan hantu mendekat lalu menekan tuts, dan sinkronkan bunyi dengan tangan di tuts. Bila aset atau animasi kontak belum tersedia, pilih aksi lain yang bisa ditampilkan. Efek suara atau keterangan saja tidak memenuhi aksi.
- KEJELASAN CERITA (dicek otomatis oleh satpam QA): tiap scene menyambung dari scene sebelumnya; kalau pindah tempat WAJIB ada card ("DI GEDUNG TUA...") atau alasan di dialog; scene silent hanya memakai karakter yang ada di scene sebelum/sesudahnya atau yang masuk lewat langkah walk; setiap AKSI yang disebut di dialog/caption harus tampil: air nyembur -> {{"do":"fx","kind":"spray","who":id}}, ketiduran -> {{"do":"fx","kind":"zzz","who":id}}, putar/ganti lagu -> {{"do":"music","track":"dj_funkot_ugal|dj_kazoo_kocak|dj_cicit_bebek|dj_koplo_mabuk|dj_drop_dulu|dj_kendang_kesandung|dj_terompet_goyang","gain":0.9,"label":"judul lucu"}}, lari/dikejar -> {{"do":"run","who":"id","with":[],"direction":"left","distance":1050,"dur":1.8}} di shot wide. Sambung ke latar lain dengan cast yang sama bergerak ke kiri dari sisi kanan lagi, tanpa putar arah. Isi "with" dengan id pelari lain agar mereka bergerak bersamaan dan jaga jarak, HP/live mati -> {{"do":"fx","kind":"phone_dead"}}, penonton naik -> {{"do":"fx","kind":"live_hud","viewers":angka}}, angkot lewat -> {{"do":"fx","kind":"angkot_pass"}} + {{"do":"music","mode":"pass"}}. Taruh langkah itu di "before"/"after" baris yang bersangkutan. Subtitle = persis kalimat yang diucapkan; jangan tulis dialog di caption. SETIAP EFEK SUARA (sfx) HARUS ADA AKSINYA di layar pada saat yang sama: tabrakan/jatuh -> fx shake/punch + reaksi kaget atau duduk jatuh, kendaraan (horn/engine/brake) -> angkot_pass terlihat, HP mati/nyala -> HP di tangan + fx phone_dead, ngorok -> fx zzz, jeritan hantu -> semua kaget, langkah lari -> run, pintu -> ada yang masuk/keluar. Jangan pernah suara tanpa aksi (karakter diam saja = ditolak satpam).
- Setiap baris dialog maksimal 110 karakter, satu kalimat/ucapan pendek yang enak diucapkan. Tulis angka dengan huruf. Tanpa emoji, tanpa tanda kurung.
- Lucu: salah paham, sindiran, running gag, catchphrase, punchline di akhir scene. Bersih, ramah keluarga, tanpa SARA/politik/kekerasan/kata kasar.
- emo salah satu dari: {', '.join(EMOS)}. gesture salah satu dari: {', '.join(GESTURES)}.
- sfx (opsional) salah satu dari: {', '.join(SFX)}.
- AKTIVITAS NYATA (BT-49, dicek bot produser): kalau tokoh sedang MELAKUKAN sesuatu, isi "acts" di scene ({{"nicol": "mancing"}}) atau "act" di baris (berlaku mulai baris itu, "" = berhenti). Pilihan act: mancing, makan, ngopi, nyetir, main_hp, main_game, nyapu, masak. Tokoh yang 'lagi mancing' WAJIB act mancing (joran, lempar kail, pelampung, gulung, dapat ikan), bukan cuma berdiri bengong. Tempat mancing: danau_diamond, pemancingan, sungai_mancing, waduk, sungai. Dalam mobil: mobil_depan / mobil_belakang (sopir act nyetir).
- "dir" = arahan suara singkat (emosi, tempo, volume). Bisikan HANYA bila situasi adegan memang menuntut berbisik (mengendap, takut ketahuan) dan tulis kata "bisik" di dir; baris lain jangan berbisik.
- "enter": true pada baris pertama tokoh yang masuk ke scene di tengah adegan; "exit": true jika tokoh pergi setelah baris itu.
- time: "day" atau "night". card (opsional) = teks transisi pendek seperti "SORE HARINYA..." sebelum scene.
- ANTI-SPOILER: kalau ada hantu, judul/yt_title/thumb_text/recap/hook JANGAN menyebut hantu/kunti/setan atau apa yang terjadi (contoh terlarang: 'Dikejar Hantu'). Buat misterius tapi samar ("SIAPA ITU??", "Penontonnya Nambah Satu??"). Scene 0 (pembuka) dan momen short TIDAK BOLEH memperlihatkan hantu; di pembuka cukup bayangannya: {{"do":"fx","kind":"ghost_shadow","dur":4,"x0":1700,"x1":200,"sfx":"ghost_reveal"}}. Hantu baru muncul utuh di tengah episode.
- {_opener_rule(ep_num)}
- EKSPRESI SESUAI LOGIKA ADEGAN (dicek bot produser, wajah senyum di adegan seram = DITOLAK): lari -> emo "strain" (ngos-ngosan) atau "scared"; ada hantu / adegan seram / tegang -> "scared", "shock" atau "worried", JANGAN "happy"/"smug"/"normal"/"talk". Senyum hanya di momen lucu/senang; kalau di adegan seram ada momen lucu yang memang boleh senyum, tulis "beat": "joke" di baris itu.
- LARI = PINDAH TEMPAT SUNGGUHAN: pakai langkah run (direction + distance >= 900) di shot wide, lalu scene berikutnya di LATAR LAIN dengan "run_continuation": true dan langkah run ke arah yang sama. Dilarang lari di tempat.
- SUARA HATI / LAMUNAN (gaya Tekotok): baris yang hanya dipikirkan tokoh tulis "inner": true (mulut tertutup, subtitle "(dalam hati)"); pakai 1-2 kali per episode untuk lamunan lucu.
- PENAKUT: Udin dan Iqbal sama-sama penakut (gemetar, sembunyi di belakang orang, teriak duluan); Bayu sok berani tapi ikut kabur.
- WARKOP: kalau ngopi di warung_kopi, pemiliknya SELALU Tari (Warkop Mbak Tari) dan Tari ada di cast scene itu.
- KARAKTER KHAS: Mas Suzuki (sopir Angkot Goyang, logat Madura) SELALU memutar lagu ACAK dengan volume MENTOK setiap ada penumpang (langkah music track acak dari dj_*, gain 1.0, label judul lucu); semua harus teriak dan saling salah dengar. Mas Suzuki (sopir Angkot Goyang, logat Madura) dapat cameo atau angkotnya lewat di sebagian besar episode, dengan gag "Ma'! Salah lagu!".
- "recap": satu kalimat ringkas (maks 56 huruf, KAPITAL boleh) tentang apa yang terjadi sebelumnya (kosongkan bila arc baru).
- "short": momen paling lucu 2-5 baris berurutan DALAM SATU scene dialog (untuk dipotong jadi YouTube Shorts ~30 detik): {{"scene": indeks scene (mulai 0, hitung semua scene termasuk silent), "from_line": indeks baris, "to_line": indeks baris, "hook": "teks pancingan maks 34 huruf KAPITAL"}}.
- "memory": 2-4 hal baru yang akan DIINGAT karakter (who + remembers). "relations": perubahan hubungan (a, b, note), boleh kosong. "events": 1-3 kejadian penting untuk catatan dunia.

SKEMA JSON:
{{"title": "judul pendek episode (maks 40 huruf, KAPITAL)",
 "yt_title": "judul YouTube menarik, maks 70 huruf, tanpa nomor episode, POLANYA HARUS BEDA dari 2 judul terakhir (jangan tiga kali beruntun pakai 'Ternyata', 'Gara-Gara', 'UNBOXING', atau diakhiri ?!)",
 "thumb_text": "teks thumbnail maks 22 huruf, KAPITAL, bikin penasaran, jangan mengulang susunan kata yang sama 3 kali beruntun",
 "description": "deskripsi YouTube 2-4 kalimat, bahasa santai",
 "tags": ["8-12 tag"],
 "end_question": "pertanyaan untuk penonton (maks 40 huruf, KAPITAL)",
 "recap": "...", "summary": "ringkasan cerita 2-3 kalimat untuk log kontinuitas",
 "cliffhanger": "cliffhanger/akhir episode 1 kalimat",
 "facts": ["fakta baru penting untuk episode berikutnya"],
 "memory": [{{"who": "id", "remembers": "..."}}], "relations": [{{"a": "id", "b": "id", "note": "..."}}], "events": ["..."],
 "short": {{"scene": 0, "from_line": 0, "to_line": 2, "hook": "..."}},
 "scenes": [
  {{"set": "id latar", "time": "day", "card": "", "cast": ["bayu", "..."], "intro": [langkah silent opsional],
    "lines": [{{"who": "bayu", "text": "...", "emo": "happy", "gesture": "phone_r", "dir": "...", "sfx": "", "enter": false, "exit": false, "after": [langkah silent opsional]}}]}},
  {{"kind": "silent", "set": "id latar", "time": "night", "mood": "fun|spooky", "card": "SEMENTARA ITU...", "cast": ["id", "..."], "steps": [langkah silent], "lines": []}}
 ]}}
"""
    return system, user


def _opener_rule(ep_num):
    try:
        import drama_openers as OP
        return OP.prompt_rule(ep_num)
    except Exception:  # noqa
        return "PEMBUKA BAYU: kalimat pertama Bayu harus beda tiap episode, jangan 'penonton... rekor baru'."


def validate(ep: dict, min_est: float = 230.0) -> list[str]:
    import drama_auto_stage as ST
    cfg, roster = load("config.json"), {c["id"] for c in load("roster.json")["cast"]}
    allowed = (set(cfg["main_cast"]) | set(cfg.get("backup_cast_enabled", []))) & roster & set(R.CAST)
    sets = set(_places(cfg))
    errs = []
    for k in ("title", "yt_title", "thumb_text", "description", "summary", "scenes"):
        if not ep.get(k):
            errs.append(f"missing {k}")
    scenes = ep.get("scenes") or []
    dscenes = [s for s in scenes if s.get("kind") != "silent"]
    sscenes = [s for s in scenes if s.get("kind") == "silent"]
    if not 2 <= len(dscenes) <= 4:
        errs.append(f"need 2-4 dialog scenes, got {len(dscenes)}")
    if not 5 <= len(scenes) <= 12:
        errs.append(f"need 5-12 scenes in total, got {len(scenes)}")
    if len(sscenes) < 2:
        errs.append("need at least 2 short silent scenes (kind: silent, 8-12s, with a card/caption)")
    cast, n, nb = set(), 0, {}
    lo, hi = cfg.get("target_lines", [26, 34])
    for si, sc in enumerate(scenes):
        if sc.get("set") not in sets:
            errs.append(f"scene {si}: unknown set {sc.get('set')}")
        if sc.get("kind") == "silent":
            steps = sc.get("steps") or []
            if len(steps) < 3:
                errs.append(f"scene {si}: silent scene needs at least 3 steps")
            sdur = sum(float(x.get("dur", 1.5)) for x in steps if isinstance(x, dict))
            if sdur > 12.5:
                errs.append(f"scene {si}: silent scene too long ({sdur:.0f}s); cap at 8-12s and add a caption card")
            if not (sc.get("card") or "").strip() and not any(isinstance(x, dict) and x.get("do") == "caption" and x.get("text") for x in steps):
                errs.append(f"scene {si}: silent scene needs a card or caption so the transition is readable")
            continue
        lines = sc.get("lines") or []
        if not lines:
            errs.append(f"scene {si}: no lines")
        who = {l.get("who") for l in lines}
        if len(who | set(sc.get("cast", []))) > 3:
            errs.append(f"scene {si}: more than 3 characters on screen (max 3; split the scene)")
        if "bayu" not in who:
            errs.append(f"scene {si}: Bayu must appear")
        for li, l in enumerate(lines):
            w = l.get("who")
            if w not in allowed:
                errs.append(f"scene {si} line {li}: unknown character {w}")
            t = (l.get("text") or "").strip()
            if not t or len(t) > 130:
                errs.append(f"scene {si} line {li}: text empty or too long ({len(t)})")
            if re.search(r"[()\[\]*_#]|\d", t):
                errs.append(f"scene {si} line {li}: digits/brackets not allowed: {t[:40]}")
            cast.add(w)
            nb[w] = nb.get(w, 0) + 1
            n += 1
    if not lo - 4 <= n <= hi + 6:
        errs.append(f"need {lo}-{hi} dialogue lines, got {n}")
    if len(cast) > cfg.get("max_cast_per_episode", 5) + 1:
        errs.append(f"too many speaking characters: {sorted(cast)}")
    if nb and max(nb, key=nb.get) != "bayu":
        errs.append("Bayu must have the most lines")
    try:   # satpam reviewer rules: every described action is staged; continuity; no unexplained extras
        import drama_satpam as SP
        names = {c["id"]: c["name"] for c in load("roster.json")["cast"]}
        errs += SP.check_script(ep, names)
    except Exception as e:  # noqa
        errs.append(f"satpam check error: {type(e).__name__}")
    try:   # t859u: Bayu's opener changes every episode (no 'penonton... rekor baru' formula)
        import drama_openers as OP
        errs += OP.problems(OP.first_bayu_line(ep), OP.recent_openers(4, before=ep.get("id")))
    except Exception:  # noqa
        pass
    try:
        probe = sanitize(json.loads(json.dumps(ep)))
        est = est_seconds(probe)
        if est < min_est:
            errs.append(f"episode too short (~{est:.0f}s); add more short 8-12s silent scenes with cards (target ~4-7 min), do not lengthen a single silent scene past 12s")
        elif est > 500:
            errs.append(f"episode too long (~{est:.0f}s); trim silent steps (each silent scene max 12s)")
    except Exception as e:  # noqa
        errs.append(f"structure error: {type(e).__name__}: {e}")
    return errs


def sanitize(ep: dict) -> dict:
    import drama_auto_stage as ST
    gestures = set(R.GESTURES)
    for sc in ep["scenes"]:
        sc["time"] = "night" if sc.get("time") == "night" else "day"
        sc.setdefault("lines", [])
        sc["card"] = (sc.get("card") or "").strip()[:60]
        for l in sc["lines"]:
            l["text"] = re.sub(r"\s+", " ", l["text"]).strip()
            if l.get("emo") not in EMOS:
                l["emo"] = "talk"
            if l.get("gesture") not in GESTURES:
                l["gesture"] = {"angry": "point_r", "shock": "shock", "sad": "clasp", "worried": "scratch_r",
                                "happy": "both_out", "smug": "akimbo"}.get(l["emo"], "explain")
            if l["gesture"].startswith("cup_") and l.get("who") != "karto":
                l["gesture"] = {"cup_explain": "explain", "cup_shrug": "shrug", "cup_low": "idle"}[l["gesture"]]
            if l["gesture"] == "sip" and l.get("who") not in ("karto", "darmi"):
                l["gesture"] = "think_r"
            if l.get("sfx") not in SFX:
                l["sfx"] = ""
            l["dir"] = (l.get("dir") or "").strip()[:160]
            if "act" in l:   # BT-49: activity animation (see drama_acts.ACTS)
                import drama_acts as _ACT
                if l["act"] not in _ACT.ACTS and l["act"] != "":
                    l.pop("act")
        if isinstance(sc.get("acts"), dict):
            import drama_acts as _ACT
            sc["acts"] = {k: v for k, v in sc["acts"].items() if v in _ACT.ACTS}
            if not sc["acts"]:
                sc.pop("acts")
        spoken = [l["who"] for l in sc["lines"]]
        extra = [c for c in (sc.get("cast") or []) if c in R.CAST]
        if sc.get("kind") == "silent":
            sc["mood"] = "spooky" if sc.get("mood") == "spooky" else "fun"
            stepw = [x.get("who") for x in sc.get("steps") or [] if isinstance(x, dict)]
            reac = [r for x in sc.get("steps") or [] if isinstance(x, dict) for r in (x.get("reactors") or [])]
            ids = [c for c in dict.fromkeys(extra + stepw + reac) if c in R.CAST][:3]
            sc["cast"] = ids or ["bayu"]
            ST.prepare_silent_scene(sc, EMOS, gestures)
        else:
            sc["cast"] = list(dict.fromkeys(spoken + extra))[:3]
            sc["intro"] = ST.sanitize_steps(sc.get("intro"), set(sc["cast"]), EMOS, gestures, max_total=8.0)
            for l in sc["lines"]:
                l["after"] = ST.sanitize_steps(l.get("after"), set(sc["cast"]), EMOS, gestures, max_total=4.0)
                if not l["after"]:
                    l.pop("after", None)
                if l.get("before"):
                    l["before"] = ST.sanitize_steps(l.get("before"), set(sc["cast"]), EMOS, gestures, max_total=6.0)
                    if not l["before"]:
                        l.pop("before", None)
            if not sc["intro"]:
                sc.pop("intro", None)
    ep["title"] = ep["title"].upper()[:44]
    ep["thumb_text"] = ep["thumb_text"].upper()[:26]
    ep["end_question"] = (ep.get("end_question") or "MENURUT KAMU GIMANA?").upper()[:44]
    ep["recap"] = (ep.get("recap") or "").strip()[:60]
    sh = ep.get("short") or {}
    ok = (isinstance(sh, dict) and isinstance(sh.get("scene"), int) and 0 <= sh["scene"] < len(ep["scenes"])
          and ep["scenes"][sh["scene"]].get("kind") != "silent")
    if ok:
        n = len(ep["scenes"][sh["scene"]]["lines"])
        a, b = int(sh.get("from_line", 0)), int(sh.get("to_line", 0))
        ok = 0 <= a <= b < n and b - a <= 6
    ep["short"] = dict(scene=sh["scene"], from_line=a, to_line=b, hook=str(sh.get("hook", ""))[:34].upper()) if ok else None
    for k in ("memory", "relations", "events"):
        if not isinstance(ep.get(k), list):
            ep[k] = []
    try:
        log_ = load("episodes_log.json") or {}
        recent = [str(e.get("title") or "") for e in (log_.get("episodes") or [])[-6:] if isinstance(e, dict)]
    except Exception:
        recent = []
    ep["yt_title"] = title_pool.diversify_drama_title(str(ep.get("yt_title") or ep.get("title") or ""), recent)[:70]
    SP.despoil(ep)
    return ep


def write_episode(ep_num: int, premise: str | None, log=print, attempts=4, arc_ctx: dict | None = None) -> dict:
    system, user = build_prompt(ep_num, premise, arc_ctx)
    fb = ""
    for a in range(attempts):
        txt = llm(system, user + fb, log)
        try:
            ep = extract_json(txt)
        except Exception as e:  # noqa
            fb = f"\n\nPERCOBAAN SEBELUMNYA BUKAN JSON VALID ({type(e).__name__}). Balas JSON saja."
            continue
        errs = validate(ep, 250.0 if a < 2 else 215.0)   # relax the length floor on late attempts rather than fail
        if not errs:
            return sanitize(ep)
        log(f"  attempt {a + 1}: {len(errs)} problems: {errs[:5]}")
        fb = "\n\nPERBAIKI MASALAH INI dari percobaan sebelumnya: " + "; ".join(errs[:12])
        time.sleep(3)
    raise RuntimeError("could not get a valid script")


if __name__ == "__main__":
    import sys
    ep = write_episode(int(sys.argv[1]) if len(sys.argv) > 1 else 3, None)
    print(json.dumps(ep, indent=2, ensure_ascii=False))
