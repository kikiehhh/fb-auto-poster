"""Release a verified Komplek Diamond episode on Pararel Story."""
import argparse
import hashlib
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


PARAREL_CHANNEL = "UCsYXONkxl1DxkmvkLUdhmnA"
NICOL_PLAYLIST = "Kisah Nicol"
NICOL_PLAYLIST_DESCRIPTION = "Komplek Diamond, kisah Nicol dan warga komplek dari sudut pandang Nicol."
NICOL_RELEASE_HOUR = 19
WITA = timezone(timedelta(hours=8))
REVIEW_FOLDER = "1qvejD4wh1gm0Kwic16IP3kVfqqShzHYi"
DRIVE = "https://www.googleapis.com/drive/v3"
YOUTUBE = "https://www.googleapis.com/youtube/v3"
FILES = "id,name,createdTime,md5Checksum,parents,webViewLink,appProperties"
TITLE = "SKCK dan Masa Lalu | Komplek Diamond Eps. 2"
DESCRIPTION = (
    "Nicol mengurus berkas untuk mulai bekerja sebagai pengemudi. Lirikan di loket "
    "membawanya kembali ke masa lalu, lalu Om Dedi menyerahkan kunci yang membuka jalan baru.\n\n"
    "#KomplekDiamond #Nicol #KartunIndonesia"
)
MARKER = "[Komplek Diamond: nd02]"


def call(session, method, url, **kwargs):
    response = session.request(method, url, timeout=kwargs.pop("timeout", 45), **kwargs)
    response.raise_for_status()
    return response


def session_for(prefix):
    params = {key: os.environ.get(f"{prefix}_{key.upper()}", "") for key in
              ("client_id", "client_secret", "refresh_token")}
    if not all(params.values()):
        raise SystemExit(f"Konfigurasi OAuth {prefix} belum lengkap.")
    response = requests.post("https://oauth2.googleapis.com/token",
                             data={**params, "grant_type": "refresh_token"}, timeout=45)
    if not response.ok:
        raise SystemExit(f"OAuth {prefix} gagal (HTTP {response.status_code}).")
    token = response.json()["access_token"]
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{token}", flush=True)
    session = requests.Session()
    session.headers["Authorization"] = "Bearer " + token
    return session, token


def pages(session, url, params, field):
    params = dict(params)
    while True:
        data = call(session, "GET", url, params=params).json()
        yield from data.get(field, [])
        if not data.get("nextPageToken"):
            return
        params["pageToken"] = data["nextPageToken"]


def digest(path, algorithm):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def archive(session, path, mime, folder=REVIEW_FOLDER, *, replace=False, review=False):
    checksum = digest(path, "md5")
    query = (f"'{folder}' in parents and trashed = false and "
             f"name = '{path.name}'")
    params = {"q": query, "fields": f"nextPageToken,files({FILES})",
              "supportsAllDrives":"true", "includeItemsFromAllDrives":"true"}
    existing = list(pages(session, f"{DRIVE}/files", params, "files"))
    for item in existing:
        if item.get("md5Checksum") == checksum and (not review or
                (item.get("appProperties", {}).get("lokiReviewPackage") == "v1" and
                 datetime.now(timezone.utc) - datetime.fromisoformat(
                     item["createdTime"].replace("Z", "+00:00")) < timedelta(days=7))):
            return item
    target = "https://www.googleapis.com/upload/drive/v3/files"
    method, metadata = "POST", {"name":path.name, "parents":[folder], "mimeType":mime}
    if review:
        metadata["appProperties"] = {"lokiReviewPackage": "v1"}
    if replace and existing:
        method, target, metadata = "PATCH", f"{target}/{existing[0]['id']}", {"mimeType":mime}
    start = call(session, method, target,
                 params={"uploadType":"resumable", "fields":FILES, "supportsAllDrives":"true"},
                 json=metadata,
                 headers={"X-Upload-Content-Type":mime, "X-Upload-Content-Length":str(path.stat().st_size)})
    location = start.headers["Location"]
    if not location.startswith("https://www.googleapis.com/upload/drive/"):
        raise SystemExit("Drive mengembalikan alamat sesi unggah yang tidak dikenal.")
    with path.open("rb") as stream:
        result = call(session, "PUT", location, data=stream, headers={"Content-Type":mime}, timeout=900).json()
    if (result.get("md5Checksum") != checksum or folder not in result.get("parents", []) or
            (review and result.get("appProperties", {}).get("lokiReviewPackage") != "v1")):
        raise SystemExit("Salinan review gagal diverifikasi.")
    return result


def find_episode(session, uploads):
    items = pages(session, f"{YOUTUBE}/playlistItems",
                  {"part":"snippet", "playlistId":uploads, "maxResults":50}, "items")
    matches = []
    for item in items:
        snippet = item["snippet"]
        title = snippet.get("title", "")
        marked = MARKER in snippet.get("description", "")
        same_episode = bool(re.search(r"\b(?:eps?\.?|episode)\s*0?2\b", title, re.I)) and (
            "diamond" in title.lower() or "skck" in title.lower())
        if marked or title.casefold() == TITLE.casefold() or same_episode:
            matches.append((snippet["resourceId"]["videoId"], marked))
    if len(matches) > 1:
        raise SystemExit("Ada lebih dari satu video Home Eps. 2. Perlu dicek di Studio Pararel Story.")
    return matches[0] if matches else (None, False)


def ensure_playlist(session):
    items = pages(session, f"{YOUTUBE}/playlists",
                  {"part": "snippet,status", "mine": "true", "maxResults": 50}, "items")
    matches = [entry for entry in items
               if entry["snippet"]["title"].strip().casefold() == NICOL_PLAYLIST.casefold()]
    if len(matches) > 1:
        raise SystemExit("Ada lebih dari satu playlist Kisah Nicol di Pararel Story.")
    if matches:
        playlist = matches[0]
    else:
        playlist = call(session, "POST", f"{YOUTUBE}/playlists",
                        params={"part": "snippet,status"},
                        json={"snippet": {"title": NICOL_PLAYLIST,
                                          "description": NICOL_PLAYLIST_DESCRIPTION,
                                          "defaultLanguage": "id"},
                              "status": {"privacyStatus": "public"}}).json()
    if (playlist["snippet"]["channelId"] != PARAREL_CHANNEL or
            playlist["status"]["privacyStatus"] != "public"):
        raise SystemExit("Playlist Kisah Nicol harus publik dan milik Pararel Story.")
    return playlist["id"]


def ensure_playlist_item(session, playlist, video):
    items = pages(session, f"{YOUTUBE}/playlistItems",
                  {"part": "snippet", "playlistId": playlist, "videoId": video}, "items")
    if any(entry["snippet"]["resourceId"]["videoId"] == video for entry in items):
        return
    added = call(session, "POST", f"{YOUTUBE}/playlistItems", params={"part": "snippet"},
                 json={"snippet": {"playlistId": playlist,
                                   "resourceId": {"kind": "youtube#video", "videoId": video}}}).json()
    if (added["snippet"]["playlistId"] != playlist or
            added["snippet"]["resourceId"]["videoId"] != video):
        raise SystemExit("YouTube belum mengonfirmasi penempatan video di Kisah Nicol.")


def publish(session, token, master):
    import yt_guard
    from drama_publish import channel_guard, upload

    channel = channel_guard(token, PARAREL_CHANNEL)
    playlist = ensure_playlist(session)
    print(f"Playlist Kisah Nicol: https://www.youtube.com/playlist?list={playlist}")
    item, owned_by_workflow = find_episode(session, channel["contentDetails"]["relatedPlaylists"]["uploads"])
    if not item:
        if not master.is_file():
            print("Master Nicol belum siap. Workflow akan melanjutkan setelah render berhasil.")
            return
        if datetime.now(WITA).hour < NICOL_RELEASE_HOUR:
            print("Master Nicol siap. Menunggu slot rilis 19.00 WITA.")
            return
        pre = yt_guard.preflight("pararel", "long", master, TITLE, DESCRIPTION, token=token)
        if not pre.ok:
            print("Upload Nicol ditunda oleh pemeriksaan Pararel:", ", ".join(pre.reasons))
            return
        item = upload(token, master, {"title": TITLE, "description": DESCRIPTION + "\n\n" + MARKER,
                                      "tags": ["Komplek Diamond", "Nicol", "Kartun Indonesia"]}, "private")
        owned_by_workflow = True
    records = call(session, "GET", f"{YOUTUBE}/videos",
                   params={"id": item, "part": "snippet,status"}).json()["items"]
    if len(records) != 1 or records[0]["snippet"]["channelId"] != PARAREL_CHANNEL:
        raise SystemExit("ID video tidak terverifikasi sebagai milik Pararel Story.")
    status = records[0]["status"]
    if status["privacyStatus"] != "public":
        if not owned_by_workflow or MARKER not in records[0]["snippet"].get("description", ""):
            raise SystemExit("Sudah ada draf Nicol Eps. 2 di Studio. Cocokkan draf sebelum rilis.")
        if datetime.now(WITA).hour < NICOL_RELEASE_HOUR:
            print("Draf Nicol akan dirilis mulai 19.00 WITA.")
            return
        if status.get("uploadStatus") == "uploaded":
            print("YouTube masih memproses video. Jadwal berikutnya akan melanjutkan draf yang sama.")
            return
        if status.get("uploadStatus") != "processed":
            raise SystemExit(f"YouTube tidak bisa memproses draf {item}: {status.get('uploadStatus')}")
        pre = yt_guard.preflight("pararel", "long", None, TITLE, DESCRIPTION, check_video=False)
        if not pre.ok:
            print("Rilis Nicol ditunda oleh pemeriksaan Pararel:", ", ".join(pre.reasons))
            return
        # Add the private draft first, so a playlist error leaves it safe to retry.
        ensure_playlist_item(session, playlist, item)
        result = call(session, "PUT", f"{YOUTUBE}/videos", params={"part": "status"},
                      json={"id": item, "status": {"privacyStatus": "public",
                                                   "selfDeclaredMadeForKids": False,
                                                   "containsSyntheticMedia": True,
                                                   "embeddable": True}}).json()
        if result.get("status", {}).get("privacyStatus") != "public":
            raise SystemExit("YouTube belum mengonfirmasi visibilitas publik.")
        if not yt_guard.record(pre, item, f"https://www.youtube.com/watch?v={item}"):
            print("Rilis Nicol terkonfirmasi, tetapi catatan kuota GitHub belum tersimpan.")
    else:
        ensure_playlist_item(session, playlist, item)
    line = f"Nicol Eps. 2 publik di Pararel Story: https://www.youtube.com/watch?v={item}"
    print(line)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--playlist-only", action="store_true")
    args = cli.parse_args()
    youtube, token = session_for("PARAREL_YT")
    if args.playlist_only:
        from drama_publish import channel_guard

        channel_guard(token, PARAREL_CHANNEL)
        playlist = ensure_playlist(youtube)
        print(f"Playlist Kisah Nicol: https://www.youtube.com/playlist?list={playlist}")
    else:
        publish(youtube, token, Path("home-state/Komplek-Diamond-Eps-02.mp4"))


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else "jaringan"
        raise SystemExit(f"Operasi Google gagal ({status}). Jadwal berikutnya bisa melanjutkan.") from None
