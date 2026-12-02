"""Only a new job evicts released document caches."""
import os
from pathlib import Path
import re
import shutil
from threading import RLock
import time
from uuid import uuid4

LIMIT = 200_000_000
_LOCK = RLock()
_NAME = re.compile(r"project-\d{19}-[a-f0-9]{32}")


def plain(path):
    return not path.is_symlink() and not path.is_junction()


def size(path):
    if not plain(path):
        raise ValueError(str(path))
    if path.is_dir():
        return sum(size(p) for p in path.iterdir())
    return path.stat().st_size


def new_job(root=None):
    root = Path(root or "temp_doc").absolute()
    if root.resolve() != root:
        raise ValueError("缓存目录不允许链接")
    root.mkdir(exist_ok=True)
    with _LOCK:
        total, candidates = 0, []
        for path in root.iterdir():
            try:
                count = size(path)
                total += count
                if _NAME.fullmatch(path.name) and (path/".umi-project").is_file():
                    candidates.append((path,count))
            except (OSError, ValueError):
                continue
        for path, count in sorted(candidates):
            if total <= LIMIT:
                break
            try:
                # Windows refuses to rename an open lease; a crash closes the handle.
                marker = path/".umi-project"
                if os.name != "nt":
                    import fcntl
                    with marker.open("rb") as f:
                        fcntl.flock(f,fcntl.LOCK_EX | fcntl.LOCK_NB)
                marker.rename(path/".deleting")
                try:
                    if path.resolve().parent == root:
                        shutil.rmtree(path)
                        total -= count
                finally:
                    if path.exists():
                        marker.touch()
            except OSError:
                continue
    return root


class Project:
    def __init__(self, root=None):
        with _LOCK:
            self.path = new_job(root)/f"project-{time.time_ns():019d}-{uuid4().hex}"
            self.path.mkdir()
            self.lease = (self.path/".umi-project").open("xb")
            if os.name != "nt":
                import fcntl
                fcntl.flock(self.lease,fcntl.LOCK_EX)
