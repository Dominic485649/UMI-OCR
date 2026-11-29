"""以锁定的纯宿主依赖构建 3.2.0；所有宿主源码和启动器均重新生成。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assemble_winml_archives import read_json, load_module, member_name
from merge_runtime import _write_zip, layout
from source_snapshot import files_for_repo

ROOT = Path(__file__).resolve().parents[2]
VERSION = '3.2.0'
DATA = 'UmiOCR-data/'
DEPENDENCY_DIRS = tuple(DATA + name + '/' for name in ('runtime', 'site-packages', 'shared-runtime'))
DEPENDENCY_FILES = {DATA + name for name in ('dependencies.zip', 'shared-runtime.json', 'qt-runtime-whitelist.json')}
PROTECTED_STATE = {'.settings', '.pre_settings', '.plugins_state', 'logs', 'temp', 'temp_doc', '__pycache__', 'user', 'tasks',
                   'umi-ocr-uiunlock.dll', 'unlock-ui.dll'}
FORBIDDEN_PACKAGES = {'paddle', 'paddleocr', 'paddlex', 'nvidia'}
FORBIDDEN_PREFIXES = ('paddlepaddle', 'paddleocr-', 'paddleocr_', 'cudnn', 'cublas', 'cudart', 'onnxruntime', 'directml', 'win32_paddle')
NATIVE_TARGETS = [('PyStand', 'Umi-OCR.exe', 'Umi-OCR.exe'),
                  ('HdrCapture', 'UmiOCR-HdrCapture.dll', DATA + 'native/UmiOCR-HdrCapture.dll')]
DEPENDENCY_METADATA = {DATA + name for name in ('runtime-archives.json', 'native-dlls.lock.json')}
MAX_STAGE = 704 * 1024**2
MAX_BUILD = 256 * 1024**2
BUILD_FORMAT = 'umi-winml-host-build-v1'
SEED_ARCHIVE_SHA = '4182f79913a9389d467a7ba25200db5543767cab886e653d2ffd6ed767e4f54b'


def read_version(path):
    value = json.loads(path.read_text(encoding='utf-8-sig'))['version']
    return '.'.join(str(value[key]) for key in ('major', 'minor', 'patch'))


def facts(path):
    with path.open('rb') as stream:
        return {'bytes': path.stat().st_size, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def json_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


def is_notice(name):
    return (name in {'COPYING', 'LICENSE', 'THIRD_PARTY_NOTICES.txt'} or name.startswith('notices/')
            or name.startswith('LICENSES/') and not name.startswith('LICENSES/plugins/')
            and not any(tag in name.casefold() for tag in ('release_evidence', 'archive-manifest', 'runtime-vendor-lock',
                                                           'cuda-redistributable', 'cudnn-redistributable', 'model-rights')))


def forbidden(name):
    pieces = name.casefold().split('/')
    return (pieces[1:2] == ['plugins']
            or any(part in PROTECTED_STATE | FORBIDDEN_PACKAGES or part.startswith(FORBIDDEN_PREFIXES)
                   for part in pieces)
            or pieces[-1].endswith(('.onnx', '.gguf', '.pdiparams', '.safetensors')))


def reused_name(name):
    return name in DEPENDENCY_FILES or name.startswith(DEPENDENCY_DIRS) or is_notice(name)


def dependencies(archive, destination):
    extracted, metadata, seen, allocated = {}, {}, set(), 0
    with tarfile.open(archive, 'r|xz') as source:
        for member in source:
            name = member_name(member.name.rstrip('/') if member.isdir() else member.name).as_posix()
            folded = name.casefold()
            if (folded in seen or len(seen) >= 18000 or not (member.isfile() or member.isdir())):
                raise ValueError('纯本体依赖归档不是受限文件集合。')
            seen.add(folded)
            if member.isdir():
                continue
            if name.startswith(DATA) and forbidden(name):
                raise ValueError(f'纯本体种子含用户状态或旧推理载荷：{name}')
            if name in DEPENDENCY_METADATA:
                if not 0 < member.size <= 4 * 1024**2:
                    raise ValueError('纯宿主输入的依赖声明超限。')
                with source.extractfile(member) as stream:
                    metadata[name] = json.loads(stream.read(), object_pairs_hook=layout._json_object)
                continue
            if not reused_name(name):
                continue
            allocated += (member.size + 4095) // 4096 * 4096
            if member.size < 0 or allocated > MAX_STAGE or shutil.disk_usage(destination).free - member.size < 10 * 1024**3:
                raise ValueError('纯宿主依赖投影超出空间预算。')
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as incoming, target.open('xb') as out:
                shutil.copyfileobj(incoming, out, 1024**2)
            content = facts(target)
            if content['bytes'] != member.size:
                raise ValueError('纯宿主依赖文件不完整：' + name)
            extracted[name] = content
    return extracted, metadata


def seed_tree_plan(seed, receipt):
    """旧分发归档不在时，只用独立原归档清单核验可复用文件。"""
    if (receipt.get('status') == 'PASS' and receipt.get('component') == 'base'
            and receipt.get('archive', {}).get('sha256') == SEED_ARCHIVE_SHA
            and receipt['archive'].get('payloadVerified') is True):
        all_hashes, all_sizes = receipt['runtimePayload'], receipt['runtimeFileSizes']
    elif receipt.get('format') == BUILD_FORMAT and receipt.get('version') == VERSION:
        all_hashes = {name: row['sha256'] for name, row in receipt['payload'].items()}
        all_sizes = {name: row['bytes'] for name, row in receipt['payload'].items()}
    else:
        raise ValueError('依赖来源收据必须绑定已核验的纯本体载荷。')
    plan = {}
    for name, checksum in layout.normalize_source_hashes(all_hashes).items():
        if not reused_name(name) and name not in DEPENDENCY_METADATA:
            continue
        path = layout.plain_path(seed / name)
        actual = facts(path)
        if forbidden(name) or actual != {'bytes': all_sizes[name], 'sha256': checksum}:
            raise ValueError(f'可复用依赖与独立发行收据不匹配：{name}')
        plan[name] = actual
    return plan


def dependencies_from_tree(seed, destination, plan):
    extracted, metadata, allocated = {}, {}, 0
    for name, row in plan.items():
        source = layout.plain_path(seed / name)
        if name in DEPENDENCY_METADATA:
            metadata[name] = read_json(source)
            if facts(source) != row:
                raise ValueError(f'复用的源声明发生变化：{name}')
            continue
        allocated += (row['bytes'] + 4095) // 4096 * 4096
        if allocated > MAX_STAGE or shutil.disk_usage(destination).free - row['bytes'] < 10 * 1024**3:
            raise ValueError('纯宿主依赖投影超出容量上限。')
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with source.open('rb') as incoming, target.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing, 1024**2)
        if facts(target) != row:
            raise ValueError(f'依赖复制与已核验的来源不一致：{name}')
        extracted[name] = row
    return extracted, metadata


def dependency_closure(destination, extracted, metadata):
    manifest = metadata[DATA + 'runtime-archives.json']
    if (not DEPENDENCY_FILES | {DATA + 'runtime/python.exe', DATA + 'runtime/python313.dll', 'COPYING'} <= set(extracted)
            or manifest.get('format') != layout.FORMAT or manifest.get('kind') != 'host'):
        raise ValueError('缺少已封存的本体依赖组、许可或 CPython。')
    declared = [value for value in manifest['archives'] if value['path'] == 'dependencies.zip']
    if len(declared) != 1 or declared[0].get('source_prefix') != 'site-packages':
        raise ValueError('复用的依赖容器声明不匹配。')
    for entry in layout.verify_archive(destination / DATA, declared[0]).values():
        if forbidden(entry['logical_path']):
            raise ValueError('本体依赖容器不能内置推理闭包。')
    all_dlls = {key for key in extracted if key.lower().endswith('.dll')}
    rows = metadata[DATA + 'native-dlls.lock.json']
    private = {row['path']: row for row in rows if row['path'] in all_dlls}
    if len({row['path'] for row in rows}) != len(rows) or set(private) != all_dlls:
        raise ValueError('缺少现有依赖 DLL 的原生锁。')
    if any(row['sha256'] != extracted[name]['sha256'] for name, row in private.items()):
        raise ValueError('复用的原生 DLL 与依赖锁不匹配。')
    return declared[0], list(private.values())


def host_sources():
    # 与源码快照共用纳入规则，只取受跟踪的宿主源码，不引入插件或暂存产物。
    return {path.as_posix().removeprefix(DATA): layout.plain_path(ROOT / path)
            for path in files_for_repo(ROOT, public=True, tracked_only=True)
            if path.parts[0] == 'UmiOCR-data' and path.parts[1] != 'plugins'}


def native_sources():
    scopes = {'build/windows/' + name for name, _, _ in NATIVE_TARGETS}
    paths = {path for path in files_for_repo(ROOT, public=True, tracked_only=True) if '/'.join(path.parts[:3]) in scopes}
    paths.add(Path('build/windows/PyStand/Umi-OCR.manifest'))
    return {path.as_posix(): facts(layout.plain_path(ROOT / path)) for path in sorted(paths)}


def project_sources(destination, deps):
    out = destination / DATA
    members, inputs, payloads = [], {}, {}
    for name, path in host_sources().items():
        if path.stat().st_size > 32 * 1024**2:
            raise ValueError(f'宿主单文件源码超限：{name}')
        inputs[name] = facts(path)
        if name.startswith('py_src/'):
            payloads[name] = path.read_bytes()
            members.append({'logical_path': name, 'member': name, 'kind': 'file', **inputs[name]})
        else:
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream, path.open('rb') as contents:
                shutil.copyfileobj(contents, stream)
    if not {'main.py', 'about.json', 'py_src/run.py', 'qt_res/qml/Main.qml'} <= inputs.keys():
        raise ValueError('纯宿主源码投影不完整。')
    # 保留已部署的 Stored 格式。使用现成发行容器写入器与校验，重建 app.zip，不动 seed 的容器。
    directories = {parent.as_posix() for member in members for parent in Path(member['member']).parents
                   if parent != Path('.')}
    members.extend({'logical_path': name, 'member': name + '/', 'kind': 'directory', 'bytes': 0,
                    'sha256': layout.EMPTY_SHA256} for name in directories)
    members.sort(key=lambda row: row['member'])
    for member in members:
        member['source'] = {'logical_path': member['logical_path'], 'record_owner': None,
                            'record_path': None, 'sha256': member['sha256']}
    app = {'path': 'app.zip', 'source_prefix': '', 'selections': [{'logical_path': 'py_src', 'kind': 'package'}],
           'members': members}
    _write_zip(out, app, payloads)
    original = {'schema_version': 1, 'source_binding': 'self-recorded-not-external-source-proof',
                'files': {entry['logical_path']: {key: entry[key] for key in ('bytes', 'sha256', 'source')}
                          for record in (app, deps) for entry in record['members'] if entry['kind'] == 'file'}}
    raw = (json.dumps(original, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')
    # 运行包不嵌入审计副本；现有审计布局可按声明精确重建输入清单字节。
    json_new(out / layout.MANIFEST_NAME, {'schema_version': 1, 'kind': 'host', 'state': 'complete',
             'format': layout.FORMAT, 'archives': [app, deps],
             'inputs_manifest': {'path': layout.INPUTS_NAME, 'bytes': len(raw), 'sha256': layout.sha256_bytes(raw)}})
    return inputs


def native(destination, build_dir, dependency_dlls):
    temporary = build_dir / 'tmp'
    temporary.mkdir(parents=True)
    env = {**os.environ, 'TMP': str(temporary), 'TEMP': str(temporary)}
    lock = list(dependency_dlls)
    for name, built, installed in NATIVE_TARGETS:
        work = build_dir / name
        subprocess.run(['cmake.exe', '-S', str(ROOT / 'build/windows' / name), '-B', str(work), '-G', 'Visual Studio 18 2026',
                        '-A', 'x64', '-DCMAKE_SYSTEM_VERSION=10.0.28000.0', f'-DUMIOCR_VERSION={VERSION}'],
                       cwd=ROOT, env=env, check=True)
        subprocess.run(['cmake.exe', '--build', str(work), '--config', 'Release', '--parallel', '4'],
                       cwd=ROOT, env=env, check=True)
        dest = destination / installed
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as out, (work / 'Release' / built).open('rb') as source:
            shutil.copyfileobj(source, out)
        if installed.endswith('.dll'):
            lock.append({'path': installed, 'version': VERSION + '.0', 'sha256': facts(dest)['sha256']})
    json_new(destination / DATA / 'native-dlls.lock.json', sorted(lock, key=lambda row: row['path']))


def audit_host(destination, receipt, payload=None):
    """核对独立构建收据、当前源码、归档成员和纯宿主依赖。"""
    destination = layout.plain_path(destination)
    before = facts(receipt)
    build_record = read_json(layout.plain_path(receipt), limit=8 * 1024**2)
    if facts(receipt) != before or build_record.get('format') != BUILD_FORMAT or build_record.get('version') != VERSION:
        raise ValueError('纯本体必须使用当前独立构建收据。')
    if payload is None:
        payload = {name: facts(path) for name, path in layout.tree_files(destination).items()}
    if (payload != build_record['payload'] or build_record.get('public_release_allowed') is not False
            or (destination / 'VERSION').read_text(encoding='utf-8').strip() != VERSION
            or read_version(destination / DATA / 'about.json') != VERSION):
        raise ValueError('纯本体与 3.2.0 构建收据不一致。')
    source_files = {name: facts(path) for name, path in host_sources().items()}
    if source_files != build_record['sourceFiles'] or native_sources() != build_record['nativeSources']:
        raise ValueError('纯本体构建输入与对应源码不同。')
    loose = {DATA + name: row for name, row in source_files.items() if not name.startswith('py_src/')}
    reused = build_record['reused']
    generated = DEPENDENCY_METADATA | {name for _, _, name in NATIVE_TARGETS} | {DATA + 'app.zip', 'VERSION', 'SOURCE.txt'}
    if (set(payload) != set(loose) | set(reused) | generated or any(forbidden(name) for name in payload)
            or any(not reused_name(name) or payload[name] != row for name, row in reused.items())
            or any(payload[name] != row for name, row in loose.items())):
        raise ValueError('本体含未知成员、源码偏差或旧推理载荷。')
    data = destination / DATA
    with layout.load_layout(data, recover_externalized_inputs=True) as view:
        if set(view.archives) != {'app.zip', 'dependencies.zip'}:
            raise ValueError('纯本体缺少应用或依赖容器。')
        packaged = {row['logical_path']: {key: row[key] for key in ('bytes', 'sha256')}
                    for row in view.archives['app.zip']['members'] if row['kind'] == 'file'}
        if packaged != {name: row for name, row in source_files.items() if name.startswith('py_src/')}:
            raise ValueError('app.zip 与当前 Python 源码不完全一致。')
        if any(forbidden(row['logical_path']) for row in view.archives['dependencies.zip']['members']):
            raise ValueError('依赖容器含旧推理载荷。')
        shared = load_module(ROOT / DATA / 'shared_runtime_bootstrap.py')
        groups = shared.host_groups(data, [data / name for name in view.archives])
        if not groups or any(group.kind != 'common' for group in groups):
            raise ValueError('本体仅使用已绑定的通用共享运行组。')
        shared.dll_paths(groups)
    lock = read_json(data / 'native-dlls.lock.json')
    expected = {name: row['sha256'] for name, row in payload.items() if name.endswith('.dll')}
    if len(expected) != len(lock) or {row['path']: row['sha256'] for row in lock} != expected:
        raise ValueError('本体原生 DLL 锁与实际运行载荷不一致。')
    return {'artifact_kind': 'winml-host', 'version': VERSION, 'hostBuildSha256': before['sha256'],
            'files': len(payload), 'capsuleVerified': True, 'mupdf_component_handling': 'SKIPPED_BY_PROJECT_POLICY',
            'current_source_e2e': 'NOT_RUN', 'public_release_allowed': False, 'public_prerelease_allowed': False}


def build(seed, sha256, destination, evidence, allocated, *, seed_receipt=None):
    seed, destination, evidence = map(layout.plain_path, (seed, destination, evidence))
    destination.relative_to(ROOT / 'build/staging')
    evidence.relative_to(ROOT / 'build/audit')
    if (not seed.is_relative_to(ROOT) or destination.exists() or evidence.exists()
            or destination.is_relative_to(seed) or not destination.parent.is_dir() or not evidence.parent.is_dir()
            or not 0 < allocated < 300 * 1024**3 - MAX_STAGE - MAX_BUILD
            or shutil.disk_usage(destination.parent).free < 10 * 1024**3 + MAX_STAGE + MAX_BUILD):
        raise ValueError('纯本体构建需要已验依赖、全新目录与足够预算。')
    if seed_receipt is not None:
        seed.relative_to(ROOT / 'build/staging')
        digest_input = layout.plain_path(seed_receipt)
        digest_input.relative_to(ROOT / 'build/audit')
    elif seed.name.endswith('.tar.xz'):
        digest_input = seed
    else:
        raise ValueError('复用已重装依赖时必须提供独立的原始载荷收据及摘要。')
    seed_facts = facts(digest_input)
    if not re.fullmatch(r'[0-9a-f]{64}', sha256) or seed_facts['sha256'] != sha256 or read_version(ROOT / DATA / 'about.json') != VERSION:
        raise ValueError('纯本体输入摘要或源码版本不是本次封存版本。')
    plan = seed_tree_plan(seed, read_json(digest_input, limit=8 * 1024**2)) if seed_receipt else None
    native_inputs = native_sources()
    destination.mkdir()
    evidence.mkdir()
    reused, metadata = dependencies(seed, destination) if plan is None else dependencies_from_tree(seed, destination, plan)
    declared, dlls = dependency_closure(destination, reused, metadata)
    source_files = project_sources(destination, declared)
    native(destination, evidence / 'native-build', dlls)
    (destination / 'VERSION').write_text(VERSION + '\n', encoding='utf-8')
    (destination / 'SOURCE.txt').write_text(
        f'组件：Umi-OCR {VERSION} Windows x64 纯本体。\n'
        f'对应源码：Umi-OCR_base_v{VERSION}_CorrespondingSource.tar.xz（独立核对，不内嵌）。\n'
        '这是本地验收用运行包；正式分发前须在同一交付位置免费提供精确对应源码。\n'
        'AGPL 覆盖内容的复制、修改与再分发权利不受分包方式限制。\n', encoding='utf-8')
    files = {name: facts(path) for name, path in layout.tree_files(destination).items()}
    if facts(digest_input) != seed_facts or native_inputs != native_sources() or any(files[key] != value for key, value in reused.items()):
        raise ValueError('复用输入、构建源码或最终文件不一致。')
    result = {'format': BUILD_FORMAT, 'version': VERSION, 'staging': str(destination),
              'seed': {'path': str(seed), 'digestInput': str(digest_input), **seed_facts},
              'reused': reused, 'sourceFiles': source_files, 'nativeSources': native_inputs,
              'payload': files, 'public_release_allowed': False}
    receipt = evidence / 'host-build.json'
    json_new(receipt, result)
    print(json.dumps(audit_host(destination, receipt, files), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('seed', 'destination', 'evidence'):
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--seed-receipt', type=Path, help='种子为原归档重装目录时，使用独立已验回执')
    parser.add_argument('--sha256', required=True, help='种子归档或 --seed-receipt 的审核摘要')
    parser.add_argument('--allocated', type=int, required=True)
    args = parser.parse_args()
    build(args.seed, args.sha256, args.destination, args.evidence, args.allocated, seed_receipt=args.seed_receipt)
