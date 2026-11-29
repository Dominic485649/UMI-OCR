"""Offline miniature CUDA/host fixtures only; no real builds or release inputs."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("overlay", ROOT / "build/tools/prepare_cuda_overlay.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
PLUGIN = Path("UmiOCR-data/plugins") / module.PLUGIN_ID
PYTHON = sys.executable


def encoded(document):
    return (json.dumps(document, indent=2) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_snapshot(records, members, version, parent="gpu-fixture-parent"):
    records.mkdir(parents=True, exist_ok=True)
    archive = records / "source-snapshot.zip"
    with zipfile.ZipFile(archive, "w") as stream:
        for name, data in sorted(members.items()):
            stream.writestr(name, data)
    manifest = {name: sha(data) for name, data in members.items()}
    (records / "source-snapshot.json").write_bytes(encoded(manifest))
    (records / "source-provenance.json").write_bytes(encoded({
        "version": version, "scope": "public", "parent_revisions": {"host": parent},
        "files": len(manifest), "archive_sha256": sha(archive.read_bytes()),
    }))


def make_gpu(root, version="3.0.3", *, host_version=None, loose_source=False, version_file=True):
    """Model the independent build exit, including its CUDA-only export marker."""
    plugin = root / PLUGIN
    plugin.mkdir(parents=True)
    plugin_manifest = encoded({"id": module.PLUGIN_ID, "version": version})
    (plugin / "umi-plugin.json").write_bytes(plugin_manifest)
    (plugin / "api.py").write_bytes(b"# GPU plugin fixture\n")
    (root / "LICENSES").mkdir()
    (root / "LICENSES/THIRD_PARTY_NOTICES.md").write_text("CUDA fixture notices", encoding="utf-8")
    for name in ("COPYING", "LICENSE", "NOTICE.md", "SOURCE-CODE.md"):
        (root / name).write_text(f"GPU {version} {name}\n", encoding="utf-8")
    files = {
        "VERSION": (version + "\n").encode("utf-8"),
        (PLUGIN / "umi-plugin.json").as_posix(): plugin_manifest,
        (PLUGIN / "api.py").as_posix(): (plugin / "api.py").read_bytes(),
        "UmiOCR-data/about.json": encoded({"version": dict(zip(("major", "minor", "patch"), map(int, (host_version or version).split("."))))}),
        "cuda-only.py": b"GPU_ONLY = True\n",
    }
    files["source-export.json"] = encoded({
        "version": version, "scope": "public-cuda-only", "parent_revision": "gpu-fixture-parent",
        "files": {name: sha(data) for name, data in files.items()},
    })
    write_snapshot(root, {"host/" + name: data for name, data in files.items()}, version)
    if version_file:
        (root / "VERSION").write_bytes(files["VERSION"])
    if loose_source:
        for name, data in files.items():
            target = root / "source" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return root


def make_host(root, version="9.8.7"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "LICENSES").mkdir(exist_ok=True)
    (root / "LICENSES/THIRD_PARTY_NOTICES.md").write_text("host fixture notices", encoding="utf-8")
    for name in ("COPYING", "LICENSE", "NOTICE.md", "SOURCE-CODE.md"):
        (root / name).write_text(f"HOST {version} {name}\n", encoding="utf-8")
    (root / "VERSION").write_bytes((version + "\r\n").encode("utf-8"))
    write_snapshot(root, {"host/host-only.py": b"HOST_ONLY = True\n"}, version, "host-fixture-parent")
    source = root / "source"
    source.mkdir()
    (source / "host-only.py").write_text("HOST_ONLY = True\n", encoding="utf-8")
    return root


def retain_records(gpu, destination):
    destination.mkdir(parents=True)
    for name in module.SOURCE_RECORDS:
        source = gpu / name
        if source.is_dir():
            shutil.copytree(source, destination / name)
        elif source.is_file():
            shutil.copy2(source, destination / name)
        elif name == "VERSION":
            with zipfile.ZipFile(gpu / "source-snapshot.zip") as archive:
                (destination / name).write_bytes(archive.read("host/VERSION"))


def make_combined(root, gpu, *, retained=True):
    make_host(root)
    shutil.copytree(gpu / PLUGIN, root / PLUGIN)
    licenses = root / "LICENSES/plugins" / module.PLUGIN_ID
    shutil.copytree(gpu / "LICENSES", licenses)
    if retained:
        retain_records(gpu, root / module.SOURCE_NAMESPACE)
    return root


def tree_bytes(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def change_archive(records, change):
    with zipfile.ZipFile(records / "source-snapshot.zip") as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    change(members)
    provenance = json.loads((records / "source-provenance.json").read_bytes())
    write_snapshot(records, members, provenance["version"], provenance["parent_revisions"]["host"])








if __name__ == "__main__":
    unittest.main()
