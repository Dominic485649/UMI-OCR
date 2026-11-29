"""从已封存的四份本地归档重新安装 WinML 验收组合；不改变 release。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile


REPO = Path(__file__).resolve().parents[2]
VERSION = '3.2.0'
ARCHIVE_NAMES = {'base': f'Umi-OCR_v{VERSION}_Windows_x64.tar.xz',
                 **{role: f'Umi-OCR-Plugin_{label}_v{VERSION}_Windows_x64.tar.xz'
                    for role, label in (('ppocr', 'PPOCR'), ('vlAdapter', 'PaddleVL'), ('vlRuntime', 'PaddleVL_Runtime'))}}
SET_FORMAT = 'umi-winml-archive-set-v2'
PLUGINS = {'ppocr': 'win32_PaddleOCRv6_WinML', 'vlAdapter': 'win32_PaddleOCRVL_1_6',
           'vlRuntime': 'win32_PaddleOCRVL_1_6'}
MAX_BYTES = {'base': 640 * 1024**2, 'ppocr': 256 * 1024**2,
             'vlAdapter': 4 * 1024**2, 'vlRuntime': 1300 * 1024**2}
INSTALL_FORMAT = 'umi-winml-local-reinstall-v2'
ORDER = tuple(ARCHIVE_NAMES)
SHA256 = re.compile(r'[0-9a-f]{64}')
RESERVE = 10 * 1024**3
REPO_LIMIT = 300 * 1024**3
CLUSTER = 4096
AUDIT_MARGIN = 64 * 1024**2
STATE = {'.settings', '.pre_settings', '.plugins_state', 'themes.json', 'startup_error.log', 'logs',
         'temp', 'temp_doc', '.download', 'tasks', 'task_resources', '.claude', 'private', 'umi-ocr-uiunlock.dll', 'unlock-ui.dll'}


def load_module(path):
    spec = importlib.util.spec_from_file_location('_umi_archive_helper', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def archive_record(path):
    return {'bytes': path.stat().st_size, 'sha256': sha256(path)}


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f'归档声明字段重复：{key}')
        value[key] = item
    return value


def read_json(path, *, limit=4 * 1024**2):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f'归档声明超出大小限制：{path.name}')
    return json.loads(raw, object_pairs_hook=_unique)


def check_budget(parent, allocated, extra):
    if (not 0 < allocated < REPO_LIMIT or allocated + extra >= REPO_LIMIT
            or shutil.disk_usage(parent).free < RESERVE + extra):
        raise RuntimeError('双仓或 D 盘未为本阶段留足容量。')


def member_name(value):
    name = PurePosixPath(value)
    if (str(name) != value or name.is_absolute() or value == '.' or '..' in name.parts
            or any(p.endswith((' ', '.')) or any(c in '\\:<>"|?*' or ord(c) < 32 for c in p)
                   or re.fullmatch(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', p, re.I) for p in name.parts)):
        raise ValueError(f'归档成员名越界或不可移植：{value}')
    return name


def mapping(kind, name, directory):
    lower = name.as_posix().casefold().split('/')
    state = set(lower) & STATE
    if kind == 'base' and lower[:7] == ['umiocr-data', 'site-packages', 'pyside6', 'qml', 'qt5compat', 'graphicaleffects', 'private']:
        state.discard('private')  # 已锁定的 Qt QML 模块命名空间，不是宿主私有目录。
    if state:
        raise ValueError(f'重装归档不能包含用户状态、任务数据或私有载荷：{kind}/{name}')
    if kind == 'base':
        if lower[:2] in (['umiocr-data', 'plugins'], ['licenses', 'plugins']) and not directory:
            raise ValueError('纯本体归档不应内置任何 OCR 插件或插件许可。')
        return name
    plugin = PLUGINS[kind]
    prefix = PurePosixPath('UmiOCR-data/plugins') / plugin
    if name.is_relative_to(prefix):
        if not directory:
            relative = name.relative_to(prefix)
            if kind.startswith('vl') and (relative.parts[0] in ('model', 'models')
                                         or name.suffix.lower() in ('.gguf', '.onnx', '.pdiparams', '.safetensors')):
                raise ValueError('PaddleVL 的权重必须与运行包分离。')
            if kind == 'vlAdapter' and (len(relative.parts) != 1 or relative.suffix not in ('.py', '.qml', '.csv', '.json')):
                raise ValueError('PaddleVL 适配器不能携带运行库。')
            if kind == 'vlRuntime' and relative.parts[0] not in ('vendor', 'resources', 'vendor.zip', 'winml-runtime.json',
                                                                    'runtime-archives.json', '.runtime-archive-candidate.json'):
                raise ValueError('PaddleVL 运行包不能覆盖适配器。')
        return name
    if directory and (prefix.is_relative_to(name) or name.parts[0] == 'LICENSES'):
        return None
    if name.parts[0] == 'LICENSES' or name.as_posix() in ('COPYING', 'VERSION', 'winml-candidate.json'):
        return PurePosixPath('LICENSES/plugins') / plugin / kind / name
    raise ValueError(f'归档包含组件边界之外的载荷：{name}')


def bounded_members(package, kind):
    """组件边界和分配上界在任何解包写入之前适用。"""
    seen, allocated = set(), 0
    for item in package:
        name = member_name(item.name.rstrip('/') if item.isdir() else item.name)
        folded = str(name).casefold()
        if (folded in seen or len(seen) >= 50_000 or not (item.isfile() or item.isdir())
                or item.size < 0 or item.sparse is not None or item.isdir() and item.size):
            raise ValueError('归档含重复成员、链接、稀疏/特殊文件或文件数超预算。')
        seen.add(folded)
        path = mapping(kind, name, item.isdir())
        if item.isfile():
            allocated += (item.size + CLUSTER - 1) // CLUSTER * CLUSTER
            if path is None or allocated > MAX_BYTES[kind]:
                raise ValueError(f'{kind} 的解包超过组件边界或写入上界。')
        yield item, path


def unpack(archive, destination, kind, allocation_limit):
    payload, members, written, allocated = {}, 0, 0, 0
    with tarfile.open(archive, 'r|xz') as package:
        for item, path in bounded_members(package, kind):
            members += 1
            if item.isdir():
                continue
            target = destination.joinpath(*path.parts)
            allocated += (item.size + CLUSTER - 1) // CLUSTER * CLUSTER
            if allocated > allocation_limit:
                raise RuntimeError(f'{kind} 的实际解包写入超过封存上界。')
            if shutil.disk_usage(destination).free - item.size < RESERVE:
                raise RuntimeError(f'{kind} 的归档重装将低于 D 盘保留量。')
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(item) as source, target.open('xb') as out:
                shutil.copyfileobj(source, out, 1024**2)
            if target.stat().st_size != item.size:
                raise ValueError(f'归档成员未完整重装：{item.name}')
            written += item.size
            payload[path.as_posix()] = archive_record(target)
    return {'members': members, 'fileBytes': written, 'alignedUpperBound': allocated}, payload


def runtime_lock():
    record = read_json(REPO.with_name('Umi-OCR-Plugin') / 'tools/winml-paddlevl-runtime.lock.json')
    if record.get('format') != 'umi-vl-winml-runtime-archive-v1' or record.get('version') != VERSION:
        raise ValueError('本地 PaddleVL 运行归档锁不属于此版本。')
    return record


def selected(archive_set, plain, archive_root=None):
    spec = read_json(archive_set, limit=64 * 1024)
    if (spec.get('format') != SET_FORMAT or spec.get('version') != VERSION or spec.get('public_release_allowed') is not False
            or set(spec.get('archives') or {}) != set(ARCHIVE_NAMES)):
        raise ValueError('必须提供 3.2.0 本体、PP-OCR、PaddleVL 适配器和 Runtime 四份归档；不接受旧集合。')
    directory = plain(archive_root or archive_set.parent)
    if directory != REPO / 'release' and not directory.is_relative_to(REPO / 'build/staging'):
        raise ValueError('归档根须位于本项目暂存或固定发行目录。')
    values = {}
    for kind in ORDER:
        row = spec['archives'][kind]
        if (row.get('name') != ARCHIVE_NAMES[kind] or row.get('version') != VERSION
                or any(not isinstance(row.get(key), str) or not SHA256.fullmatch(row[key]) for key in ('sha256', 'capsuleSha256'))
                or any(type(row.get(key)) is not int or not 0 < row[key] <= MAX_BYTES[kind]
                       for key in ('bytes', 'installedAllocationUpperBound'))):
            raise ValueError(f'封存集合的名字、版本或大小上界不匹配：{kind}')
        if archive_root is None and row.get('stagedPath') is not None:
            archive = plain(REPO / member_name(row['stagedPath']).as_posix())
            if archive.name != ARCHIVE_NAMES[kind] or not (archive.is_relative_to(REPO / 'build/staging')
                    or archive == REPO / 'release' / ARCHIVE_NAMES[kind]):
                raise ValueError(f'复用归档路径超出本项目封存区：{kind}')
        else:
            archive = plain(directory / ARCHIVE_NAMES[kind])
        if archive_record(archive) != {key: row[key] for key in ('bytes', 'sha256')}:
            raise ValueError(f'本地归档身份不匹配：{kind}')
        values[kind] = (archive, row)
    locked = runtime_lock()
    runtime = values['vlRuntime'][1]
    if (any(runtime[key] != locked[key] for key in ('bytes', 'sha256', 'installedAllocationUpperBound'))
            or runtime['capsuleSha256'] != locked['inventorySha256']):
        raise ValueError('运行包不是审核锁定的 3.2.0 字节。')
    receipt = plain(REPO / member_name(spec['hostBuildReceipt']).as_posix())
    receipt.relative_to(REPO / 'build/audit')
    if sha256(receipt) != values['base'][1]['capsuleSha256']:
        raise ValueError('本体没有匹配的独立构建回执。')
    return values, receipt


def verify_installation(destination, archives, host_receipt, role_payloads):
    host = load_module(REPO / 'build/tools/build_winml_host.py')
    host_proof = host.audit_host(destination, host_receipt, role_payloads['base'])
    if host_proof['hostBuildSha256'] != archives['base'][1]['capsuleSha256']:
        raise ValueError('本体构建回执在重装中发生变化。')
    plugins = destination / 'UmiOCR-data/plugins'
    pp = plugins / PLUGINS['ppocr']
    vl = plugins / PLUGINS['vlAdapter']
    catalog_rel = PurePosixPath('LICENSES/plugins') / PLUGINS['ppocr'] / 'ppocr/winml-candidate.json'
    catalog = destination / catalog_rel
    pp_sha = sha256(catalog)
    meta = read_json(catalog)
    if (pp_sha != archives['ppocr'][1]['capsuleSha256'] or meta.get('version') != VERSION
            or meta.get('pluginId') != PLUGINS['ppocr'] or meta.get('public_release_allowed') is not False):
        raise ValueError('PP-OCR 重装与封存身份不符。')
    expected_pp = {catalog_rel.as_posix(): archive_record(catalog)}
    for name, item in meta['files'].items():
        mapped = mapping('ppocr', member_name(name), False).as_posix()
        if mapped in expected_pp:
            raise ValueError('PP-OCR 重装清单包含重复目标。')
        expected_pp[mapped] = item
    if expected_pp != role_payloads['ppocr']:
        raise ValueError('PP-OCR 重装载荷与候选清单不符。')
    # 只从可信仓库加载检查器，不执行解包目录中的 Python 模块。
    health = load_module(REPO / 'UmiOCR-data/plugins' / PLUGINS['ppocr'] / 'health.py')
    health.verify(pp)
    vl_repo = REPO.with_name('Umi-OCR-Plugin')
    builder = load_module(vl_repo / 'tools/build_winml_variant.py')
    runtime = builder.module('winml_runtime')
    manifest_path = vl / 'umi-plugin.json'
    manifest_sha = sha256(manifest_path)
    manifest = read_json(manifest_path)
    proof = runtime.read_runtime(vl, manifest)
    if (manifest_sha != archives['vlAdapter'][1]['capsuleSha256']
            or proof['sha256'] != archives['vlRuntime'][1]['capsuleSha256']
            or manifest != builder.new_manifest(proof['sha256'], builder.module('winml_layout'))):
        raise ValueError('PaddleVL 主包、配套运行归档与当前版面配置不符。')
    adapter_prefix = builder.REL.as_posix() + '/'
    adapter_files = {name.removeprefix(adapter_prefix): item for name, item in role_payloads['vlAdapter'].items()
                     if name.startswith(adapter_prefix)}
    if (set(adapter_files) != builder.CODE | {'winml_native.py', 'umi-plugin.json'}
            or any(adapter_files[name] != archive_record(builder.SOURCE / name) for name in builder.CODE)
            or adapter_files['winml_native.py'] != archive_record(pp / 'native_runtime.py')):
        raise ValueError('PaddleVL 适配器含未封存代码，或原生 IPC 客户端与 PP-OCR 不同。')
    for kind in ('vlAdapter', 'vlRuntime'):
        version_path = destination / mapping(kind, PurePosixPath('VERSION'), False)
        if version_path.read_text(encoding='utf-8').strip() != VERSION:
            raise ValueError(f'{kind} 的归档 VERSION 不匹配。')
    if {p.name for p in plugins.iterdir()} != set(PLUGINS.values()):
        raise ValueError('组合安装身份与两个已选择插件不相符。')
    return {'hostBuildSha256': host_proof['hostBuildSha256'], 'ppocrManifestSha256': pp_sha,
            'paddleVlManifestSha256': manifest_sha, 'paddleVlRuntimeSha256': proof['sha256']}


def assemble(archive_set, destination, allocated, *, archive_root=None):
    layout = load_module(REPO / 'build/tools/runtime_archive_layout.py')
    plain = layout.plain_path
    destination, archive_set = map(plain, (destination, archive_set))
    destination.relative_to(REPO / 'build/staging')
    archive_set.relative_to(REPO / 'build')
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('重装必须使用全新的项目暂存子目录。')
    set_sha = sha256(archive_set)
    archives, host_receipt = selected(archive_set, plain, archive_root)
    budget = sum(row['installedAllocationUpperBound'] for _, row in archives.values()) + AUDIT_MARGIN
    check_budget(destination.parent, allocated, budget)
    destination.mkdir()
    receipt, all_payload, role_payloads = {}, {}, {}
    for kind in ORDER:
        file, row = archives[kind]
        limits = row['installedAllocationUpperBound']
        statistics, payload = unpack(file, destination, kind, limits)
        if statistics['alignedUpperBound'] != limits or archive_record(file) != {key: row[key] for key in ('bytes', 'sha256')}:
            raise ValueError(f'归档大小、摘要或成员上界在重装过程中不匹配：{kind}')
        if set(name.casefold() for name in all_payload) & set(name.casefold() for name in payload):
            raise ValueError('两归档声明同一个目标成员。')
        receipt[kind] = {'archiveName': file.name, 'version': VERSION, 'archiveBytes': row['bytes'],
                         'archiveSha256': row['sha256'], **statistics}
        role_payloads[kind] = payload
        all_payload.update(payload)
    if sha256(archive_set) != set_sha or set(layout.tree_files(destination)) != set(all_payload):
        raise ValueError('归档集合或重装目录在验证中发生变化。')
    result = {'format': INSTALL_FORMAT, 'archiveSetSha256': set_sha, 'archives': receipt,
              **verify_installation(destination, archives, host_receipt, role_payloads),
              'baseVersion': VERSION, 'pluginVersions': {plugin: VERSION for plugin in PLUGINS.values()},
              'current_source_e2e': 'NOT_RUN', 'public_release_allowed': False}
    path = destination / 'winml-assembly.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump({**result, 'payload': all_payload}, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps({**result, 'receipt': str(path), 'receiptSha256': sha256(path), 'payloadFiles': len(all_payload)}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive-set', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--archive-root', type=Path, help='重放平移到 release 的同名同摘要四包')
    parser.add_argument('--allocated', type=int, required=True)
    args = parser.parse_args()
    assemble(args.archive_set, args.destination, args.allocated, archive_root=args.archive_root)
