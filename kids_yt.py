#!/usr/bin/env python3
"""Kids Family daily pipeline: one long compilation (12-14.5 min, 16:9) and one
Short (<60 s, 9:16) of ORIGINAL kids songs, uploaded to the kids channel
(@kidsfamilyinc) with selfDeclaredMadeForKids=FALSE (owner decision 3 Dec 2026: general/family audience, no longer 'made for kids').

Never touches the Rahasia Dunia token (YT_REFRESH_TOKEN) or its schedule: it
only reads YT_KIDS_REFRESH_TOKEN.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import human_outro
import kids_audio as ka
import kids_video2 as kv
import kids_global as kg
import title_pool
try:
    import yt_guard
except Exception:  # noqa: BLE001  guard must never break uploads
    yt_guard = None
from kids_songs import SONGS
from kids_songs_en import SONGS_EN

BASE = Path(__file__).resolve().parent
STATE = BASE / "kids_posted.json"
WITA = timezone(timedelta(hours=8))
LONG_MIN, LONG_TARGET, LONG_MAX = 720.0, 735.0, 890.0   # YouTube: unverified channels <= 15:00
SHORT_MAX = 57.0
LIB = {"id": SONGS, "en": SONGS_EN}
TXT = {
    "id": {
        "greet_sing": ["Halo halo teman teman", "Mari bernyanyi bersama", "Loki Naila dan Syssi", "Ayo kita mulai"],
        "bye_sing": ["Terima kasih teman teman", "Sudah bernyanyi bersama", "Sampai jumpa besok lagi", "Dadah dadah semua"],
        "greet_card": "Halo teman teman! Ayo bernyanyi!", "bye_card": "Terima kasih! Sampai jumpa besok!",
        "subtitle": "Lagu baru Kids Family", "follow": "Ikuti Kids Family ya!",
    },
    "en": {
        "greet_sing": ["Hello hello all my friends", "Come and sing a song with us", "Loki Naila and Syssi", "Here we go let's start"],
        "bye_sing": ["Thank you thank you all my friends", "For singing songs with us today", "See you again tomorrow", "Bye bye bye for now"],
        "greet_card": "Hello friends! Let's sing!", "bye_card": "Thank you! See you tomorrow!",
        "subtitle": "A new Kids Family song", "follow": "Follow Kids Family!",
    },
}
CHANNEL_TAGS = {
    "id": ["lagu anak", "lagu anak indonesia", "lagu sikat gigi anak", "lagu tidur bayi", "lagu belajar angka",
           "lagu anak anak", "kids family", "kartun anak", "lagu anak original", "lagu anak terbaru",
           "lagu anak ceria", "kartun lagu anak", "loki naila syssi", "lagu keluarga"],
    "en": ["nursery rhymes", "kids songs", "toddler songs", "bedtime song", "brush teeth song",
           "songs for kids", "kids family", "cartoon for kids", "original kids songs",
           "preschool songs", "sing along", "loki naila syssi", "family songs"],
}

# Themed playlists, one set per language. Keys are stored in kids_posted.json.
PLAYLIST_DEFS = {
    "id": [
        ("pagi", "Lagu Pagi | Lagu Anak Indonesia | Kids Family",
         "Kumpulan lagu anak untuk pagi hari dari Kids Family. Nyanyi bareng Loki, Naila, dan Syssi. "
         "Lagu anak Indonesia original yang ceria dan aman ditonton seluruh keluarga."),
        ("tidur", "Lagu Tidur Bayi | Lagu Anak Indonesia | Kids Family",
         "Kumpulan lagu tidur bayi dan lagu anak yang lembut dari Kids Family. "
         "Cocok untuk waktu tidur, nyanyi pelan bareng Loki, Naila, dan Syssi. Lagu anak original."),
        ("belajar", "Belajar Angka & Warna | Lagu Anak Indonesia | Kids Family",
         "Lagu belajar angka, warna, huruf, dan bentuk dari Kids Family. "
         "Lagu anak Indonesia original untuk balita dan anak prasekolah."),
        ("kebiasaan", "Kebiasaan Baik | Lagu Sikat Gigi & Cuci Tangan | Kids Family",
         "Lagu sikat gigi anak, cuci tangan, mandi, dan kebiasaan baik lainnya dari Kids Family. "
         "Lagu anak Indonesia original, aman ditonton seluruh keluarga."),
        ("semua", "Semua Lagu Anak Indonesia | Kids Family",
         "Semua lagu anak Indonesia original di channel Kids Family. "
         "Nyanyi bareng Loki, Naila, dan Syssi. Lagu, lirik, dan musik karya Kids Family."),
    ],
    "en": [
        ("morning", "Morning Songs | Nursery Rhymes & Kids Songs | Kids Family",
         "Morning songs and nursery rhymes from Kids Family. Sing along with Loki, Naila, and Syssi. "
         "Original kids songs and toddler songs, family-friendly for everyone."),
        ("bedtime", "Bedtime Songs | Nursery Rhymes & Kids Songs | Kids Family",
         "Gentle bedtime songs and nursery rhymes from Kids Family. "
         "Original kids songs for winding down with Loki, Naila, and Syssi."),
        ("learning", "Learning Numbers & Colors | Kids Songs | Kids Family",
         "Toddler songs about numbers, colors, letters, and shapes from Kids Family. "
         "Original kids songs and nursery rhymes, family-friendly for everyone."),
        ("habits", "Good Habits | Brush Teeth Song & More | Kids Family",
         "Brush teeth songs, wash-hands songs, and other good-habits kids songs from Kids Family. "
         "Original nursery rhymes and toddler songs, family-friendly for everyone."),
        ("all", "All Kids Songs | Nursery Rhymes | Kids Family",
         "All original kids songs and nursery rhymes on the Kids Family channel. "
         "Sing along with Loki, Naila, and Syssi."),
    ],
}

_MORNING = ("pagi", "morning", "sunrise", "good morning", "hello hello", "halo halo", "bangun")
_BED = ("tidur", "bedtime", "bulan", "moon", "bintang", "stars", "selamat tidur", "nyenyak", "lullaby")
_LEARN = ("warna", "angka", "hitung", "counting", "rainbow", "huruf", "abc", "bentuk", "shape",
          "opposites", "lawan", "belajar", "letters", "weather", "cuaca", "musim", "seasons",
          "kepala", "head to", "body")
_HABIT = ("sikat", "cuci", "mandi", "brush", "wash", "bath", "sabun", "beres", "tidy",
          "dokter", "doctor", "berbagi", "sharing", "please and thank", "kata ajaib",
          "rajin", "helping", "gentle hands", "snack", "sayur", "veggies")


def _song_blob(song: dict) -> str:
    return " ".join([song.get("id", ""), song.get("title", ""), song.get("theme", "")]).lower()


def playlist_keys_for(songs: list[dict], lang: str) -> list[str]:
    keys = {"semua" if lang == "id" else "all"}
    for s in songs:
        blob = _song_blob(s)
        theme = (s.get("theme") or "").lower()
        if theme == "sunrise" or any(w in blob for w in _MORNING):
            keys.add("pagi" if lang == "id" else "morning")
        if theme == "night" or any(w in blob for w in _BED):
            keys.add("tidur" if lang == "id" else "bedtime")
        if theme == "rainbow" or any(w in blob for w in _LEARN):
            keys.add("belajar" if lang == "id" else "learning")
        if theme == "bubbles" or any(w in blob for w in _HABIT):
            keys.add("kebiasaan" if lang == "id" else "habits")
    order = [k for k, *_ in PLAYLIST_DEFS[lang]]
    return [k for k in order if k in keys]


def extra_tags_for(songs: list[dict], lang: str) -> list[str]:
    """Per-video tags drawn from the actual songs, capped later at 25."""
    tags: list[str] = []
    keys = set(playlist_keys_for(songs, lang))
    if lang == "id":
        if "pagi" in keys:
            tags += ["lagu pagi anak", "lagu anak pagi hari"]
        if "tidur" in keys:
            tags += ["lagu tidur bayi", "lagu tidur anak", "lagu anak sebelum tidur"]
        if "belajar" in keys:
            tags += ["lagu belajar angka", "lagu warna anak", "lagu anak belajar"]
        if "kebiasaan" in keys:
            tags += ["lagu sikat gigi anak", "lagu cuci tangan", "lagu anak kebiasaan baik"]
    else:
        if "morning" in keys:
            tags += ["morning songs", "good morning song"]
        if "bedtime" in keys:
            tags += ["bedtime song", "bedtime songs", "lullaby for kids"]
        if "learning" in keys:
            tags += ["learning songs", "colors song", "counting songs"]
        if "habits" in keys:
            tags += ["brush teeth song", "washing hands song"]
    return tags


def log(msg: str) -> None:
    print(f"[kids] {msg}", flush=True)


# --------------------------------------------------------------------- state

def load_state() -> dict:
    if STATE.is_file():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"long_cursor": 0, "short_cursor": 6, "days": {}}


def cur_key(kind: str, lang: str) -> str:
    return f"{kind}_cursor" + ("" if lang == "id" else f"_{lang}")


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def song_at(n: int, lang: str = "id") -> tuple[dict, int]:
    lib = LIB[lang]
    return lib[n % len(lib)], n // len(lib)


# ------------------------------------------------------------------- YouTube

def _creds() -> dict:
    sec = BASE / "secrets"
    cid = (os.environ.get("YT_CLIENT_ID") or "").strip()
    csec = (os.environ.get("YT_CLIENT_SECRET") or "").strip()
    rt = (os.environ.get("YT_KIDS_REFRESH_TOKEN") or "").strip()
    if not (cid and csec) and (sec / "yt_client.json").is_file():
        c = json.loads((sec / "yt_client.json").read_text())
        c = c.get("web") or c
        cid, csec = c["client_id"], c["client_secret"]
    if not rt and (sec / "yt_kids_token.json").is_file():
        rt = json.loads((sec / "yt_kids_token.json").read_text()).get("refresh_token", "")
    if not (cid and csec and rt):
        raise RuntimeError("Kredensial YouTube Kids belum lengkap (YT_CLIENT_ID/SECRET + YT_KIDS_REFRESH_TOKEN).")
    return {"client_id": cid, "client_secret": csec, "refresh_token": rt}


def _http(req: urllib.request.Request, timeout: int = 120) -> tuple[int, bytes, dict]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def access_token() -> str:
    c = _creds()
    data = urllib.parse.urlencode({**c, "grant_type": "refresh_token"}).encode()
    code, body, _ = _http(urllib.request.Request("https://oauth2.googleapis.com/token", data=data))
    j = json.loads(body or b"{}")
    if code != 200 or not j.get("access_token"):
        raise RuntimeError(f"Refresh token kids gagal: {j.get('error')} {j.get('error_description', '')}")
    return j["access_token"]


def channel_check(tok: str) -> dict:
    req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                                 headers={"Authorization": f"Bearer {tok}"})
    code, body, _ = _http(req)
    items = json.loads(body or b"{}").get("items") or []
    if not items:
        raise RuntimeError("Tidak ada channel di token kids.")
    it = items[0]
    return {"id": it["id"], "title": it["snippet"]["title"], "handle": it["snippet"].get("customUrl")}


def upload(path: Path, title: str, desc: str, tags: list[str], tok: str, privacy: str = "public", lang: str = "id",
           localizations: dict | None = None, publish_at: str | None = None) -> dict:
    """publish_at: RFC3339 UTC. Scheduled uploads go private until then, YouTube flips them to public."""
    size = path.stat().st_size
    pre = None
    if yt_guard is not None:
        try:
            kind = "short" if "#shorts" in title.lower() else "long"
            pre = yt_guard.preflight("kids", kind, path, title, desc, tags, token=tok, seed=f"{lang}:{title}")
            for note in pre.changed + pre.reasons:
                log(f"guard: {note}")
            if not pre.ok:
                raise RuntimeError("Guard: " + "; ".join(pre.reasons))
            title, desc, tags = pre.title, pre.description, pre.tags
            if not publish_at:
                yt_guard.jitter_sleep()
            if localizations and pre.changed and any("judul" in c for c in pre.changed):
                localizations = {k: v for k, v in localizations.items()}  # localized titles stay as built
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001  fail open
            log(f"guard error ignored: {type(exc).__name__}")
            pre = None
    # (containsSyntheticMedia, localizations): drop optional parts one at a time if the API rejects them.
    attempts = [(True, True), (False, True), (False, False)] if localizations else [(True, False), (False, False)]
    for synthetic, with_loc in attempts:
        meta = {
            "snippet": {"title": title[:100], "description": desc[:4900], "tags": tags[:25], "categoryId": "10",
                        "defaultLanguage": lang, "defaultAudioLanguage": lang},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "embeddable": True},
        }
        if publish_at:
            meta["status"]["privacyStatus"] = "private"
            meta["status"]["publishAt"] = publish_at
        parts = "snippet,status"
        if with_loc and localizations:
            meta["localizations"] = localizations
            parts += ",localizations"
        if synthetic:
            meta["status"]["containsSyntheticMedia"] = True
        req = urllib.request.Request(
            f"https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part={parts}",
            data=json.dumps(meta).encode(), method="POST",
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                     "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
        code, body, hdr = _http(req)
        if code == 400 and (synthetic or with_loc):
            log(f"init 400 (synthetic={synthetic}, localizations={with_loc}), retry with fewer options: {body[:200]!r}")
            continue
        if code != 200:
            raise RuntimeError(f"Init upload gagal HTTP {code}: {body[:300]!r}")
        loc = {k.lower(): v for k, v in hdr.items()}["location"]
        break
    last = None
    for attempt in range(3):
        with open(path, "rb") as fh:
            put = urllib.request.Request(loc, data=fh, method="PUT",
                                         headers={"Content-Length": str(size), "Content-Type": "video/mp4"})
            code, body, _ = _http(put, timeout=3600)
        if code in (200, 201):
            j = json.loads(body)
            if pre is not None:
                try:
                    yt_guard.record(pre, j["id"], f"https://www.youtube.com/watch?v={j['id']}")
                except Exception as exc:  # noqa: BLE001
                    log(f"guard record failed: {type(exc).__name__}")
            return {"id": j["id"], "url": f"https://www.youtube.com/watch?v={j['id']}", "synthetic": synthetic, "localized": bool(localizations) and with_loc}
        last = (code, body[:300])
        log(f"PUT attempt {attempt + 1} failed: {last}")
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Upload gagal: {last}")


def video_status(tok: str, vid: str) -> dict:
    req = urllib.request.Request(
        f"https://www.googleapis.com/youtube/v3/videos?part=status,contentDetails,snippet&id={vid}",
        headers={"Authorization": f"Bearer {tok}"})
    code, body, _ = _http(req)
    items = json.loads(body or b"{}").get("items") or []
    if not items:
        return {}
    it = items[0]
    return {"privacy": it["status"].get("privacyStatus"), "madeForKids": it["status"].get("madeForKids"),
            "selfDeclared": it["status"].get("selfDeclaredMadeForKids"), "upload": it["status"].get("uploadStatus"),
            "rejection": it["status"].get("rejectionReason"), "duration": it["contentDetails"].get("duration"),
            "title": it["snippet"].get("title")}


# -------------------------------------------------------------------- build

def mmss(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def pick_long(cursor: int, forced: list[str] | None, lang: str) -> list[tuple[dict, int, int]]:
    greet_arr = ka.arrangement_for(f"greet-{lang}", 0, theme="sunrise")
    total = 2 * ka.build_chant(TXT[lang]["greet_sing"], lang, key=f"greet-{lang}", arr=greet_arr).get("dur")
    out, n = [], cursor
    prev = greet_arr
    if forced:
        byid = {s["id"]: s for s in LIB[lang]}
        return [(byid[i], 0, cursor + k) for k, i in enumerate(forced)]
    while total < LONG_TARGET:
        s, c = song_at(n, lang)
        arr = ka.arrangement_for(s["id"], c, prev=prev, theme=s.get("theme"))
        d = ka.song_duration(s, c, "long", arr)
        if total + d > LONG_MAX:
            if total >= LONG_MIN:
                break
            n += 1
            continue
        out.append((s, c, n))
        total += d
        prev = arr
        n += 1
        if len(out) > 14:
            break
    return out


def pick_short(cursor: int, forced: list[str] | None, lang: str) -> list[tuple[dict, int, int]]:
    lib = LIB[lang]
    if forced:
        return [({x["id"]: x for x in lib}[forced[0]], 0, cursor)]
    for k in range(len(lib) * 2):
        s, c = song_at(cursor + k, lang)
        if ka.song_duration(s, c, "short") <= SHORT_MAX:
            return [(s, c, cursor + k)]
    raise RuntimeError("No song fits under 57 seconds.")


def assemble(kind: str, picks: list[tuple[dict, int, int]], out_dir: Path, lang: str, max_seconds: float | None = None) -> dict:
    """Render audio+video for a kind. Returns dict(path, duration, segments, stats)."""
    work = out_dir / f"work_{kind}_{lang}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    long = kind == "long"
    T = TXT[lang]
    segments, offsets = [], []
    all_plans = []
    plans = []
    t = 0.0
    prev_arr = None
    if long:
        g_arr = ka.arrangement_for(f"greet-{lang}", 0, theme="sunrise")
        g = ka.build_chant(T["greet_sing"], lang, key=f"greet-{lang}", arr=g_arr, theme="sunrise")
        segments.append({"type": "song", "card": False, "t0": 0.0, "theme": "sunrise", "plan": g, "title": None,
                         "action": "wave", "dur": g["dur"]})
        all_plans.append((g, 0.0))
        t = g["dur"]
        prev_arr = g_arr
        log(f"arr greet: {g_arr['label']}")
    for s, c, _ in picks:
        arr = ka.arrangement_for(s["id"], c, prev=prev_arr, theme=s.get("theme"))
        p = ka.build_plan(s, c, kind, arr=arr)
        plans.append(p)
        offsets.append(t)
        segments.append({"type": "song", "t0": t, "theme": s["theme"], "plan": p, "title": s["title"],
                         "subtitle": T["subtitle"], "outro_text": T["follow"] if not long else None, "dur": p["dur"],
                         "action": s.get("action")})
        all_plans.append((p, t))
        t += p["dur"]
        prev_arr = arr
        log(f"arr {s['id']}: {arr['label']}")
    if long:
        b_arr = ka.arrangement_for(f"bye-{lang}", 0, prev=prev_arr, theme="meadow")
        b = ka.build_chant(T["bye_sing"], lang, root=59, bpm=96, key=f"bye-{lang}", arr=b_arr, theme="meadow")
        segments.append({"type": "song", "card": False, "t0": t, "theme": "meadow", "plan": b, "title": None,
                         "action": "wave", "dur": b["dur"]})
        all_plans.append((b, t))
        total = t + b["dur"]
        log(f"arr bye: {b_arr['label']}")
    else:
        total = t
    log(f"{kind}/{lang}: {len(plans)} songs, total {total:.1f}s ({mmss(total)})")
    if max_seconds is None:
        if long and not (LONG_MIN - 1 <= total < 900):
            raise RuntimeError(f"Long video duration out of range: {total:.1f}s")
        if not long and total >= 59:
            raise RuntimeError(f"Short too long: {total:.1f}s")
    else:
        total = min(total, max_seconds)

    n = int((total + 3.0) * ka.SR)
    inst = np.zeros(n)
    for p, off in all_plans:
        if off >= total:
            continue
        x = ka.render_instrumental(p, melody_gain=0.12)
        i = int(off * ka.SR)
        m = min(len(x), n - i)
        inst[i:i + m] += x[:m]
    sung = True
    stats = {}
    try:
        keep = [(p, o) for p, o in all_plans if o < total]
        voc, stats = ka.render_vocals([p for p, _ in keep], [o for _, o in keep], total + 2.0, work, progress=log)
        voc_dry = voc
        voc = ka.vocal_fx(voc, work)
    except Exception as exc:  # karaoke fallback: instrumental + big lyrics
        log(f"WARN singing failed ({type(exc).__name__}: {exc}); falling back to karaoke-only audio")
        voc = voc_dry = np.zeros(n)
        sung = False
    L = min(len(inst), len(voc))
    mix = np.tanh(1.05 * (voc[:L] * (1.0 if sung else 0) + 0.45 * inst[:L]))
    wav = work / "mix.wav"
    ka.write_wav(wav, mix)
    fps = 24
    hop = ka.SR // fps
    e = ka._env(np.pad(voc_dry, (0, hop)), hop)
    e = np.convolve(e, np.ones(3) / 3, mode="same")
    ref = np.percentile(e[e > 1e-4], 90) if (e > 1e-4).any() else 1.0
    env = np.clip(e / (ref + 1e-9), 0, 1)
    if not sung:
        env = np.full(len(env), 0.5)
    W, H = (1280, 720) if long else (720, 1280)
    out = out_dir / f"kids_{kind}_{lang}.mp4"
    t0 = time.time()
    kv.render_video(W, H, fps, lang, segments, total, env, wav, out, progress=log)
    log(f"{kind}/{lang}: encoded in {time.time() - t0:.0f}s -> {out} ({out.stat().st_size / 1e6:.1f} MB)")
    if long:
        # After the bye chant: owner's real handheld outro. Never on Shorts.
        reserved = human_outro.reserved_seconds(BASE)
        if total + reserved >= 15 * 60 - 0.4:
            raise RuntimeError(f"Long video {total:.1f}s leaves no room for the human outro")
        human_outro.append_outro(out, out, base=BASE)
        total = human_outro.duration(out)
        log(f"{kind}/{lang}: human outro appended, now {total:.1f}s")
    thumb = None
    if long:
        thumb = out_dir / f"kids_{kind}_{lang}_thumb.jpg"
        kv.make_thumbnail(picks[0][0]["theme"], picks[0][0]["title"], lang, thumb,
                          layout=title_pool.choose_layout(f"{lang}:{picks[0][0]['title']}", n=3))
    return {"path": out, "duration": total, "segments": segments, "stats": stats, "sung": sung, "thumb": thumb}


CREDIT = "Vocal: Chiaki (DiffSinger voicebank, https://chiaki.ch)"


def _recent_kids_long_titles(lang: str) -> list[str]:
    st = load_state()
    recs = []
    days = st.get("days") or {}
    for day in sorted(days):
        row = days[day] if isinstance(days[day], dict) else {}
        key = "long" if lang == "id" else "long_en"
        item = row.get(key) or {}
        if isinstance(item, dict) and item.get("title"):
            recs.append({"title": item["title"]})
    return title_pool.recent_from_records(recs, key="title")


def _long_title(picks, lang: str) -> str:
    """Honest title under 100 chars, rotating the shape so it is not always 'X | Y | Kids Family'."""
    songs = [s for s, _, _ in picks]
    titles = [s["title"] for s in songs]
    keys = set(playlist_keys_for(songs, lang))
    named = []
    if lang == "id":
        hooks = []
        if "kebiasaan" in keys and any("sikat" in _song_blob(s) or "brush" in _song_blob(s) for s in songs):
            hooks.append("Lagu Sikat Gigi Anak")
        if "tidur" in keys:
            hooks.append("Lagu Tidur Bayi")
        if "belajar" in keys:
            hooks.append("Lagu Belajar Angka")
        named = [t for t in titles if t.lower() not in {h.lower() for h in hooks}][:2]
        mid = ", ".join((hooks + named)[:3]) or "Lagu Anak Ceria"
        lead = hooks[0] if hooks else (named[0] if named else "Lagu Anak")
        variants = [
            {"title": f"Lagu Anak Indonesia | {mid} | Kids Family", "shape": "pipe"},
            {"title": f"Nyanyi Bareng Loki, Naila, dan Syssi: {mid}", "shape": "nyanyi"},
            {"title": f"Kumpulan Lagu Anak Ceria: {mid}", "shape": "kumpulan"},
            {"title": f"{lead} dan lagu anak lainnya — Kids Family", "shape": "plain"},
        ]
    else:
        hooks = []
        if "habits" in keys and any("brush" in _song_blob(s) or "sikat" in _song_blob(s) for s in songs):
            hooks.append("Brush Teeth Song")
        if "bedtime" in keys:
            hooks.append("Bedtime Song")
        if "learning" in keys:
            hooks.append("Toddler Songs")
        named = [t for t in titles if t.lower() not in {h.lower() for h in hooks}][:2]
        mid = ", ".join((hooks + named)[:3]) or "Kids Songs"
        lead = hooks[0] if hooks else (named[0] if named else "Kids Songs")
        variants = [
            {"title": f"Nursery Rhymes & Kids Songs | {mid} | Kids Family", "shape": "pipe"},
            {"title": f"Sing Along with Loki, Naila & Syssi: {mid}", "shape": "nyanyi"},
            {"title": f"Kids Songs for Morning and Bedtime: {mid}", "shape": "kumpulan"},
            {"title": f"{lead} and more toddler songs — Kids Family", "shape": "plain"},
        ]
    # Keep every candidate honest and under 100 chars.
    trimmed = []
    for row in variants:
        title = row["title"]
        if len(title) > 100:
            title = title[:97].rsplit(" ", 1)[0] + "…"
        trimmed.append({"title": title, "shape": row["shape"]})
    seed = f"{lang}:" + ",".join(s["id"] for s in songs)
    return title_pool.choose_title(trimmed, _recent_kids_long_titles(lang), seed=seed)


def song_blurb(song: dict, lang: str) -> str:
    """Real per-song summary (own original lyrics): theme + first chorus lines. Keeps descriptions unique."""
    ch = [str(x).strip() for x in (song.get("chorus") or [])][:2]
    if not ch:
        return ""
    q = " / ".join(ch)
    return (f"Reff \u201c{q}\u201d" if lang == "id" else f"Chorus \u201c{q}\u201d")


def long_meta(picks, res, lang: str) -> tuple[str, str, list[str]]:
    songs = [s for s, _, _ in picks]
    title = _long_title(picks, lang)
    keys = set(playlist_keys_for(songs, lang))
    if lang == "id":
        bits = []
        if "kebiasaan" in keys:
            bits.append("lagu sikat gigi anak" if any("sikat" in _song_blob(x) for x in songs) else "lagu kebiasaan baik")
        if "tidur" in keys:
            bits.append("lagu tidur bayi")
        if "belajar" in keys:
            bits.append("lagu belajar angka dan warna")
        if "pagi" in keys:
            bits.append("lagu pagi")
        hook = ("Kumpulan lagu anak Indonesia ceria: " + ", ".join(bits) + ".") if bits else "Kumpulan lagu anak Indonesia ceria dari Kids Family."
        lines = [
            "Lagu anak Indonesia dari Kids Family. Nyanyi bareng Loki si beruang, Naila si kelinci, dan Syssi si anak ayam!",
            hook, "", "Daftar lagu:",
        ]
    else:
        bits = []
        if "habits" in keys:
            bits.append("a brush teeth song" if any("brush" in _song_blob(x) for x in songs) else "good-habits songs")
        if "bedtime" in keys:
            bits.append("a bedtime song")
        if "learning" in keys:
            bits.append("learning songs")
        if "morning" in keys:
            bits.append("morning songs")
        hook = ("A compilation of original toddler songs, including " + ", ".join(bits) + ".") if bits else "A compilation of original toddler songs and nursery rhymes."
        lines = [
            "Nursery rhymes and kids songs from Kids Family. Sing along with Loki the bear, Naila the bunny, and Syssi the chick!",
            hook, "", "Songs:",
        ]
    for seg in res["segments"]:
        if seg["type"] == "song" and seg.get("title"):
            lines.append(f"{mmss(seg['t0'])} {seg['title']}")
    blurbs = [f"{x['title']}: {song_blurb(x, lang)}" for x in songs[:4] if song_blurb(x, lang)]
    if blurbs:
        lines += ["", ("Cuplikan lirik lagu original kami:" if lang == "id" else "Lyric snippets from our original songs:")] + blurbs
    if lang == "id":
        lines += ["", "Semua lagu, lirik, dan musik di channel ini adalah karya original Kids Family. "
                  "Suara menyanyi dan musik dibuat dengan bantuan komputer/AI, dan tidak memakai lagu orang lain.",
                  CREDIT, "", "Lagu keluarga yang aman ditonton bersama, dari si kecil sampai orang dewasa.", "",
                  " ".join(["#LaguAnak", "#LaguAnakIndonesia", "#KidsFamily"]
                           + (["#LaguSikatGigiAnak"] if "kebiasaan" in keys else [])
                           + (["#LaguTidurBayi"] if "tidur" in keys else [])
                           + (["#LaguBelajarAngka"] if "belajar" in keys else []))]
    else:
        lines += ["", "All songs, lyrics, and music on this channel are original Kids Family works. "
                  "The singing voice and music are made with computer/AI tools and do not use anyone else's songs.",
                  CREDIT, "", "Family-friendly songs for the whole family to enjoy together.", "",
                  " ".join(["#NurseryRhymes", "#KidsSongs", "#ToddlerSongs", "#KidsFamily"]
                           + (["#BedtimeSong"] if "bedtime" in keys else [])
                           + (["#BrushTeethSong"] if "habits" in keys else []))]
    tags = CHANNEL_TAGS[lang] + extra_tags_for(songs, lang)
    # De-dupe, keep order, upload() already slices to 25.
    seen, out = set(), []
    for t in tags:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            out.append(t)
    return title, "\n".join(lines), out


def short_meta(song: dict, lang: str) -> tuple[str, str, list[str]]:
    keys = set(playlist_keys_for([song], lang))
    if lang == "id":
        hook = "Lagu Anak Indonesia"
        if "kebiasaan" in keys and ("sikat" in _song_blob(song) or "brush" in _song_blob(song)):
            hook = "Lagu Sikat Gigi Anak"
        elif "tidur" in keys:
            hook = "Lagu Tidur Bayi"
        elif "belajar" in keys:
            hook = "Lagu Belajar Angka"
        elif "kebiasaan" in keys:
            hook = "Lagu Anak Indonesia"
        title = f"{song['title']} | {hook} #Shorts"
        desc = (f"{song['title']} — lagu anak Indonesia original dari Kids Family. "
                "Nyanyi bareng Loki, Naila, dan Syssi!\n\n"
                f"{song_blurb(song, lang)}\n\n"
                f"{hook}. Lagu, lirik, dan musik original Kids Family (dibuat dengan bantuan komputer/AI).\n{CREDIT}\n"
                "Lagu keluarga yang aman ditonton bersama.\n\n"
                "#Shorts #LaguAnak #LaguAnakIndonesia #KidsFamily #KartunAnak")
    else:
        hook = "Kids Songs"
        if "habits" in keys and "brush" in _song_blob(song):
            hook = "Brush Teeth Song"
        elif "bedtime" in keys:
            hook = "Bedtime Song"
        elif "learning" in keys:
            hook = "Toddler Songs"
        elif "morning" in keys:
            hook = "Kids Songs"
        title = f"{song['title']} | {hook} #Shorts"
        desc = (f"{song['title']} — an original kids song and nursery rhyme from Kids Family. "
                "Sing along with Loki, Naila, and Syssi!\n\n"
                f"{song_blurb(song, lang)}\n\n"
                f"{hook}. Original song, lyrics, and music by Kids Family (made with computer/AI tools).\n{CREDIT}\n"
                "Family-friendly songs for the whole family.\n\n"
                "#Shorts #KidsSongs #NurseryRhymes #ToddlerSongs #KidsFamily")
    if len(title) > 100:
        title = f"{song['title'][:60]} | {hook} #Shorts"
        if len(title) > 100:
            title = title[:100]
    tags = CHANNEL_TAGS[lang] + extra_tags_for([song], lang) + ["shorts"]
    seen, out = set(), []
    for t in tags:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            out.append(t)
    return title, desc, out



def _api_json(method: str, url: str, tok: str, payload: dict | None = None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    code, body, _ = _http(req)
    try:
        parsed = json.loads(body or b"{}")
    except json.JSONDecodeError:
        parsed = {"raw": (body or b"")[:200].decode("utf-8", "replace")}
    return code, parsed


def list_channel_playlists(tok: str) -> list[dict]:
    out, page = [], ""
    for _ in range(10):
        url = ("https://www.googleapis.com/youtube/v3/playlists?part=snippet,status&mine=true&maxResults=50"
               + (f"&pageToken={page}" if page else ""))
        code, body = _api_json("GET", url, tok)
        if code != 200:
            log(f"playlists.list HTTP {code}: {str(body)[:200]}")
            break
        out.extend(body.get("items") or [])
        page = body.get("nextPageToken") or ""
        if not page:
            break
    return out


def ensure_playlists(tok: str, st: dict) -> dict[str, dict[str, str]]:
    """Create themed playlists if needed. Returns {lang: {key: playlistId}} and updates state.

    playlists.insert / playlistItems.insert need youtube or youtube.force-ssl.
    youtube.upload + youtube.readonly is not enough; we log and leave a re-auth note.
    """
    store = st.setdefault("playlists", {})
    existing = {((it.get("snippet") or {}).get("title") or ""): it["id"] for it in list_channel_playlists(tok)}
    out: dict[str, dict[str, str]] = {"id": dict(store.get("id") or {}), "en": dict(store.get("en") or {})}
    missing_scope = False
    for lang, defs in PLAYLIST_DEFS.items():
        for key, title, desc in defs:
            pid = out[lang].get(key) or existing.get(title)
            if not pid:
                code, body = _api_json("POST", "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status", tok, {
                    "snippet": {"title": title, "description": desc[:4900], "defaultLanguage": lang},
                    "status": {"privacyStatus": "public"},
                })
                if code in (200, 201) and (body.get("id")):
                    pid = body["id"]
                    log(f"playlist created {lang}/{key}: {title} ({pid})")
                else:
                    err = str((body.get("error") or body))[:240]
                    log(f"playlist create {lang}/{key} HTTP {code}: {err}")
                    if code in (401, 403):
                        missing_scope = True
                    continue
            out[lang][key] = pid
    st["playlists"] = out
    save_state(st)
    if missing_scope:
        log("playlists need youtube.force-ssl (token is upload+readonly only). Re-auth required; uploads still proceed.")
    return out


def playlist_has_video(tok: str, playlist_id: str, video_id: str) -> bool:
    page = ""
    for _ in range(20):
        url = ("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50"
               f"&playlistId={playlist_id}" + (f"&pageToken={page}" if page else ""))
        code, body = _api_json("GET", url, tok)
        if code != 200:
            return False
        for it in body.get("items") or []:
            rid = ((it.get("snippet") or {}).get("resourceId") or {})
            if rid.get("videoId") == video_id:
                return True
        page = body.get("nextPageToken") or ""
        if not page:
            return False
    return False


def add_to_playlists(tok: str, st: dict, lang: str, songs: list[dict], video_id: str) -> None:
    ids = ensure_playlists(tok, st)
    keys = playlist_keys_for(songs, lang)
    for key in keys:
        pid = (ids.get(lang) or {}).get(key)
        if not pid:
            continue
        if playlist_has_video(tok, pid, video_id):
            log(f"playlist {lang}/{key}: already has {video_id}")
            continue
        code, body = _api_json("POST", "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet", tok, {
            "snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": video_id}},
        })
        if code in (200, 201):
            log(f"playlist {lang}/{key}: added {video_id}")
        else:
            err = str((body.get("error") or body))[:240]
            log(f"playlist {lang}/{key} add {video_id} HTTP {code}: {err}")


def sync_existing_playlists(tok: str, st: dict) -> None:
    """Create themed playlists and add every recorded upload (idempotent)."""
    ensure_playlists(tok, st)
    for day, slots in (st.get("days") or {}).items():
        for slot, rec in (slots or {}).items():
            if not rec or not rec.get("id"):
                continue
            lang = "en" if slot.endswith("_en") else "id"
            song_ids = rec.get("songs") or []
            lib = {x["id"]: x for x in LIB[lang]}
            songs = [lib[i] for i in song_ids if i in lib]
            if not songs:
                songs = [{"id": i, "title": i, "theme": ""} for i in song_ids] or [{"id": "", "title": rec.get("title") or "", "theme": ""}]
            add_to_playlists(tok, st, lang, songs, rec["id"])


def upload_captions(tok: str, vid: str, srt: str, lang: str, name: str) -> str:
    """Upload one caption track (needs youtube.force-ssl). YouTube offers viewer-side auto-translate of it."""
    boundary = "kidsfamilycaps7a1c"
    meta = json.dumps({"snippet": {"videoId": vid, "language": lang, "name": name, "isDraft": False}})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n{srt}\r\n--{boundary}--").encode("utf-8")
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet",
        data=body, method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": f"multipart/related; boundary={boundary}"})
    code, resp, _ = _http(req)
    return "ok" if code == 200 else f"HTTP {code}: {resp[:200]!r}"


def long_localizations(picks, res) -> dict:
    songs = [s for s, _, _ in picks]
    keys = set(playlist_keys_for(songs, "en"))
    hooks = set()
    if "habits" in keys and any("brush" in _song_blob(s) or "sikat" in _song_blob(s) for s in songs):
        hooks.add("brush")
    if "bedtime" in keys:
        hooks.add("bed")
    if "learning" in keys:
        hooks.add("learn")
    timeline = [(mmss(seg["t0"]), seg["title"]) for seg in res["segments"] if seg["type"] == "song" and seg.get("title")]
    return kg.localizations_long(songs, timeline, hooks, CREDIT)


def publish_at_utc(hhmm: str | None) -> str | None:
    """Today's HH:MM WITA as RFC3339 UTC, or None if it is less than 15 min away (then publish immediately)."""
    if not hhmm:
        return None
    if yt_guard is not None:
        hhmm = yt_guard.jitter_minutes(hhmm, 20)   # randomized publish minute (+/-20 min)
    h, m = (int(x) for x in hhmm.split(":"))
    now = datetime.now(WITA)
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target - now < timedelta(minutes=15):
        return None
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def set_thumbnail(tok: str, vid: str, path: Path) -> str:
    req = urllib.request.Request(
        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}&uploadType=media",
        data=path.read_bytes(), method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
    code, body, _ = _http(req)
    return "ok" if code == 200 else f"HTTP {code}: {body[:200]!r}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["long", "short", "both"], default="both")
    ap.add_argument("--lang", choices=["id", "en", "both"], default="both")
    ap.add_argument("--dry-run", action="store_true", help="render only, do not upload or change state")
    ap.add_argument("--force", action="store_true", help="upload even if today's video already exists")
    ap.add_argument("--out", default=str(BASE / "kids_out"))
    ap.add_argument("--songs", default="", help="comma-separated song ids (testing)")
    ap.add_argument("--max-seconds", type=float, default=None, help="cut the render (samples only, implies dry run)")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    ap.add_argument("--publish-at", default="", help="HH:MM WITA: upload private and let YouTube publish then "
                    "(only if >15 min away; otherwise public right away). Applies to long videos in English.")
    ap.add_argument("--sync-playlists", action="store_true",
                    help="create themed playlists and add already-recorded uploads, then exit")
    args = ap.parse_args()
    if args.max_seconds:
        args.dry_run = True
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    st = load_state()
    today = datetime.now(WITA).date().isoformat()
    day = st["days"].setdefault(today, {})
    forced = [x for x in args.songs.split(",") if x] or None
    tok = None
    if not args.dry_run or args.sync_playlists:
        tok = access_token()
        ch = channel_check(tok)
        log(f"channel: {ch['title']} {ch['handle']} ({ch['id']})")
        # Pin by channel ID: the handle was renamed (@kidsfamilyinc -> @homestorye on 2 Dec 2026),
        # the ID never changes. KIDS_CHANNEL_ID env overrides if the channel is ever replaced.
        want_id = os.environ.get("KIDS_CHANNEL_ID", "UCOkrfk3zUp8NVTrSWPxXfjg")
        if ch["id"] != want_id:
            raise RuntimeError(f"Token points at the wrong channel: {ch}")
    if args.sync_playlists:
        if not tok:
            log("sync-playlists needs a YouTube token")
            return 1
        try:
            sync_existing_playlists(tok, st)
        except Exception as exc:
            log(f"ERROR sync-playlists: {type(exc).__name__}: {exc}")
            return 1
        return 0
    rc = 0
    kinds = ["long", "short"] if args.kind == "both" else [args.kind]
    langs = ["id", "en"] if args.lang == "both" else [args.lang]
    for lang in langs:
        for kind in kinds:
            slot = kind if lang == "id" else f"{kind}_{lang}"
            if not args.dry_run and not args.force and day.get(slot, {}).get("id"):
                log(f"{slot}: already posted for {today} ({day[slot]['url']}), skipping")
                continue
            try:
                ck = cur_key(kind, lang)
                st.setdefault(ck, 0 if kind == "long" else 6)
                picks = pick_long(st[ck], forced, lang) if kind == "long" else pick_short(st[ck], forced, lang)
                log(f"{slot}: " + ", ".join(f"{s['id']}#c{c}" for s, c, _ in picks))
                res = assemble(kind, picks, out_dir, lang, args.max_seconds)
                title, desc, tags = long_meta(picks, res, lang) if kind == "long" else short_meta(picks[0][0], lang)
                log(f"title: {title} | duration {res['duration']:.1f}s | sung={res['sung']} stats={res['stats']}")
                if kind == "long":
                    (out_dir / f"kids_long_{lang}.srt").write_text(
                        kg.srt_from_segments(res["segments"], res["duration"]), encoding="utf-8")
                if args.dry_run:
                    continue
                # Refresh just before upload: a long render can outlast the 1-hour access token.
                tok = access_token()
                pub = publish_at_utc(args.publish_at) if (args.publish_at and kind == "long" and lang == "en") else None
                locs = long_localizations(picks, res) if (kind == "long" and lang == "en") else None
                up = upload(res["path"], title, desc, tags, tok, args.privacy, lang, locs, pub)
                vs = video_status(tok, up["id"])
                log(f"UPLOADED {slot}: {up['url']} status={vs} publishAt={pub} localized={up.get('localized')}")
                if kind == "long":
                    try:
                        srt = kg.srt_from_segments(res["segments"], res["duration"])
                        cname = "English" if lang == "en" else "Indonesia"
                        log(f"captions {lang}: {upload_captions(tok, up['id'], srt, lang, cname)}")
                    except Exception as exc:
                        log(f"WARN captions failed ({type(exc).__name__}: {exc})")
                if res.get("thumb"):
                    log(f"thumbnail: {set_thumbnail(tok, up['id'], res['thumb'])}")
                url = up["url"] if kind == "long" else f"https://www.youtube.com/shorts/{up['id']}"
                day[slot] = {"id": up["id"], "url": url, "title": title, "duration": round(res["duration"], 1),
                             "songs": [s["id"] for s, _, _ in picks], "sung": res["sung"], "status": vs,
                             "publishAt": pub, "localized": up.get("localized")}
                st[ck] = (picks[-1][2] if kind == "long" else picks[0][2]) + 1
                save_state(st)
                try:
                    add_to_playlists(tok, st, lang, [s for s, _, _ in picks], up["id"])
                except Exception as exc:
                    log(f"WARN playlist add failed ({type(exc).__name__}: {exc})")
            except Exception as exc:  # one slot failing must not block the others
                log(f"ERROR {slot}: {type(exc).__name__}: {exc}")
                rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
