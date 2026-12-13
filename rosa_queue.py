"""Storage for rendered but unpublished Rosa videos in GitHub Actions artifacts."""
import json
import os
import re
import subprocess
from pathlib import Path

LIMIT = 10
KIND_FIELDS = {"short": "fact_id", "long": "topic_id"}
ARTIFACT_NAME = re.compile(
    r"rosa-ready-(short|long)-([1-9][0-9]*)-([1-9][0-9]*)-([A-Za-z0-9_-]+)"
)


def _artifact_identity(name):
    match = ARTIFACT_NAME.fullmatch(name) if isinstance(name, str) else None
    if not match:
        return None
    kind, run_id, _attempt, item_id = match.groups()
    return kind, int(run_id), item_id


def _ready_entries(kind, rows, records):
    # Count unique, still-unpublished items staged by Rosa's own runs.
    field = KIND_FIELDS[kind]
    used_names = {row.get("queue_id") for row in records}
    used_items = {str(row.get(field) or "") for row in records}
    possible = []
    for row in rows:
        name = row.get("name")
        identity = _artifact_identity(name)
        run = row.get("workflow_run") or {}
        try:
            is_eligible = (
                identity and identity[0] == kind and int(run["id"]) == identity[1]
                and row.get("expired") is False and row["size_in_bytes"] > 0
                and name not in used_names and identity[2] not in used_items
                and isinstance(row["created_at"], str) and isinstance(row["id"], int)
            )
        except (KeyError, TypeError, ValueError):
            continue
        if is_eligible:
            possible.append((row, identity[2]))
    selected = []
    seen = set()
    for row, item_id in sorted(possible, key=lambda pair: (pair[0]["created_at"], pair[0]["id"])):
        if item_id not in seen:
            selected.append(row)
            seen.add(item_id)
    return selected


def _summary(line):
    print(line, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as output:
            output.write(line + "\n")


def _gh(*args):
    return subprocess.check_output(("gh", *args), text=True)


def enabled():
    return os.environ.get("ROSA_RESERVE_ENABLED", "1") != "0"


def queued(kind, records):
    if not enabled() or not os.environ.get("GITHUB_ACTIONS"):
        return []
    # Raise on inventory failure: an API error must not look like zero stock.
    pages = json.loads(_gh("api", "--paginate", "--slurp",
                           "repos/{owner}/{repo}/actions/artifacts?per_page=100"))
    rows = (row for page in pages for row in page["artifacts"])
    ready = _ready_entries(kind, rows, records)
    _summary(f"Cadangan Rosa {kind} siap dan belum tayang: {len(ready)}/{LIMIT}.")
    return ready


def crypt(source, dest, decrypt=False):
    if not os.environ.get("YT_CLIENT_SECRET"):
        raise RuntimeError("Rosa reserve encryption key is unavailable.")
    args = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt",
            "-pass", "env:YT_CLIENT_SECRET", "-in", str(source), "-out", str(dest)]
    if decrypt:
        args.insert(2, "-d")
    subprocess.run(args, check=True)


def load(item, target):
    identity = _artifact_identity(item.get("name"))
    if not identity or int(item["workflow_run"]["id"]) != identity[1]:
        raise ValueError("Rosa reserve name does not match its workflow run.")
    _gh("run", "download", str(item["workflow_run"]["id"]),
        "--name", item["name"], "--dir", str(target))
    bundle = target / "reserve.tar.gz"
    crypt(target / "reserve.enc", bundle, decrypt=True)
    import tarfile

    with tarfile.open(bundle, "r:gz") as archive:
        seen = set()
        for member in archive.getmembers():
            if (member.name not in {"video.mp4", "thumb.jpg", "metadata.json"}
                    or member.name in seen or not member.isfile()
                    or member.size <= 0
                    or (member.name == "metadata.json" and member.size > 1024 * 1024)):
                raise ValueError("Unexpected file in Rosa reserve.")
            archive.extract(member, target, filter="data")
            seen.add(member.name)
    if not {"video.mp4", "metadata.json"}.issubset(seen):
        raise ValueError("Rosa reserve is missing the video or metadata.")
    metadata = json.loads((target / "metadata.json").read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or str(metadata.get(KIND_FIELDS[identity[0]])) != identity[2]:
        raise ValueError("Rosa reserve topic does not match its artifact name.")
    return metadata


def stage(kind, video, metadata, thumbnail=None):
    if not enabled():
        raise RuntimeError("Cadangan render Rosa dinonaktifkan.")
    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    item_id = str(metadata.get(KIND_FIELDS[kind]) or "")
    if not item_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in item_id):
        raise ValueError("Invalid Rosa queue item ID")
    name = f"rosa-ready-{kind}-{run_id}-{attempt}-{item_id}"
    if not _artifact_identity(name) or not video.is_file() or not video.stat().st_size:
        raise ValueError("Cannot stage an invalid or empty Rosa reserve.")
    target = Path(".rosa-ready") / kind
    target.mkdir(parents=True, exist_ok=True)
    import tarfile
    import tempfile

    with tempfile.TemporaryDirectory(prefix="rosa-stage-") as directory:
        work = Path(directory)
        raw_meta = work / "metadata.json"
        raw_meta.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
        bundle = work / "reserve.tar.gz"
        with tarfile.open(bundle, "w:gz", compresslevel=1) as archive:
            archive.add(video, arcname="video.mp4")
            if thumbnail and thumbnail.is_file():
                archive.add(thumbnail, arcname="thumb.jpg")
            archive.add(raw_meta, arcname="metadata.json")
        crypt(bundle, target / "reserve.enc")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"artifact={name}\n")
    _summary(f"Render Rosa {kind} selesai: {item_id}. Masuk stok setelah unggah artefak sukses.")


def reserved(items):
    return {identity[2] for row in items if (identity := _artifact_identity(row.get("name")))}

