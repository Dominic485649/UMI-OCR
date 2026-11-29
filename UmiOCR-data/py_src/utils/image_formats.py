"""图片 OCR 与结构化文档共用的格式清单；解码仍须校验实际内容。"""

from pathlib import Path

MAX_DOCUMENT_FILE_BYTES = 1024 ** 3


class DocumentFileBudgetError(ValueError):
    pass


def check_document_size(size):
    if not 0 < size <= MAX_DOCUMENT_FILE_BYTES:
        raise DocumentFileBudgetError("INPUT_FILE_BUDGET：文档须为非空且不超过 1 GiB，请拆分或另存后重试。")


def check_document_file(path):
    check_document_size(Path(path).stat().st_size)


IMAGE_SUFFIXES = (
    ".jpg", ".jpe", ".jpeg", ".jfif", ".png", ".avif", ".webp", ".jxl",
    ".jxr", ".wdp", ".hdp", ".bmp", ".tif", ".tiff",
)
DOCUMENT_SUFFIXES = (".pdf", *IMAGE_SUFFIXES)


def document_name_filter():
    return "文档和图片 (" + " ".join("*" + suffix for suffix in DOCUMENT_SUFFIXES) + ")"
