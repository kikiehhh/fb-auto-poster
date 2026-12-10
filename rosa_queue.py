"""Storage for rendered but unpublished Rosa videos in GitHub Actions artifacts."""
import json
import os
import subprocess
from pathlib import Path

LIMIT = 10


def _gh(*args):
    return subprocess.check_output(("gh", *args), text=True)


def queued(kind, records):
    if not os.environ.get("GITHUB_ACTIONS"):
        return []
    prefix = f"rosa-ready-{kind}-"
    used = {row.get("queue_id") for row in records}
    pages = json.loads(_gh("api", "--paginate", "--slurp",
                           "repos/{owner}/{repo}/actions/artifacts?per_page=100"))
    return sorted(
        (row for page in pages for row in page["artifacts"]
         if not row["expired"] and row["name"].startswith(prefix) and row["name"] not in used),
        key=lambda row: (row["created_at"], row["id"]),
    )


def crypt(source, dest, decrypt=False):
    if not os.environ.get("YT_CLIENT_SECRET"):
        raise RuntimeError("Rosa reserve encryption key is unavailable.")
    args = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt",
            "-pass", "env:YT_CLIENT_SECRET", "-in", str(source), "-out", str(dest)]
    if decrypt:
        args.insert(2, "-d")
    subprocess.run(args, check=True)


def load(item, target):
    _gh("run", "download", str(item["workflow_run"]["id"]),
        "--name", item["name"], "--dir", str(target))
    bundle = target / "reserve.tar.gz"
    crypt(target / "reserve.enc", bundle, decrypt=True)
    import tarfile

    with tarfile.open(bundle, "r:gz") as archive:
        for member in archive.getmembers():
            if member.name not in {"video.mp4", "thumb.jpg", "metadata.json"} or not member.isfile():
                raise ValueError("Unexpected file in Rosa reserve.")
            archive.extract(member, target, filter="data")
    return json.loads((target / "metadata.json").read_text(encoding="utf-8"))


def stage(kind, video, metadata, thumbnail=None):
    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    item_id = str(metadata["topic_id" if kind == "long" else "fact_id"])
    if not item_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in item_id):
        raise ValueError("Invalid Rosa queue item ID")
    name = f"rosa-ready-{kind}-{run_id}-{attempt}-{item_id}"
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


def reserved(items):
    return {row["name"].split("-", 5)[-1] for row in items}

