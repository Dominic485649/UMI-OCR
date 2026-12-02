"""Shared byte-image resampling. Region coordinates refer to source pixel edges."""
import ctypes as ct
from functools import lru_cache
from pathlib import Path


@lru_cache
def _kernel():
    fn = ct.CDLL(str(Path(__file__).resolve().parent/"native/UmiSpline.dll")).resize36
    fn.argtypes = (ct.c_void_p,ct.c_uint,ct.c_uint,ct.c_void_p,ct.c_uint,ct.c_uint,
                   ct.c_uint,ct.POINTER(ct.c_double))
    fn.restype = ct.c_int
    return fn


def resize(image, size, region=None):
    import numpy as np
    w,h = map(int,size)
    sh,sw = image.shape[:2]
    channels = image.shape[2] if image.ndim==3 else 1
    if (image.dtype!=np.uint8 or image.ndim not in (2,3) or channels not in (1,2,3,4)
        or min(w,h,sw,sh)<=0 or max(w,h,sw,sh)>1_000_000 or max(w*h,sw*sh)>256_000_000):
        raise ValueError("Spline36 图像尺寸或像素类型无效")
    x,y,rw,rh = region or (0,0,sw,sh)
    if not (0<=x<x+rw<=sw+1e-6 and 0<=y<y+rh<=sh+1e-6):
        raise ValueError("Spline36 采样范围越界")
    if (x,y,rw,rh)==(0,0,w,h) and (sw,sh)==(w,h):
        return image
    data = np.ascontiguousarray(image)
    out = np.empty((h,w,*image.shape[2:]),np.uint8)
    code = _kernel()(data.ctypes.data,sw,sh,out.ctypes.data,w,h,channels,(ct.c_double*4)(x,y,rw,rh))
    if code:
        raise RuntimeError(f"Spline36 缩放失败 ({code})")
    return out
