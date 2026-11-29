"""把本地编译输入、MuPDF 完整源码和本体实际 PyMuPDF 文件绑定为独立源码证明。"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from posixpath import dirname, join, normpath
import re
import shutil
import sys
import tarfile

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from pymupdf_source_build import (
    COMPILE_FORMAT, GIB, GIT_SHA, INPUTS_FORMAT, LOCK, MIB, NATIVE, PATCH_FORMAT,
    PATCH_PATHS, RECIPE_FILES, RECIPE_FORMAT, ROOT, SHA256, SOURCE_ARCHIVE, SOURCE_FORMAT,
    WHEEL_FORMAT, bytes_binding, file_binding, patch_row, read_source_wheel, validate_native_image,
)
from runtime_archive_layout import canonical_relative, plain_path, read_json, sha256_file, tree_files

BUNDLE = Path('third_party/pymupdf-local-build')
BINDINGS = {
    'native-source.json': ('sourceRecordSha256', SOURCE_FORMAT),
    'native-windows-patch.json': ('patchSha256', PATCH_FORMAT),
    'locked-inputs.json': ('portableInputsSha256', INPUTS_FORMAT),
    'wheel-command.json': ('recipeSha256', RECIPE_FORMAT),
    'compile-result.json': ('compileResultSha256', COMPILE_FORMAT),
}
WHEEL_RECEIPT = 'wheel-build.json'
KNOWN_UNBOUND = '000d93f313bd541de0a302e3c17b8a4ce51afe788c6062b225b2d02d52cea7ec'


def is_runtime_member(name):
    root = name.split('/', 1)[0].casefold()
    return (root in {'pymupdf', 'fitz', 'pymupdf.py', 'fitz.py', '_mupdf.pyd', 'mupdf.dll', 'mupdfcpp64.dll'}
            or re.fullmatch(r'(?:pymupdf[bd]?|fitz)[-_].+\.dist-info', root) is not None)


def required_files(version):
    dist = 'pymupdf-' + version + '.dist-info'
    return NATIVE | {'pymupdf/__init__.py', 'pymupdf/_build.py', 'fitz/__init__.py',
                     dist + '/COPYING', dist + '/METADATA', dist + '/WHEEL', dist + '/RECORD'}


def valid_file(row):
    return (isinstance(row, dict) and type(row.get('bytes')) is int and row['bytes'] >= 0
            and isinstance(row.get('sha256'), str) and SHA256.fullmatch(row['sha256']) is not None)


def load_record(root, filename):
    path = plain_path(root / filename)
    if path.stat().st_size > 12 * MIB:
        raise ValueError('PyMuPDF 来源记录超过读取预算')
    return read_json(path), sha256_file(path)


def verify_build(evidence, archive, *, source_tree=ROOT, lock_path=None):
    """核对构件与源码回执链；不导入、执行或提取任何外部归档。"""
    evidence, archive, source_tree = map(plain_path, (evidence, archive, source_tree))
    lock_path = plain_path(lock_path if lock_path is not None else LOCK)
    lock = read_json(lock_path)
    lock_hash = sha256_file(lock_path)
    if (lock.get('format') != 'umi-pymupdf-local-source-lock-v1' or lock.get('target') != 'Windows-x64-cp313'
            or lock['mupdf']['version'] != '1.29.0' or lock['pymupdf']['version'] != '1.28.0'):
        raise ValueError('本体的 PyMuPDF 构建锁格式或版本不符')
    receipt, receipt_hash = load_record(evidence, WHEEL_RECEIPT)
    mupdf, binding = lock['mupdf'], lock['pymupdf']
    if (receipt['format'] != WHEEL_FORMAT or receipt['lockSha256'] != lock_hash
            or receipt['mupdf'] != {k: mupdf[k] for k in ('version', 'revision')}
            or receipt['pymupdf'] != {'version': binding['version'], 'sourceSha256': binding['sha256']}):
        raise ValueError('PyMuPDF wheel 没有绑定本体锁定的 MuPDF 源码和绑定层')
    records = {}
    for filename, (key, expected_format) in BINDINGS.items():
        row, checksum = load_record(evidence, filename)
        if receipt[key] != checksum or row['format'] != expected_format:
            raise ValueError('PyMuPDF 记录摘要或格式不符：' + filename)
        records[filename] = row
    native, patch, inputs = (records[n] for n in ('native-source.json', 'native-windows-patch.json', 'locked-inputs.json'))
    archive_id = receipt['sourceArchive']
    repos = native['repositories']
    if (archive.name != SOURCE_ARCHIVE or not valid_file(archive_id) or archive_id['bytes'] > GIB
            or archive_id != {'filename': SOURCE_ARCHIVE, **file_binding(archive)}
            or native['sourceArchive'] != archive_id or native['lockSha256'] != lock_hash
            or repos.get('.') != mupdf['revision'] or any(repos.get(p) != v for p, v in mupdf['gitlinks'].items())
            or any(not GIT_SHA.fullmatch(v) for v in repos.values())):
        raise ValueError('MuPDF 完整源码归档或 Gitlink 清单不匹配本体构建锁')
    files = native['files']
    if (len(files) > 150000 or not {'COPYING', 'include/mupdf/fitz/version.h', *PATCH_PATHS} <= files.keys()
            or any(not any(p.startswith(repo + '/') for p in files) for repo in repos if repo != '.')
            or set(patch['changes']) != set(PATCH_PATHS)):
        raise ValueError('MuPDF 源码、子模块或补丁清单不完整')
    if (inputs['lockSha256'] != lock_hash or inputs['pymupdfSource'] != {
            k: binding[k] for k in ('filename', 'bytes', 'sha256', 'revision')}
            or inputs['sdk']['filename'] != lock['sdk']['filename'] or not valid_file(inputs['sdk'])
            or inputs['sdk']['sha512Base64'] != lock['sdk']['sha512Base64']
            or inputs['buildWheels'] != [{k: w[k] for k in ('filename', 'bytes', 'sha256')} for w in lock['buildWheels']]):
        raise ValueError('PyMuPDF 的隔离 SDK、绑定源码或构建工具输入锁不符')
    recipe, compiled = (records[n] for n in ('wheel-command.json', 'compile-result.json'))
    if (recipe['mupdfRevision'] != mupdf['revision'] or recipe['lockSha256'] != lock_hash
            or recipe['patchSha256'] != receipt['patchSha256'] or recipe['python'] != lock['pythonVersion']
            or recipe['mupdfBuild'] != '../native' or recipe['wheelFlavour'] != 'pb' or recipe['tesseract'] is not True
            or recipe['configuration'] != 'ReleaseTofuCJKExt|x64' or recipe['platformToolset'] != 'v145'
            or not all(valid_file(recipe[key]) for key in ('compiler', 'linker', 'msbuild'))
            or recipe['recipeFiles'] != {name: sha256_file(plain_path(source_tree / name)) for name in RECIPE_FILES}
            or compiled['status'] != 'PASS' or compiled['recipeSha256'] != receipt['recipeSha256']
            or not SHA256.fullmatch(compiled['logSha256'])):
        raise ValueError('PyMuPDF 编译记录未绑定当前源码、工具链或构建配方')
    wheel = receipt['wheel']
    payload = wheel['files']
    if (not valid_file(wheel) or wheel['sha256'] == binding['excludedUpstreamWheelSha256'] or wheel['bytes'] > 128 * MIB
            or not re.fullmatch(r'pymupdf-1\.28\.0-(?:cp3(?:10|11|12|13)-abi3|cp313-cp313)-win_amd64\.whl', wheel['filename'], re.I)
            or not required_files(binding['version']) <= payload.keys() or len(payload) > 5000
            or {n.split('/', 1)[0] for n in payload} != {'pymupdf', 'fitz', 'pymupdf-1.28.0.dist-info'}
            or len({n.casefold() for n in payload}) != len(payload)
            or not all(canonical_relative(n) == n and valid_file(row) for n, row in payload.items())
            or sum(row['bytes'] for row in payload.values()) > 128 * MIB
            or any(n.startswith('pymupdf/mupdf-devel/') or n.lower().endswith(('.lib', '.pdb', '.a')) for n in payload)
            or {n for n in payload if n.lower().endswith(('.pyd', '.dll'))} != NATIVE
            or payload['pymupdf/_mupdf.pyd']['sha256'] == KNOWN_UNBOUND
            or compiled['wheel'] != {k: wheel[k] for k in ('filename', 'bytes', 'sha256')}
            or set(compiled['nativeOutputs']) != NATIVE):
        raise ValueError('构建的 PyMuPDF 发行版或原生闭包不匹配 wheel 证明')
    for n in NATIVE:
        match = compiled['nativeOutputs'][n]
        if any(match[k] != payload[n][k] for k in ('bytes', 'sha256')):
            raise ValueError('实际编译输出未绑定 wheel 原生文件：' + n)
    return receipt, receipt_hash, native, patch


def verify_native_archive(archive, native, patch):
    """流式核对完整树和原始许可；保留 Git 链接目标但绝不解引用。"""
    pending = dict(native['files'])
    checked_aliases, total = set(), 0
    with tarfile.open(archive, 'r|xz') as src:
        for item in src:
            name = canonical_relative(item.name)
            if not name.startswith('mupdf/') or name.casefold() in checked_aliases:
                raise ValueError('MuPDF 源码归档路径越界或有别名')
            checked_aliases.add(name.casefold())
            relative = name[len('mupdf/'):]
            row = pending.pop(relative, None)
            if not valid_file(row) or not GIT_SHA.fullmatch(row['gitObject']):
                raise ValueError('MuPDF 源码归档有未锁定成员：' + relative)
            mode = row['gitMode']
            if mode == '120000' and item.issym():
                target = item.linkname
                if target.startswith('/') or ':' in target or '\\' in target or any(ord(c) < 32 for c in target):
                    raise ValueError('MuPDF 源码链接目标不安全：' + relative)
                canonical_relative(normpath(join(dirname(relative), target)))
                actual = bytes_binding(target.encode('utf-8'))
            elif mode in {'100644', '100755'} and item.isfile() and item.size == row['bytes']:
                total += item.size
                if total >= GIB:
                    raise ValueError('MuPDF 源码归档内容超过读取预算')
                with src.extractfile(item) as stream:
                    if relative in PATCH_PATHS:
                        data = stream.read(4 * MIB + 1)
                        if len(data) > 4 * MIB or patch_row(relative, data)[0] != patch['changes'][relative]:
                            raise ValueError('Windows 构建适配与锁定的实际源码不符：' + relative)
                        actual = bytes_binding(data)
                    elif relative == 'include/mupdf/fitz/version.h':
                        data = stream.read(64 * 1024 + 1)
                        if len(data) > 64 * 1024 or not re.search(rb'^\s*#\s*define\s+FZ_VERSION\s+"1\.29\.0"', data, re.M):
                            raise ValueError('对应源码归档未声明锁定的 MuPDF 原生版本')
                        actual = bytes_binding(data)
                    else:
                        checksum = hashlib.sha256()
                        for block in iter(lambda: stream.read(MIB), b''):
                            checksum.update(block)
                        actual = {'bytes': item.size, 'sha256': checksum.hexdigest()}
            else:
                raise ValueError('MuPDF 源码归档成员类型或长度错误：' + relative)
            if any(row[k] != actual[k] for k in ('bytes', 'sha256')):
                raise ValueError('MuPDF 源码归档实际字节不符：' + relative)
    if pending:
        raise ValueError('MuPDF 源码归档缺少清单中的成员')


def verify_binding_source(source, receipt):
    lock = read_json(plain_path(source / 'build/mupdf-129.windows.lock.json'))
    spec = lock['pymupdf']
    binding = plain_path(source / 'third_party' / spec['filename'])
    if file_binding(binding) != {k: spec[k] for k in ('bytes', 'sha256')}:
        raise ValueError('对应源码目录没有锁定的 PyMuPDF sdist')
    if spec['sha256'] != receipt['pymupdf']['sourceSha256']:
        raise ValueError('PyMuPDF 对应源码与已编译的绑定源码不匹配')


def verify_mirror(source, *, deep=False):
    source = plain_path(source)
    mirror_lock = plain_path(source / 'build/mupdf-129.windows.lock.json')
    if sha256_file(mirror_lock) != sha256_file(LOCK):
        raise ValueError('源码镜像试图替换已锁定的 MuPDF 原生输入')
    bundle = source / BUNDLE
    expected_paths = {SOURCE_ARCHIVE, WHEEL_RECEIPT, *BINDINGS}
    if set(tree_files(bundle)) != expected_paths:
        raise ValueError('PyMuPDF 对应源码镜像缺文件或含无关内容')
    archive = bundle / SOURCE_ARCHIVE
    receipt, checksum, native, patch = verify_build(bundle, archive, source_tree=source, lock_path=mirror_lock)
    verify_binding_source(source, receipt)
    if deep:
        verify_native_archive(archive, native, patch)
    return receipt, checksum


def verify_installed_payload(vendor, receipt):
    expected = receipt['wheel']['files']
    actual = {}
    for entry in plain_path(vendor).iterdir():
        if not is_runtime_member(entry.name):
            continue
        entry = plain_path(entry)
        if entry.is_dir():
            actual.update({entry.name + '/' + n: p for n, p in tree_files(entry).items()})
        else:
            actual[entry.name] = entry
    if (plain_path(vendor / 'bin/pymupdf.exe').exists() or set(actual) != set(expected)
            or any(file_binding(path) != expected[n] for n, path in actual.items())):
        raise ValueError('本体 PyMuPDF 字节或完整发行版成员与实际构建输出不符')
    for n in NATIVE:
        with actual[n].open('rb') as stream:
            validate_native_image(stream.read(4096))


def wheel_for_projection(wheel, evidence, archive):
    receipt, checksum, _, _ = verify_build(evidence, archive)
    payload, actual_wheel = read_source_wheel(wheel, read_json(LOCK))
    if actual_wheel != receipt['wheel']:
        raise ValueError('实际投影的 PyMuPDF wheel 不匹配本地编译回执')
    return payload, {'wheelSha256': actual_wheel['sha256'], 'buildReceiptSha256': checksum,
                     'mupdfRevision': receipt['mupdf']['revision']}


def copy_source_bundle(source, evidence, archive):
    source, evidence, archive = map(plain_path, (source, evidence, archive))
    bundle = plain_path(source / BUNDLE)
    if not source.is_relative_to(ROOT / 'build') or source.name != 'source' or bundle.exists():
        raise ValueError('仅允许在本项目本轮的新本体源码镜像内写入源码证明')
    if sha256_file(plain_path(source / 'build/mupdf-129.windows.lock.json')) != sha256_file(LOCK):
        raise ValueError('本体源码镜像缺少匹配的 MuPDF 锁')
    receipt, receipt_hash, native, patch = verify_build(evidence, archive, source_tree=source)
    verify_binding_source(source, receipt)
    verify_native_archive(archive, native, patch)
    bundle.mkdir()
    for leaf in (archive, *(plain_path(evidence / n) for n in (*BINDINGS, WHEEL_RECEIPT))):
        with leaf.open('rb') as incoming, (bundle / leaf.name).open('xb') as output:
            shutil.copyfileobj(incoming, output, MIB)
    if verify_mirror(source)[1] != receipt_hash:
        raise ValueError('MuPDF 对应源码材料在复制时改变')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source-mirror', 'build-evidence', 'native-archive'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    copy_source_bundle(args.source_mirror, args.build_evidence, args.native_archive)
    print('MU129_CORRESPONDING_SOURCE_BOUND')


if __name__ == '__main__':
    main()
