"""按 ONNX GridSample 像素中心约定，把矫正后的坐标映射回原图。"""
from __future__ import annotations

import math
import cv2
import numpy as np


_ROTATIONS = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}


def rotate(image, angle):
    return cv2.rotate(image, _ROTATIONS[angle]) if angle else image


def sample_grid(grid, x, y):
    height, width = grid.shape[:2]
    x, y = max(0.0, min(float(x), width - 1.0)), max(0.0, min(float(y), height - 1.0))
    ix, iy = math.floor(x), math.floor(y)
    jx, jy = min(ix + 1, width - 1), min(iy + 1, height - 1)
    dx, dy = x - ix, y - iy
    return ((1 - dx) * grid[iy, ix] + dx * grid[iy, jx]) * (1 - dy) + (
        (1 - dx) * grid[jy, ix] + dx * grid[jy, jx]) * dy


def grid_to_pixel(value, size, align_corners):
    return (float(value) + 1) * (size - 1) / 2 if align_corners else ((float(value) + 1) * size - 1) / 2


def restore_polygon(polygon, *, original_size, angle=0, grid=None, align_corners=True):
    width, height = original_size
    w, h = (height, width) if angle in (90, 270) else (width, height)
    result = []
    for x, y in polygon:
        if grid is not None:
            gx, gy = sample_grid(grid, x, y)
            x, y = grid_to_pixel(gx, w, align_corners), grid_to_pixel(gy, h, align_corners)
        if angle == 90:
            x, y = width - 1 - y, x
        elif angle == 180:
            x, y = width - 1 - x, height - 1 - y
        elif angle == 270:
            x, y = y, height - 1 - x
        result.append([round(max(0.0, min(float(x), width - 1.0))), round(max(0.0, min(float(y), height - 1.0)))])
    return result
