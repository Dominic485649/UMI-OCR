"""Check complete, update, and weight archives against the per-component release."""
from pathlib import Path
import hashlib
import sys
import tarfile

from release_component import u


def verify(folder):
    for line in (folder/"SHA256SUMS.txt").read_text().splitlines():
        digest, name = line.split("  ")
        assert u.facts(u.safe(folder,name))["sha256"] == digest, name
    spec = u.read(folder/"release.json")
    c = spec["component"]
    weights = spec["models"]
    files = spec["files"] | {u.receipt(c):spec["receipt"]}
    gpu = u.gpu_files(spec)
    packs = [(spec["install"], {k:v for k,v in files.items() if k not in gpu})]
    if gpu:
        assert not weights and spec['install']==spec['update']
        packs.append((spec["gpu"],gpu))
    if weights:
        packs.append((spec["update"],{k:v for k,v in files.items() if k not in weights}))
        packs.extend((a,{k:files[k]}) for k,a in weights.items())
    for asset, rows in packs:
        path = u.safe(folder,asset["name"])
        assert u.facts(path)=={k:asset[k] for k in ("sha256","bytes")}
        missing = set(rows)
        with tarfile.open(path,"r|xz") as archive:
            for item in archive:
                name = item.name
                assert item.isfile() and u.owns(c,name) and name in missing, name
                assert item.size == rows[name]["bytes"]
                with archive.extractfile(item) as f:
                    h=hashlib.sha256()
                    while chunk:=f.read(1<<20):
                        h.update(chunk)
                assert h.hexdigest()==rows[name]["sha256"], name
                missing.remove(name)
        assert not missing,missing
    print(folder.name,len(files),len(packs),sum(r["bytes"] for r in files.values()),"OK",flush=True)


if __name__=="__main__":
    for folder in sys.argv[1:]:
        verify(Path(folder).resolve())
