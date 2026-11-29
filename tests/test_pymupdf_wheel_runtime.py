"""用本体的 CPython 核对锁定 PyMuPDF 实际加载的 Windows 原生构件。"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import importlib
from pathlib import Path
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build/tools'))
import pymupdf_release_source as source
from pymupdf_source_build import locked, write_new


def loaded_file(name: str) -> Path:
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
    kernel.GetModuleHandleW.restype = wintypes.HMODULE
    kernel.GetModuleFileNameW.argtypes = (wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
    kernel.GetModuleFileNameW.restype = wintypes.DWORD
    handle = kernel.GetModuleHandleW(name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    path = ctypes.create_unicode_buffer(32768)
    length = kernel.GetModuleFileNameW(handle, path, len(path))
    if not length or length >= len(path):
        raise ValueError('无法读取实际 DLL 路径：' + name)
    return source.plain_path(path.value)


def check_runtime(vendor, binding, spec):
    source.verify_installed_payload(vendor, binding)
    sys.path.insert(0, str(vendor))
    pymupdf = importlib.import_module('pymupdf')
    fitz = importlib.import_module('fitz')
    if (source.plain_path(pymupdf.__file__) != vendor / 'pymupdf/__init__.py'
            or source.plain_path(fitz.__file__) != vendor / 'fitz/__init__.py'
            or pymupdf.__version__ != spec['pymupdf']['version']
            or pymupdf.mupdf.FZ_VERSION != spec['mupdf']['version']):
        raise ValueError('实际导入的绑定层或 MuPDF 核心版本不符')
    paths = {'pymupdf/mupdfcpp64.dll': loaded_file('mupdfcpp64.dll')}
    for module, name in (('pymupdf._mupdf', '_mupdf.pyd'), ('pymupdf._extra', '_extra.pyd')):
        loaded = importlib.import_module(module)
        path = loaded_file(name)
        if source.plain_path(loaded.__file__) != path:
            raise ValueError('原生扩展与实际载入模块路径不符：' + name)
        paths['pymupdf/' + name] = path
    for name, path in paths.items():
        if path != vendor / name or source.file_binding(path) != binding['wheel']['files'][name]:
            raise ValueError('实际载入了 wheel 之外的模块：' + name)
    with pymupdf.open() as document:
        if document.page_count != 0:
            raise ValueError('MuPDF 最小文档启动与关闭烟测失败')
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('build-evidence', 'mupdf-source', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--vendor', type=Path, help='新本体中已投影的依赖目录')
    inputs.add_argument('--wheel', type=Path, help='本次实际构建的新 wheel')
    parser.add_argument('--smoke-root', type=Path, help='wheel 冒烟抽查全新目录')
    args = parser.parse_args()
    lock = locked()
    receipt = source.plain_path(args.receipt)
    if (sys.platform != 'win32' or sysconfig.get_platform() != 'win-amd64'
            or '.'.join(map(str, sys.version_info[:3])) != lock['pythonVersion']
            or not receipt.is_relative_to(ROOT / 'build/audit') or receipt.exists()):
        raise ValueError('仅接受本体 Windows x64 / CPython 3.13 环境与全新外置回执')
    binding, checksum, _, _ = source.verify_build(args.build_evidence, args.mupdf_source)
    if args.wheel is not None:
        if args.smoke_root is None:
            parser.error('--wheel 需要短路径下的全新 --smoke-root')
        root = source.plain_path(args.smoke_root)
        if not root.is_relative_to(ROOT / 'build/tmp') or root.exists():
            raise ValueError('wheel 烟测根必须是本项目的新目录')
        payload, selected = source.read_source_wheel(args.wheel, lock)
        if selected != binding['wheel']:
            raise ValueError('提供的 wheel 没有绑定实际编译记录')
        vendor = root / 'site-packages'
        vendor.mkdir(parents=True)
        for name, data in payload.items():
            output = vendor / name
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open('xb') as stream:
                stream.write(data)
    else:
        vendor = source.plain_path(args.vendor)
        if args.smoke_root is not None or not vendor.is_relative_to(ROOT / 'build'):
            raise ValueError('只核对本轮隔离重装或候选，不在固定安装中执行本检查')
    paths = check_runtime(vendor, binding, lock)
    write_new(receipt, {'status': 'PASS', 'scope': 'PyMuPDF native import/open/close smoke',
        'python': lock['pythonVersion'], 'mupdfVersion': lock['mupdf']['version'],
        'pymupdfVersion': lock['pymupdf']['version'], 'buildReceiptSha256': checksum,
        'wheelSha256': binding['wheel']['sha256'], 'installedPayload': str(vendor),
        'loadedNative': {n: {'path': str(p), **source.file_binding(p)} for n, p in paths.items()}})
    print('MU129_ACTUAL_NATIVE_LOAD_PASS', lock['mupdf']['version'], binding['wheel']['sha256'], flush=True)


if __name__ == '__main__':
    main()
