"""Offline Markdown preview with bounded raster snapshots."""
import base64
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote
from hashlib import sha256
from PySide6.QtCore import QObject, Property, QUrl, Slot

MAX_DOCUMENT_BYTES = 16 * 1024 * 1024
MAX_ASSETS_BYTES = 128 * 1024 * 1024
CHUNK_SIZE = 6144
TRANSFER_SIZE = 262144

def initialize_preview():
    os.environ["QT_WEBVIEW_PLUGIN"] = "webview2"
    from PySide6.QtWebView import QtWebView
    QtWebView.initialize()


def _plain_file(path, root):
    path, root = Path(path).absolute(), Path(root).absolute()
    path.relative_to(root)
    for node in (path, *path.parents):
        if node.is_symlink() or node.is_junction(): raise ValueError("链接不允许用于结果预览")
    if path.resolve() != path or not path.is_file(): raise ValueError("无效的结果资产")
    return path


def _raster_mime(content):
    if content.startswith(b"\x89PNG\r\n\x1a\n"): return "image/png"
    if content.startswith(b"\xff\xd8\xff"): return "image/jpeg"
    if content[:6] in (b"GIF87a", b"GIF89a"): return "image/gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP": return "image/webp"
    return None  # 不向识别 HTML 开放 SVG、HTML 或任意二进制。


def _segments(text):
    """Break long pages on blank lines outside code, math and HTML tables."""
    if len(text) <= CHUNK_SIZE:
        yield text
        return
    start = offset = depth = 0
    fence = math = ""
    for line in text.splitlines(keepends=True):
        offset += len(line)
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
        if fence:
            continue
        value = line.strip()
        if math:
            if value.endswith(math):
                math = ""
            continue
        if value.startswith(("$$", "\\[")):
            end = "$$" if value.startswith("$$") else "\\]"
            if not value[2:].endswith(end):
                math = end
        if "<" in line:
            depth += len(re.findall(r"<(?:div|table|pre)\b", line, re.I))
            depth = max(0, depth - len(re.findall(r"</(?:div|table|pre)\s*>", line, re.I)))
        if not value and not math and not depth and offset - start >= CHUNK_SIZE:
            yield text[start:offset]
            start = offset
    if start < len(text):
        yield text[start:]


def _pages(markdown, spans):
    if not spans:
        yield 0, markdown
        return
    # The offsets supplied by QML are UTF-16 code units, not Python code points.
    raw = markdown.encode("utf-16-le")
    cursor = 0
    for page, start, end in spans:
        start, end = int(start), int(end)
        if not cursor <= start <= end <= len(raw) // 2:
            break
        yield page, raw[cursor*2:end*2].decode("utf-16-le")
        cursor = end
    if cursor * 2 < len(raw):
        yield "tail", raw[cursor*2:].decode("utf-16-le")


def _index(markdown, records, spans, revision, root):
    if len(markdown.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        return [], {}, "size"
    aliases, paths, chunks, sections = {}, {}, [], []
    for i, record in enumerate(records):
        if not isinstance(record, dict) or not record.get("path"):
            continue
        path = Path(str(record["path"])).absolute()
        if not path.is_relative_to(root):
            continue
        key = str(i)
        paths[key] = path
        refs = [str(path), path.as_posix(), path.as_uri(), record.get("uri"), record.get("source")]
        refs.extend(record.get("sourceReferences") or [])
        for ref in refs:
            if isinstance(ref, str) and ref:
                for name in (ref, unquote(ref)):
                    if aliases.setdefault(name, key) != key:
                        aliases[name] = None
    for page, text in _pages(markdown, spans):
        for i, part in enumerate(_segments(text)):
            if not part.strip():
                continue
            chunks.append(part)
            sections.append([f"{page}:{i}", sha256(part.encode()).hexdigest(), len(part),
                             part.count("\n"), part.count("![") + part.count("<img")])
    config = {"revision": revision, "assets": aliases, "sections": sections}
    return chunks, paths, json.dumps(config)


def _read_image(path, root, remaining, cached):
    # Only the host resolves a recorded path. Tiles always use this same validated snapshot.
    try:
        if cached is None:
            path = _plain_file(path, root)
            limit = remaining
            if path.stat().st_size > limit:
                return None, ""
            with path.open("rb") as stream:
                cached = stream.read(limit + 1)
            if len(cached) > limit:
                return None, ""
        mime = _raster_mime(cached)
        if mime:
            return cached, "data:" + mime + ";base64," + base64.b64encode(cached).decode("ascii")
    except (OSError, ValueError):
        pass
    return None, ""


class MarkdownPreviewConnector(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._asset_root = Path.cwd() / "temp_doc"
        self._chunks = []
        self._revision = 0
        self._rasters = {}
        self._job = self._index = None
        self._transfer = iter(())
        self._image = None
        self._paths = {}
        self._total = 0

    @Property(bool, constant=True)
    def available(self):
        import winreg
        key = r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as handle:
                    if winreg.QueryValueEx(handle, "pv")[0] not in ("", "0.0.0.0"):
                        return True
            except OSError:
                pass
        return False

    @Property(QUrl, constant=True)
    def shellUrl(self):
        return QUrl.fromLocalFile(str(Path(__file__).resolve().parents[2] / "qt_res/preview/index.html"))

    @Slot(str, "QVariant", "QVariant")
    def prepare(self, markdown, records, spans):
        if hasattr(records, "toVariant"):
            records = records.toVariant()
        if hasattr(spans, "toVariant"):
            spans = spans.toVariant()
        for future in (self._job, self._index):
            if future:
                future.cancel()
        self._revision += 1
        self._job = None
        self._transfer = iter(())
        records = records if isinstance(records, (list, tuple)) else []
        self._index = _pool().submit(_index, markdown, records, spans or [], self._revision, self._asset_root)

    def _send(self, kind, job, text):
        # Bound each WebView2 call even for a single large figure or fenced block.
        prefix = "umiPreview.receive(" + json.dumps([kind, job]) + ","
        for offset in range(0, max(len(text), 1), TRANSFER_SIZE):
            part = text[offset:offset + TRANSFER_SIZE]
            last = "true" if offset + TRANSFER_SIZE >= len(text) else "false"
            yield prefix + json.dumps(part) + "," + last + ")"

    @Slot(str, result=str)
    def nextScript(self, request):
        if self._index:
            if not self._index.done():
                return "pending"
            chunks, paths, config = self._index.result()
            self._index = None
            # Retain validated snapshots for a strictly appended result only.
            extend = (0 < len(self._chunks) < len(chunks) and chunks[:len(self._chunks)] == self._chunks
                      and all(paths.get(key) == path for key, path in self._paths.items()))
            if not extend:
                self._rasters.clear()
                self._total = 0
            self._chunks, self._paths = chunks, paths
            if config == "size":
                return "size"
            return f"umiPreview.begin({config},{json.dumps(extend)})"
        if request:
            job = json.loads(request)
            if job.get("revision") != self._revision:
                return ""
            kind, key = job["kind"], job.get("key")
            if kind == "section" and 0 <= job["index"] < len(self._chunks):
                self._transfer = self._send(kind, job, self._chunks[job["index"]])
            elif kind == "image" and key in self._paths and not self._job:
                self._image = job
                self._job = _pool().submit(_read_image, self._paths[key], self._asset_root,
                                           MAX_ASSETS_BYTES, self._rasters.get(key))
            elif kind == "tile" and key in self._rasters and not self._job:
                self._image = None
                self._job = _pool().submit(_make_tile, self._rasters[key], job)
        script = next(self._transfer, None)
        if script is not None:
            return script
        if not self._job:
            return ""
        if not self._job.done():
            return "busy"
        future, self._job = self._job, None
        if self._image is None:
            try:
                return future.result()
            except (OSError, ValueError, RuntimeError):
                return ""  # Keep the source image if high-quality resampling fails.
        content, data = future.result()
        key = self._image["key"]
        if content and key not in self._rasters:
            # Bound the live preview cache, never the number of illustrations in a book.
            while self._rasters and self._total + len(content) > MAX_ASSETS_BYTES:
                self._total -= len(self._rasters.pop(next(iter(self._rasters))))
            self._rasters[key] = content
            self._total += len(content)
        self._transfer = self._send("image", self._image, data)
        return next(self._transfer)


@lru_cache
def _pool():
    from concurrent.futures import ThreadPoolExecutor
    return ThreadPoolExecutor(max_workers=2)


def _make_tile(raw, job):
    from PySide6.QtGui import QImage
    from PySide6.QtCore import QBuffer, QIODevice
    from ..image_controller.resample import tile
    w,h = job["size"]
    x,y,r,b = job["bounds"]
    if not (0 < w <= 16384 and 0 < h <= 16384 and w*h <= 16_777_216
            and 0 <= x < r <= 1 and 0 <= y < b <= 1):
        return ""
    src = QImage.fromData(raw)
    if src.isNull(): return ""
    rect = (x*src.width(), y*src.height(), (r-x)*src.width(), (b-y)*src.height())
    output = tile(src,rect,(w,h))
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not output.save(buf,"PNG"): return ""
    data = base64.b64encode(buf.data()).decode("ascii")
    return "umiPreview.setTile(" + json.dumps(job) + ',"' + data + '")'
