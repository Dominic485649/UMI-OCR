"""仅在显式授权下获取锁定的 Windows ML 模型；不执行或改写权重。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import ssl
from urllib import request


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCK = ROOT / 'build/winml-models-windows-x64.lock.json'
MAX_TOTAL_BYTES = 384 * 1024**2
RESERVE_BYTES = 10 * 1024**3
KINDS = frozenset({'doc_orientation', 'doc_unwarp', 'textline_orientation',
                   'text_detection', 'text_recognition', 'document_layout'})


def load_download_helpers():
    source = ROOT / 'UmiOCR-data/py_src/plugins_controller/model_downloads.py'
    spec = importlib.util.spec_from_file_location('_umi_winml_download_boundary', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_lock(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('format') != 'umi-winml-onnx-models-v1' or data.get('namespace') != 'PaddlePaddle':
        raise ValueError('不支持的模型锁或发布者')
    models = data.get('models')
    if not isinstance(models, dict) or set(models) != KINDS:
        raise ValueError('模型锁的能力集合不完整')
    total = 0
    for item in models.values():
        if (not re.fullmatch(r'[A-Za-z0-9_.-]+_onnx', item['repository'])
                or not re.fullmatch(r'[a-f0-9]{40}', item['revision'])
                or not re.fullmatch(r'[a-f0-9]{64}', item['onnxSha256'])
                or not re.fullmatch(r'[a-f0-9]{40}', item['configGitBlob'])
                or type(item['onnxBytes']) is not int or not 0 < item['onnxBytes'] <= 256 * 1024**2
                or type(item['configBytes']) is not int or not 0 < item['configBytes'] <= 1024**2
                or item['license'] != 'apache-2.0'):
            raise ValueError('模型修订、大小、摘要或许可锁无效')
        total += item['onnxBytes'] + item['configBytes']
    if total > MAX_TOTAL_BYTES:
        raise ValueError('模型集合超过批准的写入预算')
    return models, total


def fetch(opener, url, path, length, *, checksum=None, git_blob=None):
    if path.exists() or path.is_symlink():
        raise FileExistsError(f'不覆盖既有模型：{path}')
    temporary = path.with_suffix(path.suffix + '.partial')
    digest = hashlib.sha256()
    git_digest = hashlib.sha1(f'blob {length}\0'.encode('ascii')) if git_blob else None
    received = 0
    with opener.open(request.Request(url, headers={'User-Agent': 'locked-model-download', 'Accept-Encoding': 'identity'}), timeout=30) as response:
        if response.status != 200 or response.headers.get('Content-Encoding', 'identity') != 'identity':
            raise ValueError('官方模型未返回未经内容编码的完整响应')
        reported = response.headers.get('Content-Length')
        if reported is not None and int(reported) != length:
            raise ValueError('远端报告的模型文件大小已变化')
        with temporary.open('xb') as out:
            try:
                for chunk in iter(lambda: response.read(1024**2), b''):
                    received += len(chunk)
                    if received > length or shutil.disk_usage(path.parent).free < RESERVE_BYTES + len(chunk):
                        raise ValueError('写入超出模型锁定尺寸或磁盘保留线')
                    out.write(chunk)
                    digest.update(chunk)
                    if git_digest is not None:
                        git_digest.update(chunk)
            except Exception:
                # 将失败输入留在隔离 *.partial，不把它识别为可用权重。
                raise
    actual = digest.hexdigest()
    if received != length or checksum is not None and actual != checksum or git_blob is not None and git_digest.hexdigest() != git_blob:
        raise ValueError(f'文件字节数或摘要与锁不符：{path.name}')
    temporary.rename(path)
    return {'bytes': received, 'sha256': actual}


def run(lock, destination):
    models, total = read_lock(lock)
    helpers = load_download_helpers()
    destination = helpers.plain_path(destination)
    destination.relative_to(ROOT / 'build' / 'staging')
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('模型必须下载到项目暂存中尚不存在的独立目录')
    if shutil.disk_usage(destination.parent).free < RESERVE_BYTES + total:
        raise RuntimeError('模型阶段无法留足卷上保留空间')
    destination.mkdir()
    opener = request.build_opener(helpers.SecureRedirect(), request.HTTPSHandler(context=ssl.create_default_context()))
    results = {}
    for name, entry in models.items():
        output = destination / name
        output.mkdir()
        base = f"https://huggingface.co/PaddlePaddle/{entry['repository']}/resolve/{entry['revision']}"
        config = fetch(opener, base + '/inference.yml', output / 'inference.yml', entry['configBytes'], git_blob=entry['configGitBlob'])
        weight = fetch(opener, base + '/inference.onnx', output / 'inference.onnx', entry['onnxBytes'], checksum=entry['onnxSha256'])
        results[name] = {'repository': entry['repository'], 'revision': entry['revision'], 'license': entry['license'],
                         'source': base, 'inference.yml': config, 'inference.onnx': weight}
        print(f"{name}: {weight['bytes']} 字节，SHA-256 匹配。", flush=True)
    with (destination / 'receipt.json').open('x', encoding='utf-8') as stream:
        json.dump({'format': 'umi-winml-verified-download-v1', 'models': results}, stream, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock', type=Path, default=DEFAULT_LOCK)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--download-authorized', action='store_true')
    args = parser.parse_args()
    if not args.download_authorized:
        parser.error('未确认本地模型下载授权')
    run(args.lock, args.output)
