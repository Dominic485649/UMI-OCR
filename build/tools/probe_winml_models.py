"""用实际 Windows ML 运行锁定模型的图契约和最小张量烟测。"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import time

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SIZES = {
    'doc_orientation': [(1, 3, 224, 224)],
    'doc_unwarp': [(1, 3, 256, 128)],
    'textline_orientation': [(1, 3, 80, 160)],
    'text_detection': [(1, 3, 128, 192), (1, 3, 192, 256)],
    'text_recognition': [(1, 3, 48, 160), (1, 3, 48, 320)],
    'document_layout': [(1, 3, 800, 800)],
}


def helper():
    spec = importlib.util.spec_from_file_location('winml_native_runtime',
        ROOT / 'UmiOCR-data/plugins/win32_PaddleOCRv6_WinML/native_runtime.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inputs_for(fields, shape):
    inputs = {}
    for field in fields:
        variable = field['shape']
        name = field['name']
        dtype = field['type']
        if len(variable) == 4:
            inputs[name] = np.zeros(tuple(value if value > 0 else proposed for value, proposed in zip(variable, shape)), dtype=dtype)
        elif len(variable) == 2 and name in ('scale_factor', 'im_shape', 'image_shape'):
            inputs[name] = np.array([[1.0, 1.0] if name == 'scale_factor' else [shape[2], shape[3]]], dtype=dtype)
        else:
            raise ValueError(f'尚未声明该模型输入：{field}')
    return inputs


def profile_providers(folder):
    result = Counter()
    for path in folder.glob('*.json'):
        if path.stat().st_size > 64 * 1024**2:
            raise ValueError('ORT 性能记录超过审计可读上限')
        for event in json.loads(path.read_text(encoding='utf-8')):
            provider = event.get('args', {}).get('provider')
            if event.get('cat') == 'Node' and provider:
                result[provider] += 1
    return dict(result)


def run(executable, models, output, modes, roles, ordinal=-1):
    if output.exists() or not output.parent.is_dir():
        raise ValueError('张量检查必须使用新的审计子目录')
    output.mkdir()
    runtime = helper()
    results = []
    for role in roles:
        for mode in modes:
            folder = output / f'{role}-{mode}'
            folder.mkdir()
            result = {'model': role, 'mode': mode, 'observed': [], 'passed': False}
            try:
                with runtime.WinMLWorker(executable, models, device=mode, adapter=ordinal if mode == 'gpu' else -1, profile_dir=folder) as worker:
                    result['runtime'] = worker.status()
                    result['graph'] = graph = worker.load(role, require_gpu=False)
                    if mode == 'gpu' and not graph['gpuQualified']:
                        raise runtime.WinMLError('CPU 放置了关键算子，或未使用物理 GPU。')
                    for shape in SIZES[role]:
                        feeds = inputs_for(graph['inputs'], shape)
                        started = time.perf_counter()
                        response = worker.run(role, feeds)
                        result['observed'].append({'inputs': {n: list(x.shape) for n, x in feeds.items()},
                            'outputs': {n: {'shape': list(x.shape), 'dtype': str(x.dtype), 'finite': bool(np.isfinite(x).all())} for n, x in response.items()},
                            'wallMs': round((time.perf_counter() - started) * 1000, 2)})
                result['profileProviders'] = profile_providers(folder)
                if mode == 'gpu' and not result['profileProviders'].get('DmlExecutionProvider'):
                    raise runtime.WinMLError('只有静态放置，没有 GPU 节点执行证据。')
                if not all(row['finite'] for sample in result['observed'] for row in sample['outputs'].values()):
                    raise runtime.WinMLError('探针输出含非有限数。')
                result['passed'] = True
            except (OSError, ValueError, runtime.WinMLError) as error:
                result['error'] = str(error)
            with (folder / 'result.json').open('x', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            results.append(result)
            print(json.dumps({k: v for k, v in result.items() if k != 'graph'}, ensure_ascii=False), flush=True)
    with (output / 'results.json').open('x', encoding='utf-8') as f:
        json.dump({'scope': '合成张量图契约验证，不是 OCR 或文档等价/性能验收', 'results': results}, f, ensure_ascii=False, indent=2)
    return all(row['passed'] for row in results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mode', choices=('cpu', 'gpu', 'both'), default='both')
    parser.add_argument('--model', choices=tuple(SIZES), action='append')
    parser.add_argument('--adapter', type=int, default=-1)
    args = parser.parse_args()
    ok = run(args.worker.absolute(), args.models.absolute(), args.output.absolute(),
             ('cpu', 'gpu') if args.mode == 'both' else (args.mode,), args.model or list(SIZES), args.adapter)
    raise SystemExit(0 if ok else 2)
