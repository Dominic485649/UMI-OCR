"""从已封存的 MuPDF 开发快照实际编译 PyMuPDF，禁止从索引或旧 wheel 回退。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import sysconfig
import tarfile
import zipfile

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from pymupdf_source_build import (
    COMPILE_FORMAT, GIB, LOCK, NATIVE, RECIPE_FILES, RECIPE_FORMAT, ROOT, SOURCE_ARCHIVE, SOURCE_FORMAT,
    apply_windows_profile, bytes_binding, check_capacity, file_binding, locked, record, utc, write_new,
)
from runtime_archive_layout import canonical_relative, plain_path, read_json, sha256_file


def verify_inputs(work, audit, lock):
    inputs = read_json(plain_path(audit / 'build-inputs.json'))
    native = read_json(plain_path(audit / 'native-source.json'))
    lock_hash = sha256_file(LOCK)
    if (inputs['format'] != 'umi-pymupdf-build-inputs-v1' or native['format'] != SOURCE_FORMAT
            or inputs['lockSha256'] != lock_hash or native['lockSha256'] != lock_hash
            or native['repositories']['.'] != lock['mupdf']['revision']
            or native['sourceArchive'] != {'filename': SOURCE_ARCHIVE, **file_binding(work / SOURCE_ARCHIVE)}):
        raise ValueError('输入回执不绑定锁定源码和归档')
    sdk_package = plain_path(work / 'inputs' / lock['sdk']['filename'])
    with sdk_package.open('rb') as stream:
        sdk_sha512 = base64.b64encode(hashlib.file_digest(stream, 'sha512').digest()).decode('ascii')
    if (file_binding(sdk_package) != {k: inputs['sdk'][k] for k in ('bytes', 'sha256')}
            or sdk_sha512 != lock['sdk']['sha512Base64']):
        raise ValueError('SDK 原包与输入锁不符')
    with zipfile.ZipFile(sdk_package) as src:
        for name in ('python.exe', 'python313.dll', 'include/Python.h', 'libs/python313.lib', 'libs/python3.lib'):
            if file_binding(work / 'sdk' / name) != bytes_binding(src.read('tools/' + name)):
                raise ValueError('隔离 SDK 构建文件不符：' + name)
    wheels = []
    for row in lock['buildWheels']:
        p = plain_path(work / 'inputs' / row['filename'])
        if file_binding(p) != {k: row[k] for k in ('bytes', 'sha256')}:
            raise ValueError('构建工具 wheel 不匹配锁定输入：' + p.name)
        wheels.append(p)
    binding = plain_path(Path(inputs['pymupdfSource']['path']))
    if (not binding.is_relative_to(ROOT / 'build') or binding.name != lock['pymupdf']['filename']
            or file_binding(binding) != {k: lock['pymupdf'][k] for k in ('bytes', 'sha256')}):
        raise ValueError('PyMuPDF sdist 不匹配输入锁')
    with tarfile.open(binding, 'r|gz') as src:
        for item in src:
            if item.isdir():
                continue
            stem, relative = canonical_relative(item.name).split('/', 1)
            if not item.isfile() or stem != 'pymupdf-' + lock['pymupdf']['version']:
                raise ValueError('PyMuPDF sdist 中有未知源成员')
            with src.extractfile(item) as stream:
                expected = {'bytes': item.size, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}
            if file_binding(work / 'pymupdf' / relative) != expected:
                raise ValueError('PyMuPDF 构建源码与 sdist 不匹配：' + relative)
    return native, wheels


def scratch_size(root):
    """按普通文件向上取整估算本轮写入上界，不跟随源码链接。"""
    pending, total = [root], 0
    while pending:
        with os.scandir(pending.pop()) as children:
            for item in children:
                info = item.stat(follow_symlinks=False)
                if info.st_file_attributes & 0x400:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(item.path)
                elif stat.S_ISREG(info.st_mode):
                    total += (info.st_size + 4095) & ~4095
    return total


def run_logged(command, env, log):
    with plain_path(log).open('xb') as stream:
        return subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                              stderr=subprocess.STDOUT, check=False).returncode


def build(args):
    work, audit, vs = map(plain_path, (args.work, args.audit, args.vs_root))
    if (not work.is_relative_to(ROOT / 'build/tmp') or not audit.is_relative_to(ROOT / 'build/audit')
            or not re.fullmatch(r'[A-Za-z]:\\[\w.\\-]+', str(work), re.ASCII)
            or not re.fullmatch(r'14\.5\d\.\d+', args.msvc) or not re.fullmatch(r'10\.0\.\d+\.0', args.windows_sdk)):
        raise ValueError('只接受本项目短路径、独立审计路径和明确版本的 v145 编译环境')
    sdk = plain_path(work / 'sdk')
    lock = locked()
    if (sys.platform != 'win32' or sysconfig.get_platform() != 'win-amd64' or sys.prefix != str(sdk)
            or '.'.join(map(str, sys.version_info[:3])) != lock['pythonVersion']):
        raise ValueError('应由锁定的 CPython 3.13 x64 SDK 执行构建')
    check_capacity(work, args.capacity, 4 * GIB)
    native, wheels = verify_inputs(work, audit, lock)
    msbuild = plain_path(vs / 'MSBuild/Current/Bin/amd64/MSBuild.exe')
    compiler = plain_path(vs / 'VC/Tools/MSVC' / args.msvc / 'bin/Hostx64/x64')
    sdk_anchor = Path(os.environ['ProgramFiles(x86)']) / 'Windows Kits/10/Lib' / args.windows_sdk
    for p in (msbuild, compiler / 'cl.exe', compiler / 'link.exe', vs / 'VC/Auxiliary/Build/vcvars64.bat',
              sdk_anchor / 'um/x64/kernel32.lib', sdk_anchor / 'ucrt/x64/ucrt.lib',
              vs / 'MSBuild/Microsoft/VC/v180/Platforms/x64/PlatformToolsets/v145/Toolset.props'):
        if not plain_path(p).is_file():
            raise ValueError('Windows x64 构建工具缺少成员：' + str(p))
    for p in ('wheel', 'temp', 'msbuild-user', 'native/build', 'native/platform/win32/x64', 'pymupdf/src/build'):
        if plain_path(work / p).exists():
            raise FileExistsError('拒绝复用本应为新建的构建输出：' + p)
    for p in ('native-windows-patch.json', 'install-build-tools.log', 'toolchain-probe.log', 'wheel-command.json',
              'compile-wheel.log', 'compile-result.json', 'locked-inputs.json', 'wheel-build.json'):
        if plain_path(audit / p).exists():
            raise FileExistsError('不覆盖已有审计项：' + p)
    baseline_usage = scratch_size(work)
    baseline_free = shutil.disk_usage(work).free

    def sample(label):
        growth = scratch_size(work) - baseline_usage
        free = shutil.disk_usage(work).free
        if max(growth, baseline_free - free) >= 3 * GIB or free < 10 * GIB:
            raise OSError('本轮新增写入超出 3 GiB 构建预算：' + label)
        return {'phase': label, 'estimatedNewBytes': growth, 'driveFreeBytes': free}

    for name in ('wheel', 'temp', 'msbuild-user'):
        (work / name).mkdir()
    site = plain_path(sdk / 'Lib/site-packages')
    for name in ('pipcl', 'packaging', 'clang', 'swig'):
        if plain_path(site / name).exists():
            raise FileExistsError('SDK 已包含外部构建依赖：' + name)
    excluded = ('PYTHON', 'PYMUPDF', 'PIP_', 'UMI_MUPDF', 'SWIG', 'WDEV_', 'GIT_', 'VSCMD_')
    cleared = {'CL', '_CL_', 'LINK', '_LINK_', 'INCLUDE', 'LIB', 'LIBPATH', 'VSINSTALLDIR', 'VCINSTALLDIR',
               'VCTARGETSPATH', 'VCTOOLSVERSION', 'WINDOWSSDKVERSION', 'PLATFORM', 'DOTNET_CLI_HOME'}
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(excluded) and k.upper() not in cleared}
    system = Path(os.environ['SystemRoot'])
    git_exe = Path(shutil.which('git') or 'git')
    if not git_exe.is_absolute() or not git_exe.is_file():
        raise ValueError('未找到已用于 checkout 的 Git')
    swig = plain_path(site / 'swig/data/bin')
    env.update({
        'COMSPEC': str(system / 'System32/cmd.exe'),
        'PATH': os.pathsep.join(map(str, (sdk, swig, git_exe.parent, system / 'System32', system))),
        'TEMP': str(work / 'temp'), 'TMP': str(work / 'temp'), 'DOTNET_CLI_HOME': str(work / 'temp'),
        'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'VSCMD_SKIP_SENDTELEMETRY': '1',
        'MSBUILDDISABLENODEREUSE': '1', 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1',
        'PYTHONNOUSERSITE': '1', 'PIP_CONFIG_FILE': os.devnull, 'PIP_NO_INDEX': '1',
        'GIT_CEILING_DIRECTORIES': str(work), 'GIT_TERMINAL_PROMPT': '0',
        'WDEV_VS_YEAR': '2026', 'WDEV_VS_VERSION': args.msvc, 'UMI_MUPDF_VS_ROOT': str(vs),
        'UMI_MUPDF_MSBUILD': str(msbuild), 'UMI_MUPDF_MSVC': args.msvc, 'UMI_MUPDF_WINSDK': args.windows_sdk,
        'UMI_MUPDF_USER_PROPS': str(work / 'msbuild-user') + '/',
        'SWIG_LIB': str(site / 'swig/data/share/swig/4.3.1'),
        'PYMUPDF_SETUP_FLAVOUR': 'pb', 'PYMUPDF_SETUP_MUPDF_BUILD': '../native',
        'PYMUPDF_SETUP_MUPDF_TESSERACT': '1', 'PYMUPDF_SETUP_MUPDF_BUILD_TYPE': 'release',
        'PYMUPDF_SETUP_MUPDF_VS_UPGRADE': '0', 'PYMUPDF_SETUP_PY_LIMITED_API': '1',
        'PYMUPDF_SETUP_DEVENV': str(ROOT / 'build/windows/PyMuPDF-MSBuild.cmd'),
    })
    python = [str(sdk / 'python.exe'), '-I', '-B', '-X', 'utf8', '-u']
    pip = python + ['-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir']
    stage = pip + ['install', '--no-index', '--no-deps', '--no-compile', '--target', str(site), *map(str, wheels)]
    print('MU129_INSTALLING_LOCKED_BUILD_TOOLS', flush=True)
    if run_logged(stage, env, audit / 'install-build-tools.log'):
        raise RuntimeError('无法安装锁定的构建工具')
    if not (swig / 'swig.exe').is_file() or not (Path(env['SWIG_LIB']) / 'swig.swg').is_file():
        raise ValueError('锁定 SWIG 实际缺少 exe 或标准库')
    probe = (
        'import os; from pathlib import Path; from pipcl import wdev; from clang.cindex import Index; '
        'v=wdev.windows_vs(); print(v.description_ml()); Index.create(); '
        'assert Path(v.directory)==Path(os.environ["UMI_MUPDF_VS_ROOT"]); '
        'assert v.version==os.environ["UMI_MUPDF_MSVC"]; '
        'assert v.cpu.bits == 64; import subprocess; subprocess.run(["swig", "-version"], check=True)'
    )
    if run_logged(python + ['-c', probe], env, audit / 'toolchain-probe.log'):
        raise RuntimeError('隔离 SWIG、libclang 或实际 MSVC 选择未通过')
    apply_windows_profile(work, audit, native)
    checkpoints = [sample('before-native-compile')]
    write_new(audit / 'wheel-command.json', {
        'format': RECIPE_FORMAT, 'lockSha256': sha256_file(LOCK),
        'mupdfRevision': lock['mupdf']['revision'], 'python': lock['pythonVersion'],
        'compiler': file_binding(compiler / 'cl.exe'), 'linker': file_binding(compiler / 'link.exe'),
        'msbuild': file_binding(msbuild), 'msvcVersion': args.msvc, 'windowsSdkVersion': args.windows_sdk,
        'platformToolset': 'v145', 'configuration': 'ReleaseTofuCJKExt|x64', 'tesseract': True,
        'wheelCommand': ['pip', 'wheel', '--no-build-isolation', '--no-deps', '--no-index', '--wheel-dir', 'wheel', 'pymupdf'],
        'mupdfBuild': '../native', 'wheelFlavour': 'pb',
        'patchSha256': sha256_file(audit / 'native-windows-patch.json'),
        'recipeFiles': {p: sha256_file(ROOT / p) for p in RECIPE_FILES},
    })
    command = pip + ['wheel', '--no-build-isolation', '--no-deps', '--no-index', '--verbose',
                     '--wheel-dir', str(work / 'wheel'), str(work / 'pymupdf')]
    print('MU129_COMPILING_SOURCE_X64', flush=True)
    exit_code = run_logged(command, env, audit / 'compile-wheel.log')
    checkpoints.append(sample('after-native-compile'))
    if exit_code:
        raise RuntimeError(f'PyMuPDF 编译退出 {exit_code}；保留详细编译日志')
    candidates = list((work / 'wheel').glob('*.whl'))
    native_out = list((work / 'native/build').glob('shared-tesseract-release-TOFU_CJK_EXT-*-x64-py3.13'))
    if len(candidates) != 1 or len(native_out) != 1:
        raise ValueError('编译没有生成唯一的本地 wheel 和原生构建目录')
    outputs = {n: native_out[0] / n.split('/')[-1] for n in NATIVE}
    outputs['pymupdf/_extra.pyd'] = work / 'pymupdf/src/build/_extra.pyd'
    write_new(audit / 'compile-result.json', {
        'format': COMPILE_FORMAT, 'status': 'PASS', 'wheel': {'filename': candidates[0].name, **file_binding(candidates[0])},
        'recipeSha256': sha256_file(audit / 'wheel-command.json'), 'logSha256': sha256_file(audit / 'compile-wheel.log'),
        'nativeOutputs': {n: {**file_binding(p), 'path': p.relative_to(work).as_posix()} for n, p in outputs.items()},
        'capacitySamples': checkpoints, 'utc': utc(),
    })
    record(work, audit, candidates[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('work', 'audit', 'capacity', 'vs-root'):
        parser.add_argument('--' + name, required=True, type=Path)
    for name in ('msvc', 'windows-sdk'):
        parser.add_argument('--' + name, required=True)
    build(parser.parse_args())


if __name__ == '__main__':
    main()
