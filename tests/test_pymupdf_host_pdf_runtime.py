"""在新装本体内验证旋转 PDF 的预览、任务栅格化和可搜索文本层。"""
from __future__ import annotations

import argparse
from io import BytesIO
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build/tools'))
from pymupdf_source_build import write_new
from runtime_archive_layout import plain_path, sha256_file
from staging_smoke import configure_runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('data', 'work', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    options = parser.parse_args()
    data, work, output = map(plain_path, (options.data, options.work, options.output))
    if (not data.is_relative_to(ROOT / 'build/tmp') or not work.is_relative_to(ROOT / 'build/tmp')
            or work.exists() or work.is_relative_to(data) or not output.is_relative_to(ROOT / 'build/audit')
            or output.exists()):
        raise ValueError('PDF 验收只能读取本轮隔离包，输出写到全新测试目录及审计根')
    work.mkdir()
    os.chdir(work)
    handles = configure_runtime(data)
    import fitz
    import pymupdf
    from PIL import Image
    from PySide6.QtGui import QGuiApplication
    from py_src.image_controller.image_provider import PixmapProvider
    from py_src.mission import doc_preview_connector, mission_doc
    from py_src.ocr.output import output_pdf_layered
    from py_src.utils.thread_pool import GlobalThreadPool

    for module in (pymupdf, doc_preview_connector, mission_doc, output_pdf_layered):
        if not Path(module.__file__).is_relative_to(data):
            raise ValueError('加载的模块不属于重装包：' + module.__name__)
    if pymupdf.__version__ != '1.28.0' or pymupdf.mupdf.FZ_VERSION != '1.29.0':
        raise ValueError('重装包没有加载锁定的绑定层及 MuPDF 版本')

    label = 'Umi-rotated-text-310'
    layer = 'Umi-layer-310'
    source = work / '旋转双页.pdf'
    with fitz.open() as doc:
        page = doc.new_page(width=320, height=180)
        page.insert_text((24, 36), label)
        page.set_rotation(90)
        doc.new_page(width=320, height=180)
        doc.save(source)
    original = sha256_file(source)

    app = QGuiApplication([])
    info, rendered = [], []
    connector = doc_preview_connector.DocPreviewConnector()
    connector.previewInfo.connect(info.append)
    connector.previewImg.connect(rendered.append)
    try:
        connector.preview(str(source), 1, '')
        deadline = time.monotonic() + 10
        while not rendered:
            app.processEvents()
            if time.monotonic() > deadline:
                raise TimeoutError('等待包内 PDF 预览超时')
            time.sleep(0.01)
        image = PixmapProvider.getPixmap(rendered[-1])
        if not info or info[-1]['pageCount'] != 2 or info[-1]['error'] or image is None or image.size().toTuple() != (180, 320):
            raise ValueError('旋转页图像尺寸或文档页数不符')
    finally:
        connector.clear()
        if not GlobalThreadPool.waitForDone(10000):
            raise TimeoutError('预览任务没有释放')

    raster = []

    class FakeOCR:
        def addMissionWait(self, arguments, images):
            if len(images) != 1 or arguments['ocr.taskType'] != 'document':
                raise ValueError('实际任务没有生成独立的单页识别请求')
            item = images[0]
            with Image.open(BytesIO(item['bytes'])) as page_image:
                width, height = page_image.size
                if page_image.format != 'PNG' or not width < height or abs(width / height - 180 / 320) > 0.01:
                    raise ValueError('任务没有按旋转页的尺寸栅格化')
            raster.append([width, height])
            box = [[.15 * width, .30 * height], [.85 * width, .30 * height],
                   [.85 * width, .40 * height], [.15 * width, .40 * height]]
            return [{**item, 'result': {'code': 100, 'data': [{'box': box, 'text': layer, 'score': 1}]}}]

    with mission_doc.FitzOpen(str(source)) as doc:
        job = {'doc': doc, 'argd': {'doc.extractionMode': 'textOnly'}, 'ignoreArea': None, 'tbpu': []}
        copied = mission_doc.MissionDOC.msnTask(job, 0)
        if copied['code'] != 100 or label not in [r['text'] for r in copied['data']]:
            raise ValueError('实际任务未能复用旋转页的文本')
        job.update(argd={'doc.extractionMode': 'fullPage'}, ocrManager=FakeOCR())
        boxes = mission_doc.MissionDOC.msnTask(job, 0)
    if boxes['code'] != 100 or not raster:
        raise ValueError('PDF 任务栅格化失败')

    result = output_pdf_layered.OutputPdfLayered({'outputDir': str(work), 'originPath': str(source),
                                                  'outputFileName': 'layered', 'password': ''})
    subset_done = []
    subset_fonts = fitz.Document.subset_fonts

    def observe(doc, *args, **kwargs):
        value = subset_fonts(doc, *args, **kwargs)
        subset_done.append(True)
        return value

    with patch.object(fitz.Document, 'subset_fonts', observe):
        result.print({'page': 1, **boxes})
        result.onEnd()
    product = Path(result.outputPath)
    with fitz.open(product) as doc:
        if (not subset_done or doc.page_count != 1 or doc[0].rotation != 90 or layer not in doc[0].get_text()
                or not any(row['saved'] for row in result.getArtifacts()) or sha256_file(source) != original):
            raise ValueError('旋转页的搜索文字层、字体子集或原文件保留核验失败')
    write_new(output, {'status': 'PASS', 'mupdfVersion': '1.29.0', 'baseRoot': str(data.parent),
                       'sourceSha256': original, 'outputSha256': sha256_file(product), 'previewSize': [180, 320],
                       'taskRasterSize': raster, 'inference': 'NOT_RUN', 'desktopCapture': 'NOT_RUN'})
    del handles
    print('MU129_HOST_PDF_PREVIEW_RASTER_LAYER_PASS', flush=True)


if __name__ == '__main__':
    main()
