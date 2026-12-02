"""Portable release format and out-of-process Windows update transaction."""
import ctypes
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from urllib.parse import urlsplit

HOST = "Dominic485649/UMI-OCR"
PLUGINS = HOST + "_plugins"
IDS = {"host": "", "ppocr": "win32_PaddleOCRv6_WinML", "paddlevl": "win32_PaddleOCRVL_1_6"}
TAGS = {"host": "v", "ppocr": "ppocr-v", "paddlevl": "paddlevl-v"}
ABI = "cp315-win_amd64"
MAX = 4 << 30
WORK = ".umi-update"


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def save(path, value):
    tmp = path.with_suffix(".writing")
    with tmp.open("w",encoding="utf8") as stream:
        json.dump(value,stream,ensure_ascii=False,separators=(",",":"))
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def facts(path):
    with path.open("rb") as f:
        return {"bytes":os.fstat(f.fileno()).st_size,"sha256":hashlib.file_digest(f,"sha256").hexdigest()}


def due(last, now):
    return last is None or now-last > 21600


def version(text):
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}",text, re.ASCII):
        raise ValueError("版本格式错误")
    return tuple(map(int,text.split(".")))


def prefix(component):
    return "UmiOCR-data/plugins/"+IDS[component]+"/" if IDS[component] else ""


def receipt(component):
    return prefix(component)+"component.json"


def gpu_files(spec):
    if spec["component"] != "paddlevl" or "gpu" not in spec:
        return {}
    folder = prefix("paddlevl")+"resources/llama.cpp/"
    return {k:v for k,v in spec["files"].items() if k.startswith(folder)}


def safe(root, name):
    for part in name.split("/"):
        if (not part or part.endswith((" ",".")) or re.search(r'[<>:"\\|?*\x00-\x1f]',part)
                or os.path.isreserved(part)):
            raise ValueError("非法路径 "+name)
    p = root/name
    if p.resolve() != p.absolute() or any(x.is_symlink() or x.is_junction() for x in (p,*p.parents)):
        raise ValueError("路径包含链接 "+name)
    return p


def owns(c, name):
    if c!="host":
        if not name.startswith(prefix(c)):
            return False
        part = name[len(prefix(c)):].split("/")[0].lower()
        return part in ("models","runtime","resources","vendor","vision","doc_core") or (
            "/" not in name[len(prefix(c)):] and part.endswith((".py",".qml",".json",".csv")))
    if name.startswith("UmiOCR-data/"):
        return name.split("/")[1] in ("py_src","qt_res","i18n","native","runtime","site-packages",
            "about.json","umi_resize.py","main.py","updater.py","shared_runtime_bootstrap.py","runtime_archive_bootstrap.py",
            "Help 帮助.txt","legacy-320.json.gz","libraries.json")
    return name in ("Umi-OCR.exe","LICENSE","COPYING","VERSION","component.json","SOURCE.txt")


def installed(root):
    result = {}
    for c in IDS:
        p = root/receipt(c)
        if p.exists():
            result[c] = read(p)
        elif c=="host" or (root/prefix(c)/"umi-plugin.json").exists():
            v = (root/"VERSION").read_text().strip() if c=="host" else read(root/prefix(c)/"umi-plugin.json")["version"]
            if v!="3.2.0":
                raise ValueError(f"{c} 缺少组件清单，请使用独立安装目录")
            result[c] = {"version":v,"abi":"cp313-win_amd64","api":[2,10]}
    return result


def compatible(host, plugin):
    return (host["abi"]==plugin["abi"] and plugin["api"]<=host["api"]<[3,0]
            and all(host.get("provides",{}).get(k)==v for k,v in plugin.get("requires",{}).items()))


def validate_combo(current, selected):
    combined = current | selected
    for c,spec in combined.items():
        if c!="host" and not compatible(combined["host"],spec):
            raise ValueError(f"请同时选择兼容的本体与 {c}，无法混用 Python ABI 或运行库")


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if u.scheme!="https" or u.netloc not in ("github.com","api.github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"):
            raise ValueError("非 GitHub 下载来源")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url):
    return urllib.request.build_opener(Redirect()).open(url,timeout=25)


def release_url(c,v):
    return f"https://github.com/{HOST if c=='host' else PLUGINS}/releases/download/{TAGS[c]}{v}/"


def discover(root, target=None):
    current = installed(root)
    candidates, errors = {}, []
    for repo in (HOST, PLUGINS):
        if target and repo != (HOST if target=="host" else PLUGINS):
            continue
        try:
            tags = []
            page = 1
            while True:
                with fetch(f"https://api.github.com/repos/{repo}/releases?per_page=100&page={page}") as f:
                    rows=json.loads(f.read(24<<20))
                for row in rows:
                    if not row["draft"] and not row["prerelease"]:
                        tags.append(row["tag_name"])
                if len(rows)<100:
                    break
                page+=1
            for c in (["host"] if repo==HOST else ["ppocr","paddlevl"]):
                valid = [t[len(TAGS[c]):] for t in tags if re.fullmatch(TAGS[c]+r"\d+\.\d+\.\d+",t)]
                candidates[c] = sorted(valid,key=version,reverse=True)
        except Exception as exc:
            errors.append(str(exc))

    cache = {}
    def newer(c):
        if target and c!=target:
            return
        for v in candidates.get(c, ()):
            if c in current and version(v) <= version(current[c]["version"]):
                break
            key = (c,v)
            if key not in cache:
                cache[key] = None
                try:
                    with fetch(release_url(c,v)+"release.json") as f:
                        spec=json.loads(f.read(16<<20))
                    if (spec["component"],spec["version"],spec["platform"]) == (c,v,"win_amd64"):
                        cache[key] = spec
                except Exception as exc:
                    errors.append(f"{c} {v}: {exc}")
            if cache[key]:
                yield cache[key]

    from itertools import chain
    for host in chain(newer("host"), [current["host"]]):
        results = {} if host is current["host"] else {"host":host}
        for c in ("ppocr","paddlevl"):
            candidate = next((s for s in newer(c) if compatible(host,s)), None)
            if candidate:
                results[c] = candidate
            elif c in current and not compatible(host,current[c]):
                break
        else:
            return results,errors
    return {}, errors + ["没有兼容的组件组合"]


def download(work,c,spec,asset,progress):
    name=asset["name"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+",name) or not 0<asset["bytes"]<=MAX:
        raise ValueError("附件格式或大小异常")
    dest=safe(work,name)
    last=time.monotonic()
    with fetch(release_url(c,spec["version"])+name) as src, dest.open("xb") as out:
        while chunk:=src.read(1<<20):
            if out.tell()+len(chunk)>asset["bytes"]:
                raise ValueError(name)
            out.write(chunk)
            if time.monotonic()-last >= .5:
                progress(f"正在下载 {c}   {out.tell()/2**20:.1f} / {asset['bytes']/2**20:.1f} MiB")
                last=time.monotonic()
    return dest


def unpack(archive,asset,dest,files):
    if facts(archive)!={k:asset[k] for k in ("bytes","sha256")}:
        raise ValueError("下载摘要不符")
    remaining=set(files)
    with tarfile.open(archive,"r|xz") as tar:
        for m in tar:
            if not m.isfile() or m.name not in remaining or files[m.name]["bytes"]!=m.size:
                raise ValueError("归档与清单不符 "+m.name)
            p=safe(dest,m.name)
            p.parent.mkdir(parents=True,exist_ok=True)
            with tar.extractfile(m) as src,p.open("xb") as out:
                shutil.copyfileobj(src,out)
            remaining.remove(m.name)
    if remaining:
        raise ValueError("归档不完整")


def stage(root,selected,source=None,*,offline=None,gpu_only=False,progress=lambda message: None):
    current=installed(root)
    if gpu_only and (selected != {"paddlevl":current.get("paddlevl")} or not gpu_files(selected["paddlevl"])):
        raise ValueError("请先安装支持独立运行库的 PaddleOCR-VL")
    validate_combo(current,selected)
    work=safe(root,WORK)
    if work.exists() and not (work/"journal.json").exists() and (work/"owner").is_file():
        import psutil
        if (work/"done").exists() or not psutil.pid_exists(int((work/"owner").read_text())):
            with (work/"lock").open("a+b") as lock:
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                if (work/"journal.json").exists():
                    raise ValueError("请先恢复上一次更新")
            shutil.rmtree(work)
    work.mkdir()
    (work/"owner").write_text(str(os.getpid()))
    try:
        incoming=work/"new"
        incoming.mkdir()
        changes={}
        legacy={}
        if any("files" not in row for row in current.values()):
            legacy=json.loads(gzip.decompress(Path(__file__).with_name("legacy-320.json.gz").read_bytes()))
        for c,spec in selected.items():
            if spec["component"]!=c or spec["platform"]!="win_amd64":
                raise ValueError(c)
            version(spec["version"])
            if c in current and version(spec["version"]) < version(current[c]["version"]):
                raise ValueError("不能安装更早版本 "+c)
            old=current.get(c,{}).get("files",legacy.get(c,{}) if c in current else {})
            gpu=gpu_files(spec)
            files=gpu if gpu_only else spec["files"]
            names=set()
            for name,row in files.items():
                safe(root,name)
                if (not owns(c,name) or name.casefold() in names or name==receipt(c)
                        or not 0<=row["bytes"]<=MAX or not re.fullmatch("[0-9a-f]{64}",row["sha256"])):
                    raise ValueError(name)
                names.add(name.casefold())
            size=sum(v["bytes"] for v in files.values())
            if size>MAX or shutil.disk_usage(work).free < size*3+(128<<20):
                raise ValueError("暂存空间不足或包体超限")
            folded={k.casefold():v for k,v in old.items()}
            missing={}
            for name,row in files.items():
                dest=safe(root,name)
                before=facts(dest) if dest.exists() else None
                if before==row:
                    continue
                if before and before!=folded.get(name.casefold()) and not (name in gpu and name in old):
                    raise ValueError("本地文件已修改，请先移出以保留原件 "+name)
                changes[name]=[before,row]
                missing[name]=row
            for name,row in (() if gpu_only else old.items()):
                retired = c == "host" and name == "Migrate.cmd"
                if name.casefold() in names or name.startswith(prefix(c)+"models/") or not (owns(c,name) or retired or name in legacy.get(c,{})):
                    continue
                p=safe(root,name)
                if p.is_file() and facts(p)==row:
                    changes[name]=[row,None]
            if source is None:
                def obtain(asset,rows):
                    if offline is None:
                        progress(f"下载 {asset['name']}（{asset['bytes']/2**20:.1f} MiB）")
                        archive=download(work,c,spec,asset,progress)
                    else:
                        archive=offline if gpu_only else safe(offline,asset["name"])
                    progress("正在校验 "+asset["name"])
                    unpack(archive,asset,incoming,rows)
                weights=spec.get("models",{})
                if not gpu_only:
                    app={k:v for k,v in files.items() if k not in weights and k not in gpu}
                    app[receipt(c)]=spec["receipt"]
                    obtain(spec["update"],app)
                if missing.keys() & gpu.keys():
                    obtain(spec["gpu"],gpu)
                elif gpu_only:
                    shutil.rmtree(work)
                    return None
                if gpu_only:
                    continue
                for k in missing.keys() & weights.keys():
                    obtain(weights[k],{k:files[k]})
            else:
                for name in [*missing,receipt(c)]:
                    dst=safe(incoming,name)
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(safe(source,name),dst)
            r=receipt(c)
            if source is None and facts(incoming/r)!=spec["receipt"]:
                raise ValueError("组件清单摘要不匹配")
            meta=read(incoming/r)
            if any(spec[k]!=meta[k] for k in meta) or meta["files"]!=files or spec.get("gpu")!=meta.get("gpu"):
                raise ValueError("组件清单不匹配")
            changes[r]=[facts(root/r) if (root/r).exists() else None,facts(incoming/r)]
        for name in list(changes):
            if name.endswith(".py"):
                parent = root/Path(name).parent/"__pycache__"
                for cache in parent.glob(Path(name).stem+".cpython-*.pyc"):
                    key = cache.relative_to(root).as_posix()
                    changes[key] = [facts(safe(root,key)),None]
        if "Umi-OCR.exe" in changes:
            changes={"Umi-OCR.exe":changes["Umi-OCR.exe"], **changes}
        for name,(_,after) in changes.items():
            if after and facts(incoming/name)!=after:
                raise ValueError(name)
        shutil.copytree(Path(__file__).parent/"runtime",work/"runtime")
        shutil.copyfile(__file__,work/"updater.py")
        save(work/"transaction.json",changes)
        return work
    except BaseException:
        shutil.rmtree(work)
        raise


def rollback(root,work):
    journal=work/"journal.json"
    for name,(before,after) in reversed(read(journal).items()):
        p=safe(root,name)
        actual=facts(p) if p.exists() else None
        if actual==before:
            continue
        if actual!=after:
            raise ValueError("回滚时发现文件被更改 "+name)
        if before:
            backup=safe(work/"old",name)
            if facts(backup)!=before:
                raise ValueError(name)
            backup.replace(p)
        elif p.exists():
            p.unlink()
    journal.unlink()


def selfcheck(root):
    data=root/"UmiOCR-data"
    code = """
import main, sys, importlib, updater
main.initRuntimeEnvironment()
sys.path[:0] = ['py_src/imports','plugins']
import umi_about
assert umi_about.init('../Umi-OCR.exe',deferSystemInfo=True)
for key in updater.installed(updater.Path.cwd().parent):
    if key!='host':
        health=importlib.import_module(updater.IDS[key]+'.health').check()
        if not health['ok']:
            raise RuntimeError(health['message'])
from py_src.run import runQml
from py_src.utils import pre_configs
pre_configs._FileName = '../.umi-update/.pre_settings'
runQml('site-packages/PySide6/qml',500,settingsPath='../.umi-update/.settings')
"""
    result = subprocess.run([str(data/"runtime/python.exe"),"-I","-B","-X","utf8","-c",code],
                   cwd=data,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("启动自检失败 " + (result.stderr or result.stdout)[-1800:].decode("utf8","replace"))


def apply(root,work,check=selfcheck):
    changes=read(work/"transaction.json")
    for name,(before,after) in changes.items():
        dest=safe(root,name)
        if (facts(dest) if dest.exists() else None)!=before:
            raise ValueError("更新前文件已变化 "+name)
        if before:
            backup=safe(work/"old",name)
            backup.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(dest,backup)
            if facts(backup)!=before:
                raise ValueError(name)
        if after and facts(safe(work/"new",name))!=after:
            raise ValueError(name)
    save(work/"journal.json",changes)
    try:
        for name,(_,after) in changes.items():
            dest=safe(root,name)
            if after:
                dest.parent.mkdir(parents=True,exist_ok=True)
                safe(work/"new",name).replace(dest)
            else:
                dest.unlink()
        if any(k.startswith(prefix("paddlevl")) for k in changes):
            for name,row in gpu_files(read(root/receipt("paddlevl"))).items():
                if facts(safe(root,name))!=row:
                    raise ValueError("运行库校验失败 "+name)
        check(root)
    except BaseException:
        rollback(root,work)
        raise
    (work/"journal.json").unlink()
    folders = {p for name,(_,after) in changes.items() if not after
               for p in (root/name).parents if p != root and p.is_relative_to(root)}
    for p in sorted(folders, key=lambda p:len(p.parts),reverse=True):
        try:
            p.rmdir()
        except OSError:
            pass


def spawn(root,work):
    subprocess.Popen([str(work/"runtime/python.exe"),"-I","-B",str(work/"updater.py"),"apply",str(os.getpid())],
                     cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)


def helper(mode,pid):
    work=Path(__file__).resolve().parent
    root=work.parent
    import msvcrt
    with (work/"lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        kernel=ctypes.windll.kernel32
        process=kernel.OpenProcess(0x100000,False,int(pid))
        if process:
            kernel.WaitForSingleObject(process,0xffffffff)
            kernel.CloseHandle(process)
        try:
            if mode=="apply":
                apply(root,work)
            else:
                rollback(root,work)
        except Exception as exc:
            ctypes.windll.user32.MessageBoxW(None,str(exc),"更新失败",16)
            if (work/"journal.json").exists():
                return
        (work/"done").touch()
    subprocess.Popen([str(root/"Umi-OCR.exe")],cwd=root)


def migrate():
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    app=QApplication([])
    source=Path(__file__).resolve().parents[1]
    name=QFileDialog.getExistingDirectory(None,"选择旧版 Umi-OCR 根目录")
    if not name:
        return
    try:
        root=Path(name)
        if root==source or not (root/"Umi-OCR.exe").is_file():
            raise ValueError("请选择另一个安装目录")
        old=installed(root)
        new=installed(source)
        if not old.keys()<=new.keys():
            raise ValueError("请先把所需插件解压到新版目录 "+", ".join(old.keys()-new.keys()))
        selected={c:new[c] for c in old}
        message="请退出旧版。将一起迁移以下组件\n"+"\n".join(c+" "+s["version"] for c,s in selected.items())
        if QMessageBox.question(None,"迁移",message)==QMessageBox.Yes:
            spawn(root,stage(root,selected,source))
    except Exception as exc:
        QMessageBox.critical(None,"迁移失败",str(exc))


if __name__=="__main__":
    if sys.argv[1]=="migrate":
        migrate()
    else:
        helper(*sys.argv[1:])
