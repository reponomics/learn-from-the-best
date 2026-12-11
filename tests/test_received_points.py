"""Level-aware scoring filters use one predicate for pages, counts and single projects."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from advanced_filters import parse_advanced_filters
from build_index import insert_project
from criterion_catalog import CATALOG, index_catalog
from response_features import validate_response_features
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary, matching_ids, search


class ReceivedPointsTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        # Same response has different requirements at Passing and Silver.
        self.connection.execute("""UPDATE catalog_levels SET requirement='MUST',
            met_url_required=0,met_justification_required=0,na_justification_required=0
            WHERE criterion_id='warnings_strict'""")
        self.connection.execute("""UPDATE catalog_levels SET requirement='SHOULD',
            met_url_required=1,met_justification_required=1,na_justification_required=1
            WHERE criterion_id='warnings_strict' AND level='silver'""")
        cases = [('Met', ''), ('Met', 'abcde'), ('Met', 'https://example.org'),
                 ('Unmet', 'abcde'), ('Unmet', 'abcd'), ('N/A', ''), ('N/A', 'abcde'),
                 ('?', ''), (None, 'Evidence'), ('Met', '// https://example.org'),
                 ('Met', 'HTTP://example.org'), ('Met', 'http://localhost')]
        for project, (status, text) in enumerate(cases, 1):
            insert_project(self.connection, {'id': project, 'tiered_percentage': 198,
                'warnings_strict_status': status, 'warnings_strict_justification': text})
        self.connection.executescript(INDEX_SCHEMA)

    def check(self, flags, expected, query='', **filters):
        options = {'include_empty': True, 'advanced': parse_advanced_filters(flags), **filters}
        actual, after = [], 0
        while True:
            page = search(self.connection, query, limit=2, after=after, **options)
            actual.extend(row['project_id'] for row in page['rows'])
            if not page['has_more']:
                break
            self.assertGreater(page['next_after'], after)
            after = page['next_after']
        self.assertEqual(actual, expected)
        self.assertEqual(count_summary(self.connection, query, **options),
                         {'total': len(expected), 'projects_total': len(expected)})
        self.assertEqual(count_matches(self.connection, query, **options), len(expected))
        self.assertEqual(count_matches(self.connection, query, distinct_projects=True, **options), len(expected))

    def test_status_is_independent_from_points_and_empty_answers_can_receive_points(self):
        self.check('received_points=1', [1, 2, 3, 6, 7, 10, 11, 12], level='passing')
        self.check('received_points=0', [4, 5, 8, 9], level='passing')
        self.check('received_points=1', [3, 4, 7], level='silver')
        self.check('received_points=0', [1, 2, 5, 6, 8, 9, 10, 11, 12], level='silver')
        self.check('received_points=1', [4], level='silver', statuses=('Unmet',))
        self.check('received_points=0', [1, 2, 10, 11, 12], level='silver', statuses=('Met',))

    def test_selected_levels_are_existential_without_duplicate_responses(self):
        self.check('received_points=1', [1, 2, 3, 4, 6, 7, 10, 11, 12], series_levels=('passing,silver', 'none'))
        self.check('received_points=0', [1, 2, 4, 5, 6, 8, 9, 10, 11, 12], series_levels=('passing,silver', 'none'))
        self.check('received_points=0', [], series_levels=('none', 'all'))
        self.check('received_points=0', [], series_levels=('none', 'none'))
        # Both properties must be true at the same selected level.
        self.check('received_points=1&met_url_required=1', [3, 4, 7], series_levels=('passing,silver', 'none'))
        self.check('received_points=0&met_url_required=0', [4, 5, 8, 9], series_levels=('passing,silver', 'none'))

    def test_projects_text_status_and_evidence_flags_intersect_before_pagination(self):
        for selection in (2, (2,)):
            self.check('received_points=0', [2], project_id=selection, level='silver')
            self.check('received_points=1', [], project_id=selection, level='silver')
        self.check('received_points=0&justification_length=1&justification_url=0', [2, 9, 11, 12], level='silver')
        self.check('received_points=0&justification_present=0', [1, 6, 8, 10], level='silver')
        self.check('received_points=0&justification_url=0', [10, 11], query='example', level='silver')
        self.check('received_points=1', [3], query='example', level='silver', criterion='warnings_strict')
        self.check('received_points=0', [2], level='silver', project_group=(2, 3), tiered_range=(198, 198))
        advanced = parse_advanced_filters('received_points=0')
        self.assertEqual(len(matching_ids(self.connection, 'example', advanced=advanced, level='silver')), 2)

    def test_baseline_integer_status_and_aliases(self):
        key = 'osps_qa_07_01'
        insert_project(self.connection, {'id': 20, key + '_status': 3, key + '_justification': 'https://example.org'})
        insert_project(self.connection, {'id': 21, key + '_status': 1, key + '_justification': ''})
        self.check('received_points=1', [20], series_levels=('none', 'baseline-3'))
        self.check('received_points=0', [21], series_levels=('none', 'baseline-3'))

    def test_public_baseline_alias_and_absent_status_keep_search_parity(self):
        key = 'OSPS-QA-07.01'
        records = [
            {'id': 20, key + '_status': 3, key + '_justification': 'https://example.org'},
            {'id': 21, key + '_justification': 'Evidence without a recorded status'},
            {'id': 22, key + '_status': None, key + '_justification': 'Evidence with null status'},
        ]
        for record in records:
            insert_project(self.connection, record)
        options = {'criterion': key, 'series_levels': ('none', 'baseline-3')}
        self.check('received_points=1', [20], **options)
        self.check('received_points=0', [21, 22], **options)
        for selection in (21, (21,)):
            self.check('received_points=0', [21], project_id=selection, **options)

    def test_suggested_unmet_receives_points(self):
        self.connection.execute("UPDATE catalog_levels SET requirement='SUGGESTED' WHERE criterion_id='warnings_strict'")
        insert_project(self.connection, {'id': 20, 'warnings_strict_status': 'Unmet'})
        self.check('received_points=1', [20], project_id=20, level='passing')

    def test_unrecognized_status_is_browsable_without_an_invented_points_value(self):
        insert_project(self.connection, {'id': 20, 'warnings_strict_status': 'Unexpected',
                                        'warnings_strict_justification': 'Original evidence'})
        self.check('received_points=1', [], project_id=20)
        self.check('received_points=0', [], project_id=20)
        self.check('', [20], project_id=20)

    def test_legacy_index_has_actionable_rebuild_error(self):
        self.connection.execute('DROP TABLE response_points')
        with self.assertRaisesRegex(ValueError, 'refresh-index'):
            validate_response_features(self.connection)

    def test_catalog_replacement_requires_full_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'index.sqlite'
            with sqlite3.connect(database) as destination:
                self.connection.commit()
                self.connection.backup(destination)
            index_catalog(database)
            changed = json.loads(CATALOG.read_text())
            changed['criteria'][0]['met_url_required'] = not changed['criteria'][0]['met_url_required']
            catalog = Path(directory) / 'criteria.json'
            catalog.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'refresh-index'):
                index_catalog(database, catalog)
