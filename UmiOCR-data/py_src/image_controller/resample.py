"""Visible-region resampling for Qt Quick, off the GUI thread."""
from math import ceil, floor
from urllib.parse import unquote
from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider


def tile(src, rect, size):
    import ctypes as ct
    from umi_resize import _kernel
    x,y,w,h = rect
    dw,dh = size
    # Preserve the filter support just outside the viewport.
    pad = ceil(4*max(1,w/dw,h/dh))
    left,top = max(0,floor(x)-pad),max(0,floor(y)-pad)
    right,bottom = min(src.width(),ceil(x+w)+pad),min(src.height(),ceil(y+h)+pad)
    fmt = QImage.Format_RGBA8888_Premultiplied
    crop = src.copy(left,top,right-left,bottom-top).convertToFormat(fmt)
    out = QImage(dw,dh,fmt)
    if crop.isNull() or out.isNull():
        raise ValueError("预览图像尺寸无效")
    def address(image):
        return ct.addressof(ct.c_char.from_buffer(image.bits()))
    rect = (ct.c_double*4)(x-left,y-top,w,h)
    if _kernel()(address(crop),crop.width(),crop.height(),address(out),dw,dh,4,rect):
        raise ValueError("Spline36 预览失败")
    return out


class TileProvider(QQuickImageProvider):
    def __init__(self,pixmaps):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.pixmaps=pixmaps
        self.last=None

    def requestImage(self,path,size,requestedSize):
        geometry,source=path.split("/",1)
        x,y,w,h,dw,dh=map(float,geometry.split(","))
        url=QUrl(unquote(source))
        if url.scheme()=="data" and len(source)<32_000_000:
            import base64
            src=QImage.fromData(base64.b64decode(unquote(source).split(",",1)[1]))
        elif url.isLocalFile():
            from pathlib import Path
            path=Path(url.toLocalFile())
            if not path.is_file(): return QImage()
            key=(path,path.stat().st_mtime_ns)
            if not self.last or self.last[0]!=key:
                self.last=(key,QImage(str(path)))
            src=self.last[1]
        elif url.host()=="pixmapprovider":
            pix=self.pixmaps.getPixmap(url.path().rsplit("/",1)[-1])
            if pix is None: return QImage()
            src=pix.toImage()
        else:
            return QImage()
        if src.isNull() or dw*dh>40_000_000: return QImage()
        return tile(src,(x,y,w,h),(int(dw),int(dh)))
