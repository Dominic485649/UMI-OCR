"""同份票据比较已安装旧 CUDA 与隔离 WinML 候选；只启动各自创建的 worker。"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import statistics
import sys
import time


CUDA = 'win32_PaddleOCRv6_CUDA'
WINML = 'win32_PaddleOCRv6_WinML'


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def report(parent, source, installed, candidate):
    for path in (parent, source, installed, candidate):
        if not path.is_absolute():
            raise ValueError('使用明确的绝对候选与测试路径。')
    parent.mkdir()
    temp = parent / 'temp'
    temp.mkdir()
    os.chdir(parent)
    os.environ.update(TEMP=str(temp), TMP=str(temp), CUDA_CACHE_PATH=str(temp),
                      HF_HUB_OFFLINE='1', PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True')
    sys.path[:0] = [str(candidate / 'UmiOCR-data/plugins'), str(installed / 'UmiOCR-data/plugins')]
    run_opts = {'docOrientation': True, 'textlineOrientation': 'on', 'undistort': 'off', 'taskTimeoutSeconds': 60}
    facts = {'inputSha256': digest(source), 'assemblySha256': digest(candidate / 'winml-assembly.json'),
             'scope': '旧 Paddle 与 WinML 使用同一张合成票据和同功能配置；预热一次，正式采样三次，不是跨机型认证。',
             'configuration': run_opts, 'runs': {}}
    for name, device, label in ((CUDA, 'gpu:0', 'paddleCuda'), (WINML, 'gpu:0', 'winmlDirectML'), (WINML, 'cpu', 'winmlCpu')):
        plugin = (installed if name == CUDA else candidate) / 'UmiOCR-data/plugins' / name
        manifest = plugin / 'umi-plugin.json'
        module = importlib.import_module(f'{name}.api')
        if not Path(module.__file__).is_relative_to(plugin):
            raise ValueError('加载的 PP-OCR 插件与实测路径不符。')
        result = facts['runs'][label] = {'samples': [], 'code': 'NOT_RUN', 'deviceRequested': device,
                                        'version': json.loads(manifest.read_text(encoding='utf-8'))['version'],
                                        'pluginManifestSha256': digest(manifest),
                                        'runtimeLockSha256': digest(plugin / 'runtime.lock.json')}
        instance = module.Api({'device': device})
        try:
            began = time.perf_counter()
            start = instance.start(run_opts)
            result.update(startupMs=round((time.perf_counter() - began) * 1000, 2), startupError=start)
            if start:
                continue
            result['execution'] = instance.get_execution_info()
            value = instance.runPath(source)
            result['warmupCode'] = value.get('code')
            if value.get('code') != 100:
                continue
            for _ in range(3):
                began = time.perf_counter()
                value = instance.runPath(source)
                duration = round((time.perf_counter() - began) * 1000, 2)
                payload = value.get('data')
                texts = [block['text'] for block in payload] if value.get('code') == 100 and isinstance(payload, list) else []
                result['samples'].append({'ms': duration, 'code': value.get('code'), 'texts': texts})
            result['medianMs'] = statistics.median(v['ms'] for v in result['samples'])
            result['code'] = 'PASS' if all(row['code'] == 100 for row in result['samples']) else 'FAIL'
        finally:
            instance.release()
    a = facts['runs']['paddleCuda']
    b = facts['runs']['winmlDirectML']
    if a['code'] == b['code'] == 'PASS':
        facts['winmlToPaddleCudaMedianRatio'] = b['medianMs'] / a['medianMs']
        values = [v['samples'][0]['texts'] if v['samples'] else [] for v in facts['runs'].values()]
        facts['sameTextOnAll'] = all([''.join(item.split()).casefold() for item in v] ==
                                    [''.join(item.split()).casefold() for item in values[0]] for v in values)
    with (parent / 'performance.json').open('x', encoding='utf-8') as out:
        json.dump(facts, out, ensure_ascii=False, indent=2)
    print(json.dumps({name: {key: value.get(key) for key in ('code', 'medianMs', 'startupError')}
                      for name, value in facts['runs'].items()}, ensure_ascii=False))
    return all(row['code'] == 'PASS' for row in facts['runs'].values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'sample', 'installed', 'candidate'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if report(args.output, args.sample, args.installed, args.candidate) else 2)
