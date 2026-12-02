"""Offline Markdown preview with bounded raster snapshots."""
import base64
import json
import os
from pathlib import Path
from urllib.parse import unquote
from hashlib import sha256
from PySide6.QtCore import QObject, Property, QUrl, Slot

MAX_DOCUMENT_BYTES = 16 * 1024 * 1024
MAX_ASSET_BYTES = 16 * 1024 * 1024
MAX_ASSETS_BYTES = 128 * 1024 * 1024
MAX_ASSETS = 500
CHUNK_SIZE = 32768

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


class MarkdownPreviewConnector(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._asset_root = Path.cwd() / "temp_doc"
        self._chunks = []
        self._revision = 0
        self._rasters = {}
        self._job = None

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

    @Slot(str, "QVariant", "QVariant", result="QVariant")
    def prepare(self, markdown, records, presentation):
        if hasattr(records, "toVariant"): records = records.toVariant()
        if hasattr(presentation, "toVariant"): presentation = presentation.toVariant()
        self._revision += 1
        self._rasters.clear()
        self._job = None
        self._chunks = []
        if len(markdown.encode("utf-8")) > MAX_DOCUMENT_BYTES:
            return {"error": "size", "chunks": 0}
        assets, aliases, total, denied = {}, {}, 0, 0
        records = records if isinstance(records, (list, tuple)) else []
        for record in records[:MAX_ASSETS]:
            if not isinstance(record, dict): continue
            try:
                path = _plain_file(str(record["path"]), self._asset_root)
                size = path.stat().st_size
                if size > MAX_ASSET_BYTES or total + size > MAX_ASSETS_BYTES: raise ValueError("资产超出预览预算")
                # 快照后不再按浏览器提供的路径读盘，也不受后续文件替换／junction 变化影响。
                with path.open("rb") as stream: content = stream.read(MAX_ASSET_BYTES + 1)
                mime = _raster_mime(content)
                if not mime or len(content) > MAX_ASSET_BYTES: raise ValueError("非支持的栅格图片")
                key = "assets/" + sha256(content).hexdigest()
                self._rasters[key] = content
                assets[key] = "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")
                total += len(content)
                references = [str(path), path.as_posix(), path.as_uri(), record.get("uri"), record.get("source")]
                references.extend(record.get("sourceReferences") or [])
                for reference in references:
                    if isinstance(reference, str) and reference:
                        for name in (reference, unquote(reference)):
                            if aliases.setdefault(name, key) != key:
                                aliases[name] = None
            except (OSError, TypeError, ValueError, KeyError):
                denied += 1
        self._chunks = [markdown[index:index + CHUNK_SIZE] for index in range(0, len(markdown), CHUNK_SIZE)]
        self._images = [(key, data[i:i + 262144]) for key, data in assets.items()
                        for i in range(0, len(data), 262144)]
        config = {"revision": self._revision, "assets": aliases, "deniedAssets": denied,
                  "presentation": presentation if isinstance(presentation, dict) else {}}
        return {"chunks": len(self._chunks) + len(self._images), "begin": "umiPreview.begin(" + json.dumps(config, ensure_ascii=True) + ")", "error": ""}

    @Slot(int, result=str)
    def chunkScript(self, index):
        if index >= len(self._chunks):
            return "umiPreview.image(..." + json.dumps(self._images[index - len(self._chunks)]) + ")"
        return "umiPreview.append(" + json.dumps(self._chunks[index], ensure_ascii=True) + ")"

    @Slot(str)
    def requestTile(self, request):
        job = json.loads(request)
        original = self._rasters.get(job['key'])
        if original:
            self._job = _pool().submit(_make_tile, original, job)

    @Slot(result=str)
    def tileScript(self):
        if self._job is None:
            return ""
        if not self._job.done():
            return "pending"
        job, self._job = self._job, None
        return job.result()


from functools import lru_cache


@lru_cache
def _pool():
    from concurrent.futures import ThreadPoolExecutor
    return ThreadPoolExecutor(max_workers=1)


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
