"""长图带重叠分块，在原图坐标内折叠跨块的相同结果。"""
from __future__ import annotations

from collections import defaultdict


MAX_IMAGE_BYTES = 64 * 1024**2
MAX_IMAGE_PIXELS = 64 * 1024**2
MAX_IMAGE_SIDE = 50_000
MAX_TILES = 64


def check_size(width, height):
    if min(width, height) < 1 or width * height > MAX_IMAGE_PIXELS or max(width, height) > MAX_IMAGE_SIDE:
        raise ValueError('图片尺寸超出预算。')


def _positions(length, side, overlap):
    if length <= side:
        return [0]
    last = length - side
    values = list(range(0, last + 1, side - overlap))
    if values[-1] != last:
        values.append(last)
    return values


def tiles(width, height, side):
    check_size(width, height)
    overlap = min(256, max(64, side // 12))
    xs, ys = _positions(width, side, overlap), _positions(height, side, overlap)
    if len(xs) * len(ys) > MAX_TILES:
        raise ValueError('图片分块数超出预算。')
    return [(x, y, min(width, x + side), min(height, y + side)) for y in ys for x in xs]


def _bounds(item):
    xs, ys = zip(*item['box'], strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _duplicates(a, b):
    x1, y1, x2, y2 = a
    u1, v1, u2, v2 = b
    overlap = max(0, min(x2, u2) - max(x1, u1)) * max(0, min(y2, v2) - max(y1, v1))
    return overlap >= 0.6 * max(1, min((x2 - x1) * (y2 - y1), (u2 - u1) * (v2 - v1)))


def merge(items):
    kept, buckets = [], defaultdict(list)
    for item in sorted(items, key=lambda value: value['score'], reverse=True):
        a = _bounds(item)
        normalized = item['text'].strip()
        cells = [(normalized, x, y) for x in range(a[0] // 256, a[2] // 256 + 1)
                 for y in range(a[1] // 256, a[3] // 256 + 1)]
        compared = {i for cell in cells for i in buckets.get(cell, ())}
        if any(_duplicates(a, kept[i][0]) for i in compared):
            continue
        for cell in cells:
            buckets[cell].append(len(kept))
        kept.append((a, item))
    return [item for _, item in sorted(kept, key=lambda value: (value[0][1], value[0][0]))]
