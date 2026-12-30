#!/usr/bin/env python3
"""Upload a vertical video to YouTube as a Short.

Never log client secrets, refresh tokens, or access tokens.
YouTube failures are returned as a result dict; they should not raise
into the Facebook publish path.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import yt_guard
except Exception:  # noqa: BLE001  guard must never break uploads
    yt_guard = None

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_INIT = (
    "https://www.googleapis.com/upload/youtube/v3/videos"
    "?uploadType=resumable&part=snippet,status"
)
VIDEOS_API = "https://www.googleapis.com/youtube/v3/videos"
UA = "fbreels-poster-yt/1.0"
CATEGORY_EDUCATION = "27"
MAX_TITLE = 100

# Optional hooks filled by post_one when imported from there.
log = None  # type: ignore
register_secret = None  # type: ignore
scrub = None  # type: ignore


def _log(level: str, msg: str) -> None:
    text = _scrub(msg)
    if log:
        log(level, text)
        return
    print(f"[{level}] {text}", flush=True)


def _register(value: str | None) -> None:
    if value and register_secret:
        register_secret(value)


def _scrub(text: str) -> str:
    if scrub:
        return scrub(str(text))
    t = str(text)
    t = re.sub(r"(access_token=)[^&\s]+", r"\1***", t, flags=re.I)
    t = re.sub(r"(Bearer\s+)\S+", r"\1***", t, flags=re.I)
    t = re.sub(r"(client_secret=)[^&\s]+", r"\1***", t, flags=re.I)
    t = re.sub(r"(refresh_token=)[^&\s]+", r"\1***", t, flags=re.I)
    return t


def _first(*values: str) -> str:
    for v in values:
        if v and str(v).strip():
            return str(v).strip()
    return ""


def load_yt_credentials(base: Path) -> dict | None:
    """Load client id/secret + refresh token. Env wins in Actions; files win on the box."""
    secrets = base / "secrets"
    env_id = (os.environ.get("YT_CLIENT_ID") or "").strip()
    env_secret = (os.environ.get("YT_CLIENT_SECRET") or "").strip()
    env_refresh = (os.environ.get("YT_REFRESH_TOKEN") or "").strip()
    file_id = file_secret = file_refresh = ""
    client_path = secrets / "yt_client.json"
    token_path = secrets / "yt_token.json"
    if client_path.is_file():
        try:
            data = json.loads(client_path.read_text(encoding="utf-8"))
            web = data.get("web") if isinstance(data, dict) else None
            src = web if isinstance(web, dict) else data
            file_id = str((src or {}).get("client_id") or "").strip()
            file_secret = str((src or {}).get("client_secret") or "").strip()
        except (OSError, json.JSONDecodeError) as exc:
            _log("WARN", f"yt_client.json unreadable: {exc}")
    if token_path.is_file():
        try:
            data = json.loads(token_path.read_text(encoding="utf-8"))
            file_refresh = str((data or {}).get("refresh_token") or "").strip()
        except (OSError, json.JSONDecodeError) as exc:
            _log("WARN", f"yt_token.json unreadable: {exc}")

    in_actions = (os.environ.get("GITHUB_ACTIONS") or "").lower() == "true"
    if in_actions:
        cid, csec, refresh = _first(env_id, file_id), _first(env_secret, file_secret), _first(env_refresh, file_refresh)
    else:
        cid, csec, refresh = _first(file_id, env_id), _first(file_secret, env_secret), _first(file_refresh, env_refresh)

    _register(cid)
    _register(csec)
    _register(refresh)
    if not (cid and csec and refresh):
        return None
    return {"client_id": cid, "client_secret": csec, "refresh_token": refresh}


def refresh_access_token(creds: dict) -> tuple[str | None, dict]:
    """Exchange the refresh token. Returns (access_token, error_info)."""
    work = Path(tempfile.mkdtemp(prefix="yt_tok_"))
    body = work / "body"
    out = work / "out"
    try:
        # Write form body to a 0600 file so secrets never appear in argv logs.
        form = (
            "grant_type=refresh_token"
            f"&client_id={creds['client_id']}"
            f"&client_secret={creds['client_secret']}"
            f"&refresh_token={creds['refresh_token']}"
        )
        body.write_text(form, encoding="utf-8")
        body.chmod(0o600)
        proc = subprocess.run(
            [
                "curl", "-sS", "-L", "-A", UA,
                "-X", "POST", TOKEN_URL,
                "-H", "Content-Type: application/x-www-form-urlencoded",
                "--data-binary", f"@{body}",
                "-o", str(out),
                "-w", "%{http_code}",
            ],
            capture_output=True, text=True, timeout=45,
        )
        http = (proc.stdout or "").strip()
        raw = out.read_text(encoding="utf-8") if out.is_file() else ""
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {}
        if proc.returncode != 0 or http.startswith("4") or http.startswith("5") or not data.get("access_token"):
            err = str((data or {}).get("error") or "")
            desc = str((data or {}).get("error_description") or "")
            kind = "invalid_grant" if err == "invalid_grant" or "invalid_grant" in desc else "auth"
            msg = (
                "Refresh token Google tidak berlaku lagi (invalid_grant). "
                "Aplikasi sudah mode Production, jadi ini biasanya berarti otorisasi dicabut atau token lama. "
                "Perlu OAuth ulang dengan cakupan youtube.upload, youtube.readonly, dan gmail.send."
                if kind == "invalid_grant"
                else f"Gagal memperbarui akses Google (HTTP {http or '?'})."
            )
            _log("WARN", f"YouTube token refresh failed kind={kind}")
            return None, {"ok": False, "kind": kind, "error": msg}
        token = str(data["access_token"])
        _register(token)
        return token, {}
    finally:
        # Best-effort wipe
        try:
            body.write_text("", encoding="utf-8")
        except OSError:
            pass
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def yt_title(hook: str) -> str:
    hook = re.sub(r"\s+", " ", (hook or "").replace("...", "…")).strip() or "Rahasia Dunia"
    suffix = " #Shorts"
    budget = MAX_TITLE - len(suffix)
    if len(hook) > budget:
        hook = hook[: max(1, budget - 1)].rstrip(" .,;:") + "…"
    if "#shorts" not in hook.lower():
        hook = hook + suffix
    return hook[:MAX_TITLE]


def yt_description(hook: str, script: str, hashtags: str, comment_prompt: str | None = None) -> str:
    hook = (hook or "").strip()
    script = re.sub(r"\s+", " ", (script or "").strip())
    # Keep a readable summary, not a wall of text.
    if len(script) > 700:
        cut = script[:700]
        sp = cut.rfind(". ")
        script = (cut[: sp + 1] if sp > 200 else cut.rstrip()) + "…"
    tags = (hashtags or "#RahasiaDunia").strip()
    if "#Shorts" not in tags and "#shorts" not in tags:
        tags = tags + " #Shorts"
    cta = "Subscribe, like, dan komen."
    prompt = (comment_prompt or "").strip()
    if prompt:
        cta = f"{cta} {prompt}"
    parts = [p for p in (hook, cta, script, tags, "Video: Pixabay\nMusik: FreePD (CC0)") if p]
    return "\n\n".join(parts)


def _curl_json(args: list[str], timeout: int, header_file: Path | None = None) -> tuple[int, dict, dict]:
    cmd = ["curl", "-sS", "-L", "-A", UA, "--fail-with-body", *args]
    if header_file is not None:
        cmd[1:1] = ["-D", str(header_file)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    raw = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    http = 0
    # When -w is used we'll parse separately; here parse body JSON.
    body = proc.stdout or ""
    try:
        data = json.loads(body) if body.strip().startswith("{") or body.strip().startswith("[") else {}
    except json.JSONDecodeError:
        data = {}
    headers: dict[str, str] = {}
    if header_file is not None and header_file.is_file():
        for line in header_file.read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
            elif line.startswith("HTTP/"):
                try:
                    http = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
    if proc.returncode != 0 and not data:
        raise RuntimeError(_scrub(raw[-400:] or f"curl exit {proc.returncode}"))
    return http, data, headers


def _fetch_status(access: str, video_id: str) -> dict:
    hdr = Path(tempfile.mkdtemp(prefix="yt_h_")) / "h"
    try:
        url = f"{VIDEOS_API}?part=status,snippet&id={urllib_quote(video_id)}"
        # use header file for bearer
        hfile = hdr
        hfile.write_text(f"Authorization: Bearer {access}\n", encoding="utf-8")
        hfile.chmod(0o600)
        proc = subprocess.run(
            ["curl", "-sS", "-L", "-A", UA, "-H", f"@{hfile}", url],
            capture_output=True, text=True, timeout=45,
        )
        try:
            data = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            data = {}
        items = data.get("items") or []
        if items and isinstance(items[0], dict):
            return items[0]
        return {}
    finally:
        import shutil
        shutil.rmtree(hfile.parent, ignore_errors=True)


def urllib_quote(s: str) -> str:
    import urllib.parse
    return urllib.parse.quote(s, safe="")


def upload_short(
    video: Path,
    title: str,
    description: str,
    *,
    category_id: str = CATEGORY_EDUCATION,
    privacy: str = "public",
    language: str = "id",
    access_token: str,
    as_short: bool = True,
    tags: list[str] | None = None,
    put_timeout: int | None = None,
    guard_kind: str | None = None,
    strict_guard: bool = False,
) -> dict:
    if not video.is_file() or video.stat().st_size < 1000:
        return {"ok": False, "kind": "upload", "error": "File video YouTube kosong atau tidak ada."}
    size = video.stat().st_size
    meta = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": category_id,
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "madeForKids": False,
        },
    }
    if tags:
        cleaned = [str(x).strip() for x in tags if str(x).strip()]
        if cleaned:
            meta["snippet"]["tags"] = cleaned[:25]
    # Safeguards (anti mass-produced/reused content): unique metadata, daily cap, duplicate video guard.
    pre = None
    if strict_guard and yt_guard is None:
        return {"ok": False, "kind": "guard", "error": "Guard unavailable"}
    if guard_kind is not None and (guard_kind != "experiment" or not strict_guard or not as_short):
        return {"ok": False, "kind": "guard", "error": "Invalid experiment guard scope"}
    if yt_guard is not None:
        try:
            if strict_guard:
                _, state_sha = yt_guard.load_state()
                if not state_sha:
                    return {"ok": False, "kind": "guard", "error": "Persistent guard state unavailable"}
            pre = yt_guard.preflight("rosa", guard_kind or ("short" if as_short else "long"), video, title, description,
                                     list(meta["snippet"].get("tags") or []), token=access_token,
                                     summary="", seed=title, strict=strict_guard)
            for note in pre.changed + pre.reasons:
                _log("INFO", f"guard: {note}")
            if not pre.ok:
                return {"ok": False, "kind": "guard", "error": "Guard: " + "; ".join(pre.reasons)}
            meta["snippet"]["title"] = pre.title[:MAX_TITLE]
            meta["snippet"]["description"] = pre.description
            if pre.tags:
                meta["snippet"]["tags"] = pre.tags[:25]
            yt_guard.jitter_sleep()
        except Exception as exc:  # noqa: BLE001  fail open
            if strict_guard:
                return {"ok": False, "kind": "guard", "error": "Strict guard error: " + type(exc).__name__}
            _log("WARN", f"guard error ignored: {type(exc).__name__}")
            pre = None
    meta["status"]["containsSyntheticMedia"] = True  # AI/synthetic disclosure (AI narration)
    work = Path(tempfile.mkdtemp(prefix="yt_up_"))
    try:
        meta_path = work / "meta.json"
        hdr_path = work / "init.hdr"
        auth_path = work / "auth.hdr"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        auth_path.write_text(
            "\n".join([
                f"Authorization: Bearer {access_token}",
                "Content-Type: application/json; charset=UTF-8",
                "X-Upload-Content-Type: video/mp4",
                f"X-Upload-Content-Length: {size}",
                "",
            ]),
            encoding="utf-8",
        )
        auth_path.chmod(0o600)
        _log("INFO", f"Starting YouTube resumable upload size={size} title_len={len(title)}")
        for _synth_try in (True, False):
            init = subprocess.run(
                [
                    "curl", "-sS", "-A", UA, "-D", str(hdr_path),
                    "-X", "POST", UPLOAD_INIT,
                    "-H", f"@{auth_path}",
                    "--data-binary", f"@{meta_path}",
                ],
                capture_output=True, text=True, timeout=60,
            )
            headers: dict[str, str] = {}
            http = 0
            if hdr_path.is_file():
                for line in hdr_path.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("HTTP/"):
                        try:
                            http = int(line.split()[1])
                        except (IndexError, ValueError):
                            pass
                    elif ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.strip().lower()] = v.strip()
            if http == 400 and _synth_try and "containsSyntheticMedia" in meta["status"] and not strict_guard:
                _log("WARN", "init 400 with containsSyntheticMedia; retrying without it")
                meta["status"].pop("containsSyntheticMedia", None)
                meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                continue
            break
        location = headers.get("location") or ""
        if init.returncode != 0 or not location or http not in (0, 200, 201):
            err_body = _scrub((init.stdout or init.stderr or "")[:300])
            return {"ok": False, "kind": "upload", "error": f"Gagal memulai unggahan YouTube (HTTP {http}): {err_body}"}

        put_hdr = work / "put.hdr"
        put_auth = work / "put.auth"
        put_auth.write_text(
            "\n".join([
                f"Authorization: Bearer {access_token}",
                "Content-Type: video/mp4",
                f"Content-Length: {size}",
                "",
            ]),
            encoding="utf-8",
        )
        put_auth.chmod(0o600)
        put = subprocess.run(
            [
                "curl", "-sS", "-A", UA, "-D", str(put_hdr),
                "-X", "PUT", location,
                "-H", f"@{put_auth}",
                "--data-binary", f"@{video}",
            ],
            capture_output=True, text=True, timeout=put_timeout or (900 if not as_short else 600),
        )
        try:
            data = json.loads(put.stdout or "{}")
        except json.JSONDecodeError:
            data = {}
        video_id = str(data.get("id") or "")
        if put.returncode != 0 or not video_id:
            err_body = _scrub((put.stdout or put.stderr or "")[:300])
            return {"ok": False, "kind": "upload", "error": f"Gagal mengunggah file ke YouTube: {err_body}"}

        # Confirm privacy (unverified API projects are often forced private).
        status = ((data.get("status") or {}) if isinstance(data.get("status"), dict) else {})
        privacy_now = str(status.get("privacyStatus") or "")
        extra = _fetch_status(access_token, video_id)
        if extra:
            status = extra.get("status") or status
            privacy_now = str(status.get("privacyStatus") or privacy_now)
        locked = (privacy == "public" and privacy_now and privacy_now != "public")
        url = (
            f"https://www.youtube.com/shorts/{video_id}"
            if as_short
            else f"https://www.youtube.com/watch?v={video_id}"
        )
        _log(
            "INFO",
            f"YouTube uploaded id={video_id} privacy={privacy_now or '?'} "
            f"requested={privacy} locked_private={locked}",
        )
        if pre is not None:
            try:
                yt_guard.record(pre, video_id, url)
            except Exception as exc:  # noqa: BLE001
                _log("WARN", f"guard record failed: {type(exc).__name__}")
        return {
            "ok": True,
            "video_id": video_id,
            "url": url,
            "privacy_status": privacy_now or privacy,
            "requested_privacy": privacy,
            "locked_private": locked,
            "upload_status": status.get("uploadStatus"),
        }
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


INVALID_GRANT_MSG = (
    "Refresh token Google tidak berlaku lagi (invalid_grant). "
    "Aplikasi sudah mode Production, jadi ini biasanya berarti otorisasi dicabut atau token lama. "
    "Perlu OAuth ulang dengan cakupan youtube.upload, youtube.readonly, dan gmail.send."
)

MISSING_MSG = (
    "Rahasia YouTube belum diisi (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN). "
    "Unggahan Short dilewati."
)



CHANNELS_API = "https://www.googleapis.com/youtube/v3/channels"
GMAIL_SEND_API = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def _auth_curl(url: str, access_token: str, method: str = "GET", raw_json: Path | None = None, timeout: int = 45) -> tuple[int, dict, str]:
    """Authenticated JSON call. Never puts the token on the argv in a way we log."""
    work = Path(tempfile.mkdtemp(prefix="gapi_"))
    hdr = work / "hdr"
    out = work / "out"
    try:
        hdr.write_text(f"Authorization: Bearer {access_token}\nContent-Type: application/json\n", encoding="utf-8")
        hdr.chmod(0o600)
        cmd = [
            "curl", "-sS", "-L", "-A", UA,
            "-X", method, url,
            "-H", f"@{hdr}",
            "-o", str(out),
            "-w", "%{http_code}",
        ]
        if raw_json is not None:
            cmd += ["--data-binary", f"@{raw_json}"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        http = int((proc.stdout or "0").strip() or 0)
        raw = out.read_text(encoding="utf-8") if out.is_file() else ""
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {}
        return http, data if isinstance(data, dict) else {}, raw
    finally:
        try:
            hdr.write_text("", encoding="utf-8")
        except OSError:
            pass
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def fetch_channel_stats(access_token: str) -> dict:
    """Channel views/subs/videos for the authorized account (youtube.readonly)."""
    url = CHANNELS_API + "?part=snippet,statistics&mine=true"
    http, data, raw = _auth_curl(url, access_token)
    if http == 403 and "accessNotConfigured" in raw:
        return {"ok": False, "kind": "accessNotConfigured", "error": "YouTube Data API belum aktif di proyek Google."}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    if http >= 400 or not items:
        err = ((data.get("error") or {}) if isinstance(data.get("error"), dict) else {}).get("message")
        return {"ok": False, "error": str(err or f"Gagal membaca statistik kanal (HTTP {http}).")}
    item = items[0] if isinstance(items[0], dict) else {}
    snip = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    hidden = bool(stats.get("hiddenSubscriberCount"))
    return {
        "ok": True,
        "title": snip.get("title") or "",
        "view_count": int(stats["viewCount"]) if str(stats.get("viewCount") or "").isdigit() else None,
        "subscriber_count": None if hidden else (
            int(stats["subscriberCount"]) if str(stats.get("subscriberCount") or "").isdigit() else None
        ),
        "subscribers_hidden": hidden,
        "video_count": int(stats["videoCount"]) if str(stats.get("videoCount") or "").isdigit() else None,
    }


def fetch_video_stats(access_token: str, video_id: str) -> dict:
    vid = (video_id or "").strip()
    if not vid:
        return {"ok": False, "error": "no id"}
    url = VIDEOS_API + "?part=statistics,status&id=" + vid
    http, data, _raw = _auth_curl(url, access_token)
    items = data.get("items") if isinstance(data.get("items"), list) else []
    if http >= 400 or not items:
        return {"ok": False, "error": f"HTTP {http}"}
    item = items[0] if isinstance(items[0], dict) else {}
    stats = item.get("statistics") or {}
    status = item.get("status") or {}
    def _n(key):
        val = stats.get(key)
        return int(val) if str(val or "").isdigit() else None
    return {
        "ok": True,
        "view_count": _n("viewCount"),
        "like_count": _n("likeCount"),
        "comment_count": _n("commentCount"),
        "privacy_status": status.get("privacyStatus"),
    }


def send_gmail_message(access_token: str, raw_b64: str) -> dict:
    """POST users/me/messages/send. raw_b64 is URL-safe base64 RFC 2822."""
    work = Path(tempfile.mkdtemp(prefix="gmail_"))
    body = work / "body.json"
    try:
        body.write_text(json.dumps({"raw": raw_b64}), encoding="utf-8")
        body.chmod(0o600)
        http, data, raw = _auth_curl(GMAIL_SEND_API, access_token, method="POST", raw_json=body, timeout=60)
        if http in (200, 202) and data.get("id"):
            return {"ok": True, "id": data.get("id"), "via": "gmail-api"}
        if http == 403 and ("accessNotConfigured" in raw or "has not been used" in raw or "is disabled" in raw):
            return {
                "ok": False,
                "kind": "accessNotConfigured",
                "error": (
                    "Gmail API belum diaktifkan di proyek Google (accessNotConfigured). "
                    "Aktifkan Gmail API, lalu coba kirim lagi."
                ),
            }
        err = ((data.get("error") or {}) if isinstance(data.get("error"), dict) else {}).get("message")
        return {"ok": False, "error": str(err or f"Gmail API HTTP {http}"), "http": http}
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def publish_youtube_short(
    base: Path,
    video: Path,
    hook: str,
    script: str,
    hashtags: str,
    comment_prompt: str | None = None,
) -> dict:
    """High-level helper: skip if creds missing, never raise to the caller."""
    try:
        creds = load_yt_credentials(base)
        if not creds:
            _log("WARN", MISSING_MSG)
            return {"ok": False, "skipped": True, "kind": "missing", "error": MISSING_MSG}
        access, err = refresh_access_token(creds)
        if not access:
            return {"ok": False, "skipped": False, **err}
        title = yt_title(hook)
        description = yt_description(hook, script, hashtags, comment_prompt=comment_prompt)
        result = upload_short(video, title, description, access_token=access)
        return result
    except Exception as exc:  # noqa: BLE001
        _log("WARN", f"YouTube upload failed: {type(exc).__name__}: {_scrub(str(exc))}")
        return {"ok": False, "kind": "upload", "error": _scrub(str(exc))}



def strip_channel_title_prefix(title: str) -> str:
    """Remove a leading 'Rahasia Dunia:' (or similar) from a long-form title."""
    text = re.sub(r"\s+", " ", (title or "").strip())
    text = re.sub(r"^(Rahasia Dunia)\s*[:\-–—]\s*", "", text, flags=re.I)
    return text.strip() or text


def set_long_thumbnail(access_token: str, video_id: str, path: Path) -> str:
    """Best-effort custom thumbnail. Unverified channels often get HTTP 403."""
    if not video_id or not path or not Path(path).is_file():
        return "skipped"
    import urllib.request
    data = Path(path).read_bytes()
    ctype = "image/jpeg" if Path(path).suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    req = urllib.request.Request(
        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}&uploadType=media",
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": ctype,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            code = getattr(resp, "status", 200) or 200
            return "ok" if code in (200, 201) else f"HTTP {code}"
    except Exception as exc:  # noqa: BLE001
        msg = _scrub(str(exc))
        _log("WARN", f"Long-form thumbnail set failed: {msg}")
        return msg[:180]


def publish_youtube_long(
    base: Path,
    video: Path,
    title: str,
    description: str,
    tags: list[str] | None = None,
    privacy: str = "public",
    thumbnail: Path | None = None,
) -> dict:
    """Upload a regular (non-Shorts) YouTube video. Never raises."""
    try:
        creds = load_yt_credentials(base)
        if not creds:
            return {"ok": False, "skipped": True, "kind": "missing", "error": MISSING_MSG}
        access, err = refresh_access_token(creds)
        if not access:
            if isinstance(err, dict):
                return {"ok": False, "skipped": False, **err}
            return {"ok": False, "kind": "auth", "error": _scrub(str(err))}
        result = upload_short(
            video,
            title,
            description,
            access_token=access,
            as_short=False,
            tags=tags,
            privacy=privacy,
        )
        if result.get("ok") and thumbnail and result.get("video_id"):
            result["thumbnail"] = set_long_thumbnail(access, str(result.get("video_id")), Path(thumbnail))
        write_job_summary(result)
        return result
    except Exception as exc:  # noqa: BLE001
        _log("WARN", f"YouTube long upload failed: {type(exc).__name__}: {_scrub(str(exc))}")
        return {"ok": False, "kind": "upload", "error": _scrub(str(exc))}


def write_job_summary(result: dict | None) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY") or ""
    if not path:
        return
    result = result or {"ok": False, "skipped": True, "error": "Tidak ada hasil YouTube."}
    lines = ["## YouTube Short", ""]
    if result.get("skipped") or result.get("kind") == "missing":
        lines += [f"⚠️ Dilewati: {result.get('error') or MISSING_MSG}", ""]
    elif result.get("kind") == "invalid_grant":
        lines += [f"⚠️ **invalid_grant:** {result.get('error') or INVALID_GRANT_MSG}", ""]
    elif result.get("ok"):
        priv = result.get("privacy_status") or "?"
        url = result.get("url") or ""
        if result.get("locked_private"):
            lines += [
                f"✅ Video terunggah, tetapi YouTube **mengunci ke private** (diminta public).",
                f"- URL: {url}",
                f"- privacyStatus: `{priv}`",
                "- Ini kadang terjadi jika kanal belum diizinkan mengunggah sebagai publik, atau ada pembatasan akun.",
                "- Langkah berikutnya: publikasikan aplikasi (homepage + kebijakan privasi) dan isi formulir audit YouTube API bila diminta.",
                "",
            ]
        else:
            lines += [f"✅ Terunggah sebagai `{priv}`.", f"- URL: {url}", ""]
    else:
        lines += [f"⚠️ Gagal unggah YouTube: {result.get('error') or 'kesalahan tidak diketahui'}", ""]
        lines.append("Post Facebook tetap dilanjutkan / sudah berhasil. Job ini tetap hijau.")
        lines.append("")
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="Upload one vertical video to YouTube Shorts")
    p.add_argument("--video", required=True)
    p.add_argument("--hook", default="Rahasia Dunia")
    p.add_argument("--script", default="")
    p.add_argument("--hashtags", default="#RahasiaDunia #Motivasi #Shorts")
    p.add_argument("--base", default=str(Path(__file__).resolve().parent))
    args = p.parse_args(argv)
    res = publish_youtube_short(
        Path(args.base), Path(args.video), args.hook, args.script, args.hashtags,
    )
    write_job_summary(res)
    print(f"YT_OK={int(bool(res.get('ok')))}", flush=True)
    print(f"YT_SKIPPED={int(bool(res.get('skipped')))}", flush=True)
    print(f"YT_KIND={res.get('kind') or ('ok' if res.get('ok') else 'error')}", flush=True)
    print(f"YT_URL={res.get('url') or ''}", flush=True)
    print(f"YT_ID={res.get('video_id') or ''}", flush=True)
    print(f"YT_PRIVACY={res.get('privacy_status') or ''}", flush=True)
    print(f"YT_LOCKED_PRIVATE={int(bool(res.get('locked_private')))}", flush=True)
    if res.get("error"):
        print(f"YT_ERROR={res.get('error')}", flush=True)
    return 0 if res.get("ok") or res.get("skipped") else 1


if __name__ == "__main__":
    raise SystemExit(main())

