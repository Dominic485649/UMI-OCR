"""准备锁定的 Windows PyMuPDF 构建输入；不安装到系统或运行输入归档中的代码。"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import urllib.request
import zipfile

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from runtime_archive_layout import canonical_relative, plain_path, sha256_file

ROOT = TOOLS.parents[1]
LOCK = ROOT / 'build/mupdf-129.windows.lock.json'
GIB = 1024**3
MIB = 1024**2


def download(asset, root, *, sdk=False):
    name = canonical_relative(asset['filename'])
    if '/' in name:
        raise ValueError('构建依赖文件名不应包含目录')
    target = plain_path(root / name)
    temporary = plain_path(root / (name + '.partial'))
    if target.exists() or temporary.exists():
        raise FileExistsError('保留已有输入或不完整的下载，不予覆盖：' + name)
    limit = 64 * MIB if sdk else asset['bytes']
    checksum = hashlib.sha512() if sdk else hashlib.sha256()
    req = urllib.request.Request(asset['url'], headers={'User-Agent': 'Source-Build-Input-Check'})
    written = 0
    with urllib.request.urlopen(req, timeout=120) as response, temporary.open('xb') as out:
        if response.geturl() != asset['url']:
            raise ValueError('构建输入意外跳转，锁未覆盖新地址：' + name)
        while content := response.read(MIB):
            written += len(content)
            if written > limit or shutil.disk_usage(root).free <= 10 * GIB + MIB:
                raise OSError('构建输入超过字节或磁盘预算：' + name)
            out.write(content)
            checksum.update(content)
    if sdk:
        if checksum.digest() != base64.b64decode(asset['sha512Base64'], validate=True):
            raise ValueError('CPython SDK SHA-512 与发布者记录不符')
    elif written != limit or checksum.hexdigest() != asset['sha256']:
        raise ValueError('构建依赖长度或摘要不符：' + name)
    temporary.rename(target)
    return {'path': str(target), 'bytes': written, 'sha256': sha256_file(target)}


def extract_selected(items, root, prefix, *, limit, max_files):
    """items 给出已验证输入中的名字、大小、类型及只读流入口；不跟随链接。"""
    root = plain_path(root)
    if root.exists():
        raise FileExistsError('构建源码/SDK 只允许解到新目录')
    root.mkdir()
    seen, total = set(), 0
    for name, size, is_file, is_dir, open_member in items:
        name = canonical_relative(name.rstrip('/'))
        if name == prefix and is_dir:
            continue
        if not name.startswith(prefix + '/'):
            raise ValueError('构建源码成员越过指定归档前缀：' + name)
        relative = canonical_relative(name[len(prefix) + 1:])
        if relative.casefold() in seen or len(seen) >= max_files or not (is_file or is_dir):
            raise ValueError('构建输入包含路径别名、非文件成员或超出成员预算：' + name)
        seen.add(relative.casefold())
        target = plain_path(root / relative)
        if is_dir:
            target.mkdir(parents=True, exist_ok=True)
            continue
        total += size
        if size < 0 or total > limit or shutil.disk_usage(root).free <= 10 * GIB + size:
            raise OSError('解码构建输入超过大小或磁盘预算：' + name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open_member() as incoming, target.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing, MIB)
        if target.stat().st_size != size:
            raise ValueError('解码构建输入长度不符：' + name)
    if not seen:
        raise ValueError('构建输入为空')


def unpack_sdk(package, root):
    with zipfile.ZipFile(package) as archive:
        def entries():
            for rec in archive.infolist():
                if not rec.filename.startswith('tools/'):
                    continue
                mode = (rec.external_attr >> 16) & 0o170000
                is_file = not rec.is_dir() and mode in {0, 0o100000}
                is_dir = rec.is_dir() and mode in {0, 0o040000}
                yield rec.filename, rec.file_size, is_file, is_dir, lambda: archive.open(rec)
        extract_selected(entries(), root, 'tools', limit=256 * MIB, max_files=30000)
    for required in ('include/Python.h', 'libs/python313.lib', 'python.exe', 'python313.dll'):
        if not plain_path(root / required).is_file():
            raise ValueError('官方 SDK 缺少开发成员：' + required)


def unpack_pymupdf_source(archive_path, root, lock):
    with tarfile.open(archive_path, 'r|gz') as archive:
        def entries():
            for entry in archive:
                yield entry.name, entry.size, entry.isfile(), entry.isdir(), lambda: archive.extractfile(entry)
        extract_selected(entries(), root, 'pymupdf-' + lock['version'], limit=512 * MIB, max_files=5000)
    if not plain_path(root / 'setup.py').is_file():
        raise ValueError('缺少已锁 PyMuPDF 构建后端')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--audit', required=True, type=Path)
    parser.add_argument('--pymupdf-source', required=True, type=Path)
    args = parser.parse_args()
    work, audit, source = map(plain_path, (args.work, args.audit, args.pymupdf_source))
    lock = json.loads(LOCK.read_text('utf-8'))
    if (not work.is_dir() or not audit.is_dir() or not work.is_relative_to(ROOT / 'build/tmp')
            or not audit.is_relative_to(ROOT / 'build/audit') or not source.is_relative_to(ROOT / 'build')
            or lock['format'] != 'umi-pymupdf-local-source-lock-v1' or lock['target'] != 'Windows-x64-cp313'):
        raise ValueError('只接受本项目隔离根、审计根及 Windows x64 原始源码锁')
    if (source.name != lock['pymupdf']['filename'] or source.stat().st_size != lock['pymupdf']['bytes']
            or sha256_file(source) != lock['pymupdf']['sha256']):
        raise ValueError('PyMuPDF 原始 sdist 与锁不符')
    cap = json.loads((audit.parent / 'development-trim-20261122-r1/capacity-mupdf129-start.json').read_text('utf-8-sig'))
    roots = [str(ROOT), str(ROOT.parent / 'Umi-OCR-Plugin')]
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(cap['observedUtc'])).total_seconds()
    # 该输入阶段与同轮 Git checkout 合计使用 3 GiB 的预留。
    if (cap['status'] != 'NTFS_FILE_CENSUS_COMPLETE' or cap['errorCount'] or cap['roots'] != roots
            or not 0 <= age < 1800 or cap['combinedAllocated'] + 3 * GIB >= 300 * GIB
            or shutil.disk_usage(work).free < 10 * GIB + 3 * GIB):
        raise OSError('没有可核对的 MuPDF 输入阶段容量余量')
    inputs = work / 'inputs'
    inputs.mkdir()
    sdk = download(lock['sdk'], inputs, sdk=True)
    for row in lock['buildWheels']:
        download(row, inputs)
    unpack_sdk(Path(sdk['path']), work / 'sdk')
    unpack_pymupdf_source(source, work / 'pymupdf', lock['pymupdf'])
    receipt = {'format': 'umi-pymupdf-build-inputs-v1', 'lockSha256': sha256_file(LOCK),
               'sdk': sdk, 'pymupdfSource': {'path': str(source), 'sha256': lock['pymupdf']['sha256']},
               'buildWheels': [{k: row[k] for k in ('filename', 'bytes', 'sha256')} for row in lock['buildWheels']]}
    with (audit / 'build-inputs.json').open('x', encoding='utf-8') as out:
        json.dump(receipt, out, ensure_ascii=False, indent=2)
        out.write('\n')
    print('MU129_LOCKED_SDK_AND_BUILD_INPUTS_READY', flush=True)


if __name__ == '__main__':
    main()
