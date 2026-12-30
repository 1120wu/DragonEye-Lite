"""Cache ownership, serialization and cleanup shared by MCP and the Mac UI."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path.home()/"Movies"/"DragonEye Lite"
BASE = ROOT/".ai-cache"
WATCH = re.compile(r"watch-[a-z0-9_]{8}")
LEGACY_SPEECH = re.compile(r"speech-(?:vad1-)?[0-9a-f]{64}\.json")
OWNED = re.compile(r"(?:[0-9]{4}\.jpg|index\.(?:csv|json)|session\.json|timing\.txt|transcript\.json|audio\.wav|ocr-v1\.json|ocr-original\.json|ui(?:-speech)?\.json)")
TTL = 86400


@contextmanager
def locked(wait=True):
    if ROOT.is_symlink() or BASE.is_symlink():
        raise ValueError("缓存目录无效")
    BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd = os.open(BASE/".lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield
    finally:
        os.close(fd)


def legacy_session(folder):
    marker = folder/"session.json"
    if marker.is_symlink() or not marker.is_file():
        return False
    try:
        data = json.loads(marker.read_text())["data"]
        return data["watch_id"]==folder.name and data["folder"]==str(folder)
    except (OSError,ValueError,KeyError,TypeError):
        return False


def files(folder):
    # Never follow a manifest path or recursively delete a user directory.
    for p in folder.iterdir():
        if p.is_symlink():
            continue
        if p.is_file() and OWNED.fullmatch(p.name):
            yield p
        elif folder.parent==BASE and p.is_dir() and p.name=="inbox":
            for child in p.iterdir():
                if (not child.is_symlink() and child.is_file() and
                    re.fullmatch("ai-"+folder.name+r"\.[a-zA-Z0-9]+",child.name)):
                    yield child
        elif folder.parent==BASE and p.is_dir() and re.fullmatch(r"ocr-[a-z0-9_]{8}",p.name):
            for child in p.iterdir():
                if not child.is_symlink() and child.is_file() and re.fullmatch(r"[0-9]{3}\.png",child.name):
                    yield child


def remove(folder):
    if (folder.parent not in (BASE,ROOT/"out") or folder.parent.is_symlink()
            or not WATCH.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir()):
        return 0
    if folder.parent!=BASE and not legacy_session(folder):
        return 0
    total = 0
    for path in list(files(folder)):
        size = path.stat().st_size
        path.unlink()
        total += size
    for child in folder.glob("ocr-*"):
        if re.fullmatch(r"ocr-[a-z0-9_]{8}",child.name) and child.is_dir() and not child.is_symlink() and not any(child.iterdir()):
            child.rmdir()
    inbox = folder/"inbox"
    if folder.parent==BASE and not inbox.is_symlink() and inbox.is_dir() and not any(inbox.iterdir()):
        inbox.rmdir()
    if not any(folder.iterdir()):
        folder.rmdir()
    return total


def manage(action):
    if action not in ("status","clear","expire"):
        raise ValueError("无效的缓存操作")
    total = released = count = 0
    for base in ([BASE] if action=="expire" else [BASE,ROOT/"out"]):
        if base.is_symlink() or not base.is_dir():
            continue
        for folder in list(base.iterdir()):
            if folder.is_symlink():
                continue
            if base!=BASE and folder.is_file() and LEGACY_SPEECH.fullmatch(folder.name):
                size = folder.stat().st_size
                if action=="clear":
                    folder.unlink()
                    released += size
                else:
                    total += size
                continue
            if not WATCH.fullmatch(folder.name) or not folder.is_dir():
                continue
            if base!=BASE and not legacy_session(folder):
                continue
            if action=="expire" and time.time()-folder.stat().st_mtime < TTL:
                continue
            if action=="status":
                count += 1
                total += sum(p.stat().st_size for p in files(folder))
            else:
                released += remove(folder)
    return dict(bytes=total,sessions=count,released_bytes=released)


if __name__=="__main__":
    with locked(wait=False):
        print(json.dumps(manage(sys.argv[1])))
