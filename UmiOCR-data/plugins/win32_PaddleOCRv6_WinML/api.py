"""Host API 2.10 OCR 入口：仅启动与本插件封存运行库相匹配的子进程。"""
from __future__ import annotations

import base64
from copy import deepcopy
from pathlib import Path
import stat
import threading
import time

from .config import MODEL, normalize
from .health import ROOT, WORKER, check, verify
from .image_tiles import MAX_IMAGE_BYTES


class Api:
    def __init__(self, globalArgd, *, profile_dir=None):
        self._defaults = dict(globalArgd or {})
        self._profile_dir = profile_dir
        self._operation = threading.Lock()
        self._state = threading.Lock()
        self._cancelled = None
        self._worker = self._pipeline = self._options = None
        self._error = ''
        self._timing = {}
        self._used = 0
        self._limit = 300
        self._startup = {}

    def _drop(self):
        # 必须在操作锁内调用。取消线程始终只接触仍属于本实例的进程。
        with self._state:
            worker, self._worker = self._worker, None
            self._pipeline = self._options = None
            self._startup = {}
        if worker is not None:
            worker.close()

    def start(self, argd):
        with self._operation:
            cancelled = threading.Event()
            with self._state:
                self._cancelled = cancelled
            began = time.monotonic()
            try:
                options, seconds = normalize(self._defaults, argd)
                self._limit = seconds
                if options == self._options and self._worker is not None and self._worker.alive:
                    self._error = ''
                    return ''
                self._drop()
                declared = check()
                if not declared['ok']:
                    raise ValueError(declared['message'])
                spec = verify(ROOT, cancelled=cancelled)
                from .native_runtime import WinMLWorker
                from .pipeline import PpOcrPipeline, load_model_config

                config = load_model_config(ROOT / 'models')
                with self._state:
                    if cancelled.is_set():
                        raise InterruptedError('启动已取消。')
                    worker = self._worker = WinMLWorker(ROOT / WORKER, ROOT / 'models', device=options['device'],
                                                       adapter=options['adapterIndex'], profile_dir=self._profile_dir)
                status = worker.status()
                if status.get('runtime') != spec['onnxRuntime'] or status.get('device') != options['device'].upper():
                    raise ValueError('WinML 进程的实际设备或运行时版本不匹配。')
                pipeline = PpOcrPipeline(worker, config, options)
                with self._state:
                    if cancelled.is_set():
                        raise InterruptedError('启动已取消。')
                    self._pipeline, self._options = pipeline, options
                    self._startup = {**status, 'graphPlacement': pipeline.placement(),
                                     'loadMs': round((time.monotonic() - began) * 1000, 2)}
                    self._used = time.monotonic()
                    self._error = ''
                return ''
            except (OSError, RuntimeError, ValueError, ImportError, KeyError, TypeError) as exc:
                self._error = f'[Error] PP-OCRv6 Windows ML 启动失败：{exc}'
                self._drop()
                return self._error
            finally:
                with self._state:
                    self._cancelled = None

    @staticmethod
    def _read_path(value):
        path = Path(value)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_IMAGE_BYTES:
            raise ValueError('OCR 图片不是普通文件、为空或超过大小预算。')
        with path.open('rb') as stream:
            return stream.read(MAX_IMAGE_BYTES + 1)

    def runPath(self, imgPath):
        return self._run(lambda: self._read_path(imgPath))

    def runBytes(self, imageBytes):
        return self._run(lambda: imageBytes)

    def runBase64(self, imageBase64):
        def decode():
            if not isinstance(imageBase64, (bytes, str)) or len(imageBase64) > (MAX_IMAGE_BYTES + 2) // 3 * 4:
                raise ValueError('Base64 图片超过预算或类型无效。')
            return base64.b64decode(imageBase64, validate=True)
        return self._run(decode)

    def _run(self, read_bytes):
        with self._operation:
            if self._pipeline is None or self._worker is None or not self._worker.alive:
                return {'code': 203, 'data': '[Error] Windows ML worker 尚未启动，请重新加载模型。'}
            from .pipeline import TaskCancelled, decode_image
            from .native_runtime import WinMLError

            began = time.monotonic()
            cancelled = threading.Event()
            with self._state:
                self._cancelled = cancelled
            result = None
            try:
                raw = read_bytes()
                if not isinstance(raw, (bytes, bytearray, memoryview)):
                    raise ValueError('图片输入必须为字节。')
                image = decode_image(raw)
                result = self._pipeline.predict(image, deadline=began + self._limit, cancelled=cancelled)
            except TaskCancelled:
                result = {'code': 204, 'data': '[Error] OCR 任务已取消。', 'errorType': 'CANCELLED'}
            except (OSError, ValueError, TypeError) as exc:
                result = {'code': 202, 'data': f'[Error] 图片输入无效：{exc}'}
            except WinMLError as exc:
                result = {'code': 204, 'data': f'[Error] Windows ML 推理失败：{exc}', 'errorType': 'INFERENCE_FAILED'}
            finally:
                with self._state:
                    self._cancelled = None
                    if cancelled.is_set():
                        result = {'code': 204, 'data': '[Error] OCR 任务已取消。', 'errorType': 'CANCELLED'}
                    self._used = time.monotonic()
                    self._timing = {'totalMs': round((self._used - began) * 1000, 2)}
                    self._error = str(result['data']) if result and result['code'] >= 200 else ''
                if not self._worker.alive:
                    self._drop()
            return result

    def get_execution_info(self):
        with self._state:
            return {'device': self._startup.get('adapter') or self._startup.get('device') or '设备未确认',
                    'model': MODEL, 'engine': 'Windows ML'}

    def get_status(self):
        with self._state:
            active = self._worker is not None and self._worker.alive and self._pipeline is not None
            return {'state': 'loaded' if active else 'unloaded', 'error': self._error,
                    'idleSeconds': max(0.0, time.monotonic() - self._used) if active else 0,
                    'architecture': 'separate-worker-stdio-ipc', 'lastTiming': dict(self._timing),
                    'startup': deepcopy(self._startup)}

    def health(self, _argd=None):
        return check()

    def release(self):
        with self._operation:
            self._drop()
            with self._state:
                self._timing, self._error = {}, ''
        return '[Success] Windows ML worker 已释放。'

    def stop(self):
        self.release()

    def cancel(self):
        with self._state:
            if self._cancelled is not None:
                self._cancelled.set()
                if self._worker is not None:
                    self._worker.cancel()


def health(_argd=None):
    return check()
