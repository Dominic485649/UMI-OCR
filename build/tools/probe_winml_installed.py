"""用已核验重装本体的 Python 验证插件发现、PP-OCR 或旧 CUDA 对照。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch


PP = 'win32_PaddleOCRv6_WinML'
VL = 'win32_PaddleOCRVL_1_6'
REPO = Path(__file__).resolve().parents[2]


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def bootstrap(install, audit):
    if not sys.flags.isolated or not sys.dont_write_bytecode or not Path(sys.executable).samefile(install / 'UmiOCR-data/runtime/python.exe'):
        raise RuntimeError('必须用这份已核验宿主的 CPython，且启用 -I -B -S。')
    assembly = install / 'winml-assembly.json'
    receipt = json.loads(assembly.read_text(encoding='utf-8'))
    if receipt.get('format') not in ('umi-winml-local-reinstall-v1', 'umi-winml-local-reinstall-v2'):
        raise ValueError('缺少实际组合重装见证。')
    if receipt['format'] == 'umi-winml-local-reinstall-v2' and (
            receipt.get('baseVersion') != '3.2.0' or receipt.get('pluginVersions') != {PP: '3.2.0', VL: '3.2.0'}):
        raise ValueError('组合重装见证的三个组件须为 3.2.0。')
    audit.relative_to(REPO / 'build/audit')
    audit.mkdir()
    temporary = audit / 'tmp'
    temporary.mkdir()
    os.chdir(audit)
    os.environ.update(TEMP=str(temporary), TMP=str(temporary), CUDA_CACHE_PATH=str(temporary),
                      HF_HOME=str(temporary), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      PADDLE_PDX_CACHE_HOME=str(temporary), PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True')
    data = install / 'UmiOCR-data'
    sys.path[:0] = [str(data), str(data / 'py_src/imports'), str(data / 'app.zip'), str(data / 'app.zip/py_src/imports')]
    from runtime_archive_bootstrap import prepare_archives
    from shared_runtime_bootstrap import host_groups, dll_paths

    archives = [Path(item) for item in prepare_archives(data, kind='host')]
    groups = host_groups(data, archives)
    sys.path[:0] = [*(str(path) for path in archives), *(str(group.site) for group in groups)]
    site = data / 'site-packages'
    sys.path += [str(site), str(data / 'plugins')]
    handles = [os.add_dll_directory(str(path)) for path in dll_paths(groups)]
    if (site / 'PySide6').is_dir():
        handles.append(os.add_dll_directory(str(site / 'PySide6')))
    return handles


def host_contract(install, audit):
    from py_src.plugins_controller import plugins_controller as controller
    from py_src.plugins_controller.capabilities import getCapabilityRegistry
    from py_src.plugins_controller.host_api import HOST_API_VERSION
    from py_src.plugins_controller.services import PluginServices

    controller.PLUGINS_PATH = str(install / 'UmiOCR-data/plugins')
    instance = controller._PluginsControllerClass()
    instance.init()
    entries = {row['id']: row for row in instance.getPlugins()}
    checks = {'hostApi': HOST_API_VERSION == '2.10',
              'exactPlugins': set(entries) == {PP, VL},
              'registeredWithoutImportingInference': PP + '.api' not in sys.modules and VL + '.worker' not in sys.modules
              and not any(name in sys.modules for name in ('paddle', 'paddlex', 'onnxruntime')),
              'sharedServiceDeclared': PluginServices.has(VL, 'paddlevl')}
    for plugin, capability in ((PP, 'ocr'), (VL, 'ocr'), (VL, 'document')):
        implementation, error = getCapabilityRegistry(capability).resolve(plugin)
        checks[f'{plugin}/{capability}'] = callable(implementation) and not error
    for plugin in (PP, VL):
        checks[f'{plugin}/health'] = bool(instance.runHealthCheck(plugin)['ok'])
    from win32_PaddleOCRv6_WinML import api, health, native_runtime
    incomplete = audit / 'incomplete-ppocr'
    incomplete.mkdir()
    (incomplete / health.LOCK).write_bytes((health.ROOT / health.LOCK).read_bytes())
    with patch.object(health, 'ROOT', incomplete), patch.object(native_runtime, 'WinMLWorker') as worker:
        api_instance = api.Api({'device': 'gpu'})
        message = api_instance.start({})
        checks['incompleteRuntimeRefusedBeforeStartingWorker'] = '闭包不完整' in message and not worker.called
    report = {'assemblySha256': sha(install / 'winml-assembly.json'), 'checks': checks,
              'plugins': {key: {'state': row['state'], 'version': row['version'], 'message': row['message']}
                          for key, row in entries.items()}}
    with (audit / 'host-contract.json').open('x', encoding='utf-8') as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))
    return all(checks.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--mode', choices=('host', 'both', 'cpu', 'gpu', 'performance'), required=True)
    parser.add_argument('--adapter', type=int, default=-1)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--sample', type=Path)
    args = parser.parse_args()
    install, audit = args.install.absolute(), args.audit.absolute()
    baseline, sample = (p.absolute() if p else None for p in (args.baseline, args.sample))
    if args.mode == 'performance' and (baseline is None or sample is None):
        parser.error('性能对照需要旧安装和本轮验收的同一张固定票据。')
    handles = bootstrap(install, audit)
    if args.mode == 'host':
        return host_contract(install, audit)
    sys.path.append(str(Path(__file__).resolve().parent))
    if args.mode == 'performance':
        from compare_winml_ocr import report
        return report(audit / 'performance', sample, baseline, install)
    from probe_winml_ocr import acceptance
    modes = ('cpu', 'gpu') if args.mode == 'both' else (args.mode,)
    return acceptance(install, audit / 'ocr', args.adapter, modes)


if __name__ == '__main__':
    raise SystemExit(0 if main() else 2)
