"""Track searches agree with raw records across indexing, counts and pagination."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import build
from search_core import connect_database, count_matches, matching_ids, search
from track_query_oracle import CASES, collect_oracle


def fixture_records():
    # More than two default pages for every nonempty scenario. Reverse project IDs
    # and scramble fields so that ordering cannot accidentally follow either one.
    records = []
    for number in range(72):
        records.append({
            "id": 100 - number,
            "name": f"Track fixture {number}",
            "tiered_percentage": 300,
            "baseline_tiered_percentage": 100,
            "zzz_unknown_justification": "Unknown Security response",
            "OSPS-AC-01.01_status": "3" if number % 2 else "Met",
            "OSPS-AC-01.01_justification": "Baseline SECURITY response",
            "dynamic_analysis_status": "Met",
            "dynamic_analysis_justification": "Security fuzzing",
            "description_good_justification": "Project description",
            "osps_ac_02_01_justification": "Canonical baseline Security response",
            "OSPS-BR-01.02_status": "Met",
            "OSPS-BR-01.02_justification": "Retired Security response",
            "osps_br_01_02_justification": "Retired alias Security response",
            "interact_justification": "   ",
            "contribution_requirements_justification": None,
        })
    # Boundary and unknown progress values, unanswered participation, and text
    # misses ensure the oracle is checking actual filtering as well as ordering.
    records[-1]["tiered_percentage"] = None
    records[-2]["tiered_percentage"] = 199
    records[-3]["baseline_tiered_percentage"] = None
    records[-4]["baseline_tiered_percentage"] = 99
    records[-5]["OSPS-AC-01.01_status"] = "?"
    records[-5]["OSPS-BR-01.02_status"] = "?"
    records[-6]["OSPS-AC-01.01_justification"] = "No matching substring"
    records[-7]["tiered_percentage"] = 299
    records[-8]["baseline_tiered_percentage"] = 300
    return records


class TrackQueryIntegrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        snapshot = root / "projects.json"
        snapshot.write_text("[\n" + ",\n".join(json.dumps(record, sort_keys=True)
                                              for record in fixture_records()) + "\n]\n")
        self.expected = collect_oracle(snapshot)
        database = root / "search.sqlite"
        with redirect_stdout(io.StringIO()):
            build(snapshot, database)
        self.connection = connect_database(database)
        self.addCleanup(self.connection.close)

    def test_track_matrix_matches_raw_records_and_two_pages(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                expected = self.expected[case["name"]]
                if case["name"] == "retired_baseline":
                    self.assertEqual(expected, [])
                else:
                    self.assertGreater(len(expected), 60)
                query, filters = case["query"], case["filters"]
                self.assertEqual(matching_ids(self.connection, query, **filters), expected)
                self.assertEqual(count_matches(self.connection, query, **filters), len(expected))
                first = search(self.connection, query, **filters)
                self.assertEqual([row["id"] for row in first["rows"]], expected[:30])
                self.assertEqual(first["has_more"], len(expected) > 30)
                second = search(self.connection, query, after=first["next_after"], **filters)
                self.assertEqual([row["id"] for row in second["rows"]], expected[30:60])
                self.assertEqual(second["has_more"], len(expected) > 60)
