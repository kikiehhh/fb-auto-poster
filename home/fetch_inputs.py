"""Materialize explicitly configured Home inputs from Drive without exposing their contents."""
import json
import os
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile
from pathlib import Path

from release import DRIVE, archive, call, digest, pages, session_for

DRIVE_ID = re.compile(r"[A-Za-z0-9_-]{15,}")


def fetch(session, file_id, destination):
    if not DRIVE_ID.fullmatch(file_id):
        raise SystemExit(f"ID Drive untuk {destination.name} belum diisi atau tidak valid.")
    with call(session, "GET", f"{DRIVE}/files/{file_id}", params={"alt":"media","supportsAllDrives":"true"},
              stream=True, timeout=120) as response:
        with destination.open("wb") as stream:
            for chunk in response.iter_content(chunk_size=256*1024):
                stream.write(chunk)


def checkpoint(session, manifest, save):
    folder = os.environ.get("HOME_STATE_FOLDER_ID", "")
    if not DRIVE_ID.fullmatch(folder):
        raise SystemExit("HOME_STATE_FOLDER_ID harus menunjuk folder privat untuk cache produksi.")
    permissions = pages(session, f"{DRIVE}/files/{folder}/permissions",
                        {"supportsAllDrives":"true","fields":"nextPageToken,permissions(type)"}, "permissions")
    if any(item.get("type") not in ("user",) for item in permissions):
        raise SystemExit("Folder cache produksi harus dibatasi ke akun yang ditunjuk.")
    revision = digest(manifest, "sha256")[:16] + "-" + digest(Path("home/render_home_ep02.py"), "sha256")[:12]
    packet = manifest.with_name(f"nd02-progress-{revision}.zip")
    state = Path("home-state")
    state.mkdir(exist_ok=True)
    master = "Komplek-Diamond-Eps-02.mp4"
    if save:
        files = sorted(state.glob("line_*.wav"))
        if (state/master).is_file():
            files.append(state/master)
        if files:
            with ZipFile(packet,"w",ZIP_DEFLATED) as archive_zip:
                for path in files:
                    archive_zip.write(path,path.name)
            archive(session,packet,"application/zip",folder,replace=True)
        return
    query = f"'{folder}' in parents and trashed = false and name = '{packet.name}'"
    items = pages(session,f"{DRIVE}/files",{"q":query,"fields":"nextPageToken,files(id)"},"files")
    file = next(items,None)
    if file is None:
        return
    fetch(session,file["id"],packet)
    with ZipFile(packet) as archive_zip:
        for entry in archive_zip.infolist():
            if entry.filename == master or re.fullmatch(r"line_[0-9a-f]{16}[.]wav",entry.filename):
                archive_zip.extract(entry,state)


def main():
    directory = Path("home-inputs")
    directory.mkdir(exist_ok=True)
    manifest = directory/"nd02.json"
    local_manifest = os.environ.get("HOME_MANIFEST_JSON", "")
    drive_ready = all(os.environ.get(f"LOKI_GDRIVE_{part}") for part in
                      ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN"))
    if len(sys.argv) == 2 and sys.argv[1] == "--save":
        if drive_ready:
            session, _ = session_for("LOKI_GDRIVE")
            checkpoint(session, manifest, True)
        return
    if local_manifest:
        manifest.write_text(local_manifest, encoding="utf-8")
    elif not drive_ready:
        raise SystemExit("Configure HOME_MANIFEST_JSON in GitHub Actions Secrets or connect Drive.")
    if drive_ready:
        session, _ = session_for("LOKI_GDRIVE")
        if not local_manifest:
            fetch(session, os.environ.get("HOME_MANIFEST_FILE_ID", ""), manifest)
    data = json.loads((directory/"nd02.json").read_text(encoding="utf-8"))
    if data.get("episode_id") != "nd02" or data.get("channel") != "@homestorye":
        raise SystemExit("Manifest Drive tidak cocok dengan Home Eps. 2.")
    if not drive_ready:
        return
    checkpoint(session, manifest, False)
    voice_archive = os.environ.get("HOME_VOICE_FILE_ID","")
    if voice_archive:
        fetch(session, voice_archive, directory/"voices.zip")


if __name__ == "__main__":
    main()
