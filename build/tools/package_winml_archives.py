"""封存三份新建 3.2.0 归档和一份逐字节复用的 PaddleVL 运行归档。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_winml_archives as assembly
import build_winml_host as host
from package_tar_xz import create_archive
import runtime_archive_layout as layout
import winml_candidate


ROOT = Path(__file__).resolve().parents[2]
VL = ROOT.with_name('Umi-OCR-Plugin')


def source_bounds(root, kind):
    """按文件分配字节计算重装边界；压缩写入另外用硬上限保护。"""
    files = layout.tree_files(root)
    allocated = 0
    for name, path in files.items():
        assembly.mapping(kind, assembly.member_name(name), False)
        size = path.stat().st_size
        allocated += (size + assembly.CLUSTER - 1) // assembly.CLUSTER * assembly.CLUSTER
    if not 0 < allocated <= assembly.MAX_BYTES[kind]:
        raise ValueError(f'{kind} 超出本地重装边界。')
    archive_cap = min(assembly.MAX_BYTES[kind], allocated + 8192 * len(files) + 1024**2)
    return allocated, archive_cap


def copy_locked(archive, final, expected):
    """保留原始见证，不重压缩或修改配套运行包。"""
    with archive.open('rb') as stream, final.open('xb') as out:
        remaining = expected['bytes']
        while remaining:
            data = stream.read(min(remaining, 1024**2))
            if not data:
                raise ValueError('锁定运行归档提前结束。')
            out.write(data)
            remaining -= len(data)
        if stream.read(1):
            raise ValueError('锁定运行归档超过预留写入。')
    if assembly.archive_record(final) != expected:
        raise ValueError('配套运行包的新命名副本与原归档不同。')


def package(base, base_receipt, ppocr, vl, output, allocated):
    base, base_receipt, ppocr, vl, output = map(layout.plain_path, (base, base_receipt, ppocr, vl, output))
    for path in (base, ppocr, output):
        path.relative_to(ROOT / 'build/staging')
    base_receipt.relative_to(ROOT / 'build/audit')
    vl.relative_to(VL / 'build/staging')
    if output.exists() or not output.parent.is_dir() or any(output.is_relative_to(tree) for tree in (base, ppocr, vl)):
        raise ValueError('新归档目录不能与候选载荷混在一起。')
    base_info = host.audit_host(base, base_receipt)
    pp_info = winml_candidate.audit(ppocr)
    builder = assembly.load_module(VL / 'tools/build_winml_variant.py')
    vl_info = builder.audit_adapter(vl)
    if (any(item['version'] != assembly.VERSION for item in (base_info, pp_info, vl_info))
            or vl_info['ppocrCandidateSha256'] != pp_info['local_payload_sha256']):
        raise ValueError('只允许封存同版且原生绑定一致的 3.2.0 本地载荷。')
    trees = {'base': base, 'ppocr': ppocr, 'vlAdapter': vl / 'adapter'}
    bounds = {kind: source_bounds(path, kind) for kind, path in trees.items()}
    adapter_root = layout.tree_files(trees['vlAdapter'])
    if set(adapter_root) != {'COPYING', 'VERSION', *(f'{builder.REL.as_posix()}/{name}'
                                                      for name in builder.CODE | {'winml_native.py', 'umi-plugin.json'})}:
        raise ValueError('PaddleVL 主包携带未声明的加载或源码材料。')
    lock = assembly.runtime_lock()
    archived_runtime = vl_info['runtimeArchive']
    runtime_facts = {key: lock[key] for key in ('bytes', 'sha256')}
    runtime_source = layout.plain_path(Path(archived_runtime['path']))
    assembly.check_budget(output.parent, allocated,
                          sum(cap for _, cap in bounds.values()) + runtime_facts['bytes'] + assembly.AUDIT_MARGIN)
    capsules = {'base': base_info['hostBuildSha256'], 'ppocr': pp_info['local_payload_sha256'],
                'vlAdapter': vl_info['manifestSha256'], 'vlRuntime': lock['inventorySha256']}
    output.mkdir()
    archives = {}
    for kind in assembly.ORDER:
        final = output / assembly.ARCHIVE_NAMES[kind]
        print(f'封存 {kind}：{final.name}', flush=True)
        if kind == 'vlRuntime':
            copy_locked(runtime_source, final, runtime_facts)
            result = runtime_facts
            install_cap = lock['installedAllocationUpperBound']
        else:
            install_cap, cap = bounds[kind]
            result = create_archive(trees[kind], final, streaming=True, max_write_bytes=cap)
        archives[kind] = {'name': final.name, 'version': assembly.VERSION, 'bytes': result['bytes'],
                          'sha256': result['sha256'], 'capsuleSha256': capsules[kind],
                          'installedAllocationUpperBound': install_cap}
    with (output / 'winml-archive-set.json').open('x', encoding='utf-8') as report:
        json.dump({'format': assembly.SET_FORMAT, 'version': assembly.VERSION, 'archives': archives,
                   'hostBuildReceipt': base_receipt.relative_to(ROOT).as_posix(),
                   'paddleVlAdapterProjectionSha256': vl_info['projectionSha256'],
                   'runtimeArchiveOrigin': archived_runtime,
                   'public_release_allowed': False, 'installed_archive_smoke': 'NOT_RUN'}, report,
                  indent=2, ensure_ascii=False)
        report.write('\n')
    print(json.dumps(archives, ensure_ascii=False))


def refresh_base(base, base_receipt, previous, output, allocated, *, vl=None, archive_root=None):
    """重封改动的本体和可选适配器，不复制或重压缩其余归档。"""
    base, base_receipt, previous, output = map(layout.plain_path, (base, base_receipt, previous, output))
    for path in (base, previous, output):
        path.relative_to(ROOT / 'build/staging')
    base_receipt.relative_to(ROOT / 'build/audit')
    if output.exists() or not output.parent.is_dir() or output.is_relative_to(base):
        raise ValueError('新版归档需要全新封存目录。')
    old, _ = assembly.selected(previous, layout.plain_path, archive_root)
    info = host.audit_host(base, base_receipt)
    trees = {'base': base}
    capsules = {'base': info['hostBuildSha256']}
    spec = assembly.read_json(previous)
    if vl is not None:
        vl = layout.plain_path(vl)
        builder = assembly.load_module(VL / 'tools/build_winml_variant.py')
        adapter = builder.audit_adapter(vl)
        if (adapter['version'] != assembly.VERSION
                or adapter['ppocrCandidateSha256'] != old['ppocr'][1]['capsuleSha256']):
            raise ValueError('新适配器与保留的 PP-OCR 原生载荷不匹配。')
        trees['vlAdapter'] = vl / 'adapter'
        expected = {'COPYING', 'VERSION', *(f'{builder.REL.as_posix()}/{name}'
                                            for name in builder.CODE | {'winml_native.py', 'umi-plugin.json'})}
        if set(layout.tree_files(trees['vlAdapter'])) != expected:
            raise ValueError('PaddleVL 主包携带未声明材料。')
        capsules['vlAdapter'] = adapter['manifestSha256']
        spec['paddleVlAdapterProjectionSha256'] = adapter['projectionSha256']
        spec['runtimeArchiveOrigin'] = adapter['runtimeArchive']
    bounds = {kind: source_bounds(tree, kind) for kind, tree in trees.items()}
    assembly.check_budget(output.parent, allocated, sum(cap for _, cap in bounds.values()) + assembly.AUDIT_MARGIN)
    output.mkdir()
    unchanged = []
    for kind in assembly.ORDER:
        if kind not in trees:
            archive, sealed = old[kind]
            spec['archives'][kind] = {**sealed, 'stagedPath': archive.relative_to(ROOT).as_posix()}
            unchanged.append(kind)
            continue
        name = assembly.ARCHIVE_NAMES[kind]
        install_cap, cap = bounds[kind]
        result = create_archive(trees[kind], output / name, streaming=True, max_write_bytes=cap)
        spec['archives'][kind] = {'name': name, 'version': assembly.VERSION, 'bytes': result['bytes'],
                                  'sha256': result['sha256'], 'capsuleSha256': capsules[kind],
                                  'installedAllocationUpperBound': install_cap}
    spec['supersedesSetSha256'] = assembly.sha256(previous)
    spec['hostBuildReceipt'] = base_receipt.relative_to(ROOT).as_posix()
    spec['installed_archive_smoke'] = 'NOT_RUN'
    with (output / 'winml-archive-set.json').open('x', encoding='utf-8') as stream:
        json.dump(spec, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    print(json.dumps({'refreshedArchives': {kind: spec['archives'][kind] for kind in trees},
                      'unchangedArchives': unchanged}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'base-receipt', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    for name in ('ppocr', 'vl', 'previous-set', 'previous-archive-root'):
        parser.add_argument('--' + name, type=Path)
    parser.add_argument('--allocated', required=True, type=int)
    args = parser.parse_args()
    if args.previous_set:
        if args.ppocr:
            parser.error('重封时复用先前集合的 PP-OCR；无需指定 PP-OCR 候选目录。')
        refresh_base(args.base, args.base_receipt, args.previous_set, args.output, args.allocated,
                     vl=args.vl, archive_root=args.previous_archive_root)
    else:
        if not args.ppocr or not args.vl or args.previous_archive_root:
            parser.error('首次完整封存需指定 PP-OCR 与 PaddleVL 候选目录。')
        package(args.base, args.base_receipt, args.ppocr, args.vl, args.output, args.allocated)
