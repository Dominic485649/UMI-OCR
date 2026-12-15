from io import BytesIO
import mmap
import os
from pathlib import Path

from .image_formats import MAX_DOCUMENT_FILE_BYTES, check_document_size

import cv2
import numpy as np
from PIL import Image, ImageOps


class ImageDecodeError(ValueError):
    pass


_AVIF_SUFFIXES = {".avif"}
_JXL_SUFFIXES = {".jxl"}
_JXR_SUFFIXES = {".jxr", ".wdp", ".hdp"}


def decode_image_bgr(source, *, max_pixels=None, max_side=None):
    """Decode a path or encoded bytes to contiguous BGR uint8 pixels."""
    data, suffix = _read_source(source)
    return _decode_buffer(data, suffix, max_pixels=max_pixels, max_side=max_side)


def _decode_buffer(data, suffix, *, max_pixels, max_side):
    format_ = _detect_format(data, suffix)
    def bounded(image):
        height, width = image.shape[:2]
        if ((max_pixels is not None and width * height > max_pixels)
                or (max_side is not None and max(width, height) > max_side)):
            raise ImageDecodeError("IMAGE_DECODE_BUDGET：图片超过解码像素预算。")
        return image
    try:
        if max_pixels is not None and format_ not in {"jxl", "jxr"}:
            with Image.open(_pillow_stream(data)) as metadata:
                if metadata.width * metadata.height > max_pixels or (max_side and max(metadata.size) > max_side):
                    raise ImageDecodeError("IMAGE_DECODE_BUDGET：图片超过解码像素预算。")
        if format_ == "avif":
            image = _decode_with_pillow(data, require_avif=True)
            return _to_bgr8(bounded(image), "rgb")
        if format_ in {"jxl", "jxr"}:
            image = _decode_with_imagecodecs(data, format_, max_pixels=max_pixels)
            return _to_bgr8(bounded(image), "rgb")

        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if image is not None:
            image = _apply_exif_orientation(image, data)
            return _to_bgr8(bounded(image), "bgr")
        return _to_bgr8(bounded(_decode_with_pillow(data)), "rgb")
    except ImageDecodeError:
        raise
    except Exception as exc:
        raise ImageDecodeError(f"无法解码 {format_.upper()} 图片：{exc}") from exc


def decode_image_pil(source, *, max_pixels=None, max_side=None):
    bgr = decode_image_bgr(source, max_pixels=max_pixels, max_side=max_side)
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), "RGB")


def decode_document_image_pil(source, *, max_pixels, max_side, max_bytes=MAX_DOCUMENT_FILE_BYTES):
    """限制已打开文档的映射长度，不在解码前复制整份编码数据。"""
    path = Path(source)
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        check_document_size(size, max_bytes)
        with mmap.mmap(stream.fileno(), size, access=mmap.ACCESS_READ) as data:
            bgr = _decode_buffer(data, path.suffix.lower(), max_pixels=max_pixels, max_side=max_side)
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), "RGB")


def _pillow_stream(data):
    return data if isinstance(data, mmap.mmap) else BytesIO(data)


def _read_source(source):
    if isinstance(source, (bytes, bytearray, memoryview)):
        data = bytes(source)
        suffix = ""
    elif isinstance(source, (str, Path)):
        path = Path(source)
        suffix = path.suffix.lower()
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ImageDecodeError(f"无法读取图片：{path}：{exc}") from exc
    else:
        raise TypeError(f"图片输入必须是路径或字节，不能是 {type(source).__name__}。")
    if not data:
        raise ImageDecodeError("图片数据为空。")
    return data, suffix


def _detect_format(data, suffix):
    if suffix in _AVIF_SUFFIXES:
        return "avif"
    if suffix in _JXL_SUFFIXES:
        return "jxl"
    if suffix in _JXR_SUFFIXES:
        return "jxr"
    if len(data) >= 12 and data[4:8] == b"ftyp" and (
        data[8:12] in {b"avif", b"avis"} or b"avif" in data[12:32]
    ):
        return "avif"
    if data[:2] == b"\xff\x0a" or data[:12] == b"\x00\x00\x00\x0cJXL \x0d\x0a\x87\x0a":
        return "jxl"
    if data[:4] in {b"II\xbc\x01", b"MM\x01\xbc"}:
        return "jxr"
    return "image"


def _decode_with_pillow(data, require_avif=False):
    if require_avif:
        from PIL import AvifImagePlugin

        if not AvifImagePlugin.SUPPORTED or not AvifImagePlugin._avif.decoder_codec_available(
            "dav1d"
        ):
            raise ImageDecodeError("AVIF 解码器 dav1d 不可用。")
        AvifImagePlugin.DECODE_CODEC_CHOICE = "dav1d"

    with Image.open(_pillow_stream(data)) as image:
        if require_avif and image.format != "AVIF":
            raise ImageDecodeError("文件不是有效的 AVIF 图片。")
        image = ImageOps.exif_transpose(image)
        if image.has_transparency_data:
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, "white")
            image = Image.alpha_composite(background, rgba).convert("RGB")
        else:
            image = image.convert("RGB")
        return np.asarray(image)


def _decode_with_imagecodecs(data, format_, *, max_pixels=None):
    try:
        import imagecodecs
    except ImportError as exc:
        raise ImageDecodeError(
            "JPEG XL/JPEG XR 解码组件 imagecodecs 未安装或损坏。"
        ) from exc
    decoder = imagecodecs.jpegxl_decode if format_ == "jxl" else imagecodecs.jpegxr_decode
    kwargs = {"index": 0} if format_ == "jxl" else {}
    if max_pixels is not None:
        # 锁定 imagecodecs 在创建像素数组前检查 out 缓冲容量；不让超大头部直接分配任意输出。
        kwargs["out"] = bytearray(min(max_pixels * 8, 256 * 1024 * 1024))
    try:
        image = decoder(data, **kwargs)
    except ValueError as exc:
        if max_pixels is not None and "buffer" in str(exc).lower():
            raise ImageDecodeError("IMAGE_DECODE_BUDGET：解码输出超过受限缓冲预算。") from exc
        raise
    if image is None:
        raise ImageDecodeError(f"{format_.upper()} 解码器未返回图像。")
    return image


def _apply_exif_orientation(image, data):
    try:
        with Image.open(_pillow_stream(data)) as metadata:
            orientation = metadata.getexif().get(274, 1)
    except Exception:
        return image
    if orientation == 2:
        return cv2.flip(image, 1)
    if orientation == 3:
        return cv2.rotate(image, cv2.ROTATE_180)
    if orientation == 4:
        return cv2.flip(image, 0)
    if orientation == 5:
        return cv2.transpose(image)
    if orientation == 6:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if orientation == 7:
        return cv2.flip(cv2.transpose(image), -1)
    if orientation == 8:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def _to_bgr8(image, channel_order):
    image = np.asarray(image)
    if image.ndim not in {2, 3}:
        raise ImageDecodeError(f"不支持的图像维度：{image.shape}。")
    image = _to_uint8(image)
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    channels = image.shape[2]
    if channels == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    if channels not in {3, 4}:
        raise ImageDecodeError(f"不支持的通道数：{channels}。")

    color = image[:, :, :3]
    if channels == 4:
        alpha = image[:, :, 3:4].astype(np.float32) / 255.0
        color = np.rint(color * alpha + 255.0 * (1.0 - alpha)).astype(np.uint8)
    if channel_order == "rgb":
        color = color[:, :, ::-1]
    return np.ascontiguousarray(color)


def _to_uint8(image):
    if image.dtype == np.uint8:
        return image
    if image.dtype == np.bool_:
        return image.astype(np.uint8) * 255
    if np.issubdtype(image.dtype, np.unsignedinteger):
        maximum = np.iinfo(image.dtype).max
        if image.dtype == np.uint16 and image.size:
            # libjxl keeps 10/12-bit code values in a uint16 array.
            peak = int(np.max(image))
            if peak <= 1023:
                maximum = 1023
            elif peak <= 4095:
                maximum = 4095
        return np.rint(image.astype(np.float64) * (255.0 / maximum)).astype(np.uint8)
    if np.issubdtype(image.dtype, np.signedinteger):
        info = np.iinfo(image.dtype)
        scaled = (image.astype(np.float64) - info.min) * (255.0 / (info.max - info.min))
        return np.rint(scaled).astype(np.uint8)
    if np.issubdtype(image.dtype, np.floating):
        finite = np.nan_to_num(image, nan=0.0, posinf=1.0, neginf=0.0)
        if finite.size and float(np.max(finite)) > 1.0:
            finite = finite / 255.0
        return np.rint(np.clip(finite, 0.0, 1.0) * 255.0).astype(np.uint8)
    raise ImageDecodeError(f"不支持的像素类型：{image.dtype}。")
