"""Archive a verified Home episode, then release it from the correct YouTube channel."""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


HOME_CHANNEL = "UCOkrfk3zUp8NVTrSWPxXfjg"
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
REVIEW_TIME = timedelta(hours=2)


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
        raise SystemExit("Ada lebih dari satu video Home Eps. 2. Perlu dicek di Studio.")
    return matches[0] if matches else (None, False)


def publish(session, token, master):
    from drama_publish import channel_guard

    channel = channel_guard(token, HOME_CHANNEL)
    item, owned_by_workflow = find_episode(session, channel["contentDetails"]["relatedPlaylists"]["uploads"])
    if not item:
        from drama_publish import upload

        item = upload(token, master, {"title":TITLE, "description":DESCRIPTION + "\n\n" + MARKER,
                                      "tags":["Komplek Diamond","Nicol","Kartun Indonesia"]}, "private")
        owned_by_workflow = True
    records = call(session, "GET", f"{YOUTUBE}/videos",
                   params={"id":item, "part":"snippet,status"}).json()["items"]
    if len(records) != 1 or records[0]["snippet"]["channelId"] != HOME_CHANNEL:
        raise SystemExit("ID video tidak terverifikasi sebagai milik Home.")
    status = records[0]["status"]
    if status["privacyStatus"] == "public":
        print(f"Home Eps. 2 sudah publik: https://www.youtube.com/watch?v={item}")
        return
    if not owned_by_workflow:
        raise SystemExit("Sudah ada draf Eps. 2 di Studio. Cocokkan draf sebelum rilis.")
    if MARKER not in records[0]["snippet"].get("description", ""):
        raise SystemExit("Penanda draf Home tidak cocok.")
    if status.get("uploadStatus") == "uploaded":
        print("YouTube masih memproses video. Jadwal berikutnya akan melanjutkan draf yang sama.")
        return
    if status.get("uploadStatus") != "processed":
        raise SystemExit(f"YouTube tidak bisa memproses draf {item}: {status.get('uploadStatus')}")
    result = call(session, "PUT", f"{YOUTUBE}/videos", params={"part":"status"},
                  json={"id":item,"status":{"privacyStatus":"public","selfDeclaredMadeForKids":False,
                                             "containsSyntheticMedia":True,"embeddable":True}}).json()
    if result.get("status", {}).get("privacyStatus") != "public":
        raise SystemExit("YouTube belum mengonfirmasi visibilitas publik.")
    print(f"Home Eps. 2 publik: https://www.youtube.com/watch?v={item}")


def main():
    master = Path("home-state/Komplek-Diamond-Eps-02.mp4")
    if not master.is_file():
        print("Master belum siap. Arsip dan unggah dilanjutkan setelah render berhasil.")
        return
    youtube, token = session_for("HOME_YT")
    channel = channel_guard(token, HOME_CHANNEL)
    item, _ = find_episode(youtube, channel["contentDetails"]["relatedPlaylists"]["uploads"])
    if item:
        result = call(youtube, "GET", f"{YOUTUBE}/videos",
                      params={"id": item, "part": "status"}).json()["items"]
        if result and result[0]["status"]["privacyStatus"] == "public":
            print(f"Home Eps. 2 sudah publik: https://www.youtube.com/watch?v={item}")
            return
    checksum = digest(master, "sha256")
    details = master.with_suffix(".json")
    details.write_text(json.dumps({"id":"nd02","title":TITLE,"description":DESCRIPTION,
                                   "channel":"@homestorye","sha256":checksum}, ensure_ascii=False) + "\n",
                       encoding="utf-8")
    print(f"SHA-256 master: {checksum}")
    drive, _ = session_for("LOKI_GDRIVE")
    archived = [archive(drive, master, "video/mp4", review=True),
                archive(drive, details, "application/json", review=True)]
    ready_since = max(datetime.fromisoformat(row["createdTime"].replace("Z","+00:00")) for row in archived)
    print(f"Paket review terverifikasi di https://drive.google.com/drive/folders/{REVIEW_FOLDER}")
    if datetime.now(timezone.utc) - ready_since < REVIEW_TIME:
        print("Paket review masih dalam jendela dua jam. Jadwal berikutnya akan mencoba lagi.")
        return
    publish(youtube, token, master)


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else "jaringan"
        raise SystemExit(f"Operasi Google gagal ({status}). Jadwal berikutnya bisa melanjutkan.") from None
