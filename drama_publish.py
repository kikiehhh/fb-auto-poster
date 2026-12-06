#!/usr/bin/env python3
"""Upload one finished "Kos Bu Darmi" episode to the Pararel Story YouTube channel.

Safety:
- Uses ONLY YT_CLIENT_ID / YT_CLIENT_SECRET / YT_HORROR_REFRESH_TOKEN (Pararel Story token).
- Channel guard: aborts unless channels.list(mine=true) returns the expected Pararel Story id.
- De-dup: skips if the episode id is already in drama_auto/published.json.
- Secrets are never printed (scrubbed from every log/error line).

Usage: python drama_publish.py --video ep.mp4 --thumb thumb.png --meta meta.json [--dry-run]
meta.json: {"episode_id","title","description","tags":[...],"playlist"}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
try:
    import yt_guard
except Exception:  # noqa: BLE001  (guard must never break uploads if the module is missing)
    yt_guard = None
CONFIG = ROOT / "drama_auto" / "config.json"
PUBLISHED = ROOT / "drama_auto" / "published.json"
WITA = timezone(timedelta(hours=8))
_SECRETS: list[str] = []
# Distinct from 0 so drama_auto_publish can try the next ready episode.
SKIPPED_DUPLICATE = 10


def scrub(s: str) -> str:
    for v in _SECRETS:
        if v:
            s = s.replace(v, "***")
    return s


def log(msg: str) -> None:
    print(scrub(str(msg)), flush=True)


def cfg() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def http(method: str, url: str, token: str | None = None, body=None, headers=None, raw: bytes | None = None,
         timeout: int = 120):
    h = dict(headers or {})
    if token:
        h["Authorization"] = f"Bearer {token}"
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json; charset=UTF-8")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode() or "{}"
            return r.status, json.loads(txt) if txt.strip().startswith(("{", "[")) else {}, dict(r.headers)
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")[:600]
        return e.code, {"error": scrub(txt)}, dict(e.headers or {})


def access_token() -> str:
    cid = os.environ.get("YT_CLIENT_ID", "").strip()
    sec = os.environ.get("YT_CLIENT_SECRET", "").strip()
    ref = os.environ.get("YT_HORROR_REFRESH_TOKEN", "").strip()
    _SECRETS.extend([cid, sec, ref])
    if not (cid and sec and ref):
        raise SystemExit("Pararel Story credentials missing (YT_CLIENT_ID/YT_CLIENT_SECRET/YT_HORROR_REFRESH_TOKEN).")
    data = urllib.parse.urlencode({"client_id": cid, "client_secret": sec, "refresh_token": ref,
                                   "grant_type": "refresh_token"}).encode()
    st, js, _ = http("POST", "https://oauth2.googleapis.com/token", raw=data,
                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    tok = js.get("access_token") if st == 200 else None
    if not tok:
        raise SystemExit(f"Token refresh failed (HTTP {st}): {scrub(json.dumps(js))[:300]}")
    _SECRETS.append(tok)
    return tok


def channel_guard(tok: str, expected: str) -> dict:
    st, js, _ = http("GET", "https://www.googleapis.com/youtube/v3/channels?part=id,snippet,contentDetails&mine=true", tok)
    items = js.get("items") or []
    if st != 200 or not items:
        raise SystemExit(f"Channel check failed (HTTP {st}). Upload aborted.")
    ch = items[0]
    if ch.get("id") != expected:
        raise SystemExit(f"Channel guard: token belongs to {ch.get('id')} not {expected}. Upload aborted.")
    log(f"Channel guard OK: {ch['id']} '{ch['snippet'].get('title')}' {ch['snippet'].get('customUrl', '')}")
    return ch


def find_or_create_playlist(tok: str, name: str, desc: str, privacy: str) -> str | None:
    page = ""
    while True:
        st, js, _ = http("GET", "https://www.googleapis.com/youtube/v3/playlists?part=id,snippet&mine=true&maxResults=50"
                         + (f"&pageToken={page}" if page else ""), tok)
        if st != 200:
            log(f"WARN playlists.list HTTP {st}")
            return None
        for it in js.get("items", []):
            if it["snippet"]["title"].strip().lower() == name.strip().lower():
                return it["id"]
        page = js.get("nextPageToken") or ""
        if not page:
            break
    st, js, _ = http("POST", "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status", tok,
                     body={"snippet": {"title": name, "description": desc, "defaultLanguage": "id"},
                           "status": {"privacyStatus": privacy}})
    if st not in (200, 201):
        log(f"WARN playlist create HTTP {st}: {json.dumps(js)[:300]}")
        return None
    log(f"Playlist created: {name} ({js['id']})")
    return js["id"]


def playlist_titles(tok: str, pid: str) -> set[str]:
    out, page = set(), ""
    while True:
        st, js, _ = http("GET", f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pid}"
                         + (f"&pageToken={page}" if page else ""), tok)
        if st != 200:
            return out
        out |= {it["snippet"]["title"].strip() for it in js.get("items", [])}
        page = js.get("nextPageToken") or ""
        if not page:
            return out


def upload(tok: str, video: Path, meta: dict, privacy: str) -> str:
    snippet = {"title": meta["title"][:100], "description": meta["description"][:4900],
               "tags": meta.get("tags", [])[:30], "categoryId": "24", "defaultLanguage": "id",
               "defaultAudioLanguage": "id"}
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "embeddable": True,
              "containsSyntheticMedia": True}   # AI/synthetic content disclosure (animated + AI voices)
    size = video.stat().st_size
    for attempt_status in (status, {k: v for k, v in status.items() if k != "containsSyntheticMedia"}):
        st, js, hd = http("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                          tok, body={"snippet": snippet, "status": attempt_status},
                          headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
        if st == 400 and "containsSyntheticMedia" in attempt_status:
            log(f"WARN init 400 with containsSyntheticMedia, retrying without: {json.dumps(js)[:200]}")
            continue
        break
    loc = hd.get("Location") or hd.get("location")
    if st != 200 or not loc:
        raise SystemExit(f"Upload session failed (HTTP {st}): {json.dumps(js)[:400]}")
    for attempt in range(5):
        st, js, _ = http("PUT", loc, tok, raw=video.read_bytes(), headers={"Content-Type": "video/mp4"}, timeout=1800)
        if st in (200, 201) and js.get("id"):
            return js["id"]
        log(f"WARN upload attempt {attempt + 1} HTTP {st}: {json.dumps(js)[:300]}")
        time.sleep(10 * (attempt + 1))
    raise SystemExit("Upload failed after retries.")


def delete_video(tok: str, vid: str) -> None:
    """Permanently delete a video on the guarded channel. Raises if the API rejects it."""
    if not vid or not all(c.isalnum() or c in "-_" for c in vid):
        raise SystemExit(f"refusing to delete invalid video id")
    st, js, _ = http("DELETE", f"https://www.googleapis.com/youtube/v3/videos?id={vid}", tok)
    if st not in (200, 204):
        raise SystemExit(f"YouTube delete failed HTTP {st}: {json.dumps(js)[:300]}")
    log(f"deleted YouTube video {vid}")


def video_exists(tok: str, vid: str) -> bool:
    st, js, _ = http("GET", f"https://www.googleapis.com/youtube/v3/videos?part=id&id={vid}", tok)
    if st != 200:
        raise SystemExit(f"YouTube videos.list failed HTTP {st}: {json.dumps(js)[:300]}")
    return bool((js or {}).get("items"))


def reconcile_scheduled(pub):
    pending = pub.get("scheduled", [])
    if not pending:
        return pub
    tok = access_token()
    channel = cfg()["channel_id"]
    channel_guard(tok, channel)
    remaining = []
    for record in pending:
        query = urllib.parse.urlencode({"part": "snippet,status", "id": record["video_id"]})
        st, payload, _ = http("GET", f"https://www.googleapis.com/youtube/v3/videos?{query}", tok)
        if st != 200 or len(payload.get("items", [])) != 1:
            raise SystemExit(f"Cannot verify scheduled Bayu video (HTTP {st}).")
        video = payload["items"][0]
        if video["snippet"]["channelId"] != channel:
            raise SystemExit("Unexpected channel in scheduled Bayu video.")
        status = video["status"]
        if status["privacyStatus"] == "public":
            pub["videos"].append({k: v for k, v in record.items() if k not in ("publish_at", "target_playlist")})
            log(f"Scheduled Bayu video is public: {record['url']}")
        else:
            if not status.get("publishAt") and record.get("target_playlist") == record.get("playlist"):
                target = datetime.fromisoformat(record["publish_at"])
                update = {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                          "containsSyntheticMedia": True, "embeddable": True}
                if target > datetime.now(WITA):
                    update.update(privacyStatus="private", publishAt=target.isoformat())
                st, _, _ = http("PUT", "https://www.googleapis.com/youtube/v3/videos?part=status",
                                tok, body={"id": record["video_id"], "status": update})
                if st != 200:
                    raise SystemExit(f"Cannot resume Bayu schedule (HTTP {st}).")
            remaining.append(record)
    if remaining != pending:
        pub["scheduled"] = remaining
        PUBLISHED.write_text(json.dumps(pub, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return pub


def main(argv=None) -> int:

    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--thumb")
    ap.add_argument("--meta", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish-at", type=datetime.fromisoformat)
    a = ap.parse_args(argv)
    c = cfg()
    meta = json.loads(Path(a.meta).read_text(encoding="utf-8"))
    epid = meta["episode_id"]
    pub = json.loads(PUBLISHED.read_text(encoding="utf-8")) if PUBLISHED.exists() else {"videos": []}
    if any(v.get("episode_id") == epid for v in pub["videos"] + pub.get("scheduled", [])):
        log(f"{epid} already published -> skip (no double post).")
        return SKIPPED_DUPLICATE
    if not c.get("upload_enabled"):
        log("upload_enabled=false in drama_auto/config.json -> skip upload.")
        return 0
    video = Path(a.video)
    log(f"Episode {epid}: {meta['title']} ({video.stat().st_size / 1e6:.1f} MB)")
    if a.dry_run:
        log("dry-run: not uploading.")
        return 0
    tok = access_token()
    ch = channel_guard(tok, c["channel_id"])
    pl_name = meta.get("playlist") or c.get("playlist", "Kos Bu Darmi")
    pid = find_or_create_playlist(tok, pl_name, c.get("playlist_description", ""), c.get("privacy", "public"))
    existing = set()
    up = (ch.get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads")
    if up:
        existing |= playlist_titles(tok, up)
    if pid:
        existing |= playlist_titles(tok, pid)
    log(f"channel has {len(existing)} known video title(s)")
    if meta["title"][:100].strip() in existing:
        log("Same title already on the channel -> skip (no double post).")
        return SKIPPED_DUPLICATE
    pre = None
    if yt_guard is not None:
        try:
            kind = "short" if str(epid).startswith("short_") else "long"
            pre = yt_guard.preflight(
                "pararel", kind, video, meta["title"], meta["description"], meta.get("tags", []), token=tok,
                summary=str(meta.get("summary") or ""), variants=meta.get("title_variants") or [], seed=epid)
            for note in pre.changed + pre.reasons:
                log(f"guard: {note}")
            if not pre.ok:
                log(f"guard BLOCK {epid}: " + "; ".join(pre.reasons))
                return SKIPPED_DUPLICATE
            meta = dict(meta, title=pre.title, description=pre.description, tags=pre.tags)
            yt_guard.jitter_sleep("schedule" if (os.environ.get("EVENT") == "schedule" or
                                                 os.environ.get("GATED", "").lower() in ("1", "true", "yes")) else "")
        except Exception as exc:  # noqa: BLE001  fail open
            log(f"guard error ignored: {type(exc).__name__}")
            pre = None
    if a.publish_at and a.publish_at.tzinfo is None:
        ap.error("--publish-at requires an explicit time zone.")
    publish_at = a.publish_at if a.publish_at and a.publish_at > datetime.now(WITA) else None
    if publish_at and (pub.get("scheduled") or not pid):
        raise SystemExit("Bayu has a pending scheduled upload, or its playlist could not be verified.")
    vid = upload(tok, video, meta, "private" if publish_at else c.get("privacy", "public"))
    url = f"https://youtu.be/{vid}"
    if pre is not None and not publish_at:
        try:
            yt_guard.record(pre, vid, url)
        except Exception as exc:  # noqa: BLE001
            log(f"guard record failed: {type(exc).__name__}")
    log(f"UPLOADED {url}")
    rec = {"episode_id": epid, "video_id": vid, "url": url, "title": meta["title"],
           "published_wita": datetime.now(WITA).strftime("%Y-%m-%d %H:%M")}
    if a.thumb and Path(a.thumb).exists():
        st, js, _ = http("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", tok,
                         raw=Path(a.thumb).read_bytes(), headers={"Content-Type": "image/png"})
        rec["thumbnail"] = "ok" if st == 200 else f"HTTP {st}"
        log(f"thumbnail: {rec['thumbnail']} {'' if st == 200 else json.dumps(js)[:300]}")
    if pid:
        st, js, _ = http("POST", "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet", tok,
                         body={"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}})
        rec["playlist"] = pid if st in (200, 201) else f"HTTP {st}"
        log(f"playlist add: {rec['playlist']}")
    if publish_at:
        rec.update(publish_at=publish_at.isoformat(), published_wita=publish_at.strftime("%Y-%m-%d %H:%M"),
                   target_playlist=pid)
        pub.setdefault("scheduled", []).append(rec)
        PUBLISHED.write_text(json.dumps(pub, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if rec.get("playlist") != pid:
            raise SystemExit(f"Playlist assignment failed for private draft {url}")
        status = {"privacyStatus": "private", "publishAt": publish_at.isoformat(),
                  "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "embeddable": True}
        st, response, _ = http("PUT", "https://www.googleapis.com/youtube/v3/videos?part=status",
                               tok, body={"id": vid, "status": status})
        actual = response.get("status", {}).get("publishAt")
        if st != 200 or not actual or datetime.fromisoformat(actual.replace("Z", "+00:00")) != publish_at:
            raise SystemExit(f"YouTube did not confirm the schedule for private draft {url} (HTTP {st}).")
        log(f"Scheduled for {publish_at.isoformat()} {url}")
    else:
        pub["videos"].append(rec)
    PUBLISHED.write_text(json.dumps(pub, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"### {'Scheduled' if publish_at else 'Uploaded'} {epid}\n{meta['title']}\n\n{url}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())


def retry_thumbnails(download) -> None:
    """Re-try custom thumbnails that failed earlier (e.g. 403 before the channel was phone-verified).
    download(ep_id) -> Path | None returns the local thumbnail file."""
    pub = json.loads(PUBLISHED.read_text(encoding="utf-8")) if PUBLISHED.exists() else {"videos": []}
    todo = [v for v in pub["videos"] if v.get("thumbnail") not in ("ok", None) and v.get("thumb_tries", 0) < 60]
    if not todo:
        return
    c = cfg()
    tok = access_token()
    channel_guard(tok, c["channel_id"])
    for v in todo:
        p = download(v["episode_id"])
        if not p:
            continue
        st, js, _ = http("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={v['video_id']}", tok,
                         raw=Path(p).read_bytes(), headers={"Content-Type": "image/png"})
        v["thumb_tries"] = v.get("thumb_tries", 0) + 1
        v["thumbnail"] = "ok" if st == 200 else f"HTTP {st}"
        log(f"thumbnail retry {v['episode_id']}: {v['thumbnail']}")
        if st == 403:
            log("  -> channel still not allowed to set custom thumbnails (verify the channel at youtube.com/verify)")
            break
    PUBLISHED.write_text(json.dumps(pub, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
