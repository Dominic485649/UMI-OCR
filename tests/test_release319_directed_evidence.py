"""只测试 R2 配置的绑定与拒绝逻辑；不运行发布、不联网。"""
from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch


TOOLS = Path(__file__).resolve().parents[1] / 'build/tools'


def load(name):
    spec = importlib.util.spec_from_file_location('test_formal_r2_' + name, TOOLS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gates = load('release_gate_inputs')
r2 = gates.directed319
verifier = load('verify_release_evidence')


class Release319Tests(unittest.TestCase):
    def test_named_gate_exception_must_be_explicit_and_singular(self):
        document = {'schema_version': 1, 'artifact_kind': 'base', 'release_version': '3.1.9',
                    'publication_authorized': True, 'current_source_e2e': {'validation_scope': r2.SCOPE}}
        receipt = Path('fixture-only.json')
        for altered in ({}, {'authorized_skip': 'cuda'}, {'authorized_skip': [r2.AUTHORIZED_SKIP, 'cuda']}):
            supplied = {**document, **altered}
            with self.subTest(supplied=supplied), patch.object(verifier.release_gate_inputs, 'read_json', return_value=supplied):
                with self.assertRaisesRegex(ValueError, '点名授权'):
                    verifier.requested_sealed_r2(receipt, 'base')
                with patch.object(gates, 'read_json', return_value=supplied), patch.object(gates, 'artifact_inputs', return_value=('3.1.9', {}, {})):
                    statuses = gates.validate_release_gates(receipt, Path.cwd(), 'base')
                    self.assertEqual({x['status'] for x in statuses.values()}, {'BLOCK'})
        with patch.object(verifier.release_gate_inputs, 'read_json', return_value={**document, 'authorized_skip': r2.AUTHORIZED_SKIP}):
            self.assertTrue(verifier.requested_sealed_r2(receipt, 'base'))
            self.assertFalse(verifier.requested_sealed_r2(receipt, 'gpu'))

    def test_cuda_namespace_is_scoped_to_the_correct_component_and_release(self):
        checkout = Path.cwd()
        role = {'role': 'cuda', 'url': gates.PUBLIC_REPOSITORIES['cuda'],
                'tag': 'cuda-v3.1.2', 'commit': 'a' * 40, 'checkout': str(checkout)}
        record = {'status': 'PASS', 'repositories': [role]}
        with patch.object(gates, 'public_tag', return_value={'refs/tags/cuda-v3.1.2': 'a' * 40}) as remote, \
             patch.object(gates, 'git_source_matches') as compare:
            result = gates.verify_source_delivery(record, 'gpu', '3.1.2', {}, checkout, scope=r2.SCOPE)
            self.assertTrue(result['verified'])
            remote.assert_called_once(); compare.assert_called_once()
            for kind, version, scope in (('base', '3.1.2', r2.SCOPE), ('gpu', '3.1.2', None), ('gpu', '3.1.1', r2.SCOPE)):
                with self.subTest(kind=kind, version=version, scope=scope), self.assertRaises(ValueError):
                    gates.verify_source_delivery(record, kind, version, {}, checkout, scope=scope)
            role['tag'] = 'v3.1.2'
            with self.assertRaises(ValueError):
                gates.verify_source_delivery(record, 'gpu', '3.1.2', {}, checkout, scope=r2.SCOPE)

    def test_notes_manual_coverage_and_gpu_boundary_are_independent_requirements(self):
        current = {'validation_scope': r2.SCOPE, 'artifact_kind': 'gpu', 'release_version': '3.1.2',
                   'status': 'ACCEPTED_WITH_LIMITATIONS', 'verified': True, 'publication_authorized': True,
                   'approval_sha256': r2.APPROVAL, 'notes_sha256': r2.APPROVED_NOTES['gpu'],
                   'packSha256': r2.PACKS['gpu'][2], 'manual_checks': r2.MANUAL,
                   'gpu_workflows': {'status': 'PASS', 'worker_boundary_verified': True, 'host_loaded_paddle': False}}
        self.assertTrue(r2.verified_receipt(current))
        for key, altered in (('notes_sha256', '0' * 64), ('packSha256', '0' * 64), ('approval_sha256', '0' * 64),
                             ('manual_checks', {}), ('gpu_workflows', None), ('status', 'PASS'), ('publication_authorized', False)):
            with self.subTest(key=key):
                self.assertFalse(r2.verified_receipt({**current, key: altered}))
        self.assertFalse(r2.verified_receipt({**current, 'gpu_workflows': {**current['gpu_workflows'], 'host_loaded_paddle': True}}))
        self.assertEqual(verifier.sealed_r2_gpu_e2e(current['gpu_workflows'], {'verified': False})['status'], 'BLOCK')

    def test_a_restored_view_can_only_use_the_dedicated_sibling(self):
        one = Path.cwd() / 'build/staging/dt319/cu129'
        restored = one.parent.with_name(r2.RESTORED_VIEW) / one.name
        record = {'inputRoot': str(one)}
        self.assertTrue(r2.exact_stage_location(one, record))
        self.assertTrue(r2.exact_stage_location(restored, record))
        self.assertEqual(r2.case_root(restored), r2.case_root(one))
        self.assertFalse(r2.exact_stage_location(restored.parent / 'base-r4', record))

    def test_versioned_cuda_still_rejects_changed_inventory_import_or_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            vendor = root / 'vendor'
            binary = vendor / 'nvidia/libnvjitlink/bin/nvJitLink_120_0.dll'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'Test fixture, not a PE')
            terms = root / 'upstream.html'
            terms.write_bytes(b'Test fixture, not a license')
            data = {'cuda_path': terms, 'cuda_sha256': gates.digest(terms), 'cuda_url': 'https://example.invalid',
                    'cuda_entries': {binary.name: 'libnvJitLink.dll'},
                    'nvidia_files': {binary.relative_to(root).as_posix(): gates.digest(binary)}}
            scans = {'scan_errors': [], 'import_tables': []}
            with patch.object(verifier, 'scan_pe_import_tables', return_value=scans):
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=data)['status'], 'PASS')
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9')['status'], 'BLOCK')
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms={**data, 'cuda_sha256': '0' * 64})['status'], 'BLOCK')
                scans['import_tables'] = [{'artifact_path': 'test.exe', 'SHA256': '0' * 64,
                                          'normal_imports': ['cusolvermg64_11.dll'], 'delay_imports': []}]
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=data)['status'], 'BLOCK')
                scans['import_tables'].clear()
                lib = vendor / 'nvidia/cuda_runtime/lib/x64/cuda.lib'
                lib.parent.mkdir(parents=True)
                lib.write_bytes(b'Known excluded test input')
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=data)['status'], 'BLOCK')
                recorded = {**data, 'build_only': {lib.relative_to(root).as_posix(): gates.digest(lib)}}
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=recorded)['status'], 'PASS')
                lib.write_bytes(b'Unrecognized input')
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=recorded)['status'], 'BLOCK')
                lib.unlink()
                binary.write_bytes(b'Changed vendor binary')
                self.assertEqual(verifier.verify_nvidia(root, vendor, cuda_version='12.9', versioned_terms=data)['status'], 'BLOCK')


if __name__ == '__main__':
    unittest.main()
