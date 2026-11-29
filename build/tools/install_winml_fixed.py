"""以新归档、真实应用验收和独立旧权属预演或更新固定安装。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
from importlib import _bootstrap_external as pyc_format
import json
from pathlib import Path
import re
import struct
import sys
import time
from types import CodeType
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_winml_archives as assembly
import fixed_installation_update as files
from merge_runtime import running_processes


ROOT = Path(__file__).resolve().parents[2]
FIXED = ROOT / 'release/Umi-OCR'
PLACE = ROOT / 'release'
CHECKS = ('host', 'cpu-nvidia', 'arc', 'document', 'application')
CUDA = 'UmiOCR-data/plugins/win32_PaddleOCRv6_CUDA/'
VL = 'UmiOCR-data/plugins/' + assembly.PLUGINS['vlAdapter'] + '/'
PP = 'UmiOCR-data/plugins/' + assembly.PLUGINS['ppocr'] + '/'
CP313_CACHE = re.compile(r'[^/]+\.cpython-313(?:\.opt-([12]))?\.pyc(?:\.([0-9]{1,20}))?')


class Occupancy:
    """关键边界强制查进程；逐文件操作由排他句柄与短期快照共同保护。"""

    def __init__(self):
        self.last, self.busy = float('-inf'), []

    def fresh(self):
        if not self.busy:
            self.busy = running_processes(FIXED)
        self.last = time.monotonic()
        return self.busy

    def __call__(self):
        return self.fresh() if time.monotonic() - self.last > 1.0 else self.busy


def all_pass(checks):
    return bool(checks) and all(result is True for result in checks.values())


def gpu_pass(result, name):
    return (result.get('passed') is True and name in result['startup']['adapter']
            and all(result['profiles'].get(role, {}).get('DmlExecutionProvider', 0) > 0
                    for role in ('text_detection', 'text_recognition')))


def acceptance(paths, reinstalled, digest):
    rows, bindings = {}, {}
    for role, path in zip(CHECKS, paths, strict=True):
        path = files.layout.plain_path(path)
        path.relative_to(ROOT / 'build/audit')
        before = assembly.archive_record(path)
        row = assembly.read_json(path)
        if row.get('assemblySha256') != digest or assembly.archive_record(path) != before:
            raise ValueError(f'验收报告与本次重装摘要不匹配：{role}')
        rows[role], bindings[role] = row, {'path': str(path), **before}
    host = rows['host']
    first = rows['cpu-nvidia']
    arc = rows['arc']
    document = rows['document']
    app = rows['application']
    if (not all_pass(host['checks']) or {key: row['version'] for key, row in host['plugins'].items()} != reinstalled['pluginVersions']
            or first['candidateManifest'] != reinstalled['ppocrManifestSha256'] or arc['candidateManifest'] != reinstalled['ppocrManifestSha256']
            or first['modes']['cpu']['passed'] is not True or not gpu_pass(first['modes']['gpu'], 'RTX 4060 Laptop')
            or not gpu_pass(arc['modes']['gpu'], 'Intel(R) Arc')
            or document.get('passed') is not True or document.get('serviceStopped') is not True
            or app.get('passed') is not True or not all_pass(app['checks'])):
        raise ValueError('本机组合未通过完整实际验收，固定目录不更新。')
    return bindings


def old_cuda_overlay(before, receipt_path, checksum):
    """同版替代 CUDA 档使用独立的原始分包清单，不用现装扫描生成权属。"""
    receipt_path = files.layout.plain_path(receipt_path)
    receipt_path.relative_to(ROOT / 'build/audit')
    if assembly.sha256(receipt_path) != checksum:
        raise ValueError('CUDA 档位权属收据摘要不符。')
    receipt = assembly.read_json(receipt_path, limit=16 * 1024**2)
    if (receipt.get('status') != 'PASS' or receipt.get('scope') != 'LOCAL_RUNTIME_AND_SOURCE_ARCHIVES_BYTE_VERIFIED'
            or receipt.get('component') != 'cuda' or receipt.get('version') != '3.1.2'
            or receipt.get('gpuTier') != 'cu129' or receipt['archive'].get('payloadVerified') is not True):
        raise ValueError('不是已经封存的 3.1.2 CUDA 12.9 独立权属。')
    inventory = files.layout.normalize_source_hashes(receipt['runtimePayload'])
    anchor = CUDA + 'cuda-support.json'
    if anchor not in inventory or before.get(anchor) != inventory[anchor] or any(not name.startswith(CUDA) for name in inventory):
        raise ValueError('实际旧 CUDA 档位与审核清单不同。')
    return {name: sha for name, sha in inventory.items() if before.get(name) == sha}


def _distinct_frozensets(code):
    """只从本次编译所得常量构造不共享 frozenset 的 marshal 表示。"""
    original = code.co_consts
    regenerated = tuple(_distinct_frozensets(item) if isinstance(item, CodeType)
                        else frozenset(tuple(item)) if type(item) is frozenset else item
                        for item in original)
    if all(a is b for a, b in zip(original, regenerated, strict=True)):
        return code
    return code.replace(co_consts=regenerated)


def old_bytecode(root, before, owned):
    """从已验的同目录源码逐字节重建缓存；不反序列化、不执行旧字节码。"""
    if sys.implementation.cache_tag != 'cpython-313':
        raise ValueError('字节码回收见证要求 CPython 3.13。')
    result = {}
    for name, checksum in before.items():
        relative = next((name[len(prefix):] for prefix in (CUDA, VL) if name.startswith(prefix)), '')
        parts = relative.split('/')
        if len(parts) < 2 or parts[-2] != '__pycache__' or not (len(parts) == 2 or parts[0] == 'vendor'):
            continue
        match = CP313_CACHE.fullmatch(parts[-1])
        if match is None:
            continue
        target = files.layout.plain_path(root / name)
        sibling = target.with_suffix('') if match[2] else target
        atomic = sibling.relative_to(root).as_posix() if match[2] else None
        # 原子写入遗留文件只接受与正式缓存相同的完整副本。
        if atomic and before.get(atomic) != checksum:
            continue
        source = Path(importlib.util.source_from_cache(str(sibling)))
        python_source = source.relative_to(root).as_posix()
        original = owned.get(python_source)
        if not original or before.get(python_source) != original or files.preserved_reason(python_source):
            continue
        with target.open('rb') as stream:
            raw = stream.read(8 * 1024**2 + 1)
        if not 16 < len(raw) <= 8 * 1024**2 or raw[:4] != importlib.util.MAGIC_NUMBER or hashlib.sha256(raw).hexdigest() != checksum:
            continue
        with files.layout.plain_path(source).open('rb') as stream:
            text = stream.read(8 * 1024**2 + 1)
        if len(text) > 8 * 1024**2 or hashlib.sha256(text).hexdigest() != original:
            continue
        flags, stamp, size = struct.unpack_from('<III', raw, 4)
        if flags not in (0, 1, 3) or flags == 0 and size != len(text):
            continue
        level = int(match[1] or 0)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', SyntaxWarning)
            code = compile(text, str(source), 'exec', dont_inherit=True, optimize=level)
        def encode(current):
            return (pyc_format._code_to_timestamp_pyc(current, stamp, size) if flags == 0
                    else pyc_format._code_to_hash_pyc(current, importlib.util.source_hash(text), bool(flags & 2)))

        regenerated = encode(code)
        representation = 'compiler'
        if regenerated != raw:
            # 两个相同的集合常量可能分别序列化，而不是用 marshal 引用去重。
            code = _distinct_frozensets(code)
            regenerated = encode(code)
            representation = 'distinct-frozensets'
        if regenerated == raw:
            result[name] = {'sha256': checksum, 'source': python_source, 'sourceSha256': original,
                            'flags': flags, 'timestamp': stamp if flags == 0 else None, 'optimization': level,
                            'representation': representation, 'atomicSibling': atomic}
    return result


def inspect(args):
    plain = files.layout.plain_path
    source, set_path, prior, preview, work = map(plain, (args.source, args.archive_set, args.prior_receipt, args.preview, args.work))
    source.relative_to(ROOT / 'build/staging')
    set_path.relative_to(ROOT / 'build/staging')
    for path in (prior, preview):
        path.relative_to(ROOT / 'build/audit')
    work.relative_to(ROOT / 'build/staging')
    proof = plain(source / 'winml-assembly.json')
    before_archive = assembly.sha256(proof)
    reinstalled = assembly.read_json(proof, limit=8 * 1024**2)
    if (reinstalled.get('format') != assembly.INSTALL_FORMAT or reinstalled.get('baseVersion') != assembly.VERSION
            or reinstalled.get('public_release_allowed') is not False or assembly.sha256(set_path) != reinstalled['archiveSetSha256']):
        raise ValueError('固定更新只接受当前四份已验的 3.2.0 归档。')
    archives, _ = assembly.selected(set_path, plain)
    for kind, (_, row) in archives.items():
        expected = reinstalled['archives'][kind]
        if any(expected[key] != value for key, value in {'archiveName': row['name'], 'archiveBytes': row['bytes'],
                                                         'archiveSha256': row['sha256'], 'version': assembly.VERSION}.items()):
            raise ValueError(f'验收使用了其它归档：{kind}')
    if reinstalled['ppocrManifestSha256'] != archives['ppocr'][1]['capsuleSha256']:
        raise ValueError('PP-OCR 模型验收与归档封存件不一致。')
    verified = acceptance([getattr(args, name.replace('-', '_')) for name in CHECKS], reinstalled, before_archive)
    if assembly.sha256(prior) != args.prior_sha256:
        raise ValueError('指定的旧权属收据摘要不匹配。')
    old = assembly.read_json(prior, limit=16 * 1024**2)
    if old.get('status') != 'FIXED_INSTALL_UPDATED_PAYLOAD_AND_USER_STATE_VERIFIED' or Path(old['target']) != FIXED:
        raise ValueError('要求该固定目录上一次验证的独立旧权属收据。')
    owned = dict(old['finalPayload'])
    process = Occupancy()
    files._check(process, boundary=True)
    before = files._binding(FIXED)
    if args.prior_cuda_rtx_receipt:
        owned.update(old_cuda_overlay(before, args.prior_cuda_rtx_receipt, args.prior_cuda_rtx_sha256))
    caches = old_bytecode(FIXED, before, owned)
    owned.update({name: row['sha256'] for name, row in caches.items()})
    models = files.verified_winml_model_payload(source, before_archive)
    desired = {name: row['sha256'] for name, row in reinstalled['payload'].items()}
    split = files.separate_protected_payload(source, FIXED, desired, before, winml_models=models)
    expected = split['transactionExpected']
    plan = files.plan_update(source, FIXED, work, expected, owned, before, process, winml_models=models)
    sealed_directories = (VL + 'vendor/', VL + 'resources/llama.cpp/', VL + 'resources/windowsml/',
                          PP + 'vendor/', PP + 'models/', PP + 'runtime/')
    residue = [row['path'] for row in plan['preserved'] if row['path'] not in desired
               and (row['path'].startswith(sealed_directories)
                    or (row['path'].startswith((PP, VL)) and row['path'].endswith('.pyc')))]
    if residue:
        raise ValueError(f'保留的 {len(residue)} 个未知文件会阻断新插件闭包；不覆盖或移动：{residue[:4]}')
    peak = sum(((source / name).stat().st_size + 4095) & ~4095 for name in plan['changes']) + 512 * 1024**2
    assembly.check_budget(work.parent, args.allocated, peak)
    plan.pop('createdUtc')  # 与真正事务的自有时间戳分开，允许按摘要重放预演。
    version = {'base': assembly.VERSION, **reinstalled['pluginVersions']}
    full = {'format': 'umi-winml-fixed-preview-v1', 'plan': plan, 'assemblySha256': before_archive,
            'archives': reinstalled['archives'], 'version': version, 'acceptance': verified,
            'protectedPayload': split['protectedVerified'], 'priorOwnershipSha256': args.prior_sha256,
            'priorCudaRtxOwnershipSha256': args.prior_cuda_rtx_sha256, 'regenerableBytecode': caches,
            'transactionAdditionalUpperBound': peak, 'newSealedModelPaths': sorted(set(models.hashes) - set(before)),
            'publicReleaseAuthorized': False}
    return full, (source, FIXED, work, expected, owned, before, process), models, desired, preview


def execute(args):
    record, tx, models, desired, preview = inspect(args)
    if not args.apply_preview_sha256:
        files._write_new(preview, record)
        plan = record['plan']
        print(json.dumps({'preview': str(preview), 'sha256': assembly.sha256(preview),
                          'changes': len(plan['changes']), 'retire': len(plan['retire']),
                          'preserved': len(plan['preserved']), 'retiredLogicalBytes': plan['retiredLogicalBytes'],
                          'transactionAdditionalUpperBound': record['transactionAdditionalUpperBound']}, ensure_ascii=False))
        return
    if assembly.sha256(preview) != args.apply_preview_sha256 or assembly.read_json(preview, limit=32 * 1024**2) != record:
        raise ValueError('预演或固定目录状态改变；未执行事务。')

    def still_matches(plan):
        if {key: value for key, value in plan.items() if key != 'createdUtc'} != record['plan']:
            raise ValueError('最后一次预演不匹配；保留原件。')

    applied = files.update_files(*tx, preview_callback=still_matches, winml_models=models,
                                 repository_allocated=args.allocated)
    source, fixed, work = tx[:3]
    files._check(tx[-1], boundary=True)
    after = files._binding(fixed)
    protected = {row['path']: row['sha256'] for row in record['plan']['preserved']}
    if after != {**desired, **protected} or any(name in after for name in record['plan']['retire']):
        raise files.UpdateBlocked('事务提交后的固定版本或用户状态此时无法确认，停止归档落位。')
    files._write_new(work / 'winml-installed.json', {
        'status': applied['status'], 'assemblySha256': record['assemblySha256'], 'version': record['version'],
        'previewSha256': args.apply_preview_sha256, 'retired': len(record['plan']['retire']),
        'payloadCount': len(desired), 'preservedCount': len(protected), 'allPayloadHashesMatch': True,
        'allPreservedHashesUnchanged': True, 'archives': record['archives'], 'publicReleaseAuthorized': False})
    if applied['status'] != 'COMMITTED':
        raise files.UpdateBlocked('固定安装已核对，但回滚副本回收被阻塞，原证据保留。')
    print(json.dumps({'fixed': str(fixed), 'version': record['version'], 'receipt': str(work / 'winml-installed.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('source', 'archive-set', 'prior-receipt', 'preview', 'work', *CHECKS):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--prior-sha256', required=True)
    parser.add_argument('--prior-cuda-rtx-receipt', type=Path)
    parser.add_argument('--prior-cuda-rtx-sha256')
    parser.add_argument('--allocated', type=int, required=True)
    parser.add_argument('--apply-preview-sha256', help='使用完整本机验收后生成且逐项不变的预演')
    args = parser.parse_args()
    if bool(args.prior_cuda_rtx_receipt) != bool(args.prior_cuda_rtx_sha256):
        parser.error('RTX 档位的独立收据和摘要必须成对指定。')
    execute(args)
