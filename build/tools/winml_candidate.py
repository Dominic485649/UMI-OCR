"""构造和审计独立 WinML OCR 本地候选；不会修改已安装目录或公开发布。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import stat
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = 'win32_PaddleOCRv6_WinML'
REL = Path('UmiOCR-data/plugins') / PLUGIN
SOURCE = ROOT / REL
CODE = frozenset({'__init__.py', 'api.py', 'config.py', 'coordinates.py', 'health.py',
                  'image_tiles.py', 'native_runtime.py', 'pipeline.py', 'umi-plugin.json'})
WHEEL = 'pyclipper-1.4.0-cp313-cp313-win_amd64.whl'
WHEEL_LICENSE = 'pyclipper-1.4.0.dist-info/licenses/LICENSE'
LICENSES = frozenset({'COPYING', 'WindowsML-LICENSE', 'WindowsML-ThirdPartyNotices',
                      'pyclipper-LICENSE', 'PaddlePaddle-APACHE-2.0', 'MODEL-SOURCES.json'})


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


def read_json(path):
    with path.open('rb') as stream:
        raw = stream.read(1024**2 + 1)
    if len(raw) > 1024**2:
        raise ValueError(f'候选清单超过预算：{path.name}')
    return json.loads(raw)


def record(path):
    with path.open('rb') as stream:
        return {'bytes': path.stat().st_size, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def bytes_record(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def list_tree(path, limit=128):
    pending, files = [path], {}
    while pending:
        for item in pending.pop().iterdir():
            info = item.lstat()
            if getattr(info, 'st_file_attributes', 0) & 0x400 or stat.S_ISLNK(info.st_mode):
                raise ValueError(f'候选含符号链接或 junction：{item}')
            if stat.S_ISDIR(info.st_mode):
                pending.append(item)
            elif stat.S_ISREG(info.st_mode):
                files[item.relative_to(path).as_posix()] = item
            else:
                raise ValueError(f'候选含特殊文件：{item}')
            if len(pending) + len(files) > limit:
                raise ValueError('候选文件数超出预算')
    return files


def locks(repo):
    return (read_json(repo / 'build/winml-runtime-windows-x64.lock.json'),
            read_json(repo / 'build/winml-models-windows-x64.lock.json'))


def model_records(model_lock, roles):
    derivation = model_lock['localDerivation']
    return {role: {key: derivation[key] for key in ('bytes', 'sha256')} if role == 'doc_unwarp'
            else {'bytes': model_lock['models'][role]['onnxBytes'], 'sha256': model_lock['models'][role]['onnxSha256']}
            for role in roles}


def prepared_ocr_config(config, model_lock, roles):
    with config.open('rb') as stream:
        data = stream.read(1024**2 + 1)
    if len(data) > 1024**2 or hashlib.sha256(data).hexdigest() != model_lock['localDerivation']['preparedConfigSha256']:
        raise ValueError('模型配置未由锁定的六份 YAML 及获准派生图生成。')
    config_data = json.loads(data)
    config_data['models'] = {role: config_data['models'][role] for role in roles}
    del config_data['layoutLabels']
    return config_data


def manifest_version(path):
    data = read_json(path)
    version = data.get('version')
    if data.get('id') != PLUGIN or not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('WinML 插件标识或独立版本无效。')
    return version


def build(candidate, native, sdk, wheel, models):
    stage = ROOT / 'build/staging'
    plain = module(ROOT / 'build/tools/prepare_winml_sdk.py').plain
    candidate, native, sdk, wheel, models = map(plain, (candidate, native, sdk, wheel, models))
    for path in (candidate, native, sdk, wheel, models):
        path.relative_to(stage)
    if candidate.exists() or not candidate.parent.is_dir():
        raise ValueError('WinML 候选必须使用全新的项目暂存目录。')
    health = module(SOURCE / 'health.py')
    winml, model_lock = locks(ROOT)
    manifest_version(SOURCE / 'umi-plugin.json')
    if record(sdk) != {'bytes': winml['archiveBytes'], 'sha256': winml['archiveSha256']}:
        raise ValueError('官方 Microsoft Windows ML NuGet 不匹配。')
    wheel_lock = (ROOT / 'build/requirements-winml-tooling-windows.lock').read_text(encoding='utf-8')
    wheel_digest, = re.findall(r'^pyclipper==1\.4\.0 --hash=sha256:([0-9a-f]{64})$', wheel_lock, re.M)
    if wheel.name != WHEEL or record(wheel)['sha256'] != wheel_digest:
        raise ValueError('私有 pyclipper wheel 与锁不匹配。')
    files = {f'plugin/{name}': plain(SOURCE / name) for name in CODE}
    sha = model_records(model_lock, health.ROLES)
    for role, expected in sha.items():
        relative = f'models/{role}/inference.onnx'
        source = plain(models / role / 'inference.onnx')
        if record(source) != expected:
            raise ValueError(f'模型与本地使用锁不匹配：{role}')
        files['plugin/' + relative] = source
    for name, expected in winml['runtimeFiles'].items():
        source = plain(native / name)
        if record(source) != expected:
            raise ValueError(f'WinML 运行库不匹配：{name}')
        files['plugin/runtime/' + name] = source
    exe = plain(native / Path(health.WORKER).name)
    if not 0 < exe.stat().st_size <= 8 * 1024**2:
        raise ValueError('原生 worker 形态无效。')
    files['plugin/' + health.WORKER] = exe
    files['license/COPYING'] = plain(ROOT / 'COPYING')
    files['license/PaddlePaddle-APACHE-2.0'] = plain(ROOT / 'LICENSES/Apache-2.0.txt')
    config = prepared_ocr_config(plain(models / 'model-config.json'), model_lock, health.ROLES)
    packed = {'plugin/models/model-config.json': json_bytes(config), 'license/MODEL-SOURCES.json': json_bytes({
        'publishedBy': model_lock['namespace'], 'distribution': 'LOCAL_ONLY',
        'models': {role: model_lock['models'][role] for role in health.ROLES},
        'uvdocLocalDerivation': model_lock['localDerivation'],
    })}
    with zipfile.ZipFile(sdk) as archive:
        for name, member in (('WindowsML-LICENSE', 'license.txt'), ('WindowsML-ThirdPartyNotices', 'ThirdPartyNotices.txt')):
            packed['license/' + name] = archive.read(member)
    with zipfile.ZipFile(wheel) as archive:
        for name in health.PY_DEPS:
            packed['plugin/' + name] = archive.read(name.removeprefix('vendor/'))
        packed['license/pyclipper-LICENSE'] = archive.read(WHEEL_LICENSE)
    total = (sum(path.stat().st_size for path in files.values()) + sum(map(len, packed.values())))
    if total > 256 * 1024**2 or shutil.disk_usage(candidate.parent).free < 10 * 1024**3 + total + 1024**2:
        raise RuntimeError('WinML 候选超过本阶段容量预算。')
    candidate.mkdir()
    plug = candidate / REL
    license_root = candidate / 'LICENSES'
    for item in sorted({*files, *packed}):
        kind, _, relative = item.partition('/')
        path = (plug if kind == 'plugin' else license_root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if item in packed:
            with path.open('xb') as out:
                out.write(packed[item])
        else:
            shutil.copyfile(files[item], path)
            if record(files[item]) != record(path):
                raise ValueError(f'候选复制后摘要有变化：{relative}')
    closure = {'format': 'umi-ppocr-winml-closure-v1', 'pluginVersion': manifest_version(plug / 'umi-plugin.json'),
               'abi': 'cp313-win_amd64', 'winml': winml['version'], 'onnxRuntime': '1.28.3',
               'files': {name: record(plug / name) for name in sorted(health.SEALED_FILES)}}
    (plug / health.LOCK).write_bytes(json_bytes(closure))
    checksum = {name: record(path) for name, path in list_tree(candidate).items()}
    (candidate / 'winml-candidate.json').write_bytes(json_bytes({
        'format': 'umi-winml-local-candidate-v1', 'pluginId': PLUGIN,
        'version': manifest_version(plug / 'umi-plugin.json'), 'files': checksum,
        'public_release_allowed': False, 'reinstall': 'NOT_RUN',
        'cpu_gpu_ocr': 'NOT_RUN', 'new_platform_matrix': 'NOT_RUN',
    }))
    return audit(candidate, ROOT)


def audit(candidate, repo=ROOT):
    candidate, repo = Path(candidate).absolute(), Path(repo).absolute()
    plain = module(repo / 'build/tools/prepare_winml_sdk.py').plain
    plain(candidate)
    health = module(repo / REL / 'health.py')
    winml, model_lock = locks(repo)
    plug = candidate / REL
    closure = health.verify(plug)
    version = manifest_version(plug / 'umi-plugin.json')
    if version != manifest_version(repo / REL / 'umi-plugin.json'):
        raise ValueError('WinML 候选不是当前独立版本。')
    expected = {f'{REL.as_posix()}/{name}' for name in CODE | health.SEALED_FILES | {health.LOCK}}
    expected |= {f'LICENSES/{name}' for name in LICENSES}
    files = list_tree(candidate)
    meta = read_json(files.pop('winml-candidate.json'))
    if (set(files) != expected or meta.get('format') != 'umi-winml-local-candidate-v1'
            or meta.get('public_release_allowed') is not False or meta.get('pluginId') != PLUGIN
            or meta.get('version') != version or meta.get('files') != {name: record(path) for name, path in files.items()}):
        raise ValueError('WinML 候选超出本地封存边界或载荷摘要有变化。')
    for name in CODE:
        if record(plug / name) != record(plain(repo / REL / name)):
            raise ValueError(f'WinML 候选与对应源码不匹配：{name}')
    if any(closure['files']['runtime/' + name] != expected for name, expected in winml['runtimeFiles'].items()):
        raise ValueError('WinML DLL 与官方锁不匹配。')
    if any(closure['files'][f'models/{role}/inference.onnx'] != expected
           for role, expected in model_records(model_lock, health.ROLES).items()):
        raise ValueError('WinML 模型与锁定的本地使用记录不匹配。')
    return {'artifact_kind': 'winml', 'version': version, 'local_candidate': True, 'capsuleVerified': True,
            'local_payload_sha256': record(candidate / 'winml-candidate.json')['sha256'],
            'payloadFiles': len(files), 'payloadBytes': sum(item['bytes'] for item in meta['files'].values()),
            'public_release_allowed': False, 'public_prerelease_allowed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('output', 'native', 'sdk', 'wheel', 'models'):
        parser.add_argument('--' + option, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.native, args.sdk, args.wheel, args.models), ensure_ascii=False))


if __name__ == '__main__':
    main()
