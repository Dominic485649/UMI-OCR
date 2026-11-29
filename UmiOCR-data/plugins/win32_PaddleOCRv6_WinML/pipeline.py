"""PP-OCRv6 的图像处理与结果解码；推理仅由原生 Windows ML worker 执行。"""
from __future__ import annotations

from io import BytesIO
import json
import math
from pathlib import Path
import time

import cv2
import numpy as np
from PIL import Image

from .vendor import pyclipper
from .coordinates import restore_polygon, rotate
from .image_tiles import MAX_IMAGE_BYTES, check_size, merge, tiles
from .native_runtime import MAX_TENSOR_BYTES, WinMLError


MEAN = np.array((0.485, 0.456, 0.406), dtype=np.float32)
STD = np.array((0.229, 0.224, 0.225), dtype=np.float32)


def decode_image(raw):
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError('图片为空或超过大小预算。')
    try:
        with Image.open(BytesIO(raw)) as image:
            check_size(*image.size)
        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (Image.DecompressionBombError, cv2.error) as error:
        raise ValueError('图片尺寸超过预算或无法解码。') from error
    if image is None:
        raise ValueError('图片无法解码。')
    check_size(image.shape[1], image.shape[0])
    return image


def load_model_config(root):
    path = Path(root) / 'model-config.json'
    if path.stat().st_size > 1024**2:
        raise ValueError('WinML 模型配置超出预算。')
    config = json.loads(path.read_text(encoding='utf-8'))
    if config.get('format') != 'umi-winml-model-config-v1':
        raise ValueError('WinML 模型配置格式不匹配。')
    return config


def _chw(image):
    data = image.astype(np.float32)
    data *= np.float32(1 / 255)
    data -= MEAN
    data /= STD
    return data.transpose(2, 0, 1)


def _mini_quad(contour):
    (center, shape, angle) = cv2.minAreaRect(np.asarray(contour, dtype=np.float32))
    vertices = sorted(cv2.boxPoints((center, shape, angle)), key=lambda p: (p[0], p[1]))
    left = sorted(vertices[:2], key=lambda p: p[1])
    right = sorted(vertices[2:], key=lambda p: p[1])
    return np.array((left[0], right[0], right[1], left[1]), dtype=np.float32), min(shape)


def _region_score(scores, quad):
    height, width = scores.shape
    start = np.floor(quad.min(axis=0)).astype(int).clip(0, (width - 1, height - 1))
    end = np.ceil(quad.max(axis=0)).astype(int).clip(0, (width - 1, height - 1))
    x0, y0 = start
    x1, y1 = end
    mask = np.zeros((y1 - y0 + 1, x1 - x0 + 1), np.uint8)
    cv2.fillPoly(mask, [(quad - start).astype(np.int32)], 1)
    return cv2.mean(scores[y0:y1 + 1, x0:x1 + 1], mask)[0]


def detect_quads(scores, size, settings):
    height, width = size
    if scores.ndim != 2 or not np.isfinite(scores).all():
        raise WinMLError('PP-OCR 检测置信度输出无效。')
    mh, mw = scores.shape
    bitmap = np.asarray(scores > settings['thresh'], dtype=np.uint8) * 255
    contours, _ = cv2.findContours(bitmap, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours[:settings['max_candidates']]:
        quad, short = _mini_quad(contour)
        if short < 3 or _region_score(scores, quad) < settings['box_thresh']:
            continue
        length = cv2.arcLength(quad, True)
        if not length:
            continue
        distance = cv2.contourArea(quad) * settings['unclip_ratio'] / length
        offset = pyclipper.PyclipperOffset()
        offset.AddPath(quad.astype(np.int64).tolist(), pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
        polygon = offset.Execute(distance)
        if len(polygon) != 1 or len(polygon[0]) < 3:
            continue
        quad, short = _mini_quad(polygon[0])
        if short < 5:
            continue
        quad = np.rint(quad * (width / mw, height / mh)).clip(0, (width - 1, height - 1)).astype(np.float32)
        if np.linalg.norm(quad[0] - quad[1]) <= 3 or np.linalg.norm(quad[0] - quad[3]) <= 3:
            continue
        boxes.append(quad)
    return sorted(boxes, key=lambda box: (box[0][1], box[0][0]))


def crop_quad(image, quad):
    width = int(max(np.linalg.norm(quad[0] - quad[1]), np.linalg.norm(quad[2] - quad[3])))
    height = int(max(np.linalg.norm(quad[0] - quad[3]), np.linalg.norm(quad[1] - quad[2])))
    check_size(width, height)
    dst = np.array(((0, 0), (width, 0), (width, height), (0, height)), np.float32)
    transform = cv2.getPerspectiveTransform(quad, dst)
    result = cv2.warpPerspective(image, transform, (width, height), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    return np.ascontiguousarray(np.rot90(result)) if height / width >= 1.5 else result


def decode_ctc(logits, alphabet):
    if logits.ndim != 3 or logits.shape[-1] != len(alphabet) or not np.isfinite(logits).all():
        raise WinMLError('PP-OCR 识别输出的字典维度或分值不匹配。')
    indexes = logits.argmax(axis=-1)
    estimates = logits.max(axis=-1)
    answers = []
    for row, scores in zip(indexes, estimates):
        mask = row != 0
        mask[1:] &= row[1:] != row[:-1]
        text = ''.join(alphabet[int(index)] for index in row[mask])
        score = float(scores[mask].mean()) if mask.any() else 0.0
        if not 0 <= score <= 1:
            raise WinMLError('识别模型没有给出有效的置信度。')
        answers.append((text, score))
    return answers


class TaskCancelled(WinMLError):
    pass


def _check_task(deadline, cancelled):
    if cancelled.is_set():
        raise TaskCancelled('任务已取消。')
    if time.monotonic() >= deadline:
        raise WinMLError('已用尽任务时间预算。')


class PpOcrPipeline:
    def __init__(self, worker, model_config, options):
        self._worker = worker
        self._model_config = model_config
        self._options = options
        wanted = ['text_detection', 'text_recognition']
        for flag, role in (('docOrientation', 'doc_orientation'), ('useTextlineOrientation', 'textline_orientation'), ('useDocUnwarping', 'doc_unwarp')):
            if options[flag]:
                wanted.append(role)
        self._graphs = {role: worker.load(role) for role in wanted}
        dictionary = model_config['characters']
        if self._graphs['text_recognition']['outputs'][0]['shape'][-1] not in (-1, len(dictionary)):
            raise WinMLError('识别字典不对应当前模型。')
        if options['useDocUnwarping']:
            contract = model_config['models']['doc_unwarp']
            if {item['name'] for item in self._graphs['doc_unwarp']['outputs']} != {contract.get('imageOutput'), contract.get('gridOutput')}:
                raise WinMLError('UVDoc 没有保留能够还原坐标的网格输出。')

    def placement(self):
        return {name: {key: graph[key] for key in ('providers', 'cpuCriticalOps', 'gpuQualified')}
                for name, graph in self._graphs.items()}

    def _run(self, model, blob, deadline):
        left = deadline - time.monotonic()
        if left <= 0:
            raise WinMLError('已用尽任务时间预算。')
        inputs = self._graphs[model]['inputs']
        if len(inputs) != 1:
            raise WinMLError('传统 OCR 的模型输入契约变化。')
        return self._worker.run(model, {inputs[0]['name']: blob}, timeout=left)

    def _one(self, model, blob, deadline):
        values = self._run(model, blob, deadline)
        if len(values) != 1:
            raise WinMLError('传统 OCR 的单输出模型契约变化。')
        return next(iter(values.values()))

    def _orientation(self, image, role, deadline):
        if role == 'doc_orientation':
            height, width = image.shape[:2]
            factor = 256 / min(height, width)
            dims = (max(224, int(width * factor)), max(224, int(height * factor)))
            # 使用中心区域等效采样，避免极窄大图先放大整个长边。
            if dims[0] * dims[1] > 16 * 1024**2:
                cx, cy = width / 2, height / 2
                transform = np.array(((factor, 0, 112 - factor * cx), (0, factor, 112 - factor * cy)), np.float32)
                crop = cv2.warpAffine(image, transform, (224, 224), flags=cv2.INTER_LINEAR)
            else:
                scaled = cv2.resize(image, dims)
                x, y = (dims[0] - 224) // 2, (dims[1] - 224) // 2
                crop = scaled[y:y + 224, x:x + 224]
        else:
            crop = cv2.resize(image, (160, 80))
        scores = self._one(role, _chw(crop[:, :, ::-1])[None], deadline)
        labels = self._model_config['angles'][role]
        if scores.shape != (1, len(labels)) or not np.isfinite(scores).all():
            raise WinMLError('方向分类输出维度不匹配。')
        return labels[int(scores[0].argmax())]

    def _preprocess(self, image, deadline):
        angle = self._orientation(image, 'doc_orientation', deadline) if self._options['docOrientation'] else 0
        rotated = rotate(image, angle)
        undo = {'original_size': (image.shape[1], image.shape[0]), 'angle': angle}
        if not self._options['useDocUnwarping']:
            return rotated, undo
        contract = self._model_config['models']['doc_unwarp']
        blob = rotated.astype(np.float32)
        blob *= np.float32(1 / 255)
        results = self._run('doc_unwarp', blob.transpose(2, 0, 1)[None], deadline)
        warped = results[contract['imageOutput']]
        grid = results[contract['gridOutput']]
        if (warped.ndim != 4 or warped.shape[:2] != (1, 3) or min(warped.shape[2:]) < 1
                or grid.shape != (1, *warped.shape[2:], 2)
                or not np.isfinite(warped).all() or not np.isfinite(grid).all()):
            raise WinMLError('矫正图或坐标网格无效。')
        undo.update(grid=grid[0], align_corners=contract['alignCorners'])
        warped *= 255
        np.clip(warped, 0, 255, out=warped)
        return warped[0].transpose(1, 2, 0).astype(np.uint8), undo

    def _detector(self, image, deadline):
        h, w = image.shape[:2]
        limit = min(4000, self._options['longSide'])
        ratio = min(1.0, limit / max(h, w))
        dest = (max(32, round(int(w * ratio) / 32) * 32), max(32, round(int(h * ratio) / 32) * 32))
        scaled = cv2.resize(image, dest) if dest != (w, h) else image
        value = self._one('text_detection', _chw(scaled)[None], deadline)
        if value.ndim != 4 or value.shape[:2] != (1, 1):
            raise WinMLError('检测模型没有返回一张置信度图。')
        return detect_quads(value[0, 0], (h, w), self._model_config['db'])

    def _recognizer(self, images, deadline):
        alphabet = self._model_config['characters']
        widths = [min(3200, max(320, math.ceil(48 * im.shape[1] / im.shape[0]))) for im in images]
        output = []
        cursor = 0
        while cursor < len(images):
            end = min(len(images), cursor + self._options['recBatchSize'])
            while True:
                width = max(widths[cursor:end])
                # 输出 CTC 表的保守上界，同时限制 IPC 内存而不丢文本行。
                if (end - cursor) * math.ceil(width / 8) * len(alphabet) * 4 <= MAX_TENSOR_BYTES:
                    break
                end -= 1
            blob = np.zeros((end - cursor, 3, 48, width), np.float32)
            for i, item in enumerate(images[cursor:end]):
                actual = min(width, math.ceil(48 * item.shape[1] / item.shape[0]))
                part = cv2.resize(item, (actual, 48)).astype(np.float32)
                blob[i, :, :, :actual] = part.transpose(2, 0, 1) / 127.5 - 1
            values = self._one('text_recognition', blob, deadline)
            if values.shape[0] != end - cursor:
                raise WinMLError('识别模型遗漏批次成员。')
            output.extend(decode_ctc(values, alphabet))
            cursor = end
        return output

    def predict(self, image, *, deadline, cancelled):
        height, width = image.shape[:2]
        side = self._options['longSide']
        if self._options['useDocUnwarping']:
            # 三个图像通道 + 两个网格通道，预留 IPC 输出预算。
            side = min(side, math.isqrt(MAX_TENSOR_BYTES // 20))
        results, notes = [], []
        completed = 0
        regions = tiles(width, height, side)
        crop_batch = min(8, self._options['recBatchSize'])
        for x0, y0, x1, y1 in regions:
            try:
                _check_task(deadline, cancelled)
                tile = image[y0:y1, x0:x1]
                working, undo = self._preprocess(tile, deadline)
                boxes = self._detector(working, deadline)
                items = []
                for i in range(0, len(boxes), crop_batch):
                    batch = boxes[i:i + crop_batch]
                    crops = []
                    for box in batch:
                        _check_task(deadline, cancelled)
                        crop = crop_quad(working, box)
                        if self._options['useTextlineOrientation'] and self._orientation(crop, 'textline_orientation', deadline) == 180:
                            crop = rotate(crop, 180)
                        crops.append(crop)
                    for box, (text, score) in zip(batch, self._recognizer(crops, deadline), strict=True):
                        if text.strip() and score >= self._options['scoreThreshold']:
                            coords = [[x + x0, y + y0] for x, y in restore_polygon(box, **undo)]
                            items.append({'text': text, 'score': score, 'box': coords})
                _check_task(deadline, cancelled)
                results.extend(items)
                completed += 1
            except TaskCancelled:
                raise
            except (WinMLError, ValueError, cv2.error) as error:
                if cancelled.is_set():
                    raise TaskCancelled('任务已取消。') from error
                notes.append(f'分块 ({x0}, {y0}) 未完成：{error}')
                if isinstance(error, WinMLError) or time.monotonic() >= deadline:
                    break
        if not completed:
            return {'code': 901, 'data': '\n'.join(notes) or '没有已完成的图像分块。'}
        result = {'code': 100, 'data': merge(results)} if results else {'code': 101, 'data': ''}
        if notes:
            result.update(warnings=notes, partial=True, completedTiles=completed, totalTiles=len(regions))
        return result
