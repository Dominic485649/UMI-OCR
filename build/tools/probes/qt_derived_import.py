"""Exercise the derived bindings' real ABI and record actual Windows DLL providers.
No desktop capture, HDR/mixed-display test or sandbox disabling is performed.
"""
import argparse
from datetime import datetime, timezone
import ctypes
from ctypes import wintypes
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import sys


def loaded_modules():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    process = kernel.GetCurrentProcess()
    array = (wintypes.HMODULE * 4096)()
    needed = wintypes.DWORD()
    psapi.EnumProcessModulesEx.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.DWORD)
    psapi.GetModuleFileNameExW.argtypes = (wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
    if not psapi.EnumProcessModulesEx(process, array, ctypes.sizeof(array), ctypes.byref(needed), 3):
        raise ctypes.WinError(ctypes.get_last_error())
    if needed.value > ctypes.sizeof(array):
        raise ValueError('Loaded module budget exceeded')
    result = []
    for entry in array[:needed.value // ctypes.sizeof(wintypes.HMODULE)]:
        name = ctypes.create_unicode_buffer(32768)
        length = psapi.GetModuleFileNameExW(process, entry, name, len(name))
        if not length or length == len(name):
            raise ctypes.WinError(ctypes.get_last_error())
        result.append(Path(name.value))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-packages', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--crt-record', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not sys.flags.isolated or sys.flags.optimize or sys.platform != 'win32':
        raise ValueError('Use isolated Windows Python without assertion-disabling optimization')
    tools = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('_derived_qt_probe_bundle', tools / 'project_derived_qt.py')
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    site, output = map(Q.L.plain_path, (args.site_packages, args.output))
    if not output.is_relative_to(tools.parent / 'audit') or not output.parent.is_dir():
        raise ValueError('Use a new project audit directory')
    output.mkdir(exist_ok=False)
    report = {'status': 'RUNNING', 'startedUtc': datetime.now(timezone.utc).isoformat(),
              'producerSha256': Q.L.sha256_file(Path(__file__)), 'python': sys.version,
              'scope': 'All 12 imports, QObject ownership/signals, QImage buffer/NumPy and Qt relocation paths; not the rich-preview test.',
              'captureHdrMixedDisplay': 'NOT_RUN', 'publicReleaseAllowed': False}
    try:
        with Q.verified_bundle(args.bundle, args.lock, tools.parent / 'qt-runtime-whitelist.json') as (_, lock, payload, runtime):
            expected = {name.removeprefix('site-packages/'): entry for name, entry in payload['files'].items() if name.startswith('site-packages/')}
            for name, entry in expected.items():
                path = Q.L.plain_path(site / name)
                Q.require(path.is_file() and path.stat().st_size == entry['bytes'] and Q.L.sha256_file(path) == entry['sha256'], 'Probe target differs from bundle: ' + name)
            report['bundleSha256'] = lock['archive']['sha256']
            report['lockSha256'] = Q.L.sha256_file(args.lock)
            version = lock['derivedVersion']
            Q.require(Q.L.sha256_file(args.crt_record) == lock['inputRecords']['crt'], 'CRT receipt differs from the bundle input')
        crt = Q.file_json(args.crt_record)
        Q.require(crt['status'] == 'OFFICIAL_TERMS_AND_RELEASE_CRT_BOUND_ENTITLEMENT_NOT_ASSERTED', 'Successful CRT provenance required')
        assert sys.version_info[:3] == (3, 13, 16)
        if os.environ.get('QTWEBENGINE_DISABLE_SANDBOX') or '--no-sandbox' in os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', ''):
            raise ValueError('Cannot accept a sandbox-disabled environment')
        for key in ('QT_PLUGIN_PATH', 'QML2_IMPORT_PATH', 'QML_IMPORT_PATH', 'QTWEBENGINEPROCESS_PATH', 'QTWEBENGINE_RESOURCES_PATH', 'QTWEBENGINE_LOCALES_PATH'):
            os.environ.pop(key, None)
        os.environ['PATH'] = os.pathsep.join([str(site / 'PySide6'), str(site / 'shiboken6'), str(Path(sys.executable).parent),
                                            str(Path(os.environ['SystemRoot']) / 'System32'), os.environ['SystemRoot']])
        os.environ['QML_DISABLE_DISK_CACHE'] = '1'
        handles = [os.add_dll_directory(str(site / name)) for name in ('PySide6', 'shiboken6')]
        sys.path.insert(0, str(site))
        import PySide6
        import shiboken6
        from shiboken6 import Shiboken
        from PySide6 import QtCore
        assert PySide6.__version__ == shiboken6.__version__ == version
        assert QtCore.qVersion() == '6.11.2'
        QtCore.QCoreApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
        imported = {}
        for extension in runtime['pythonExtensions']:
            module = importlib.import_module('PySide6.' + extension.removesuffix('.pyd'))
            path = Path(module.__file__).resolve()
            assert path == (site / 'PySide6' / extension).resolve(), path
            imported[extension] = {'path': str(path), 'sha256': Q.L.sha256_file(path)}
        for distribution in Q.DISTRIBUTIONS:
            actual = importlib.metadata.distribution(distribution)
            assert actual.version == version and Path(actual.locate_file('')).resolve() == site
        from PySide6 import QtGui, QtQuick, QtQuickControls2, QtWidgets, QtWebEngineQuick
        QtQuick.QQuickWindow.setGraphicsApi(QtQuick.QSGRendererInterface.GraphicsApi.Direct3D11)
        QtQuickControls2.QQuickStyle.setStyle('Basic')
        QtWebEngineQuick.QtWebEngineQuick.initialize()
        app = QtWidgets.QApplication(['derived-qt-abi-probe'])
        app.setQuitOnLastWindowClosed(False)
        class SignalProbe(QtCore.QObject):
            changed = QtCore.Signal(int)
        obj = SignalProbe()
        seen = []
        obj.changed.connect(seen.append)
        obj.changed.emit(42)
        assert seen == [42]
        pointer = Shiboken.getCppPointer(obj)[0]
        assert pointer and Shiboken.wrapInstance(pointer, QtCore.QObject) is obj
        assert Shiboken.isValid(obj)
        Shiboken.delete(obj)
        assert not Shiboken.isValid(obj)
        image = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888)
        image.fill(QtGui.QColor(255, 255, 255))
        import numpy as np
        assert np.__version__ == '2.3.5'
        array = np.frombuffer(image.bits(), dtype=np.uint8).reshape(2, 2, 4)
        array[0, 0] = [17, 34, 51, 255]
        assert image.pixelColor(0, 0).getRgb() == (17, 34, 51, 255)
        locations = {}
        for label, member, relative in [('plugins', 'PluginsPath', 'plugins'), ('qml', 'QmlImportsPath', 'qml'),
                                         ('helper', 'LibraryExecutablesPath', ''), ('translations', 'TranslationsPath', 'translations')]:
            path = Path(QtCore.QLibraryInfo.path(getattr(QtCore.QLibraryInfo.LibraryPath, member))).resolve()
            assert path == (site / 'PySide6' / relative).resolve(), (label, path)
            locations[label] = str(path)
        app.processEvents()
        providers = []
        crt_hashes = {entry['name'].casefold(): entry['sha256'] for entry in crt['crtFiles']}
        qt_native_names = {Path(name).name.casefold() for name in expected if Path(name).suffix.casefold() in {'.dll', '.pyd'}}
        for path in loaded_modules():
            name = path.name.casefold()
            if name in crt_hashes:
                assert Q.L.sha256_file(path) == crt_hashes[name], ('Different loaded CRT bytes', str(path))
                providers.append({'path': str(path), 'sha256': crt_hashes[name], 'kind': 'bound-Microsoft-CRT'})
            elif name in qt_native_names or name.startswith(('qt5', 'qt6', 'pyside6', 'shiboken6')):
                assert path.resolve().is_relative_to(site), ('External Qt/binding/plugin DLL', str(path))
                relative = path.resolve().relative_to(site).as_posix()
                assert relative in expected and Q.L.sha256_file(path) == expected[relative]['sha256'], ('Unpinned loaded provider', relative)
                providers.append({'path': str(path), 'sha256': Q.L.sha256_file(path), 'kind': 'derived-Qt-binding'})
        assert sum(item['kind'] == 'derived-Qt-binding' for item in providers) >= 10
        report.update(status='DERIVED_QT_ABI_IMPORT_PASS', derivedVersion=version, numpyVersion=np.__version__,
                      imports=imported, relocatedQtPaths=locations, nativeProviders=providers,
                      tested=['12 exact binding modules', 'all four derived metadata versions', 'QObject signal and native ownership',
                              'QImage writable buffer with NumPy 2.3.5', 'Qt plugin/QML/helper/translation paths', 'actual loaded Qt/CRT provider hashes'])
        app.quit()
        del handles
    except Exception as exc:
        report.update(status='FAILED', error=type(exc).__name__ + ': ' + str(exc))
        raise
    finally:
        report['finishedUtc'] = datetime.now(timezone.utc).isoformat()
        with (output / 'result.json').open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        print(json.dumps({key: value for key, value in report.items() if key not in {'imports', 'nativeProviders'}}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
