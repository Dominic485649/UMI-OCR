"""Stage Windows x64 from locked wheels, embedded Python and native launcher inputs."""
from pathlib import Path
import json
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / 'build/staging/321'
BASE = STAGE / 'host'
DATA = BASE / 'UmiOCR-data'
SITE = DATA / 'site-packages'
WHEELS = STAGE / 'wheels'
sys.path.insert(0, str(STAGE / 'tools'))


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def qt_files():
    import pefile
    qt = WHEELS / 'PySide6'
    names = set((ROOT / 'build/qt-portable.txt').read_text().splitlines())
    queue = [p for p in qt.rglob('*') if p.is_file() and
             (p.relative_to(qt).as_posix() in names or 'webview' in str(p).lower()
              and 'webengine' not in str(p).lower() and p.suffix not in ('.pyi', '.h', '.lib'))]
    seen = set()
    while queue:
        p = queue.pop()
        if p in seen:
            continue
        seen.add(p)
        copy(p, SITE / p.relative_to(WHEELS))
        if p.suffix not in ('.pyd', '.dll'):
            continue
        with pefile.PE(str(p), fast_load=True) as pe:
            pe.parse_data_directories(directories=[1])
            for entry in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
                dep = qt / entry.dll.decode()
                if dep.exists() and dep not in seen:
                    queue.append(dep)


def source():
    src = ROOT / 'UmiOCR-data'
    # Refresh builds must also pick up the newly required extension.
    copy(WHEELS/'imagecodecs/_jpegli.pyd', SITE/'imagecodecs/_jpegli.pyd')
    for name in ['py_src','qt_res','i18n']:
        shutil.copytree(src/name, DATA/name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.ts'))
    for file in src.iterdir():
        if file.suffix in ('.py','.txt') or file.name == 'about.json':
            copy(file,DATA/file.name)
    v = json.loads((src/'about.json').read_text('utf8'))['version']
    (BASE/'VERSION').write_text('.'.join(str(v[k]) for k in ('major','minor','patch')))
    copy(ROOT/'build/legacy-320.json.gz',DATA/'legacy-320.json.gz')
    copy(STAGE/'launcher/Release/Umi-OCR.exe',BASE/'Umi-OCR.exe')
    copy(STAGE/'zlib/UmiSpline.dll',DATA/'native/UmiSpline.dll')
    copy(STAGE/'zimg-release-3.0.6/COPYING',DATA/'native/zimg-COPYING')
    for name in ('COPYING','LICENSE'):
        copy(ROOT/name,BASE/name)


def stage():
    SITE.mkdir(parents=True)
    with zipfile.ZipFile(STAGE/'python.zip') as z:
        z.extractall(DATA/'runtime')
    (DATA/'runtime/python315._pth').write_text('python315.zip\n.\n..\n../site-packages\n')
    name = 'UmiOCR-data/native/UmiOCR-HdrCapture.dll'
    copy(STAGE/'inputs'/name, BASE/name)
    for p in WHEELS.rglob('*'):
        if not p.is_file():
            continue
        rel = p.relative_to(WHEELS)
        name = rel.parts[0].lower()
        if name.startswith(('shapely','bs4','beautifulsoup','soupsieve','pyside6_pdf','pyside6_webengine')) or name in ('pyside6','bin','scripts'):
            continue
        if {'tests','test','include','__pycache__'}.intersection(rel.parts) or p.suffix in ('.pyi','.lib','.h','.pdb','.pyc'):
            continue
        if name=='imagecodecs' and p.suffix=='.pyd' and not p.name.startswith(('_shared','_jpegxl','_jpegxr')):
            continue
        if name=='cv2' and 'ffmpeg' in p.name:
            continue
        copy(p,SITE/rel)
    qt_files()
    source()


if __name__ == '__main__':
    source() if '--refresh' in sys.argv else stage()
