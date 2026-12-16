"""Prepared browse totals match search semantics and remain transactionally replaceable."""

import itertools
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from default_counts import read_default_counts, refresh_default_counts
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary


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
        criterion_original = list(self.connection.execute("SELECT * FROM criterion_search_counts"))
        with self.assertRaisesRegex(RuntimeError, 'abort preparation'):
            with self.connection:
                self.connection.execute('DELETE FROM criterion_statuses')
                refresh_default_counts(self.connection)
                self.assertEqual(read_default_counts(self.connection)[True], original[False])
                raise RuntimeError('abort preparation')
        self.assertEqual(read_default_counts(self.connection), original)
        self.assertEqual(list(self.connection.execute("SELECT * FROM criterion_search_counts")), criterion_original)
        self.assertEqual(self.connection.execute('SELECT count(*) FROM criterion_statuses').fetchone()[0], 3)
        with self.connection:
            self.connection.execute('DELETE FROM criterion_statuses')
            refresh_default_counts(self.connection)
        self.assertEqual(read_default_counts(self.connection)[True], original[False])

    def test_prepared_counts_match_scan_for_every_badge_checkbox_combination(self):
        for record in (
            {'id': 1, 'description_good_status': 'Met', 'description_good_justification': 'Evidence',
             'contribution_requirements_status': 'Met', 'dynamic_analysis_status': 'Met',
             'OSPS-AC-01.01_status': 'Met', 'OSPS-AC-01.01_justification': 'Account'},
            {'id': 2, 'unknown_metal_status': 'Met', 'unknown_metal_justification': 'Unknown',
             'OSPS-UNKNOWN_status': 'Met', 'OSPS-UNKNOWN_justification': 'Unknown baseline'},
            {'id': 3, 'osps_ac_01_01_justification': 'Alias without a status'},
            {'id': 4, 'build_reproducible_justification': 'Gold without a status'},
            {'id': 5},
        ):
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)
        def selections(levels):
            return ['all', 'none', *[','.join(group) for size in (1, 2, 3)
                                     for group in itertools.combinations(levels, size)]]
        for metal, baseline, include_empty in itertools.product(
                selections(('passing', 'silver', 'gold')),
                selections(('baseline-1', 'baseline-2', 'baseline-3')), (False, True)):
            filters = {'series_levels': (metal, baseline), 'include_empty': include_empty}
            with self.subTest(**filters):
                expected = {'total': count_matches(self.connection, '', **filters),
                            'projects_total': count_matches(self.connection, '', distinct_projects=True, **filters)}
                self.assertEqual(count_summary(self.connection, '', **filters), expected)

    def test_legacy_indexes_fall_back_to_exact_counts(self):
        self.populate()
        self.connection.execute('DROP TABLE criterion_search_counts')
        self.assertEqual(count_summary(self.connection, '', include_empty=True, track='metal'),
                         {'total': 5, 'projects_total': 3})

    def test_sparse_populated_selections_fit_a_bounded_query_budget(self):
        self.connection.executemany('INSERT INTO projects (id) VALUES (?)',
                                    ((project,) for project in range(1, 3001)))
        rows = [(project, f'unrelated_{index}', 'Evidence', 'evidence')
                for project in range(1, 3001) for index in range(4)]
        rows.extend([(1, 'build_reproducible', 'Evidence', 'evidence'),
                     (1, 'dynamic_analysis', 'Evidence', 'evidence'),
                     (2, 'dynamic_analysis', 'Evidence', 'evidence'),
                     (1, 'OSPS-AC-01.01', 'Evidence', 'evidence'),
                     (1, 'osps_ac_02_01', 'Evidence', 'evidence'),
                     (2, 'osps_ac_01_01', 'Evidence', 'evidence')])
        self.connection.executemany(
            'INSERT INTO justifications (project_id,criterion,text,search_text) VALUES (?,?,?,?)', rows)
        refresh_default_counts(self.connection)

        for filters, expected in (
            ({'criterion': 'build_reproducible'}, {'total': 1, 'projects_total': 1}),
            ({'criterion': ('build_reproducible', 'dynamic_analysis')}, {'total': 3, 'projects_total': 2}),
            ({'category': 'baseline:Access Control'}, {'total': 3, 'projects_total': 2}),
            ({'category': ('baseline:Access Control', 'Access Control')}, {'total': 3, 'projects_total': 2}),
        ):
            with self.subTest(**filters):
                # A sparse selection should not inspect every project's unrelated
                # responses. Count SQLite instructions, independently of host speed.
                budget = iter([0] * 20)
                self.connection.set_progress_handler(lambda budget=budget: next(budget, 1), 1000)
                try:
                    self.assertEqual(count_summary(
                        self.connection, '', **filters,
                        series_levels=('silver,gold', 'all')), expected)
                finally:
                    self.connection.set_progress_handler(None, 0)

    def test_unpopulated_summaries_fall_back_and_default_validation_stays_independent(self):
        self.populate()
        self.connection.execute('UPDATE criterion_search_counts SET total=0')
        self.assertEqual(count_summary(self.connection, '', include_empty=True),
                         {'total': 5, 'projects_total': 3})
        self.connection.execute('DELETE FROM criterion_search_counts')
        self.assertEqual(count_summary(self.connection, '', include_empty=True, track='metal'),
                         {'total': 5, 'projects_total': 3})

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
