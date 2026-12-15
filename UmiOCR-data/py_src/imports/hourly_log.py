"""One UTF-8 JSON record per line. Only the host writes the application's hourly files."""
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
import re
import time

ERROR_BYTES = 10 * 1024**2
DEBUG_BYTES = 100 * 1024**2
RETENTION = timedelta(days=10)
NAME = re.compile(r"(\d{4}\.\d{2}\.\d{2})_(\d\d)-(\d\d)(_debug)?\.log\Z")
LEGACY = re.compile(r".+\.log(?:\.\d+)?|log_.+\.jsonl\.txt(?:\.\d+)?|.+\.jsonl", re.I)
SECRET = re.compile(r"""(?i)\b(authorization|password|access[_-]?token|api[_-]?key)\b["']?\s*[:=]\s*"""
                    r"""(?:"[^"]*"|'[^']*'|(?:bearer\s+)?[^\s,;]+)""")
IMAGE = re.compile(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+")


def clean(text):
    return IMAGE.sub("<image>", SECRET.sub(r"\1=<redacted>", str(text)))


def hour_name(now, debug):
    return f"{now:%Y.%m.%d_%H}-{(now.hour + 1) % 24:02d}{'_debug' if debug else ''}.log"


def timestamp(name):
    match = NAME.fullmatch(name)
    if not match:
        return None
    day, start, end, debug = match.groups()
    try:
        if (int(start) + 1) % 24 == int(end):
            return datetime.strptime(day + start, "%Y.%m.%d%H"), bool(debug)
    except ValueError:
        pass
    return None


def plain(path):
    return not path.is_symlink() and not path.is_junction()


class HourlyLog(logging.Handler):
    def __init__(self, root):
        super().__init__(logging.ERROR)
        self.root = Path(root).absolute()
        self.debug = False
        self._file = None
        self._path = None
        self._total = 0
        self._next_scan = 0
        self._next_flush = 0

    @property
    def limit(self):
        return DEBUG_BYTES if self.debug else ERROR_BYTES

    def _close(self):
        if self._file is not None:
            self._file.close()
        self._file = self._path = None

    def flush(self):
        with self.lock:
            if self._file is not None:
                self._file.flush()

    def close(self):
        with self.lock:
            self._close()
        super().close()

    def configure(self, debug, now=None):
        with self.lock:
            self.debug = debug
            self.setLevel(logging.DEBUG if debug else logging.ERROR)
            self._close()
            self._prune(now or datetime.now())

    def maintain(self):
        # Also expire old hours while the application is idle in ERROR mode.
        with self.lock:
            try:
                self._prune(datetime.now())
            except OSError:
                self._next_scan = 0

    def _prune(self, now, incoming=0):
        self._close()
        if not plain(self.root):
            raise OSError("Refusing to manage a linked log directory")
        self.root.mkdir(exist_ok=True, parents=True)
        self._total = 0
        rows = []
        for path in self.root.iterdir():
            try:
                if not plain(path) or not path.is_file():
                    continue
                key = timestamp(path.name)
                if not key:
                    if LEGACY.fullmatch(path.name):
                        path.unlink()
                    continue
                start, is_debug = key
                info = path.stat()
                size = info.st_size
                if info.st_nlink != 1:
                    continue
                if start <= now - RETENTION or size > self.limit:
                    path.unlink()
                    continue
                # When returning to ERROR, erase debug files before any ordinary hour.
                rows.append((not self.debug and not is_debug, start, path, size))
                self._total += size
            except OSError:
                continue
        current = self.root / hour_name(now, self.debug)
        for _, _, path, size in sorted(rows):
            if self._total + incoming <= self.limit:
                break
            try:
                if path == current and incoming and size:
                    # Keep complete, recent records. Reclaim a batch to avoid per-line rewrites.
                    reserve = max(self.limit // 8, self._total + incoming - self.limit)
                    with path.open("r+b") as stream:
                        stream.seek(min(size, reserve))
                        stream.readline()
                        tail = stream.read()
                        stream.seek(0)
                        stream.write(tail)
                        stream.truncate()
                    self._total -= size - len(tail)
                else:
                    path.unlink()
                    self._total -= size
            except OSError:
                continue
        self._next_scan = time.monotonic() + 60

    def emit(self, record):
        try:
            if record.levelno < self.level:
                return
            now = datetime.fromtimestamp(record.created)
            path = self.root / hour_name(now, self.debug)
            item = dict(time=now.strftime("%Y-%m-%d %H:%M:%S.%f"), level=record.levelname,
                        source=record.name, message=clean(record.getMessage()), file=record.filename,
                        line=record.lineno, function=record.funcName, thread=record.threadName,
                        pid=record.process)
            if record.exc_info:
                item["exception"] = clean(logging.Formatter().formatException(record.exc_info))
            if record.stack_info:
                item["stack"] = clean(record.stack_info)
            raw = (json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8", "backslashreplace")
            if len(raw) > self.limit:
                raw = (json.dumps(dict(time=item["time"], level=record.levelname,
                                       message="Single log record exceeds log capacity")) + "\n").encode()
            clock = time.monotonic()
            if path != self._path or self._total + len(raw) > self.limit or clock >= self._next_scan:
                self._prune(now, len(raw))
                if self._total + len(raw) > self.limit:
                    return
            if self._file is None:
                if not plain(path) or (path.exists() and path.stat().st_nlink != 1):
                    return
                self._file = path.open("ab")
                self._path = path
            self._file.write(raw)
            self._total += len(raw)
            if record.levelno >= logging.ERROR or clock >= self._next_flush:
                self._file.flush()
                self._next_flush = clock + 0.25
        except Exception:
            self.handleError(record)
