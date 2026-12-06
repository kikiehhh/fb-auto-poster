"""Release a verified Komplek Diamond episode on Pararel Story."""
import argparse
import hashlib
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


PARAREL_CHANNEL = "UCsYXONkxl1DxkmvkLUdhmnA"
NICOL_PLAYLIST = "Kisah Nicol"
NICOL_PLAYLIST_DESCRIPTION = "Komplek Diamond, kisah Nicol dan warga komplek dari sudut pandang Nicol."
NICOL_RELEASE_HOUR = 18
NICOL_PREPARE_HOUR = 13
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
EPISODE_ONE = (
    "Udin Ajak Mantan Preman | Komplek Diamond Eps. 1",
    "Awal kisah Nicol dan Udin di Komplek Diamond. #KomplekDiamond #Nicol",
    "[Komplek Diamond: nd01]",
)
EPISODE_ONE_SHORT = (
    "Udin Ajak Mantan Preman | Komplek Diamond Eps. 1 #Shorts",
    "Cuplikan Komplek Diamond Eps. 1. #KomplekDiamond #Nicol #Shorts",
    "[Komplek Diamond: nd01-short]",
)
EPISODE_TWO = (TITLE, DESCRIPTION, "[Komplek Diamond: nd02]")
EPISODE_ONE_DRIVE = "1ZyMcbkkhMg2fyz63S8j5YpjsKRr0Vglm"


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


def find_episode(session, uploads, episode):
    title_expected, _, marker = episode
    items = pages(session, f"{YOUTUBE}/playlistItems",
                  {"part":"snippet", "playlistId":uploads, "maxResults":50}, "items")
    matches = []
    for item in items:
        snippet = item["snippet"]
        title = snippet.get("title", "")
        marked = marker in snippet.get("description", "")
        same_episode = (
            marker == EPISODE_TWO[2]
            and bool(re.search(r"\b(?:eps?\.?|episode)\s*0?2\b", title, re.I))
            and ("diamond" in title.lower() or "skck" in title.lower())
            and "#shorts" not in title.casefold()
        )
        if marked or title.casefold() == title_expected.casefold() or same_episode:
            matches.append((snippet["resourceId"]["videoId"], marked))
    if len(matches) > 1:
        raise SystemExit("Ada lebih dari satu salinan episode Nicol. Perlu dicek di Studio Pararel Story.")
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


def publish(session, token, master, episode, *, prepare=None, prerequisite=None):
    import yt_guard
    from drama_publish import channel_guard, upload

    title, description, marker = episode
    kind = "short" if episode == EPISODE_ONE_SHORT else "long"
    channel = channel_guard(token, PARAREL_CHANNEL)
    playlist = ensure_playlist(session)
    uploads = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    previous_public = True
    if prerequisite:
        previous, _ = find_episode(session, uploads, prerequisite)
        previous_public = bool(previous and video_record(session, previous)["status"]["privacyStatus"] == "public")
        if kind == "short" and not previous_public:
            print("Menunggu episode sumber Nicol tayang.")
            return False
        if kind == "short":
            description += f"\n\nEpisode penuh: https://youtu.be/{previous}"
    item, owned_by_workflow = find_episode(session, uploads, episode)
    now = datetime.now(WITA)
    target = now.replace(hour=NICOL_RELEASE_HOUR, minute=0, second=0, microsecond=0)
    if episode == EPISODE_TWO and not item and now.hour < NICOL_PREPARE_HOUR:
        print("Menunggu jendela unggah privat Nicol mulai 13.00 WITA.")
        return False
    pre = None
    if not item:
        if not master.is_file() and prepare:
            prepare(master)
        if not master.is_file():
            print("Master Nicol belum siap.")
            return False
        pre = yt_guard.preflight("pararel", kind, master, title, description, token=token)
        if not pre.ok:
            print("Upload Nicol ditunda:", ", ".join(pre.reasons))
            return False
        item = upload(token, master, {"title": title, "description": description + "\n\n" + marker,
                                      "tags": ["Komplek Diamond", "Nicol", "Kartun Indonesia"]}, "private")
        owned_by_workflow = True
        if episode == EPISODE_TWO:
            print(f"Draf Nicol diunggah privat: https://youtu.be/{item}")
            return False
    row = video_record(session, item)
    status = row["status"]
    if status["privacyStatus"] != "public":
        if not previous_public:
            print("Draf tersedia. Menunggu episode pendahulu Nicol tayang.")
            return False
        if not owned_by_workflow or marker not in row["snippet"].get("description", ""):
            raise SystemExit("Penanda draf Nicol tidak cocok.")
        if status.get("publishAt"):
            print(f"Nicol sudah dijadwalkan {status['publishAt']}: https://youtu.be/{item}")
            return False
        for _ in range(12 if prepare else 0):
            if status.get("uploadStatus") != "uploaded":
                break
            import time
            time.sleep(10)
            status = video_record(session, item)["status"]
        if status.get("uploadStatus") == "uploaded":
            print("YouTube masih memproses draf Nicol. Workflow akan melanjutkan draf yang sama.")
            return False
        if status.get("uploadStatus") != "processed":
            raise SystemExit(f"YouTube tidak bisa memproses draf {item}: {status.get('uploadStatus')}")
        pre = pre or yt_guard.preflight("pararel", kind, None, title, description, check_video=False)
        if not pre.ok:
            print("Rilis Nicol ditunda:", ", ".join(pre.reasons))
            return False
        ensure_playlist_item(session, playlist, item)
        desired = {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True, "embeddable": True}
        if episode == EPISODE_TWO and now < target:
            desired.update(privacyStatus="private", publishAt=target.isoformat())
        result = call(session, "PUT", f"{YOUTUBE}/videos", params={"part": "status"},
                      json={"id": item, "status": desired}).json()["status"]
        if "publishAt" in desired:
            actual = datetime.fromisoformat(result["publishAt"].replace("Z", "+00:00"))
            if actual != target or result["privacyStatus"] != "private":
                raise SystemExit("Jadwal tayang Nicol belum dikonfirmasi YouTube.")
            print(f"Nicol dijadwalkan 18.00 WITA: https://youtu.be/{item}")
            return False
        if result["privacyStatus"] != "public":
            raise SystemExit("YouTube belum mengonfirmasi visibilitas publik.")
        yt_guard.record(pre, item, f"https://youtu.be/{item}")
    else:
        ensure_playlist_item(session, playlist, item)
    line = f"{title} publik di Pararel Story: https://youtu.be/{item}"
    print(line)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    return True


def video_record(session, video):
    records = call(session, "GET", f"{YOUTUBE}/videos",
                   params={"id": video, "part": "snippet,status"}).json()["items"]
    if len(records) != 1 or records[0]["snippet"]["channelId"] != PARAREL_CHANNEL:
        raise SystemExit("ID video tidak terverifikasi sebagai milik Pararel Story.")
    return records[0]


def prepare_episode_one(master):
    if all(os.environ.get(f"LOKI_GDRIVE_{part}") for part in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")):
        drive, _ = session_for("LOKI_GDRIVE")
        url = f"{DRIVE}/files/{EPISODE_ONE_DRIVE}"
        params = {"alt": "media", "supportsAllDrives": "true"}
    else:
        # Use the source's existing share setting. The script never changes Drive permissions.
        drive = requests.Session()
        url = "https://drive.usercontent.google.com/download"
        params = {"id": EPISODE_ONE_DRIVE, "export": "download", "confirm": "t"}
    with call(drive, "GET", url, params=params, stream=True, timeout=120) as response, master.open("wb") as output:
        if "text/html" in response.headers.get("Content-Type", "").lower():
            raise SystemExit("Master Nicol Eps. 1 memerlukan akses Drive dari runner.")
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            output.write(chunk)
    subprocess.run(["ffprobe", "-v", "error", str(master)], check=True)


def main():
    from tempfile import TemporaryDirectory

    cli = argparse.ArgumentParser()
    cli.add_argument("--playlist-only", action="store_true")
    cli.add_argument("--episode-one", action="store_true")
    args = cli.parse_args()
    youtube, token = session_for("PARAREL_YT")
    if args.playlist_only:
        from drama_publish import channel_guard

        channel_guard(token, PARAREL_CHANNEL)
        playlist = ensure_playlist(youtube)
        print(f"Playlist Kisah Nicol: https://www.youtube.com/playlist?list={playlist}")
    elif args.episode_one:
        with TemporaryDirectory() as directory:
            master = Path(directory) / "nd01.mp4"
            if publish(youtube, token, master, EPISODE_ONE, prepare=prepare_episode_one):
                def prepare_short(short):
                    if not master.is_file():
                        prepare_episode_one(master)
                    subprocess.run([
                        "ffmpeg", "-v", "error", "-ss", "15", "-i", str(master), "-t", "30",
                        "-filter_complex",
                        "[0:v]split=2[bg][fg];[bg]scale=720:1280:force_original_aspect_ratio=increase,"
                        "crop=720:1280,boxblur=16[back];[fg]scale=720:-2[front];"
                        "[back][front]overlay=0:(H-h)/2",
                        "-map", "0:a:0", "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-movflags", "+faststart", str(short)
                    ], check=True)

                publish(youtube, token, Path(directory) / "nd01-short.mp4", EPISODE_ONE_SHORT,
                        prepare=prepare_short, prerequisite=EPISODE_ONE)
    else:
        publish(youtube, token, Path("home-state/Komplek-Diamond-Eps-02.mp4"),
                EPISODE_TWO, prerequisite=EPISODE_ONE)


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else "jaringan"
        raise SystemExit(f"Operasi Google gagal ({status}). Jadwal berikutnya bisa melanjutkan.") from None
