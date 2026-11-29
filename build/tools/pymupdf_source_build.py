"""封存 MuPDF 的锁定源码和从它编译的 PyMuPDF wheel，不接收官方二进制替代品。"""
from __future__ import annotations

import argparse
import base64
import csv
from datetime import datetime, timezone
from difflib import unified_diff
from email.parser import BytesParser
import hashlib
import io
import json
import os
from pathlib import Path
import posixpath
import re
import stat
import shutil
import struct
import subprocess
import sys
import tarfile
import zipfile

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from runtime_archive_layout import canonical_relative, plain_path, read_json, sha256_file

ROOT = TOOLS.parents[1]
LOCK = ROOT / 'build/mupdf-129.windows.lock.json'
MIB = 1024**2
GIB = 1024**3
NATIVE = frozenset({'pymupdf/_mupdf.pyd', 'pymupdf/_extra.pyd', 'pymupdf/mupdfcpp64.dll'})
SHA256 = re.compile(r'[a-f0-9]{64}\Z')
GIT_SHA = re.compile(r'[a-f0-9]{40}\Z')
SOURCE_FORMAT = 'umi-mupdf-source-tree-v1'
WHEEL_FORMAT = 'umi-pymupdf-source-wheel-v1'
RECIPE_FORMAT = 'umi-pymupdf-msvc-build-v1'
COMPILE_FORMAT = 'umi-pymupdf-local-compile-v1'
PATCH_FORMAT = 'umi-mupdf-v145-build-adaptation-v1'
PATCH_PATHS = ('scripts/wdev.py', 'platform/win32/mupdfcpp.vcxproj')
SOURCE_ARCHIVE = 'mupdf-1.29.0-baaa3b2-source.tar.xz'
RECIPE_FILES = (
    'build/windows/Build-PyMuPDF.ps1', 'build/windows/PyMuPDF-MSBuild.cmd',
    'build/tools/pymupdf_build_inputs.py', 'build/tools/pymupdf_source_build.py',
    'build/tools/pymupdf_windows_build.py',
)
INPUTS_FORMAT = 'umi-pymupdf-portable-build-inputs-v1'


def write_new(path, content):
    with plain_path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(content, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


def utc():
    return datetime.now(timezone.utc).isoformat()


def locked():
    value = read_json(LOCK)
    if (value.get('format') != 'umi-pymupdf-local-source-lock-v1'
            or value.get('target') != 'Windows-x64-cp313' or not GIT_SHA.fullmatch(value['mupdf']['revision'])):
        raise ValueError('MuPDF 本体构建锁格式或目标不符')
    return value


def file_binding(path):
    leaf = plain_path(path)
    if not leaf.is_file():
        raise ValueError('源材料或构件不是普通文件：' + str(leaf))
    return {'bytes': leaf.stat().st_size, 'sha256': sha256_file(leaf)}


def git(root, *args):
    env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0'}
    result = subprocess.run(['git', '-C', str(root), *args], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env)
    if result.returncode:
        raise ValueError(f'Git 无法核对 {root.name} 的 {args[0]}：{os.fsdecode(result.stderr).strip()}')
    return result.stdout


def link_bytes(leaf, relative):
    """只读取 Git 符号链接的目标文字，不打开其指向的文件。"""
    leaf = plain_path(leaf.parent) / leaf.name
    if not stat.S_ISLNK(leaf.lstat().st_mode):
        raise ValueError('Git 符号链接没有按锁定类型检出：' + relative)
    target = os.readlink(leaf).replace('\\', '/')
    if target.startswith('/') or ':' in target or any(ord(c) < 32 for c in target):
        raise ValueError('MuPDF 上游链接包含绝对地址或非法字符：' + relative)
    canonical_relative(posixpath.normpath(posixpath.join(posixpath.dirname(relative), target)))
    return target.encode('utf-8')


def bytes_binding(value):
    return {'bytes': len(value), 'sha256': hashlib.sha256(value).hexdigest()}


def check_capacity(work, certificate, budget):
    certificate = plain_path(certificate)
    if not certificate.is_relative_to(ROOT / 'build/audit'):
        raise ValueError('容量证明必须来自本项目审计目录')
    cap = read_json(certificate)
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(cap['observedUtc'])).total_seconds()
    if (cap['status'] != 'NTFS_FILE_CENSUS_COMPLETE' or cap['errorCount'] or not 0 <= age < 1800
            or cap['roots'] != [str(ROOT), str(ROOT.parent / 'Umi-OCR-Plugin')]
            or cap['combinedAllocated'] + budget >= 300 * GIB
            or shutil.disk_usage(work).free < 10 * GIB + budget):
        raise OSError('不能在双仓 300 GiB 和 D 盘 10 GiB 保留量内完成本阶段')
    return cap


def pinned_git_files(source, spec):
    """返回实际干净 checkout 的 Gitlink 闭包及只读文件映射。"""
    source = plain_path(source)
    files, repositories = {}, {}

    def visit(root, revision, prefix, depth):
        if depth > 8 or len(repositories) >= 100:
            raise ValueError('MuPDF 子模块超出审计预算')
        if (plain_path(Path(os.fsdecode(git(root, 'rev-parse', '--show-toplevel').strip()))) != root
                or git(root, 'rev-parse', 'HEAD').decode('ascii').strip() != revision
                or git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--ignore-submodules=none')):
            raise ValueError('MuPDF checkout 不干净或不匹配已锁提交：' + (prefix or '.'))
        repositories[prefix or '.'] = revision
        links = {}
        for entry in git(root, 'ls-tree', '-r', '-z', '--full-tree', 'HEAD').split(b'\0'):
            if not entry:
                continue
            columns, name = entry.split(b'\t', 1)
            mode, kind, oid = columns.decode('ascii').split()
            relative = canonical_relative(name.decode('utf-8'))
            full = canonical_relative((prefix + '/' if prefix else '') + relative)
            if mode == '160000' and kind == 'commit' and GIT_SHA.fullmatch(oid):
                links[relative] = oid
            elif kind == 'blob' and mode in {'100644', '100755', '120000'} and GIT_SHA.fullmatch(oid):
                p = root / relative
                if full in files:
                    raise ValueError('锁定源码成员别名：' + full)
                if mode == '120000':
                    if link_bytes(p, full) != git(root, 'cat-file', 'blob', oid):
                        raise ValueError('锁定源码链接目标不符：' + full)
                elif not plain_path(p).is_file():
                    raise ValueError('锁定源码成员缺失：' + full)
                files[full] = (p, mode, oid)
            else:
                raise ValueError('未知 MuPDF Git 记录：' + full)
        if not prefix and links != spec['gitlinks']:
            raise ValueError('实际 MuPDF 直接 Gitlink 与提交锁不符')
        for name, oid in links.items():
            visit(plain_path(root / name), oid, (prefix + '/' if prefix else '') + name, depth + 1)

    visit(source, spec['revision'], '', 0)
    if (not files or len(files) > 150000 or len({name.casefold() for name in files}) != len(files)
            or 'include/mupdf/fitz/version.h' not in files):
        raise ValueError('MuPDF 源码清单超出预算或缺版本头')
    return repositories, files


def snapshot(work, audit, capacity):
    check_capacity(work, capacity, GIB)
    lock = locked()
    source = plain_path(work / 'native')
    header = (source / 'include/mupdf/fitz/version.h').read_text('utf-8')
    if not re.search(r'^\s*#\s*define\s+FZ_VERSION\s+"' + re.escape(lock['mupdf']['version']) + '"', header, re.M):
        raise ValueError('固定 MuPDF 源码头没有声明 1.29.0')
    repos, files = pinned_git_files(source, lock['mupdf'])
    total = sum(path.lstat().st_size for path, mode, _ in files.values() if mode != '120000')
    if total >= GIB - 64 * MIB or shutil.disk_usage(work).free <= 11 * GIB:
        raise OSError('当前不能在空间预算内封存原生源码')
    archive = plain_path(work / SOURCE_ARCHIVE)
    manifest = {}
    with tarfile.open(archive, 'x:xz', preset=1) as out:
        for relative, (leaf, mode, oid) in sorted(files.items()):
            info = tarfile.TarInfo('mupdf/' + relative)
            if mode == '120000':
                target = link_bytes(leaf, relative)
                current = bytes_binding(target)
                if hashlib.sha1(b'blob ' + str(len(target)).encode() + b'\0' + target).hexdigest() != oid:
                    raise ValueError('封存时锁定源码链接改变：' + relative)
                info.type = tarfile.SYMTYPE
                info.linkname = target.decode('utf-8')
                info.mode = 0o777
                out.addfile(info)
            else:
                current = file_binding(leaf)
                info.size = current['bytes']
                info.mode = 0o755 if mode == '100755' else 0o644
                with leaf.open('rb') as data:
                    out.addfile(info, data)
                if file_binding(leaf) != current:
                    raise ValueError('封存时 MuPDF 源码被修改：' + relative)
            manifest[relative] = {**current, 'gitMode': mode, 'gitObject': oid}
    receipt = {'format': SOURCE_FORMAT, 'lockSha256': sha256_file(LOCK), 'repositories': repos,
               'files': manifest, 'sourceArchive': {'filename': archive.name, **file_binding(archive)}, 'utc': utc()}
    write_new(audit / 'native-source.json', receipt)
    print('MU129_NATIVE_SOURCE_SEALED', len(files), total, flush=True)


def windows_patch_bytes(relative, original):
    if relative == 'scripts/wdev.py':
        anchor = b'            # Find `directory`.'
        newline = b'\r\n' if b'\r\n' in original else b'\n'
        insert = newline.join((
            b'            if directory := os.environ.get("UMI_MUPDF_VS_ROOT"):',
            b'                if cpu.name != "x64" or not version:',
            b'                    raise ValueError("Expected a pinned x64 MSVC version")',
            b'                vc = os.path.join(directory, "VC")',
            b'                tools = os.path.join(vc, "Tools", "MSVC", version, "bin", "Hostx64", "x64")',
            b'                self.directory = directory',
            b'                self.year, self.grade, self.version = year or "2026", grade or "Configured", version',
            b'                self.vcvars = os.path.join(vc, "Auxiliary", "Build", "vcvars64.bat")',
            b'                self.cl, self.link = (os.path.join(tools, n) for n in ("cl.exe", "link.exe"))',
            b'                self.devenv = os.path.join(directory, "Common7", "IDE", "devenv.com")',
            b'                self.msbuild = os.path.join(directory, "MSBuild", "Current", "Bin", "amd64", "MSBuild.exe")',
            b'                self.csc = None',
            b'                if not all(map(os.path.isfile, (self.vcvars, self.cl, self.link, self.devenv, self.msbuild))):',
            b'                    raise ValueError("Configured x64 MSVC path is incomplete")',
            b'                return', b'', anchor,
        ))
        if original.count(anchor) != 1:
            raise ValueError('MuPDF 工具链探测补丁与锁定源码不符')
        return original.replace(anchor, insert)
    if relative == 'platform/win32/mupdfcpp.vcxproj':
        anchor = b'python scripts\\mupdfwrap.py --venv -b 0'
        if original.count(anchor) != 7:
            raise ValueError('MuPDF 隔离生成器补丁与锁定工程不符')
        return original.replace(anchor, b'python scripts\\mupdfwrap.py -b 0')
    raise ValueError('不允许修改这个 MuPDF 上游文件：' + relative)


def patch_row(relative, original):
    modified = windows_patch_bytes(relative, original)
    changes = ''.join(unified_diff(original.decode('utf-8').splitlines(keepends=True),
                                   modified.decode('utf-8').splitlines(keepends=True),
                                   'a/' + relative, 'b/' + relative))
    return {'before': bytes_binding(original), 'after': bytes_binding(modified), 'diff': changes}, modified


def apply_windows_profile(work, audit, native):
    """仅在本轮 checkout 上应用可由原始源归档复现的两项构建适配。"""
    if native['lockSha256'] != sha256_file(LOCK) or native['format'] != SOURCE_FORMAT:
        raise ValueError('不能对未封存的 MuPDF 工作树应用构建适配')
    planned = {}
    for name in PATCH_PATHS:
        leaf = plain_path(work / 'native' / name)
        row, modified = patch_row(name, leaf.read_bytes())
        if any(native['files'][name][k] != value for k, value in row['before'].items()):
            raise ValueError('构建适配前的 MuPDF 源码与封存字节不符：' + name)
        planned[name] = (leaf, row, modified)
    for leaf, row, modified in planned.values():
        if file_binding(leaf) != row['before']:
            raise ValueError('构建适配时源码改变：' + str(leaf))
        leaf.write_bytes(modified)
    write_new(audit / 'native-windows-patch.json', {
        'format': PATCH_FORMAT, 'changes': {name: value[1] for name, value in planned.items()},
    })


def validate_native_image(payload):
    if len(payload) < 64 or payload[:2] != b'MZ':
        raise ValueError('缺少 Windows PE 文件头')
    extra = struct.unpack_from('<I', payload, 60)[0]
    if extra < 64 or extra + 6 > len(payload) or payload[extra:extra + 6] != b'PE\x00\x00\x64\x86':
        raise ValueError('MuPDF native 必须是 Windows AMD64')


def read_source_wheel(path, lock):
    path = plain_path(path)
    identity = file_binding(path)
    if (identity['sha256'] == lock['pymupdf']['excludedUpstreamWheelSha256'] or identity['bytes'] > 128 * MIB
            or not re.fullmatch(r'pymupdf-1\.28\.0-(?:cp3(?:10|11|12|13)-abi3|cp313-cp313)-win_amd64\.whl', path.name, re.I)):
        raise ValueError('拒绝官方种子 wheel、错 ABI 或非 PyMuPDF 1.28.0 派生 wheel')
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = [canonical_relative(item.filename) for item in members]
        if (not names or len(names) > 5000 or len({name.casefold() for name in names}) != len(names)
                or sum(member.file_size for member in members) > 128 * MIB
                or any(x.is_dir() or (x.external_attr >> 16) & 0o170000 not in {0, 0o100000} for x in members)):
            raise ValueError('派生 PyMuPDF wheel 成员不唯一、类型不符或超过字节预算')
        roots = {name.split('/', 1)[0] for name in names}
        distributions = {name for name in roots if name.casefold() == 'pymupdf-1.28.0.dist-info'}
        if len(distributions) != 1 or roots != {'pymupdf', 'fitz', *distributions}:
            raise ValueError('派生 wheel 的 PyMuPDF/fitz 命名空间不完整或含越界文件')
        dist = distributions.pop()
        payload = {name: archive.read(name) for name in names}
    record = dist + '/RECORD'
    rows = list(csv.reader(io.StringIO(payload[record].decode('utf-8'))))
    if any(len(row) != 3 for row in rows) or len(rows) != len(payload) or {row[0] for row in rows} != set(payload):
        raise ValueError('派生 PyMuPDF 的 RECORD 不完整')
    for name, checksum, size in rows:
        data = payload[name]
        check = 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')
        if (checksum, size) != (('', '') if name == record else (check, str(len(data)))):
            raise ValueError('派生 PyMuPDF 的 RECORD 字节不符：' + name)
    meta = BytesParser().parsebytes(payload[dist + '/METADATA'], headersonly=True)
    wheel = BytesParser().parsebytes(payload[dist + '/WHEEL'], headersonly=True)
    if ((meta.get('Name') or '').casefold() != 'pymupdf' or meta.get('Version') != lock['pymupdf']['version']
            or (wheel.get('Root-Is-Purelib') or '').casefold() != 'false'
            or not any(re.fullmatch(r'(?:cp3(?:10|11|12|13)-abi3|cp313-cp313)-win_amd64', t)
                       for t in wheel.get_all('Tag', ()))):
        raise ValueError('派生 wheel 身份/ABI 元数据不符')
    if {name for name in payload if name.casefold().endswith(('.pyd', '.dll'))} != NATIVE:
        raise ValueError('MuPDF 原生构件集合与本体闭包不一致')
    for name in NATIVE:
        validate_native_image(payload[name])
    if file_binding(path) != identity:
        raise ValueError('核对期间 PyMuPDF wheel 改变')
    members = {name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in payload.items()}
    return payload, {'filename': path.name, **identity, 'files': members}


def record(work, audit, wheel_path):
    lock = locked()
    native = read_json(plain_path(audit / 'native-source.json'))
    inputs = read_json(plain_path(audit / 'build-inputs.json'))
    source_archive = plain_path(work / SOURCE_ARCHIVE)
    lock_hash = sha256_file(LOCK)
    recipe = plain_path(audit / 'wheel-command.json')
    patch = plain_path(audit / 'native-windows-patch.json')
    compiled = plain_path(audit / 'compile-result.json')
    recipe_hash = sha256_file(recipe)
    build = read_json(recipe)
    modifications = read_json(patch)
    compile_result = read_json(compiled)
    if (native['format'] != SOURCE_FORMAT or native['lockSha256'] != lock_hash
            or inputs['format'] != 'umi-pymupdf-build-inputs-v1' or inputs['lockSha256'] != lock_hash
            or native['sourceArchive'] != {'filename': SOURCE_ARCHIVE, **file_binding(source_archive)}
            or build['format'] != RECIPE_FORMAT or build['lockSha256'] != lock_hash
            or build['mupdfRevision'] != lock['mupdf']['revision'] or build['tesseract'] is not True
            or build['patchSha256'] != sha256_file(patch) or modifications['format'] != PATCH_FORMAT
            or set(modifications['changes']) != set(PATCH_PATHS)
            or compile_result['format'] != COMPILE_FORMAT or compile_result['status'] != 'PASS'
            or compile_result['recipeSha256'] != recipe_hash
            or compile_result['logSha256'] != sha256_file(audit / 'compile-wheel.log')):
        raise ValueError('当前构建输入、适配、编译结果或完整 MuPDF 源码归档未绑定')
    for name, before in native['files'].items():
        leaf = work / 'native' / canonical_relative(name)
        after = bytes_binding(link_bytes(leaf, name)) if before['gitMode'] == '120000' else file_binding(leaf)
        expected = modifications['changes'][name]['after'] if name in PATCH_PATHS else before
        if any(after[k] != expected[k] for k in after):
            raise ValueError('构建未声明对锁定 MuPDF 源成员的修改：' + name)
    _, wheel = read_source_wheel(wheel_path, lock)
    if (compile_result['wheel'] != {k: wheel[k] for k in ('filename', 'bytes', 'sha256')}
            or set(compile_result['nativeOutputs']) != NATIVE):
        raise ValueError('实际编译结果与 wheel 身份不符')
    for name, compiled_native in compile_result['nativeOutputs'].items():
        output_file = work / canonical_relative(compiled_native['path'])
        if (file_binding(output_file) != wheel['files'][name]
                or any(compiled_native[k] != wheel['files'][name][k] for k in ('bytes', 'sha256'))):
            raise ValueError('wheel 与实际原生输出不同：' + name)
    portable = audit / 'locked-inputs.json'
    write_new(portable, {
        'format': INPUTS_FORMAT, 'lockSha256': lock_hash,
        'sdk': {'filename': lock['sdk']['filename'], 'sha512Base64': lock['sdk']['sha512Base64'],
                **{k: inputs['sdk'][k] for k in ('bytes', 'sha256')}},
        'pymupdfSource': {k: lock['pymupdf'][k] for k in ('filename', 'bytes', 'sha256', 'revision')},
        'buildWheels': inputs['buildWheels'],
    })
    output = {'format': WHEEL_FORMAT, 'lockSha256': lock_hash, 'sourceRecordSha256': sha256_file(audit / 'native-source.json'),
              'buildInputsSha256': sha256_file(audit / 'build-inputs.json'),
              'portableInputsSha256': sha256_file(portable), 'recipeSha256': recipe_hash,
              'patchSha256': sha256_file(patch), 'compileResultSha256': sha256_file(compiled),
              'mupdf': {'version': lock['mupdf']['version'], 'revision': lock['mupdf']['revision']},
              'pymupdf': {'version': lock['pymupdf']['version'], 'sourceSha256': lock['pymupdf']['sha256']},
              'sourceArchive': native['sourceArchive'], 'wheel': wheel,
              'runtimeSmoke': 'NOT_RUN', 'publicReleaseAuthorized': False, 'utc': utc()}
    write_new(audit / 'wheel-build.json', output)
    print('MU129_DERIVED_WHEEL_SEALED', wheel['filename'], wheel['sha256'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('snapshot', 'record'))
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--audit', required=True, type=Path)
    parser.add_argument('--wheel', type=Path)
    parser.add_argument('--capacity', type=Path)
    args = parser.parse_args()
    work, audit = map(plain_path, (args.work, args.audit))
    if (not work.is_relative_to(ROOT / 'build/tmp') or not audit.is_relative_to(ROOT / 'build/audit')
            or not work.is_dir() or not audit.is_dir()):
        raise ValueError('只接受本项目内的隔离工作根和审计根')
    if args.action == 'snapshot':
        if args.capacity is None:
            parser.error('snapshot 需要最新容量证明')
        snapshot(work, audit, args.capacity)
    else:
        if args.wheel is None or not plain_path(args.wheel).is_relative_to(work / 'wheel'):
            parser.error('record 需要另外指定本轮 wheel 的确切路径')
        record(work, audit, args.wheel)


if __name__ == '__main__':
    main()
