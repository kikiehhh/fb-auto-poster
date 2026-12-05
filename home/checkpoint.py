"""Checkpoint the current Home episode without exposing production assets in Actions cache."""
import base64
import hashlib
import io
import os
import re
import sys
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from cryptography.fernet import Fernet, InvalidToken

STATE = Path("home-state")
PACKAGE = Path("home-checkpoint.bin")
MASTER = "Komplek-Diamond-Eps-02.mp4"
TAKE = re.compile(r"line_[0-9a-f]{16}\.wav")


def checkpoint(mode):
    if mode == "restore" and not PACKAGE.is_file():
        return
    secret = os.environ["HOME_CHECKPOINT_KEY"]
    if not secret:
        raise SystemExit("Home checkpoint encryption key is unavailable.")
    key = hashlib.sha256(b"loki-home-checkpoint-v1\0" + secret.encode()).digest()
    cipher = Fernet(base64.urlsafe_b64encode(key))
    if mode == "save":
        payload = io.BytesIO()
        with ZipFile(payload, "w", ZIP_STORED) as archive:
            for path in sorted(STATE.iterdir()):
                if path.is_file() and (path.name == MASTER or TAKE.fullmatch(path.name)):
                    archive.write(path, path.name)
        PACKAGE.write_bytes(cipher.encrypt(payload.getvalue()))
        return
    try:
        payload = cipher.decrypt(PACKAGE.read_bytes())
    except InvalidToken:
        print("Previous Home checkpoint could not be opened. Continuing with available audio.")
        return
    STATE.mkdir(exist_ok=True)
    with ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if (name == MASTER or TAKE.fullmatch(name)) and not (STATE / name).exists():
                archive.extract(name, STATE)


if __name__ == "__main__":
    checkpoint(sys.argv[1])
