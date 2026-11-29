"""从锁定微软 NuGet 展开 Windows x64 SDK，保留原始许可及摘要。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile


ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / 'build/winml-runtime-windows-x64.lock.json'
PREFIXES = ('include/', 'lib/native/x64/', 'runtimes/win-x64/native/', 'build/cmake/')
DOCUMENTS = frozenset({'license.txt', 'ThirdPartyNotices.txt', 'Microsoft.Windows.AI.MachineLearning.nuspec'})
MAX_EXPANDED = 64 * 1024**2


def plain(path):
    path = path.absolute()
    if '..' in path.parts or str(path).startswith('\\\\'):
        raise ValueError(f'工作路径越界：{path}')
    for part in reversed((path, *path.parents)):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError(f'拒绝链接或 junction：{part}')
    return path


def prepare(package, destination):
    lock = json.loads(LOCK.read_text(encoding='utf-8'))
    if lock.get('format') != 'umi-winml-runtime-v1' or lock.get('architecture') != 'x86_64':
        raise ValueError('Windows ML 包锁格式或架构不符')
    package, destination = plain(package), plain(destination)
    destination.relative_to(ROOT / 'build' / 'staging')
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError('SDK 只允许解入项目中全新的暂存子目录')
    if shutil.disk_usage(destination.parent).free < 10 * 1024**3 + MAX_EXPANDED:
        raise RuntimeError('Windows ML 无法留出磁盘保留空间')
    if package.stat().st_size != lock['archiveBytes']:
        raise ValueError('WinML NuGet 大小不匹配')
    with package.open('rb') as raw:
        d256, d512 = hashlib.sha256(), hashlib.sha512()
        for chunk in iter(lambda: raw.read(1024**2), b''):
            d256.update(chunk)
            d512.update(chunk)
        if d256.hexdigest() != lock['archiveSha256'] or d512.digest() != base64.b64decode(lock['archiveSha512Base64'], validate=True):
            raise ValueError('WinML NuGet 摘要不匹配')
        raw.seek(0)
        with zipfile.ZipFile(raw) as archive:
            paths, seen, total = [], set(), 0
            for info in archive.infolist():
                name = info.filename
                if info.is_dir() or name not in DOCUMENTS and not name.startswith(PREFIXES):
                    continue
                member = PurePosixPath(name)
                mode = stat.S_IFMT(info.external_attr >> 16)
                if (member.is_absolute() or member.as_posix() != name or '..' in member.parts
                        or any(c in name for c in ('\\', ':')) or mode not in (0, stat.S_IFREG)
                        or name.casefold() in seen or info.file_size <= 0):
                    raise ValueError(f'无效 SDK 成员：{name}')
                seen.add(name.casefold())
                total += info.file_size
                if total > MAX_EXPANDED:
                    raise ValueError('SDK 解包超出预算')
                paths.append((info, member))
            required = set(lock['requiredRuntimePaths']) | DOCUMENTS | {
                'build/cmake/microsoft.windows.ai.machinelearning-config.cmake',
                'include/winml/onnxruntime_cxx_api.h', 'include/winml/dml_provider_factory.h',
                'lib/native/x64/onnxruntime.lib',
            }
            if not required <= {m.as_posix() for _, m in paths}:
                raise ValueError('WinML SDK 缺少 x64 运行库、声明、许可或 CMake 输入')
            destination.mkdir()
            files = {}
            for info, relative in paths:
                path = destination.joinpath(*relative.parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                checksum = hashlib.sha256()
                with archive.open(info) as stream, path.open('xb') as out:
                    for chunk in iter(lambda: stream.read(1024**2), b''):
                        checksum.update(chunk)
                        out.write(chunk)
                if path.stat().st_size != info.file_size:
                    raise ValueError(f'SDK 成员长度不匹配：{relative}')
                files[relative.as_posix()] = {'bytes': info.file_size, 'sha256': checksum.hexdigest()}
    receipt = {'format': 'umi-winml-sdk-projection-v1', 'packageSha256': lock['archiveSha256'],
               'version': lock['version'], 'architecture': lock['architecture'], 'files': files}
    with (destination / 'receipt.json').open('x', encoding='utf-8') as out:
        json.dump(receipt, out, indent=2)
        out.write('\n')
    print(f'Windows ML {lock["version"]} x64：{len(files)} 个文件，{total} 字节。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.package, args.output)
