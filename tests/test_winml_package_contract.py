"""Windows ML 本地分包、参数与原图分块边界的定向验证。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'UmiOCR-data/plugins/win32_PaddleOCRv6_WinML'


def module(path):
    spec = importlib.util.spec_from_file_location(f'_winml_test_{path.stem}', path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class PluginOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = module(PLUGIN / 'config.py')
        cls.tiles = module(PLUGIN / 'image_tiles.py')

    def test_explicit_cpu_and_gpu_are_distinct(self):
        cpu, _ = self.config.normalize({'device': 'cpu', 'adapterIndex': 2}, {})
        gpu, seconds = self.config.normalize({'device': 'gpu:2'}, {'taskTimeoutSeconds': 11})
        self.assertEqual((cpu['device'], cpu['adapterIndex']), ('cpu', -1))
        self.assertEqual((gpu['device'], gpu['adapterIndex'], seconds), ('gpu', 2, 11))
        for args in ({'adapterIndex': 257}, {'device': 'gpu:u'}, {'device': 'gpu:2', 'adapterIndex': 1}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.config.normalize(args, {})

    def test_automatic_batch_options_and_finite_values(self):
        screen, _ = self.config.normalize({}, {'textlineOrientation': 'auto'})
        batch, _ = self.config.normalize({}, {'textlineOrientation': 'auto', 'taskType': 'batch'})
        self.assertFalse(screen['useDocUnwarping'] or screen['useTextlineOrientation'])
        self.assertTrue(batch['useDocUnwarping'] and batch['useTextlineOrientation'])
        for args in ({'longSide': 640.2}, {'recBatchSize': True}, {'taskTimeoutSeconds': float('inf')},
                     {'scoreThreshold': float('nan')}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.config.normalize({}, args)

    def test_long_image_keeps_coordinates_and_repeated_text(self):
        regions = self.tiles.tiles(500, 1400, 640)
        self.assertEqual(regions[0][0:2], (0, 0))
        self.assertEqual(regions[-1][-2:], (500, 1400))
        self.assertTrue(all(right[1] < left[3] for left, right in zip(regions, regions[1:])))
        def block(y, score):
            return {'text': '重复', 'score': score, 'box': [[0, y], [20, y], [20, y + 10], [0, y + 10]]}
        self.assertEqual(self.tiles.merge([block(90, .6), block(91, .8), block(200, .7)]),
                         [block(91, .8), block(200, .7)])


class ArchiveBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = module(ROOT / 'build/tools/assemble_winml_archives.py')
        cls.prefix = PurePosixPath('UmiOCR-data/plugins/win32_PaddleOCRVL_1_6')

    def test_foreign_paths_and_reserved_names_are_rejected(self):
        for name in ('../file', 'thing/../../file', '/host', 'C:/file', 'folder\\file',
                     'folder/CON.bin', 'folder/name.', 'folder/name ', 'folder/file:stream', 'a//b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.pack.member_name(name)
        self.assertEqual(self.pack.member_name('LICENSES/简体中文'), PurePosixPath('LICENSES/简体中文'))

    def test_only_explicit_component_owns_payload(self):
        v = self.prefix
        self.assertEqual(self.pack.mapping('vlAdapter', v / 'api.py', False), v / 'api.py')
        self.assertEqual(self.pack.mapping('vlRuntime', v / 'resources/llama.cpp/llama.dll', False),
                         v / 'resources/llama.cpp/llama.dll')
        for kind, bad in (('vlAdapter', v / 'resources/llama.cpp/llama-server.exe'),
                          ('vlRuntime', v / 'api.py'), ('vlRuntime', v / 'models/weights.gguf'),
                          ('vlAdapter', v / 'model' / 'inference.onnx'), ('base', v / 'api.py'),
                          ('base', PurePosixPath('UmiOCR-data/.settings'))):
            with self.subTest(kind=kind, bad=bad), self.assertRaises(ValueError):
                self.pack.mapping(kind, bad, False)

    def test_exact_320_archive_names_and_legacy_set_rejection(self):
        self.assertEqual(set(self.pack.ARCHIVE_NAMES.values()), {
            'Umi-OCR_v3.2.0_Windows_x64.tar.xz',
            'Umi-OCR-Plugin_PPOCR_v3.2.0_Windows_x64.tar.xz',
            'Umi-OCR-Plugin_PaddleVL_v3.2.0_Windows_x64.tar.xz',
            'Umi-OCR-Plugin_PaddleVL_Runtime_v3.2.0_Windows_x64.tar.xz',
        })
        with tempfile.TemporaryDirectory() as temporary:
            spec = Path(temporary) / 'set.json'
            spec.write_text(json.dumps({'format': 'umi-winml-local-archive-set-v1', 'archives': {}}), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '不接受旧集合'):
                self.pack.selected(spec, Path)

    def test_state_rejected_but_exact_qt_dependency_namespace_allowed(self):
        for relative in ('UmiOCR-data/.SETTINGS', 'UmiOCR-data/logs/run.txt', 'Umi-OCR-UIUnlock.dll',
                         'UNLOCK-UI.dll', 'UmiOCR-data/private/code.py'):
            with self.subTest(relative=relative), self.assertRaises(ValueError):
                self.pack.mapping('base', PurePosixPath(relative), False)
        qt = PurePosixPath('UmiOCR-data/site-packages/PySide6/qml/Qt5Compat/GraphicalEffects/private/qmldir')
        self.assertEqual(self.pack.mapping('base', qt, False), qt)

    def test_component_write_limit_is_checked_before_file_creation(self):
        item = tarfile.TarInfo('VERSION')
        item.size = self.pack.MAX_BYTES['vlAdapter'] + 1
        with self.assertRaisesRegex(ValueError, '解包超过'):
            list(self.pack.bounded_members([item], 'vlAdapter'))
        for stored in ('VERSION', 'version'):
            item.size = 5
            alias = tarfile.TarInfo(stored)
            with self.subTest(name=stored), self.assertRaisesRegex(ValueError, '重复成员'):
                list(self.pack.bounded_members([item, alias], 'vlAdapter'))

    def test_stream_writer_enforces_limit(self):
        creator = module(ROOT / 'build/tools/package_tar_xz.py')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / 'source'
            src.mkdir()
            (src / 'VERSION').write_text('3.2.0\n', encoding='utf-8')
            good = root / 'good.tar.xz'
            result = creator.create_archive(src, good, streaming=True, max_write_bytes=4096)
            self.assertEqual(result['bytes'], good.stat().st_size)
            bad = root / 'bounded.tar.xz'
            with self.assertRaisesRegex(creator.ArchiveError, '压缩写入上限'):
                creator.create_archive(src, bad, streaming=True, max_write_bytes=32)
            self.assertLessEqual(bad.stat().st_size, 32)

    def test_overlay_license_never_replaces_base_license(self):
        license_path = self.pack.mapping('vlRuntime', PurePosixPath('LICENSES/NOTICE'), False)
        self.assertEqual(license_path, PurePosixPath('LICENSES/plugins/win32_PaddleOCRVL_1_6/vlRuntime/LICENSES/NOTICE'))
        self.assertEqual(self.pack.mapping('base', PurePosixPath('COPYING'), False), PurePosixPath('COPYING'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
