"""Response ordering survives indexing, filtering and cursor pagination."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search
from track_query_oracle import CASES, collect_oracle


class ResponseOrderTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        # Deliberately scramble levels, put unknowns first, and reverse project IDs.
        fields = ["zzz_retired", "OSPS-AC-01.01", "build_reproducible", "documentation_achievements",
                  "contribution_requirements", "description_good", "aaa_retired"]
        self.records = [
            {"id": 9, "name": "First", "tiered_percentage": 300, "baseline_tiered_percentage": 100,
             **{key + "_justification": key + " evidence" for key in fields},
             "OSPS-AC-01.01_status": "Met", "interact_justification": "   ", "contribution_justification": None},
            {"id": 2, "name": "Second", "osps_ac_01_01_justification": "Canonical baseline evidence",
             "description_good_justification": "Second evidence"},
        ]
        for record, retired in zip(self.records, ("OSPS-BR-01.02", "osps_br_01_02"), strict=True):
            record[retired + "_justification"] = "Retired unique evidence"
            record[retired + "_status"] = "Met"
        for record in self.records:
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)
        self.expected = [(9, key) for key in ["description_good", "contribution_requirements",
                         "documentation_achievements", "build_reproducible", "OSPS-AC-01.01",
                         "aaa_retired", "zzz_retired"]] + [(2, "description_good"), (2, "osps_ac_01_01")]

    def test_retired_answers_and_statuses_are_excluded_without_mutating_source(self):
        for record, retired in zip(self.records, ("OSPS-BR-01.02", "osps_br_01_02"), strict=True):
            with self.subTest(criterion=retired):
                self.assertEqual(record[retired + "_justification"], "Retired unique evidence")
                self.assertEqual(record[retired + "_status"], "Met")
                self.assertEqual(count_matches(self.connection, "", criterion=retired), 0)
                statuses = self.connection.execute(
                    "SELECT statuses FROM project_assessments WHERE project_id=?", (record["id"],)
                ).fetchone()[0]
                self.assertNotIn(retired, json.loads(statuses))
                self.assertEqual(self.connection.execute(
                    "SELECT count(*) FROM criterion_statuses WHERE criterion=?", (retired,)
                ).fetchone()[0], 0)
        self.assertEqual(count_matches(self.connection, "Retired unique"), 0)
        self.assertEqual(count_matches(self.connection, ""), len(self.expected))

    def test_stores_catalog_order_per_project_with_aliases_and_unknowns_last(self):
        rows = self.connection.execute("SELECT project_id,criterion FROM justifications ORDER BY id").fetchall()
        self.assertEqual([tuple(row) for row in rows], self.expected)
        shared = search(self.connection, "", criterion="contribution_requirements")["rows"]
        self.assertEqual(len(shared), 1)
        self.assertEqual(shared[0]["levels"], ["passing", "silver"])
        self.assertEqual(shared[0]["text"], "contribution_requirements evidence")

    def test_browse_and_text_search_paginate_in_the_same_fixed_order(self):
        for query in ("", "evidence", "ev"):
            with self.subTest(query=query):
                rows, after = [], 0
                while True:
                    page = search(self.connection, query, limit=2, after=after)
                    rows.extend(page["rows"])
                    if not page["has_more"]:
                        break
                    after = page["next_after"]
                self.assertEqual([(row["project_id"], row["criterion"]) for row in rows], self.expected)
                self.assertEqual([row["id"] for row in rows], list(range(1, 10)))
                self.assertEqual(count_matches(self.connection, query), len(self.expected))
        filtered = search(self.connection, "", level="silver")["rows"]
        self.assertEqual([row["criterion"] for row in filtered],
                         ["contribution_requirements", "documentation_achievements"])
        self.assertEqual([row["id"] for row in filtered], [2, 3])

    def test_raw_snapshot_oracle_tracks_catalog_order(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "projects.json"
            snapshot.write_text("[\n" + ",\n".join(json.dumps(record, sort_keys=True) for record in self.records) + "\n]\n")
            expected = collect_oracle(snapshot)
        for case in CASES:
            with self.subTest(case=case["name"]):
                self.assertEqual(matching_ids(self.connection, case["query"], **case["filters"]), expected[case["name"]])
