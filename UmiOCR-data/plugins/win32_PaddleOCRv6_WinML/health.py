"""先查封存的运行闭包及模型；不在宿主加载 Windows ML 或 Paddle。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat
import sys


ROOT = Path(__file__).absolute().parent
LOCK = 'runtime.lock.json'
WORKER = 'runtime/UmiOCR-WindowsMLWorker.exe'
RUNTIME_FILES = frozenset({WORKER, 'runtime/DirectML.dll', 'runtime/onnxruntime.dll',
                           'runtime/Microsoft.Windows.AI.MachineLearning.dll'})
PY_DEPS = frozenset({'vendor/pyclipper/__init__.py', 'vendor/pyclipper/_version.py',
                     'vendor/pyclipper/_pyclipper.cp313-win_amd64.pyd'})
ROLES = ('doc_orientation', 'doc_unwarp', 'textline_orientation', 'text_detection', 'text_recognition')
MODEL_FILES = frozenset({'models/model-config.json', *(f'models/{role}/inference.onnx' for role in ROLES)})
SEALED_FILES = RUNTIME_FILES | PY_DEPS | MODEL_FILES


def plain_file(path):
    for part in (path, *path.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError(f'不接受经链接加载的组件：{part.name}')
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f'不是普通文件：{path.name}')
    return path


def verify(root, *, hash_files=True, cancelled=None):
    root = Path(root).absolute()
    lock = plain_file(root / LOCK)
    with lock.open('rb') as data:
        raw = data.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError('Windows ML 运行锁超过预算。')
    spec = json.loads(raw)
    with plain_file(root / 'umi-plugin.json').open('rb') as manifest_file:
        manifest = json.loads(manifest_file.read(64 * 1024))
    if (not isinstance(spec, dict) or spec.get('format') != 'umi-ppocr-winml-closure-v1'
            or manifest.get('id') != 'win32_PaddleOCRv6_WinML'
            or manifest.get('runtime', {}).get('ocr_pipeline') != 'winml-ort-v1'
            or spec.get('pluginVersion') != manifest.get('version')
            or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', str(spec.get('pluginVersion')))
            or spec.get('abi') != 'cp313-win_amd64' or spec.get('winml') != '2.5.96'
            or spec.get('onnxRuntime') != '1.28.3' or not isinstance(spec.get('files'), dict)
            or set(spec['files']) != SEALED_FILES):
        raise ValueError('Windows ML 运行锁与插件版本或组件范围不符。')
    for relative, item in spec['files'].items():
        file = plain_file(root / relative)
        if (not isinstance(item, dict) or type(item.get('bytes')) is not int
                or not 0 < item['bytes'] <= 256 * 1024**2 or file.stat().st_size != item['bytes']
                or not isinstance(item.get('sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', item['sha256'])):
            raise ValueError(f'组件长度或摘要声明不匹配：{relative}')
        if hash_files:
            digest = hashlib.sha256()
            with file.open('rb') as data:
                for chunk in iter(lambda: data.read(1024**2), b''):
                    if cancelled is not None and cancelled.is_set():
                        raise InterruptedError('验证已取消。')
                    digest.update(chunk)
            if digest.hexdigest() != item['sha256']:
                raise ValueError(f'组件损坏或不匹配：{relative}')
    # Only these private directories can contribute executable code or weights.
    for folder in ('runtime', 'models', 'vendor'):
        expected = {root / name for name in SEALED_FILES if name.startswith(folder + '/')}
        directories = {path for file in expected for path in file.parents if path != root and path.is_relative_to(root)}
        pending = [root / folder]
        actual = set()
        while pending:
            for path in pending.pop().iterdir():
                info = path.lstat()
                if getattr(info, 'st_file_attributes', 0) & 0x400 or stat.S_ISLNK(info.st_mode):
                    raise ValueError(f'运行目录含链接：{path.name}')
                if path in directories and stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif path in expected and stat.S_ISREG(info.st_mode):
                    actual.add(path)
                elif folder == 'vendor' and path.name == '__pycache__' and stat.S_ISDIR(info.st_mode):
                    # 新版宿主关闭字节码写入；也不接受手工放入的缓存。
                    raise ValueError('私有运行包不接受未封存的 Python 字节码。')
                else:
                    raise ValueError(f'运行包含未封存文件：{path.relative_to(root)}')
        if actual != expected:
            raise ValueError(f'运行包不完整：{folder}')
    return spec


def check():
    details = {'architecture': 'separate-worker-stdio-ipc', 'engine': 'Windows ML', 'deviceVerified': False}
    if sys.platform != 'win32' or sys.getwindowsversion().build < 18362:
        return {'ok': False, 'message': '此插件需要 Windows 10 1903 或更新的 Windows x64。', 'details': details}
    if sys.version_info[:2] != (3, 13) or sys.maxsize <= 2**32:
        return {'ok': False, 'message': '此插件需要 Umi-OCR 的 x64 CPython 3.13 运行时。', 'details': details}
    try:
        verify(ROOT, hash_files=False)
    except (OSError, ValueError) as exc:
        return {'ok': False, 'message': f'Windows ML 插件闭包不完整，请重新导入与版本匹配的完整组件：{exc}', 'details': details}
    return {'ok': True, 'message': '封存组件齐全；摘要和设备能力将在推理进程启动前检查。', 'details': details}
