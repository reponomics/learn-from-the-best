"""Project queries agree with independent raw-record expectations."""

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import load_projects, read_snapshot
from project_query import project_count, project_predicate, project_search
from search_core import INDEX_SCHEMA, SCHEMA

# Fixed regression scenarios, independent of the benchmark workload.
CASES = [
    {"name": "fuzzing_and_reproducible", "conditions": (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", ""))},
    {"name": "ci_without_added_tests", "conditions": (("test_continuous_integration", "Met", ""), ("tests_are_added", "Unmet", ""))},
    {"name": "build_na_with_common_tools", "conditions": (("build", "N/A", ""), ("build_common_tools", "Met", ""))},
    {"name": "multiple_passing_statuses", "conditions": (("test", "Met", ""), ("license_location", "Met", ""), ("repo_public", "Met", ""))},
    {"name": "two_unanswered_baseline", "conditions": (("OSPS-AC-01.01", "?", ""), ("OSPS-AC-02.01", "?", ""))},
    {"name": "contradictory_statuses", "conditions": (("build_reproducible", "Met", ""), ("build_reproducible", "Unmet", ""))},
    {"name": "filtered_fuzzing", "conditions": (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", "")),
     "tiered_range": (200, 300), "date_filter": ("updated_at", "2020-01-01", None)},
    {"name": "status_and_substring", "conditions": (("dynamic_analysis", "Met", "sanitizer"), ("test", "Met", ""))},
]


def raw_status(value):
    if value is None or value == "":
        return "No status"
    return {"0": "?", "1": "Unmet", "2": "N/A", "3": "Met"}.get(str(value), str(value))


def raw_text(record, criterion):
    value = record.get(criterion + "_justification")
    return value if isinstance(value, str) and value.strip() else ""


def raw_condition_matches(record, condition):
    criterion, status, text = condition
    field = criterion + "_status"
    if status is not None and (field not in record or raw_status(record[field]) != status):
        return False
    return not text or text.casefold() in raw_text(record, criterion).casefold()


def raw_date_matches(record, date_filter):
    if date_filter is None:
        return True
    field, lower, upper = date_filter
    value = record.get(field)
    if value is None:
        return False
    day = datetime.fromisoformat(value).astimezone(timezone.utc).date().isoformat()
    return (lower is None or day >= lower) and (upper is None or day <= upper)


def raw_range_matches(record, bounds):
    if bounds is None:
        return True
    value = record.get("tiered_percentage")
    return value is not None and bounds[0] <= value <= bounds[1]


def raw_matches(record, case):
    return (all(raw_condition_matches(record, condition) for condition in case["conditions"])
            and raw_range_matches(record, case.get("tiered_range"))
            and raw_date_matches(record, case.get("date_filter")))


def oracle_evidence(record, conditions):
    return [{"criterion": criterion, "status_label": raw_status(record.get(criterion + "_status")),
             "text": raw_text(record, criterion)} for criterion, _status, _text in conditions]


def collect_oracle(snapshot, cases):
    expected = {case["name"]: {"ids": [], "first_page": {}} for case in cases}
    for record in read_snapshot(snapshot):
        for case in cases:
            if not raw_matches(record, case):
                continue
            entry = expected[case["name"]]
            entry["ids"].append(record["id"])
            samples = entry["first_page"]
            samples[record["id"]] = oracle_evidence(record, case["conditions"])
            if len(samples) > 10:
                del samples[max(samples)]
    for entry in expected.values():
        entry["ids"].sort()
    return expected


def query_options(case):
    return {key: case[key] for key in ("tiered_range", "date_filter") if key in case}



def project_records():
    base = {
        "dynamic_analysis_status": 3, "dynamic_analysis_justification": "FUZZ with AddressSanitizer.",
        "build_reproducible_status": "3", "build_reproducible_justification": "   ",
        "test_continuous_integration_status": "Met", "tests_are_added_status": 1,
        "build_status": 2, "build_common_tools_status": "Met",
        "test_status": "Met", "license_location_status": "3", "repo_public_status": 3,
        "OSPS-AC-01.01_status": 0, "OSPS-AC-02.01_status": "?",
        "tiered_percentage": 250, "updated_at": "2020-01-01T00:00:00Z",
    }
    records = [{**base, "id": project_id, "name": f"Project {project_id}",
                "dynamic_analysis_justification": f"Project {project_id}: FUZZ with AddressSanitizer."}
               for project_id in range(1, 33)]
    changes = {
        13: {"dynamic_analysis_justification": "Ordinary checks."},
        14: {"build_reproducible_status": "Unmet"},
        15: {"test_continuous_integration_status": "Unmet"},
        16: {"tests_are_added_status": "Met"},
        17: {"build_status": "Met"},
        18: {"build_common_tools_status": "Unmet"},
        19: {"test_status": "Unmet"},
        20: {"license_location_status": "Unmet"},
        21: {"repo_public_status": "Unmet"},
        22: {"OSPS-AC-01.01_status": "Met"},
        24: {"tiered_percentage": 199},
        25: {"tiered_percentage": None},
        26: {"updated_at": "2019-12-31T12:00:00Z"},
        27: {"updated_at": None},
        28: {"updated_at": "2019-12-31T23:30:00-01:00"},
        29: {"tiered_percentage": 300},
        30: {"tiered_percentage": 200},
        31: {"updated_at": "2020-01-01T00:30:00+01:00"},
    }
    for record in records:
        record.update(changes.get(record["id"], {}))
    del records[22]["OSPS-AC-02.01_status"]
    del records[31]["build_reproducible_status"]
    records.append({"id": 33, "name": "No recorded answers"})
    # Input order must not determine project pagination order.
    return list(reversed(records))


class ProjectQueryIntegrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.snapshot = Path(directory.name) / "projects.json"
        self.snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in project_records()) + "\n]\n")
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        load_projects(self.connection, self.snapshot)
        self.connection.executescript(INDEX_SCHEMA)

    def test_query_matrix_matches_raw_snapshot(self):
        expected = collect_oracle(self.snapshot, CASES)
        exclusions = {
            "fuzzing_and_reproducible": {13, 14, 32},
            "ci_without_added_tests": {15, 16},
            "build_na_with_common_tools": {17, 18},
            "multiple_passing_statuses": {19, 20, 21},
            "two_unanswered_baseline": {22, 23},
            "contradictory_statuses": set(range(1, 33)),
            "filtered_fuzzing": {13, 14, 24, 25, 26, 27, 31, 32},
            "status_and_substring": {13, 19},
        }
        for case in CASES:
            with self.subTest(case=case["name"]):
                reference = expected[case["name"]]
                # Anchor the oracle to deliberately constructed matches and near misses.
                self.assertEqual(reference["ids"], sorted(set(range(1, 33)) - exclusions[case["name"]]))
                self.assert_query_matches(case, reference)

    def assert_query_matches(self, case, expected):
        conditions, options = case["conditions"], query_options(case)
        where, parameters = project_predicate(conditions, **options)
        actual = [row[0] for row in self.connection.execute(
            f"SELECT p.id FROM projects p WHERE {where} ORDER BY p.id", parameters)]
        self.assertEqual(actual, expected["ids"])
        self.assertEqual(project_count(self.connection, conditions, **options), len(expected["ids"]))
        first = project_search(self.connection, conditions, **options)
        self.assertEqual([project["id"] for project in first["projects"]], expected["ids"][:10])
        self.assertEqual(first["has_more"], len(expected["ids"]) > 10)
        for project in first["projects"]:
            evidence = [{key: answer[key] for key in ("criterion", "status_label", "text")}
                        for answer in project["evidence"]]
            self.assertEqual(evidence, expected["first_page"][project["id"]])
        self.assert_remaining_pages(conditions, options, expected["ids"], first)

    def assert_remaining_pages(self, conditions, options, expected_ids, first):
        page = first
        actual = [project["id"] for project in page["projects"]]
        # Bound the traversal so a broken cursor fails instead of hanging CI.
        for offset in range(10, len(expected_ids), 10):
            cursor = page["next_after"]
            self.assertTrue(page["has_more"])
            page = project_search(self.connection, conditions, after=cursor, **options)
            ids = [project["id"] for project in page["projects"]]
            self.assertEqual(ids, expected_ids[offset:offset + 10])
            self.assertGreater(page["next_after"], cursor)
            actual.extend(ids)
        self.assertFalse(page["has_more"])
        self.assertEqual(actual, expected_ids)
        empty = project_search(self.connection, conditions, after=page["next_after"], **options)
        self.assertEqual(empty["projects"], [])
        self.assertEqual(empty["next_after"], page["next_after"])
        self.assertFalse(empty["has_more"])


if __name__ == "__main__":
    unittest.main()
