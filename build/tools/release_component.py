"""Seal independently installable portable components from a clean staging tree."""
from pathlib import Path
import sys
import json
import tarfile
import subprocess
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'UmiOCR-data'))
import updater as u

BASE = ROOT/'build/staging/321/host'
PLUGINS = ROOT.with_name("Umi-OCR-Plugin")


def manifest(c):
    parent = BASE/u.prefix(c)
    ver = (BASE/'VERSION').read_text() if c=='host' else u.read(parent/'umi-plugin.json')['version']
    files={}
    for path in sorted(parent.rglob('*')):
        rel=path.relative_to(BASE).as_posix()
        if path.is_file() and u.owns(c,rel) and rel!=u.receipt(c) and "__pycache__" not in path.parts:
            files[rel]=u.facts(u.safe(BASE,rel))
    spec=dict(component=c,version=ver,platform="win_amd64",abi=u.ABI,api=[2,11],files=files)
    spec['provides' if c=='host' else 'requires']={'numpy':2,'opencv':5,'pillow':13,'spline36':1}
    if c=='host':
        spec['provides']['split_gpu']=1
        spec['provides']['jpegli']=1
    elif c=='paddlevl':
        spec['requires']['split_gpu']=1
        spec['requires']['jpegli']=1
        spec['gpu']={}
    return spec


def licenses(c,output,files):
    root=ROOT if c=='host' else PLUGINS
    with tarfile.open(output/'licenses.tar','w') as tar:
        for name in ['COPYING','LICENSE','SOURCE-CODE.md']:
            tar.add(root/name,name)
        for name in files:
            p = Path(name)
            if any(w in p.name.lower() for w in ('copying','license','notice','copyright')) or 'licenses' in name.lower().split('/'):
                tar.add(BASE/name,name)
        if c=='host':
            for p in (ROOT/'LICENSES/markdown-preview').glob('*/LICENSE'):
                tar.add(p,'preview/'+p.parent.name+'/LICENSE')
        else:
            tar.add(PLUGINS/'notices','notices')
            if c=='paddlevl':
                tar.add(PLUGINS/u.IDS[c]/'doc_core/UPSTREAM.json','PaddleX.json')


def release(c,output=None):
    spec=manifest(c)
    folder = (output or ROOT/'release')/('v'+spec['version'])
    if c != 'host':
        folder /= c
    folder.mkdir(parents=True,exist_ok=True)
    stem={"host":"Umi-OCR","ppocr":"Umi-OCR-Plugin_PPOCR","paddlevl":"Umi-OCR-Plugin_PaddleVL"}[c]
    stem+=f"_v{spec['version']}_Windows_x64"
    def archive(suffix,names):
        dest=folder/(stem+suffix+".tar.xz")
        with tempfile.TemporaryDirectory(dir=BASE.parent) as tmp:
            plain=Path(tmp)/"payload.tar"
            with tarfile.open(plain,"w",dereference=True) as tar:
                for name in names:
                    if suffix=="_gpu":
                        # Stable bytes let an offline archive survive plugin-only releases.
                        info=tarfile.TarInfo(name)
                        info.size=files[name]['bytes']
                        with (BASE/name).open('rb') as stream:
                            tar.addfile(info,stream)
                    else:
                        tar.add(BASE/name,name,recursive=False)
            packed=plain.with_suffix(".xz")
            subprocess.run(["7z","a","-txz","-mx=5","-mmt=6",str(packed),str(plain)],check=True,stdout=subprocess.DEVNULL)
            packed.replace(dest)
        return dict(name=dest.name,**u.facts(dest))
    files=spec["files"]
    gpu=u.gpu_files(spec)
    if c=='paddlevl':
        assert u.prefix(c)+'resources/llama.cpp/llama-server.exe' in gpu
        spec['gpu']=archive("_gpu",gpu)
    u.save(BASE/u.receipt(c),spec)
    names=[u.receipt(c),*(p for p in files if p not in gpu)]
    spec["receipt"]=u.facts(BASE/u.receipt(c))
    spec["install"]=spec["update"]=archive("",names)
    spec["models"]={}
    licenses(c,folder,files)
    u.save(folder/"release.json",spec)
    checks=[spec["install"]]
    if gpu:
        checks.append(spec["gpu"])
    checks.extend(dict(name=p,**u.facts(folder/p)) for p in ["licenses.tar","release.json"])
    if (folder/"RELEASE_NOTES.md").exists():
        checks.append(dict(name="RELEASE_NOTES.md",**u.facts(folder/"RELEASE_NOTES.md")))
    (folder/"SHA256SUMS.txt").write_text("\n".join(sorted({x["sha256"]+"  "+x["name"] for x in checks}))+"\n")
    print(c,len(files),sum(row['bytes'] for row in files.values()),spec["install"],spec["update"])


if __name__=="__main__":
    for c in sys.argv[1:]:
        release(c)
