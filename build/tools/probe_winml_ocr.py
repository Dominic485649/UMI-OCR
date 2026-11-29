"""运行候选 Host API，在生成的可核对票据上验收 CPU 与 DirectML OCR。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys
import threading
import time

import cv2
import numpy as np


ID = 'win32_PaddleOCRv6_WinML'


def write_image(path, image):
    ok, encoded = cv2.imencode('.png', image)
    if not ok:
        raise RuntimeError('无法创建 OCR 验证样本。')
    raw = encoded.tobytes()
    with path.open('xb') as out:
        out.write(raw)
    return raw


def receipt():
    img = np.full((640, 880, 3), 255, dtype=np.uint8)
    rows = []
    for i, word in enumerate(('Invoice 123456', 'TOTAL 987.65', 'WINDOWS ML')):
        x, y = 82, 160 + 155 * i
        size, _ = cv2.getTextSize(word, cv2.FONT_HERSHEY_SIMPLEX, 1.85, 3)
        cv2.putText(img, word, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.85, (18, 39, 60), 3, cv2.LINE_AA)
        rows.append((word, [x, y - size[1], x + size[0], y + 7]))
    return img, rows


def long_receipt():
    img = np.full((1440, 520, 3), 255, dtype=np.uint8)
    rows = []
    for y, word in ((271, 'Zone 100'), (596, 'Shared line 200'), (1042, 'Zone 300'), (1358, 'Zone 400')):
        x = 44
        size, _ = cv2.getTextSize(word, cv2.FONT_HERSHEY_SIMPLEX, 1.35, 2)
        cv2.putText(img, word, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.35, (20, 20, 20), 2, cv2.LINE_AA)
        rows.append((word, [x, y - size[1], x + size[0], y + 7]))
    return img, rows


def norm(value):
    return re.sub(r'\s+', '', value).casefold()


def bounds(box):
    xs, ys = zip(*box, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def evaluate(result, rows, shape):
    if result.get('code') != 100 or result.get('partial'):
        return {'passed': False, 'actual': result}
    height, width = shape[:2]
    boxes = []
    for block in result['data']:
        if (len(block['box']) != 4 or not 0 <= block['score'] <= 1
                or any(not 0 <= x < width or not 0 <= y < height for x, y in block['box'])):
            return {'passed': False, 'actual': result, 'error': '坐标或置信度无效'}
        boxes.append((block['text'], bounds(block['box']), block['score']))
    if not rows:
        return {'passed': bool(boxes), 'actual': boxes}
    accepted, used = [], set()
    for text, (x1, y1, x2, y2) in rows:
        selected = [(i, name, coords) for i, (name, coords, _) in enumerate(boxes)
                    if y1 - 18 <= (coords[1] + coords[3]) / 2 <= y2 + 18]
        selected.sort(key=lambda item: item[2][0])
        actual = ' '.join(item[1] for item in selected)
        used.update(item[0] for item in selected)
        edges = (min(item[2][0] for item in selected), min(item[2][1] for item in selected),
                 max(item[2][2] for item in selected), max(item[2][3] for item in selected)) if selected else None
        delta = max(abs(a - b) for a, b in zip(edges, (x1, y1, x2, y2))) if edges else None
        accepted.append({'expected': text, 'observed': actual, 'edgeDelta': delta,
                         'passed': norm(text) == norm(actual) and delta is not None and delta <= 30})
    return {'passed': all(item['passed'] for item in accepted) and len(used) == len(boxes),
            'rows': accepted, 'actual': boxes}


def providers(directory):
    result = {}
    for path in sorted(directory.glob('*.json')):
        if path.stat().st_size > 50 * 1024**2:
            raise ValueError('ORT profile 超出审计预算。')
        roles = result.setdefault(re.split(r'_\d{4}-\d{2}-\d{2}_', path.name, maxsplit=1)[0], {})
        for event in json.loads(path.read_text(encoding='utf-8')):
            if event.get('cat') == 'Node' and (ep := event.get('args', {}).get('provider')):
                roles[ep] = roles.get(ep, 0) + 1
    return result


def verify_cancel(instance, raw):
    worker = instance._worker
    dispatched = threading.Event()
    put = worker._pending.put_nowait
    outcome = {}

    def notify(item):
        put(item)
        if item[0] and item[0]['op'] == 'run':
            dispatched.set()

    worker._pending.put_nowait = notify
    caller = threading.Thread(target=lambda: outcome.update(instance.runBytes(raw)), daemon=True)
    caller.start()
    entered = dispatched.wait(5)
    instance.cancel()
    caller.join(10)
    return {'passed': entered and not caller.is_alive() and outcome.get('errorType') == 'CANCELLED' and not worker.alive,
            'workerTerminated': not worker.alive, 'errorType': outcome.get('errorType')}


def acceptance(candidate, output, ordinal, modes):
    sys.path.insert(0, str(candidate / 'UmiOCR-data/plugins'))
    api = importlib.import_module(f'{ID}.api')
    output.mkdir()
    sample, text = receipt()
    scan, scan_text = long_receipt()
    paper = output / '票据.png'
    raw = write_image(paper, sample)
    blank = write_image(output / 'blank.png', np.full((300, 420, 3), 255, dtype=np.uint8))
    long = write_image(output / 'long.png', scan)
    rotated = write_image(output / 'rotated.png', cv2.rotate(sample, cv2.ROTATE_90_CLOCKWISE))
    metadata = candidate / 'winml-candidate.json'
    if not metadata.is_file():
        metadata = candidate / 'LICENSES/plugins' / ID / 'ppocr/winml-candidate.json'
    assembly = candidate / 'winml-assembly.json'
    report = {'images': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.glob('*.png')},
              'scope': '固定软件生成文字基准；实际候选 Host API、CPU 和所记录的单个 DirectML GPU。',
              'candidateManifest': hashlib.sha256(metadata.read_bytes()).hexdigest(), 'modes': {},
              'assemblySha256': hashlib.sha256(assembly.read_bytes()).hexdigest() if assembly.is_file() else None}
    for mode in modes:
        result = report['modes'][mode] = {'cases': {}, 'passed': False}
        profile = output / mode
        profile.mkdir()
        instance = api.Api({'device': mode, 'adapterIndex': ordinal if mode == 'gpu' else -1}, profile_dir=profile)
        options = {'docOrientation': True, 'textlineOrientation': 'on', 'undistort': 'off', 'taskTimeoutSeconds': 60}
        try:
            result['health'] = instance.health()
            result['startupError'] = instance.start(options)
            if result['startupError']:
                continue
            result['startup'] = instance.get_status()['startup']
            checks = result['cases']
            for label, method, value in (('path', instance.runPath, paper), ('bytes', instance.runBytes, raw),
                                         ('base64', instance.runBase64, base64.b64encode(raw))):
                start = time.perf_counter()
                checks[label] = evaluate(method(value), text, sample.shape)
                checks[label]['wallMs'] = round((time.perf_counter() - start) * 1000, 2)
            checks['blank'] = {'passed': instance.runBytes(blank).get('code') == 101}
            checks['invalidBase64'] = {'passed': instance.runBase64('not a base64 image/!!').get('code') == 202}
            checks['invalidImage'] = {'passed': instance.runBytes(b'not a picture').get('code') == 202}
            rshape = (sample.shape[1], sample.shape[0])
            rotation = instance.runBytes(rotated)
            def mapped_back(x, y):
                return y, sample.shape[0] - 1 - x
            if rotation.get('code') == 100:
                for block in rotation['data']:
                    if any(not 0 <= x < rshape[1] or not 0 <= y < rshape[0] for x, y in block['box']):
                        raise ValueError('页面旋转后坐标越界。')
                    block['box'] = [mapped_back(x, y) for x, y in block['box']]
            checks['orientation'] = evaluate(rotation, text, sample.shape)
            message = instance.start({**options, 'taskType': 'batch', 'longSide': 640,
                                      'docOrientation': False, 'textlineOrientation': 'off'})
            checks['longImage'] = ({'passed': False, 'error': message} if message
                                   else evaluate(instance.runBytes(long), scan_text, scan.shape))
            message = instance.start({**options, 'taskType': 'batch', 'undistort': 'auto', 'docOrientation': False})
            checks['uvDocCoords'] = ({'passed': False, 'error': message} if message
                                     else evaluate(instance.runBytes(raw), text, sample.shape))
            instance.release()
            # 强制终止的 ORT profile 不一定写完，性能证据与生命周期用例分开。
            instance._profile_dir = None
            message = instance.start({**options, 'docOrientation': False, 'textlineOrientation': 'off'})
            checks['cancelInFlight'] = ({'passed': False, 'error': message} if message else verify_cancel(instance, raw))
            message = instance.start({**options, 'longSide': 640, 'taskTimeoutSeconds': 1,
                                      'docOrientation': False, 'textlineOrientation': 'off'})
            if message:
                checks['timeout'] = {'passed': False, 'error': message}
            else:
                ok, payload = cv2.imencode('.png', np.tile(sample, (4, 4, 1)))
                if not ok:
                    raise ValueError('无法创建超时验证样本。')
                tick = time.perf_counter()
                timed = instance.runBytes(payload.tobytes())
                wall = time.perf_counter() - tick
                info = '\n'.join(timed.get('warnings') or [str(timed.get('data', ''))])
                checks['timeout'] = {'passed': (timed.get('code') == 901 or timed.get('partial') is True)
                                     and ('超时' in info or '时间预算' in info) and wall < 5,
                                     'code': timed.get('code'), 'partial': timed.get('partial', False), 'wallSeconds': wall}
            if mode == 'gpu':
                invalid = instance.start({**options, 'device': 'gpu', 'adapterIndex': 255})
                checks['noGpuFallback'] = {'passed': bool(invalid) and instance.get_status()['state'] == 'unloaded',
                                           'message': invalid}
            instance.release()
            checks['released'] = {'passed': instance.get_status()['state'] == 'unloaded'
                                  and instance.runBytes(raw).get('code') == 203}
            result['profiles'] = providers(profile)
            result['passed'] = (result['health']['ok'] and all(case['passed'] for case in checks.values())
                                and (mode == 'cpu' or all(result['profiles'].get(role, {}).get('DmlExecutionProvider', 0) > 0
                                                           for role in ('text_detection', 'text_recognition'))))
        except (ValueError, OSError, RuntimeError, ImportError) as exc:
            result['error'] = str(exc)
        finally:
            instance.release()
        print(json.dumps({'mode': mode, 'passed': result['passed'], 'startupError': result.get('startupError'),
                          'cases': {key: value['passed'] for key, value in result['cases'].items()}}, ensure_ascii=False), flush=True)
    with (output / 'results.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return all(row['passed'] for row in report['modes'].values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--adapter', type=int, default=-1)
    parser.add_argument('--mode', choices=('both', 'cpu', 'gpu'), default='both')
    args = parser.parse_args()
    modes = ('cpu', 'gpu') if args.mode == 'both' else (args.mode,)
    raise SystemExit(0 if acceptance(args.candidate, args.output, args.adapter, modes) else 2)
