import copy
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings_store import FindingsUnavailable
from missing_url_findings import LEVELS, MissingUrlFindings, validate_artifact
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


def fixture():
    snapshot = {"sha256": "a" * 64, "catalog_revision": "b" * 40, "projects": 6,
                "acquired_at": "2026-12-01T04:18:33+00:00", "acquisition_started_at": "2026-12-01T04:02:11+00:00",
                "acquisition_completed_at": "2026-12-01T04:18:33+00:00", "analysis_completed_at": "2026-12-03T12:00:00+00:00"}
    populations = [{"level": level, "eligible_assessments": 2, "score_mismatch_excluded": 0,
                    "verified_assessments": 2, "matching_assessments": 1, "matching_responses": 2,
                    "justification_qualified_responses": 2, "justification_qualified_assessments": 1,
                    "assessments_with_only_qualified_url_conditions": 1, "only_url_responses": 2,
                    "only_url_condition_count_distribution": {"2": 1}} for level in LEVELS]
    rankings = [{"level": level, "criterion": key, "assessments": 1, "justification_qualified": 1,
                 "only_url_assessments": 1} for level in LEVELS for key in ("alpha", "beta")]
    return {"format_version": 1, "snapshot": snapshot, "levels": populations, "rankings": rankings}


class MissingUrlFindingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "missing-urls.json"
        self.data = fixture()
        self.write(self.data)
        self.reader = MissingUrlFindings(self.path)

    def write(self, data):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data))
        temporary.replace(self.path)

    def test_summary_is_aggregate_only_and_pins_generation(self):
        result = self.reader.summary("")
        self.assertEqual(set(result), {"snapshot", "levels", "rankings"})
        self.assertEqual(result["levels"], self.data["levels"])
        self.assertEqual(self.reader.summary("generation=" + result["snapshot"]["generation"]), result)
        self.assertNotIn("project_id", json.dumps(result))
        self.assertNotIn("justification\"", json.dumps(result))
        self.assertNotIn("project_name", json.dumps(result))

    def test_new_artifact_exposes_missing_link_rankings_separately_from_completion_subset(self):
        self.data.update(format_version=2, missing_link_rankings=[
            {"level": "silver", "criterion": "alpha", "assessments": 6}])
        self.write(self.data)
        result = self.reader.summary("")
        self.assertEqual(result["missing_link_rankings"], self.data["missing_link_rankings"])
        self.assertEqual(result["rankings"][2]["only_url_assessments"], 1)
        for row in [None, {}, {"level": "other", "criterion": "alpha", "assessments": 1},
                    {"level": "silver", "criterion": "<script>", "assessments": 1},
                    *[{"level": "silver", "criterion": "alpha", "assessments": count}
                      for count in (0, -1, True, 1.5, 7)],
                    {"level": "silver", "criterion": "alpha", "assessments": 1, "project_ids": [1]}]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                validate_artifact({**self.data, "missing_link_rankings": [row]})
        for value in (None, self.data["missing_link_rankings"] * 2):
            with self.subTest(rankings=value), self.assertRaises(ValueError):
                validate_artifact({**self.data, "missing_link_rankings": value})
        with self.assertRaises(ValueError):
            validate_artifact({**self.data, "format_version": 1})
        del self.data["missing_link_rankings"]
        with self.assertRaises(ValueError):
            validate_artifact(self.data)

    def test_query_rejects_filters_individual_requests_and_repeated_parameters(self):
        for query in ("project=1", "level=silver", "generation=", "generation=bad", "generation=a&generation=b"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.summary(query)

    def test_rejects_original_response_content_and_unknown_fields_at_every_level(self):
        for location, field in (((), "responses"), (("snapshot",), "project_name"),
                                (("levels", 0), "project_ids"), (("rankings", 0), "justification")):
            broken = copy.deepcopy(self.data)
            target = broken
            for key in location:
                target = target[key]
            target[field] = "individual source data"
            with self.subTest(location=location), self.assertRaises(ValueError):
                validate_artifact(broken)

    def test_reconciles_denominators_rankings_and_only_url_histograms(self):
        corruptions = [
            (("levels", 0, "eligible_assessments"), 3),
            (("levels", 0, "matching_assessments"), 3),
            (("levels", 0, "justification_qualified_responses"), 3),
            (("levels", 0, "only_url_responses"), 1),
            (("levels", 0, "only_url_condition_count_distribution"), {"2": 2}),
            (("levels", 0, "only_url_condition_count_distribution"), {"3": 1}),
            (("levels", 0, "only_url_condition_count_distribution"), {"0": 1}),
            (("rankings", 0, "only_url_assessments"), 0),
            (("rankings", 0, "assessments"), True),
            (("rankings", 0, "criterion"), "<script>"),
            (("rankings", 0, "criterion"), "beta"),
            (("snapshot", "projects"), 5),
            (("snapshot", "catalog_revision"), "not a revision"),
            (("snapshot", "analysis_completed_at"), "2020-01-01T00:00:00Z"),
            (("levels", 1, "level"), "passing"),
        ]
        for location, value in corruptions:
            broken = copy.deepcopy(self.data)
            target = broken
            for key in location[:-1]:
                target = target[key]
            target[location[-1]] = value
            with self.subTest(location=location, value=value), self.assertRaises(ValueError):
                validate_artifact(broken)

    def test_corrupt_or_missing_artifact_is_unavailable_and_recovers(self):
        self.path.unlink()
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")
        self.path.write_text("bad JSON")
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")
        self.write(self.data)
        self.assertEqual(len(self.reader.summary("")["levels"]), 3)

    def test_http_adapters_get_head_errors_and_no_individual_routes(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, missing_url_findings_path=self.path)
        with SearchServer(database, 0, missing_url_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, query, expected in [("/api/missing-url-findings", "", 200),
                                              ("/api/missing-url-findings", "project=1", 400),
                                              ("/api/missing-url-finding-projects", "", 404),
                                              ("/api/missing-url-finding-responses", "", 404)]:
                    status, body, _ = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/missing-url-findings", method="HEAD")) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.read(), b"")
                self.path.write_text("bad JSON")
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/missing-url-findings"})[0], 503)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
