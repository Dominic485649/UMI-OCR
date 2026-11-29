"""在新 WinML 重装中验证实际 EXE、QML、命令行批量 OCR 和本机 HTTP。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
PP = 'win32_PaddleOCRv6_WinML'
OLD = 'win32_PaddleOCRv6_CPU'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        stream.write(data)


def run(install, image, output, *, resume_fixture=None):
    install = install.resolve(strict=True)
    install.relative_to(ROOT / 'build/staging')
    output = output.absolute()
    output.relative_to(ROOT / 'build/audit')
    receipt = install / 'winml-assembly.json'
    facts = json.loads(receipt.read_text(encoding='utf-8'))
    if facts.get('format') != 'umi-winml-local-reinstall-v2' or facts.get('baseVersion') != '3.2.0':
        raise ValueError('启动验收只使用 3.2.0 新归档重装。')
    exe, data = install / 'Umi-OCR.exe', install / 'UmiOCR-data'
    if sha(exe) != facts['payload']['Umi-OCR.exe']['sha256']:
        raise ValueError('启动器已变更。')
    settings, presets = data / '.settings', data / '.pre_settings'
    port = 0
    if resume_fixture is not None:
        resume_fixture = resume_fixture.resolve(strict=True)
        resume_fixture.relative_to(ROOT / 'build/audit')
        earlier = json.loads(resume_fixture.read_text(encoding='utf-8'))
        saved = json.loads(presets.read_text(encoding='utf-8'))
        port = earlier['port']
        if (earlier.get('assemblySha256') != sha(receipt) or earlier.get('settingsScope') != 'reinstall-fixture-only'
                or not earlier['checks'].get('cleanExit') or saved['server_port'] != port
                or f'ocr.api={OLD}' not in settings.read_text(encoding='utf-8')):
            raise ValueError('只能原样复用已退出的同次测试配置；不修改现有设置。')
    elif settings.exists() or presets.exists():
        raise ValueError('不得覆盖已有设置；用未运行过 GUI 的重装。')
    with socket.socket() as port_socket:
        port_socket.bind(('127.0.0.1', port))
        port = port_socket.getsockname()[1]
    output.mkdir()
    temporary = output / 'tmp'
    temporary.mkdir()
    if resume_fixture is None:
        write(settings, f'[Global]\nwindow.startupInvisible=true\nserver.enable=true\nserver.host=127.0.0.1\nserver.port={port}\nocr.api={OLD}\n')
        write(presets, json.dumps({'i18n': 'zh_CN', 'opengl': 'd3d11', 'server_port': port,
                                   'last_pid': -1, 'last_ptime': -1}))
    path2 = output / '同一票据第二份.png'
    raw = image.read_bytes()
    with path2.open('xb') as file:
        file.write(raw)
    cli_output = output / 'cli-batch-result.txt'
    env = {**os.environ, 'TMP': str(temporary), 'TEMP': str(temporary), 'QML_DISABLE_DISK_CACHE': '1',
           'CUDA_CACHE_PATH': str(temporary), 'NO_PROXY': '127.0.0.1,localhost,::1'}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = f'http://127.0.0.1:{port}'

    def request(path, body=None, timeout=60):
        payload = None if body is None else json.dumps(body).encode('utf-8')
        message = urllib.request.Request(base + path, data=payload, headers={'Content-Type': 'application/json'})
        with opener.open(message, timeout=timeout) as reply:
            return reply.read(4 * 1024**2).decode('utf-8')

    def cli(*args):
        return subprocess.run([str(exe), *map(str, args)], cwd=install, env=env, timeout=90,
                              creationflags=subprocess.CREATE_NO_WINDOW, check=True)

    report = {'assemblySha256': sha(receipt), 'fixtureSha256': sha(image), 'port': port,
              'realPackagedExecutable': True, 'settingsScope': 'reinstall-fixture-only', 'checks': {}}
    checks = report['checks']
    with (output / 'app.log').open('x', encoding='utf-8') as log:
        process = subprocess.Popen([str(exe), '--force'], cwd=install, env=env, stdout=log,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 60
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f'界面启动过程中退出：{process.returncode}')
                try:
                    options = json.loads(request('/api/ocr/get_options', timeout=2))
                    if options.get('ocr.detModel', {}).get('default') == 'PP-OCRv6_medium':
                        break
                except (OSError, ValueError):
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError('本地 HTTP 未就绪或没有应用从旧 CPU 迁移的 WinML 后端。')
                time.sleep(.25)
            modules = request('/argv', ['--all_pages'])
            write(output / 'pages.txt', modules)
            opened, _, available = modules.partition('All page templates that can be opened:')
            if '\tScreenshotOCR\t' not in opened:
                index = next(line.split('\t', 1)[0] for line in available.splitlines() if '\tScreenshotOCR\t' in line)
                opened = request('/argv', ['--add_page', index])
                if '[Error]' in opened:
                    raise ValueError(opened)
            deadline = time.monotonic() + 8
            while True:
                page = request('/argv', ['--call_qml', 'ScreenshotOCR', '--func', 'getValueDict', '--thread'])
                try:
                    config = json.loads(page)
                    break
                except ValueError:
                    if time.monotonic() >= deadline:
                        raise ValueError('真实页面未返回配置：' + page[:300])
                    time.sleep(.2)
            checks['qmlPageLoaded'] = config.get('ocr.detModel') == 'PP-OCRv6_medium'
            listed = json.loads(request('/api/backends'))['data']
            checks['realBackendEnumeration'] = (PP in {row['backendId'] for row in listed['ocr']}
                                                and OLD not in {row['backendId'] for row in listed['ocr']})
            retired = json.loads(request('/api/ocr/get_options?backendId=' + OLD))
            checks['explicitOldBackendRejected'] = retired.get('code') == 804 and 'UNSUPPORTED_CAPABILITY' in retired['data']
            result = json.loads(request('/api/ocr', {'base64': base64.b64encode(raw).decode('ascii'),
                                       'options': {'data.format': 'dict', 'tbpu.parser': 'none'}}))
            blocks = result.get('data', [])
            checks['loopbackOcr'] = (result.get('code') == 100 and bool(blocks)
                                     and all({'text', 'box', 'score'} <= set(item) for item in blocks))
            cli('--path', image, path2, '--output', cli_output)
            text = cli_output.read_text(encoding='utf-8')
            checks['cliBatchTwoInputs'] = text.upper().count('INVOICE') >= 2 and '[Error]' not in text
        finally:
            if process.poll() is None:
                try:
                    cli('--quit')
                    checks['cleanExit'] = process.wait(timeout=45) == 0
                except (OSError, subprocess.SubprocessError):
                    checks['cleanExit'] = False
                    report['stillRunningPid'] = process.pid if process.poll() is None else None
            report['passed'] = len(checks) == 6 and all(checks.values())
            write(output / 'result.json', json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(report, ensure_ascii=False))
    return report['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('install', 'image', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--resume-fixture', type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.install, args.image.resolve(strict=True), args.output, resume_fixture=args.resume_fixture) else 2)
