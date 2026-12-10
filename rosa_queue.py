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


def load(item, target):
    _gh("run", "download", str(item["workflow_run"]["id"]),
        "--name", item["name"], "--dir", str(target))
    return json.loads((target / "metadata.json").read_text(encoding="utf-8"))


def stage(kind, video, metadata, thumbnail=None):
    import shutil

    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    item_id = str(metadata["topic_id" if kind == "long" else "fact_id"])
    if not item_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in item_id):
        raise ValueError("Invalid Rosa queue item ID")
    name = f"rosa-ready-{kind}-{run_id}-{attempt}-{item_id}"
    target = Path(".rosa-ready") / kind
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(video, target / "video.mp4")
    if thumbnail and thumbnail.is_file():
        shutil.copy2(thumbnail, target / "thumb.jpg")
    (target / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"artifact={name}\n")


def reserved(items):
    return {row["name"].split("-", 5)[-1] for row in items}

