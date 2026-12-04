"""Response counts and distinct projects describe the same complete result set."""

import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary
from serve import count_response


class CountSummaryTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        for record in [
            {"id": 1, "tiered_percentage": 300,
             "description_good_justification": "Security Straße", "description_good_status": "Met",
             "OSPS-AC-01.01_justification": "Security account", "OSPS-AC-01.01_status": "Met"},
            {"id": 2, "tiered_percentage": 100,
             "description_good_justification": "Security elsewhere", "description_good_status": "Met"},
            {"id": 3, "description_good_justification": "", "description_good_status": "Met"},
        ]:
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)

    def test_counts_distinct_projects_after_every_response_filter(self):
        cases = [
            ("", {}, (3, 2)),
            ("", {"include_empty": True}, (4, 3)),
            ("SECURITY", {}, (3, 2)),
            ("se", {}, (3, 2)),
            ("STRASSE", {}, (1, 1)),
            ("", {"criterion": "description_good"}, (2, 2)),
            ("security", {"tiered_range": (300, 300)}, (2, 1)),
            ("", {"series_levels": ("none", "all")}, (1, 1)),
            ("absent", {}, (0, 0)),
            ("", {"project_id": 1}, (2, 1)),
            ("", {"project_id": 3}, (0, 0)),
            ("", {"project_id": 3, "include_empty": True}, (1, 1)),
            ("security", {"project_id": 3, "include_empty": True}, (0, 0)),
            ("", {"project_id": 999}, (0, 0)),
        ]
        for query, filters, expected in cases:
            with self.subTest(query=query, filters=filters):
                result = {"total": expected[0], "projects_total": expected[1]}
                self.assertEqual(count_summary(self.connection, query, **filters), result)
                # Keep the existing integer count API and the development adapter aligned.
                self.assertEqual(count_matches(self.connection, query, **filters), expected[0])
                self.assertEqual(count_matches(self.connection, query, True, **filters), expected[1])
                response = count_response(self.connection, query, **filters)
                self.assertEqual({key: response[key] for key in result}, result)

    def test_invalid_project_scope_is_rejected(self):
        for filters in ({"include_empty": 1}, {"project_id": 0}, {"project_id": True}):
            with self.subTest(filters=filters), self.assertRaises(ValueError):
                count_summary(self.connection, "", **filters)
