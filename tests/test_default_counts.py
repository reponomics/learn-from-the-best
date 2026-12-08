"""Prepared browse totals match search semantics and remain transactionally replaceable."""

import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from default_counts import read_default_counts, refresh_default_counts
from search_core import INDEX_SCHEMA, SCHEMA, count_summary


class DefaultCountTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(':memory:')
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)

    def populate(self):
        for record in (
            {'id': 1, 'name': 'Mixed', 'test_status': 'Met', 'test_justification': 'Evidence',
             'build_status': '?', 'build_justification': '', 'orphan_justification': 'No recorded status'},
            {'id': 2, 'name': 'Empty', 'test_status': 'Unmet', 'test_justification': '   '},
            {'id': 3, 'name': 'Orphan only', 'orphan_justification': 'Standalone evidence'},
            {'id': 4, 'name': 'No responses'},
        ):
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)

    def test_preparation_counts_empty_orphan_and_overlapping_responses_once(self):
        self.populate()
        stored = read_default_counts(self.connection)
        self.assertEqual(stored, {
            False: {'total': 3, 'projects_total': 2},
            True: {'total': 5, 'projects_total': 3},
        })
        for include_empty in (False, True):
            self.assertEqual(stored[include_empty], count_summary(self.connection, '', include_empty=include_empty))

    def test_zero_totals_are_prepared_even_without_projects(self):
        self.connection.executescript(INDEX_SCHEMA)
        self.assertEqual(read_default_counts(self.connection), {
            False: {'total': 0, 'projects_total': 0},
            True: {'total': 0, 'projects_total': 0},
        })

    def test_refresh_replaces_totals_and_rolls_back_with_source_changes(self):
        self.populate()
        original = read_default_counts(self.connection)
        with self.assertRaisesRegex(RuntimeError, 'abort preparation'):
            with self.connection:
                self.connection.execute('DELETE FROM criterion_statuses')
                refresh_default_counts(self.connection)
                self.assertEqual(read_default_counts(self.connection)[True], original[False])
                raise RuntimeError('abort preparation')
        self.assertEqual(read_default_counts(self.connection), original)
        self.assertEqual(self.connection.execute('SELECT count(*) FROM criterion_statuses').fetchone()[0], 3)
        with self.connection:
            self.connection.execute('DELETE FROM criterion_statuses')
            refresh_default_counts(self.connection)
        self.assertEqual(read_default_counts(self.connection)[True], original[False])

    def test_reader_accepts_plain_sqlite_rows(self):
        self.populate()
        self.connection.row_factory = None
        self.assertEqual(read_default_counts(self.connection)[True], {'total': 5, 'projects_total': 3})

    def test_missing_or_empty_table_has_an_actionable_error(self):
        with self.assertRaisesRegex(ValueError, 'make refresh-index'):
            read_default_counts(self.connection)
        self.connection.execute('DROP TABLE default_search_counts')
        with self.assertRaisesRegex(ValueError, 'make refresh-index'):
            read_default_counts(self.connection)

    def test_reader_rejects_corrupt_modes_and_totals(self):
        self.connection.execute('DROP TABLE default_search_counts')
        self.connection.execute('CREATE TABLE default_search_counts (include_empty, total, projects_total)')
        cases = (
            [(0, 1, 1)],
            [(0, 1, 1), (0, 2, 1)],
            [(0, 1, 1), (2, 2, 1)],
            [(0, 1, 1), (1, 2, 1), (2, 2, 1)],
            [(0.0, 1, 1), (1, 2, 1)],
            [(0, 1, 1), (1, -1, 0)],
            [(0, 1, 1), (1, 2, -1)],
            [(0, 1, 1), (1, 1, 2)],
            [(0, 1, 1), (1, 2, 0)],
            [(0, 1, 1), (1, 2.5, 1)],
            [(0, 1, 1), (1, 2, 1.5)],
            [(0, 1, 1), (1, '2', 1)],
            [(0, 1, 1), (1, None, 1)],
            [(0, 3, 1), (1, 2, 1)],
            [(0, 3, 3), (1, 4, 2)],
        )
        for rows in cases:
            with self.subTest(rows=rows):
                self.connection.execute('DELETE FROM default_search_counts')
                self.connection.executemany('INSERT INTO default_search_counts VALUES (?, ?, ?)', rows)
                with self.assertRaisesRegex(ValueError, 'make refresh-index'):
                    read_default_counts(self.connection)


if __name__ == '__main__':
    unittest.main()
