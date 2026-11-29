"""仅验证获准增加的 UVDoc 网格输出及实际坐标语义。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'UmiOCR-data/plugins'))
from win32_PaddleOCRv6_WinML.coordinates import restore_polygon, rotate
from win32_PaddleOCRv6_WinML.native_runtime import WinMLWorker


def source_sample(height, width):
    y, x = np.mgrid[:height, :width]
    image = np.stack((x % 251, y % 241, (x + y) % 211), axis=-1).astype(np.uint8)
    for i, text in enumerate(('UVDoc sample', 'Line 123', 'Bottom 456'), 1):
        cv2.putText(image, text, (width // 10, i * height // 4), cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.6, width / 525), (245, 245, 245), 2, cv2.LINE_AA)
    return image


def grid_sample(image, grid, *, corners, padding):
    """Independent bilinear sampling with the locked GridSample attributes."""
    height, width = image.shape[:2]
    g = grid.astype(np.float64)
    scale = np.array((width, height))
    xy = (g + 1) * (scale - 1) * 0.5 if corners else ((g + 1) * scale - 1) * 0.5
    if padding == 'border':
        xy = xy.clip(0, scale - 1)
    x, y = np.moveaxis(xy, -1, 0)
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    dx, dy = x - ix, y - iy
    sampled = np.zeros_like(image, dtype=np.float64)
    for ox, wx in ((0, 1 - dx), (1, dx)):
        for oy, wy in ((0, 1 - dy), (1, dy)):
            px, py = ix + ox, iy + oy
            inside = (px >= 0) & (py >= 0) & (px < width) & (py < height)
            sampled += image[py.clip(0, height - 1), px.clip(0, width - 1)] * (wx * wy * inside)[..., None]
    return sampled, xy


def compare(exe, original, derived, config, adapter, report):
    source = original / 'doc_unwarp/inference.onnx'
    target = derived / 'doc_unwarp/inference.onnx'
    for file, field in ((source, 'originalSha256'), (target, 'sha256')):
        with file.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != config[field]:
                raise ValueError(f'UVDoc 摘要不符：{file}')
    rows = []
    grids = {}
    for mode in ('cpu', 'gpu'):
        ordinal = adapter if mode == 'gpu' else -1
        with WinMLWorker(exe, original, device=mode, adapter=ordinal) as baseline, WinMLWorker(
                exe, derived, device=mode, adapter=ordinal) as candidate:
            key = 'doc_unwarp'
            a, b = baseline.load(key), candidate.load(key)
            report[mode] = {'runtime': candidate.status(), 'placement': b['providers'], 'measurements': []}
            if a['inputs'] != b['inputs'] or len(a['inputs']) != 1:
                raise ValueError('UVDoc 输入声明变化。')
            for height, width, angle in ((256, 128, 0), (361, 541, 90)):
                image = rotate(source_sample(height, width), angle).astype(np.float32) / 255
                value = {a['inputs'][0]['name']: image.transpose(2, 0, 1)[None]}
                before = baseline.run(key, value)[config['imageOutput']]
                after = candidate.run(key, value)
                warped = after[config['imageOutput']]
                grid = after[config['gridOutput']]
                if warped.shape != before.shape or grid.shape != (1, *warped.shape[2:], 2) or not np.isfinite(grid).all():
                    raise ValueError('UVDoc 输出形状或网格不一致。')
                if tuple(warped.shape[2:]) != image.shape[:2]:
                    raise ValueError('UVDoc 输出没有保留原图分辨率。')
                # 官方图的零填充与边界填充在未出界时等价；只接受显式锁定的模式。
                expected, pixel_xy = grid_sample(image, grid[0], corners=config['alignCorners'], padding=config['paddingMode'])
                points = [(w, h) for w, h in ((0, 0), (image.shape[1] // 2, image.shape[0] // 2),
                                     (image.shape[1] - 1, image.shape[0] - 1))]
                restored = restore_polygon(points, original_size=(width, height), angle=angle, grid=grid[0],
                                           align_corners=config['alignCorners'])
                expected_points = []
                for x, y in points:
                    px, py = pixel_xy[y, x]
                    if angle == 90:
                        px, py = width - 1 - py, px
                    expected_points.append([round(float(np.clip(px, 0, width - 1))), round(float(np.clip(py, 0, height - 1)))])
                row = {'inputShape': list(next(iter(value.values())).shape), 'gridShape': list(grid.shape),
                       'originalImageMaxDelta': float(np.max(np.abs(warped - before))),
                       'bilinearMaxDelta': float(np.max(np.abs(warped[0].transpose(1, 2, 0) - expected))),
                       'mappedPoints': [list(point) for point in zip(points, restored, strict=True)],
                       'matchesReferenceCoordinates': restored == expected_points}
                if mode == 'cpu':
                    grids[height, width] = grid[0]
                else:
                    pixel_scale = np.array((image.shape[1], image.shape[0])) / 2
                    drift = np.linalg.norm((grid[0] - grids[height, width]) * pixel_scale, axis=-1)
                    row.update(cpuGpuP99GridPixelDelta=float(np.percentile(drift, 99)), cpuGpuMaxGridPixelDelta=float(drift.max()))
                row['passes'] = (row['originalImageMaxDelta'] <= 5e-5 and row['bilinearMaxDelta'] <= 5e-4
                                 and row['matchesReferenceCoordinates'] and row.get('cpuGpuP99GridPixelDelta', 0) <= 2
                                 and row.get('cpuGpuMaxGridPixelDelta', 0) <= 5)
                rows.append(row)
                report[mode]['measurements'].append(row)
    return all(row['passes'] for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('worker', 'original', 'derived', 'tooling', 'output'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--adapter', type=int, default=-1)
    args = parser.parse_args()
    sys.path.append(str(args.tooling))
    import onnx
    from onnx import helper

    config = json.loads((args.derived / 'model-config.json').read_text(encoding='utf-8'))['models']['doc_unwarp']
    model = onnx.load_model(args.original / 'doc_unwarp/inference.onnx', load_external_data=False)
    node, = [node for node in model.graph.node if node.op_type == 'GridSample' and node.input[1] == config['gridOutput']]
    attrs = {item.name: helper.get_attribute_value(item) for item in node.attribute}
    config['paddingMode'] = attrs.get('padding_mode', b'zeros').decode('ascii')
    aliases = {output: op.input[0] for op in model.graph.node if op.op_type == 'Identity' and not op.domain
               for output in op.output}
    source = node.input[0]
    for _ in range(len(aliases)):
        if source not in aliases:
            break
        source = aliases[source]
    if (attrs.get('mode', b'linear') not in (b'linear', b'bilinear') or config['paddingMode'] not in ('zeros', 'border')
            or source != model.graph.input[0].name or bool(attrs.get('align_corners', 0)) != config['alignCorners']):
        raise ValueError('GridSample 契约与独立坐标参考不符。')
    report = {'contract': config, 'scope': '两种尺寸的 UVDoc 矫正图及坐标映射核验；不是整体 OCR 准确率验收。'}
    passed = False
    try:
        passed = compare(args.worker, args.original, args.derived, config, args.adapter, report)
    finally:
        report['passed'] = passed
        with args.output.open('x', encoding='utf-8') as out:
            json.dump(report, out, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k in ('cpu', 'gpu', 'passed')}, ensure_ascii=False))
    return 0 if passed else 2


if __name__ == '__main__':
    raise SystemExit(main())
