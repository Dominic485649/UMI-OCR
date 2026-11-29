"""空文本块排版回归；同一解析器必须能继续处理下一页。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

DATA = Path(__file__).resolve().parents[1] / 'UmiOCR-data'
sys.path[:0] = [str(DATA), str(DATA / 'py_src/imports')]
from py_src.ocr.tbpu import Parser, getParser
from py_src.ocr.tbpu.parser_tools.paragraph_parse import ParagraphParse


class EmptyTextBlocks(unittest.TestCase):
    def test_empty_and_mixed_pages_on_reused_parsers(self):
        block = {'text': '保留文字', 'box': [[10, 10], [120, 10], [120, 30], [10, 30]], 'score': 0.99}
        empty = [{'text': ''}, {}, {'text': None}]
        for key in Parser.keys() - {'none'}:
            with self.subTest(parser=key):
                parser = getParser(key)
                self.assertEqual(parser.run([]), [])
                self.assertEqual([x['text'] for x in parser.run(deepcopy(empty + [block]))], ['保留文字'])
                self.assertEqual(parser.run(deepcopy(empty)), [])
                if hasattr(parser, 'gtree'):
                    self.assertEqual(parser.gtree.get_nodes_text_blocks(), [])
                    self.assertEqual((parser.gtree.current_rows, parser.gtree.current_cuts), ([], []))
                self.assertEqual([x['text'] for x in parser.run(deepcopy([block]))], ['保留文字'])

    def test_empty_paragraph_never_reads_a_block(self):
        def unexpected(*_args):
            self.fail('空输入不应读取或写回文本块')
        self.assertEqual(ParagraphParse(unexpected, unexpected).run([]), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
