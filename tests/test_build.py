import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from snapshot_reader import read_snapshot


class SnapshotTests(unittest.TestCase):
    def read(self, value):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'projects.json'
            path.write_text(value, encoding='utf-8')
            return list(read_snapshot(path))

    def test_downloader_format(self):
        self.assertEqual(self.read('[\n{"id": 1},\n{"id": 2}\n]\n'),
                         [{'id': 1}, {'id': 2}])
        self.assertEqual(self.read('[\n]\n'), [])

    def test_invalid_framing(self):
        for value in ('', '{}', '[\n{"id":1},\n]\n', '[\n{"id":1}\n{"id":2}\n]',
                      '[\n{"id":1}\n', '[\n]\n{}', '[\n1\n]'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.read(value)
