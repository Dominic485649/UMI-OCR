# =============================================
# =============== 图片处理连接器 ===============
# =============================================

from .image_provider import copyImage, loadImage, saveImage, openImage
from .screenshot_controller import ScreenshotController
from .capture_geometry import logical_to_physical_rect

from PySide6.QtCore import QObject, Slot, Signal


class ImageConnector(QObject):
    # 对所有屏幕截图。传入延时时间。返回截图列表
    @Slot(float, float, float, result="QVariant")
    def getScreenshot(self, wait, sdrWhiteNits, peakNits):
        return ScreenshotController.getScreenshot(wait, sdrWhiteNits, peakNits)

    @Slot(float, float, float, float, float, float, int, int, result=list)
    def mapLogicalRect(self, x, y, w, h, scaleX, scaleY, pixelWidth, pixelHeight):
        return list(
            logical_to_physical_rect(
                x, y, w, h, scaleX, scaleY, pixelWidth, pixelHeight
            )
        )

    # 对一张图片做裁切。传入原图imgID和裁切参数，返回裁切后的imgID或[Error]
    @Slot(str, int, int, int, int, result=str)
    def getClipImgID(self, imgID, x, y, w, h):
        return ScreenshotController.getClipImgID(imgID, x, y, w, h)

    # 获取当前剪贴板的内容，返回 {"type":"", "": ""}
    @Slot(result="QVariant")
    def getPaste(self):
        return ScreenshotController.getPaste()

    @Slot(bool, result="QVariant")
    def pasteDocuments(self, batch):
        from PySide6.QtGui import QGuiApplication
        clipboard = QGuiApplication.clipboard()
        paths = [u.toLocalFile() for u in clipboard.mimeData().urls() if u.isLocalFile()]
        if paths:
            return {"paths": paths}
        if not batch:
            return self.getPaste()
        image = clipboard.image()
        if image.isNull():
            return {"error": "剪贴板中没有文档或图片"}
        # Batch exports default to the input directory. Keep the pasted source outside the cache.
        from PySide6.QtWidgets import QFileDialog
        from PySide6.QtCore import QBuffer, QIODevice
        import pymupdf
        name, _ = QFileDialog.getSaveFileName(None, "保存剪贴板图片为文档", "剪贴板.pdf", "PDF (*.pdf)")
        if not name:
            return {}
        try:
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            if not image.save(buf, "PNG"):
                raise ValueError("剪贴板图像编码失败")
            with pymupdf.open(stream=bytes(buf.data()), filetype="png") as doc:
                data = doc.convert_to_pdf()
            with open(name, "xb") as stream:
                stream.write(data)
            return {"paths": [name]}
        except Exception as exc:
            return {"error": str(exc)}

    @Slot(str, result=str)
    def loadImage(self, path):
        return loadImage(path)

    # 将图片写入剪贴板
    @Slot(str, result=str)
    def copyImage(self, path):
        return copyImage(path)

    # 用系统默认应用打开图片
    @Slot(str, result=str)
    def openImage(self, path):
        return openImage(path)

    # 将图片保存到本地
    @Slot(str, str, result=str)
    def saveImage(self, fromPath, toPath):
        return saveImage(fromPath, toPath)
