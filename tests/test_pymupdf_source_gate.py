"""原生核心来源门禁的定向合成测试，不导入或执行被测运行包。"""
import base64
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import struct
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('pymupdf_gate_test', ROOT / 'build/tools/verify_release_evidence.py')
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class MuPdfSourceGateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.stage = Path(self.temporary.name)
        self.vendor = self.stage / 'UmiOCR-data/site-packages'
        self.vendor.mkdir(parents=True)

    def gate(self):
        return M.verify_pymupdf_corresponding_source(self.stage, self.vendor)

    def test_absent_component_is_not_included(self):
        self.assertEqual(self.gate()['status'], 'NOT_INCLUDED')

    def test_missing_native_file_cannot_pass(self):
        (self.vendor / 'pymupdf').mkdir()
        result = self.gate()
        self.assertEqual(result['status'], 'BLOCK')
        self.assertIsNone(result['native_extension'])
        self.assertIsNone(result['observed_native_core_version'])

    def test_known_wheel_is_blocked_despite_matching_binding_sdist(self):
        native = self.vendor / 'pymupdf/_mupdf.pyd'
        native.parent.mkdir()
        native.write_bytes(b'fixture, not executable')
        source = self.stage / 'source/third_party/pymupdf-1.28.0.tar.gz'
        source.parent.mkdir(parents=True)
        source.write_bytes(b'existence alone is not correspondence')
        with patch.object(M, 'file_record', return_value={
                'artifact_path': 'UmiOCR-data/site-packages/pymupdf/_mupdf.pyd',
                'SHA256': '000d93f313bd541de0a302e3c17b8a4ce51afe788c6062b225b2d02d52cea7ec'}):
            result = self.gate()
        self.assertEqual(result['status'], 'BLOCK')
        self.assertTrue(result['known_unbound_native_artifact'])
        self.assertEqual(result['observed_native_core_version'], '1.29.0')
        self.assertFalse(result['verified'])

    def test_unknown_native_does_not_inherit_version_or_source(self):
        native = self.vendor / 'pymupdf/_mupdf.pyd'
        native.parent.mkdir()
        native.write_bytes(b'unknown native fixture')
        result = self.gate()
        self.assertEqual(result['status'], 'BLOCK')
        self.assertFalse(result['known_unbound_native_artifact'])
        self.assertIsNone(result['observed_native_core_version'])

    def test_metadata_only_and_legacy_namespace_cannot_hide_component(self):
        for name in ('pymupdf-1.28.0.dist-info', 'fitz'):
            with self.subTest(name=name):
                target = self.vendor / name
                target.mkdir()
                self.assertEqual(self.gate()['status'], 'BLOCK')
                target.rmdir()

    def test_source_block_vetoes_otherwise_verified_publication(self):
        gates = {
            'source_delivery': {'status': 'PASS', 'verified': True},
            'current_source_e2e': {'status': 'PASS', 'verified': True, 'publication_authorized': True},
            'pymupdf_corresponding_source': {'status': 'BLOCK'},
        }
        self.assertFalse(M.public_release_allowed(gates))
        self.assertIn('pymupdf-corresponding-source.json', M.report_markdown('base', gates))
        gates['pymupdf_corresponding_source'] = {'status': 'NOT_INCLUDED'}
        self.assertTrue(M.public_release_allowed(gates))


S = M.pymupdf_source
DIST = 'pymupdf-1.28.0.dist-info'


def written(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def image(machine=0x8664):
    """仅供读取文件格式的字节，不是可执行的原生模块。"""
    return b'MZ' + bytes(58) + struct.pack('<I', 64) + b'PE\0\0' + struct.pack('<H', machine)


class PyMuPDFBuildEvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.stage = Path(temporary.name)
        self.vendor = self.stage / 'UmiOCR-data/site-packages'
        self.source = self.stage / 'source'
        self.evidence = self.source / S.BUNDLE
        self.evidence.mkdir(parents=True)
        self.archive = self.evidence / S.SOURCE_ARCHIVE
        self.lock_path = self.source / 'build/mupdf-129.windows.lock.json'
        self.lock_path.parent.mkdir()
        self.lock = S.read_json(S.LOCK)
        self.lock['mupdf']['gitlinks'] = {'thirdparty/zlib': 'd' * 40}
        self.binding_spec = self.lock['pymupdf']
        self.binding_spec.update(S.bytes_binding(b'fixture binding sdist'))
        written(self.lock_path, json.dumps(self.lock).encode())
        written(self.source / 'third_party' / self.binding_spec['filename'], b'fixture binding sdist')
        lock_patch = patch.object(S, 'LOCK', self.lock_path)
        lock_patch.start()
        self.addCleanup(lock_patch.stop)
        for name in S.RECIPE_FILES:
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.source / name)
        self.source_members = {
            'COPYING': b'Synthetic license', 'include/mupdf/fitz/version.h': b'#define FZ_VERSION "1.29.0"\n',
            'scripts/wdev.py': b'            # Find `directory`.\n',
            'platform/win32/mupdfcpp.vcxproj': b'python scripts\\mupdfwrap.py --venv -b 0\n' * 7,
            'thirdparty/zlib/COPYING': b'Synthetic third-party license',
        }
        self.write_native()
        self.wheel = self.stage / 'pymupdf-1.28.0-cp310-abi3-win_amd64.whl'
        self.write_wheel()
        self.write_evidence()

    def write_native(self, *, omit=None):
        with tarfile.open(self.archive, 'w:xz', preset=0) as archive:
            for name, raw in sorted(self.source_members.items()):
                if name == omit:
                    continue
                item = tarfile.TarInfo('mupdf/' + name)
                item.size = len(raw)
                archive.addfile(item, io.BytesIO(raw))
        self.native_payload = {n: {**S.bytes_binding(data), 'gitMode': '100644',
            'gitObject': hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()}
            for n, data in self.source_members.items()}

    def write_wheel(self, *, machine=0x8664, bad_record=False):
        data = {n: image(machine) + n.encode() for n in S.NATIVE}
        data.update({'fitz/__init__.py': b'# fixture', 'pymupdf/__init__.py': b'# fixture', 'pymupdf/_build.py': b'# fixture',
                     DIST + '/COPYING': b'Fixture AGPL notice',
                     DIST + '/METADATA': b'Name: PyMuPDF\nVersion: 1.28.0\n',
                     DIST + '/WHEEL': b'Root-Is-Purelib: false\nTag: cp310-abi3-win_amd64\n'})
        rec = DIST + '/RECORD'
        rows = io.StringIO(newline='')
        writer = csv.writer(rows, lineterminator='\n')
        for n, value in sorted(data.items()):
            b64 = base64.urlsafe_b64encode(hashlib.sha256(value).digest()).rstrip(b'=').decode('ascii')
            writer.writerow((n, 'sha256=' + b64, len(value) + int(bad_record)))
        writer.writerow((rec, '', ''))
        data[rec] = rows.getvalue().encode()
        with zipfile.ZipFile(self.wheel, 'w') as bundle:
            for n, value in sorted(data.items()):
                written(self.vendor / n, value)
                bundle.writestr(n, value)
        self.payload = data
        self.wheel_id = {'filename': self.wheel.name, **S.file_binding(self.wheel)}
        self.wheel_files = {n: S.bytes_binding(value) for n, value in data.items()}

    def write_evidence(self, *, revision=None, wheel_identity=None):
        identity = wheel_identity or self.wheel_id
        lock_hash = S.sha256_file(self.lock_path)
        rev = revision or self.lock['mupdf']['revision']
        archive_id = {'filename': self.archive.name, **S.file_binding(self.archive)}
        sources = {'format': S.SOURCE_FORMAT, 'lockSha256': lock_hash, 'sourceArchive': archive_id,
            'repositories': {'.': rev, **self.lock['mupdf']['gitlinks']}, 'files': self.native_payload}
        sdk_info = {k: self.lock['sdk'][k] for k in ('filename', 'sha512Base64')}
        rows = {'native-source.json': sources,
            'native-windows-patch.json': {'format': S.PATCH_FORMAT,
                'changes': {n: S.patch_row(n, self.source_members[n])[0] for n in S.PATCH_PATHS}},
            'locked-inputs.json': {'format': S.INPUTS_FORMAT, 'lockSha256': lock_hash,
                'sdk': {**sdk_info, **S.bytes_binding(b'fixture SDK')},
                'buildWheels': [{k: w[k] for k in ('filename', 'sha256', 'bytes')} for w in self.lock['buildWheels']],
                'pymupdfSource': {k: self.binding_spec[k] for k in ('filename', 'bytes', 'sha256', 'revision')}},
            'wheel-command.json': {'format': S.RECIPE_FORMAT, 'lockSha256': lock_hash, 'mupdfRevision': rev,
                'python': self.lock['pythonVersion'], 'mupdfBuild': '../native', 'wheelFlavour': 'pb',
                'tesseract': True, 'platformToolset': 'v145', 'configuration': 'ReleaseTofuCJKExt|x64',
                'recipeFiles': {n: S.sha256_file(ROOT / n) for n in S.RECIPE_FILES},
                **{k: S.bytes_binding(k.encode()) for k in ('compiler', 'linker', 'msbuild')}},
            'compile-result.json': {'format': S.COMPILE_FORMAT, 'status': 'PASS', 'wheel': identity,
                'logSha256': '8' * 64, 'nativeOutputs': {n: self.wheel_files[n] for n in S.NATIVE}},
        }
        receipt = {'format': S.WHEEL_FORMAT, 'lockSha256': lock_hash, 'sourceArchive': archive_id,
                   'mupdf': {'version': '1.29.0', 'revision': rev}, 'pymupdf': {'version': '1.28.0',
                   'sourceSha256': self.binding_spec['sha256']}, 'wheel': {**identity, 'files': self.wheel_files}}
        for n, row in rows.items():
            if n == 'wheel-command.json':
                row['patchSha256'] = receipt['patchSha256']
            if n == 'compile-result.json':
                row['recipeSha256'] = receipt['recipeSha256']
            written(self.evidence / n, json.dumps(row).encode())
            receipt[S.BINDINGS[n][0]] = S.sha256_file(self.evidence / n)
        written(self.evidence / S.WHEEL_RECEIPT, json.dumps(receipt).encode())

    def gate(self):
        return M.verify_pymupdf_corresponding_source(self.stage, self.vendor)

    def test_matching_source_and_actual_payload_pass_only_the_source_gate(self):
        gate = self.gate()
        self.assertEqual(gate['status'], 'PASS')
        self.assertEqual(gate['mupdf_commit'], self.lock['mupdf']['revision'])
        self.assertEqual(gate['wheel_sha256'], self.wheel_id['sha256'])
        self.assertIsNone(gate['observed_native_core_version'])
        self.assertFalse(M.public_release_allowed({'pymupdf_corresponding_source': gate}))
        payload, binding = S.wheel_for_projection(self.wheel, self.evidence, self.archive)
        self.assertEqual(payload, self.payload)
        self.assertEqual(binding['wheelSha256'], self.wheel_id['sha256'])

    def test_runtime_mismatch_and_old_alias_block(self):
        name = 'pymupdf/_extra.pyd'
        written(self.vendor / name, b'not the compiled file')
        self.assertEqual(self.gate()['status'], 'BLOCK')
        written(self.vendor / name, self.payload[name])
        written(self.vendor / 'fitz.py', b'# unrelated legacy alias')
        self.assertEqual(self.gate()['status'], 'BLOCK')

    def test_changed_archive_and_incomplete_source_are_each_rejected(self):
        with self.archive.open('ab') as out:
            out.write(b'suffix')
        self.assertEqual(self.gate()['status'], 'BLOCK')
        self.write_native(omit='thirdparty/zlib/COPYING')
        self.write_evidence()  # 外层摘要匹配也不能掩盖缺失成员。
        self.assertEqual(self.gate()['status'], 'BLOCK')

    def test_unknown_native_revision_blocks_even_with_matching_hashes(self):
        self.write_evidence(revision='9' * 40)
        self.assertEqual(self.gate()['status'], 'BLOCK')

    def test_official_seed_wheel_cannot_get_a_source_pass(self):
        self.write_evidence(wheel_identity={**self.wheel_id, 'sha256': self.binding_spec['excludedUpstreamWheelSha256']})
        self.assertEqual(self.gate()['status'], 'BLOCK')

    def test_wrong_abi_blocks_projection_and_final_payload(self):
        self.write_wheel(machine=0x14c)
        self.write_evidence()
        self.assertEqual(self.gate()['status'], 'BLOCK')
        with self.assertRaisesRegex(ValueError, 'AMD64'):
            S.wheel_for_projection(self.wheel, self.evidence, self.archive)

    def test_wheel_record_must_match_actual_wheel_bytes(self):
        self.write_wheel(bad_record=True)
        self.write_evidence()
        with self.assertRaisesRegex(ValueError, 'RECORD'):
            S.wheel_for_projection(self.wheel, self.evidence, self.archive)


if __name__ == '__main__':
    unittest.main()
