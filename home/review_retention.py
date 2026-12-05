"""Move expired, workflow-tagged review copies to Google Drive Trash."""
import re
from datetime import datetime, timedelta, timezone

from release import DRIVE, REVIEW_FOLDER, call, pages, session_for

PARAREL_FOLDER = "1lgmWz40_Qx2g_0JT2tcohXvX7_A4Kaaz"
HOME_REVIEW = re.compile(r"Komplek-Diamond-Eps-02[.](?:mp4|json)")
PARAREL_REVIEW = re.compile(r"ep[0-9]{2,4}[.](?:mp4|json)")


def expire(session, now):
    cutoff = (now - timedelta(days=7)).isoformat().replace("+00:00", "Z")
    total = 0
    for folder, names in ((REVIEW_FOLDER, HOME_REVIEW), (PARAREL_FOLDER, PARAREL_REVIEW)):
        query = (
            f"'{folder}' in parents and trashed = false and createdTime <= '{cutoff}' "
            "and appProperties has { key='lokiReviewPackage' and value='v1' }"
        )
        rows = list(pages(session, f"{DRIVE}/files", {
            "q": query, "fields": "nextPageToken,files(id,name,parents,createdTime,appProperties)",
            "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
        }, "files"))
        for row in rows:
            if (row.get("parents") != [folder] or not names.fullmatch(row.get("name", "")) or
                    row.get("appProperties", {}).get("lokiReviewPackage") != "v1"):
                continue
            created = datetime.fromisoformat(row["createdTime"].replace("Z", "+00:00"))
            if created.tzinfo is None or now - created < timedelta(days=7):
                continue
            call(session, "PATCH", f"{DRIVE}/files/{row['id']}",
                 params={"supportsAllDrives": "true", "fields": "trashed"},
                 json={"trashed": True})
            total += 1
    print(f"Paket review lewat tujuh hari, jumlah file masuk Sampah: {total}")


if __name__ == "__main__":
    session, _ = session_for("LOKI_GDRIVE")
    expire(session, datetime.now(timezone.utc))
