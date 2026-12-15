"""图片 OCR 与结构化文档共用的格式清单；解码仍须校验实际内容。"""

from pathlib import Path

MAX_DOCUMENT_FILE_BYTES = 2 * 1024 ** 3


class DocumentFileBudgetError(ValueError):
    pass


def check_document_size(size, max_bytes=MAX_DOCUMENT_FILE_BYTES):
    if not 0 < size <= max_bytes:
        if max_bytes != MAX_DOCUMENT_FILE_BYTES:
            raise DocumentFileBudgetError(f"INPUT_FILE_BUDGET: input must be 1..{max_bytes} bytes")
        raise DocumentFileBudgetError("INPUT_FILE_BUDGET：文档须为非空且不超过 2 GiB，请拆分或另存后重试。")


def check_document_file(path, max_bytes=MAX_DOCUMENT_FILE_BYTES):
    check_document_size(Path(path).stat().st_size, max_bytes)


def document_pixel_capacity():
    # Allow for the decoded frame, orientation, alpha composition and RGB copies.
    # Query for each page. Previous pages never consume a cumulative pixel quota.
    import psutil
    return psutil.virtual_memory().available // 20


def check_document_frame(width, height):
    capacity = document_pixel_capacity()
    if width < 1 or height < 1 or width * height > capacity:
        raise DocumentFileBudgetError(
            f"DOCUMENT_FRAME_MEMORY: {width}x{height}, available for decoding {capacity} pixels")


IMAGE_SUFFIXES = (
    ".jpg", ".jpe", ".jpeg", ".jfif", ".png", ".avif", ".webp", ".jxl",
    ".jxr", ".wdp", ".hdp", ".bmp", ".tif", ".tiff",
)
DOCUMENT_SUFFIXES = (".pdf", *IMAGE_SUFFIXES)


def document_name_filter():
    return "文档和图片 (" + " ".join("*" + suffix for suffix in DOCUMENT_SUFFIXES) + ")"
