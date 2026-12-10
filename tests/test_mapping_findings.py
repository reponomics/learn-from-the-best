import copy
import gzip
import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_mappings import analyze, collect_projects, field_value, mapping_pairs, package
from findings import FindingsUnavailable
from mapping_findings import MappingFindings, validate_artifact
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication

SOURCE = "osps_te_01_01"
TARGET = "review"
PAIR = SOURCE + ":" + TARGET


def fixture():
    criteria = [{"criterion_id": SOURCE, "aliases": ["OSPS-TE-01.01"], "level": "baseline-1", "description": "Require review"},
                {"criterion_id": "osps_te_02_01", "aliases": ["OSPS-TE-02.01"], "level": "baseline-2", "description": "Other baseline"},
                {"criterion_id": TARGET, "aliases": [], "level": "passing", "description": "Review SHOULD be used", "met_url_required": False},
                {"criterion_id": TARGET, "aliases": [], "level": "silver", "description": "Review MUST be used", "met_url_required": True},
                {"criterion_id": "other", "aliases": [], "level": "gold", "description": "Other target"}]
    mappings = [{"source_criterion": SOURCE, "target_criterion": TARGET,
                 "confidence_met": 3, "confidence_unmet": 2, "confidence_na": [1, "Unmet"]},
                {"source_criterion": SOURCE, "target_criterion": "other",
                 "confidence_met": 3, "confidence_unmet": 0, "confidence_na": 0}]
    statuses = [("Met", "Met"), ("Met", "Unmet"), ("Unmet", "Unmet"), ("N/A", "Unmet"), ("N/A", "N/A"),
                ("Met", "?"), ("?", "Met"), ("?", "Met"), ("Unmet", "Met"), ("N/A", "?"), (None, None), ("Met", "Met")]
    records = [{"id": index, "name": f"Project {index}", "OSPS-TE-01.01_status": source,
                "OSPS-TE-01.01_justification": "Recorded source", "review_status": target,
                "review_justification": "Recorded target", "project_entry_license": "CC-BY-3.0+",
                "project_entry_attribution": "Contributors"} for index, (source, target) in enumerate(statuses, 1)]
    records[0]["review_justification"] = f"Recorded source [{SOURCE}]"
    records[6]["OSPS-TE-02.01_status"] = "Met"
    records[8]["OSPS-TE-01.01_justification"] = "Recorded target [review]"
    acquisition = {"sha256": "a" * 64, "completed_at": "2026-12-01T04:18:33Z", "projects": len(records),
                   "source": "https://www.bestpractices.dev/projects.json", "attribution": "Contributors",
                   "license_note": "CC-BY-3.0+", "limitation": "Paginated acquisition"}
    return criteria, mappings, records, acquisition


class MappingFindingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.criteria, self.mappings, self.records, self.acquisition = fixture()
        self.data = package(iter(self.records), self.criteria, self.mappings, self.acquisition)
        self.path = self.root / "mapping-fixture.json"
        self.path.write_text(json.dumps(self.data))
        self.reader = MappingFindings(self.path)
        self.query = urlencode({"pair": PAIR})

    def test_population_confidence_status_flip_and_credit_are_distinct(self):
        result = self.reader.detail(self.query)
        self.assertEqual(result["population"], {"all": 12, "baseline": 10, "selected": 10})
        pair = result["pair"]
        self.assertEqual(pair["counts"], {"population": 10, "no_source": 1, "skipped": 0, "missing_target": 2,
                                          "comparable": 7, "agree": 4, "disagree": 3, "marked": 2, "marked_excluded": 0})
        self.assertEqual(pair["agreement_percent"], 57.14)
        self.assertEqual(pair["target"]["levels"], ["passing", "silver"])
        self.assertEqual(len(pair["target"]["wording"]), 2)
        self.assertEqual(pair["rules"][2], {"source_status": "N/A", "target_status": "Unmet", "confidence": 1})
        strong = self.reader.detail(self.query + "&confidence=3")["pair"]["counts"]
        self.assertEqual((strong["comparable"], strong["agree"], strong["disagree"], strong["skipped"]), (3, 2, 1, 5))
        all_projects = self.reader.detail(self.query + "&population=all")
        self.assertEqual(all_projects["pair"]["counts"]["no_source"], 3)
        other = self.reader.detail(urlencode({"pair": SOURCE + ":other"}))["pair"]
        self.assertEqual(other["counts"]["skipped"], 5)
        self.assertIsNone(other["agreement_percent"])
        # The justified Unmet answer is still an Unmet answer for this study.
        evidence = self.reader.projects(self.query + "&outcome=agree&source_status=Unmet")["projects"]
        self.assertEqual(evidence[0]["id"], 3)
        self.assertEqual(evidence[0]["target"], {"status": "Unmet", "text": "Recorded target"})

    def test_markers_in_either_direction_and_matrix_cell_evidence(self):
        unmarked = self.reader.detail(self.query + "&reuse=unmarked")["pair"]
        self.assertEqual((unmarked["counts"]["population"], unmarked["counts"]["marked_excluded"], unmarked["counts"]["comparable"]), (8, 2, 5))
        for reuse in ("all", "unmarked"):
            detail = self.reader.detail(self.query + "&reuse=" + reuse)["pair"]
            matrix = detail["matrix"]
            for row, source in enumerate(matrix["statuses"]):
                for column, target in enumerate(matrix["statuses"]):
                    query = self.query + "&" + urlencode({"reuse": reuse, "outcome": "all", "source_status": source, "target_status": target})
                    self.assertEqual(self.reader.projects(query)["total"], matrix["cells"][row][column])
        flipped = self.reader.projects(self.query + "&outcome=agree&source_status=N%2FA")["projects"][0]
        self.assertEqual((flipped["expected"], flipped["confidence"], flipped["target"]["status"]), ("Unmet", 1, "Unmet"))
        self.assertEqual(flipped["project_entry_attribution"], "Contributors")
        unknown = self.reader.projects(self.query + "&outcome=no_source")["projects"][0]
        self.assertEqual((unknown["expected"], unknown["confidence"]), (None, 0))

    def test_wording_keeps_url_requirements_specific_to_each_published_level(self):
        pair = self.reader.detail(self.query)["pair"]
        self.assertEqual(pair["target"]["wording"], [
            {"level": "passing", "description": "Review SHOULD be used", "met_url_required": False},
            {"level": "silver", "description": "Review MUST be used", "met_url_required": True},
        ])
        self.assertIs(pair["target"]["met_url_required"], False)
        self.assertNotIn("met_url_required", pair["source"])
        self.assertNotIn("met_url_required", pair["source"]["wording"][0])

    def test_alias_conflicts_status_validation_and_source_population(self):
        definition = self.data["pairs"][0]["source"]
        self.assertEqual(field_value({SOURCE + "_status": "Met", "OSPS-TE-01.01_status": "Met"}, definition, "_status"), "Met")
        for record, suffix in [({SOURCE + "_status": "Met", "OSPS-TE-01.01_status": "Unmet"}, "_status"),
                               ({SOURCE + "_status": "Invalid"}, "_status"),
                               ({SOURCE + "_justification": 4}, "_justification")]:
            with self.assertRaises(ValueError):
                field_value(record, definition, suffix)
        with self.assertRaises(ValueError):
            collect_projects([self.records[0], self.records[0]], self.data["pairs"], self.criteria)
        with self.assertRaises(ValueError):
            package([], self.criteria, self.mappings, self.acquisition)
        for bad in ([4, "Met"], [1, "?"], True):
            with self.assertRaises(ValueError):
                mapping_pairs(self.criteria, [{**self.mappings[0], "confidence_met": bad}])
        with self.assertRaises(ValueError):
            mapping_pairs(self.criteria, [self.mappings[0], self.mappings[0]])
        for value in (False, 0, [], {}):
            with self.subTest(justification=value), self.assertRaises(ValueError):
                field_value({SOURCE + "_justification": value}, definition, "_justification")

    def test_pagination_and_outcomes_reconcile_with_rankings(self):
        records = [{**self.records[1], "id": index} for index in range(1, 67)]
        self.path.write_text(json.dumps(package(reversed(records), self.criteria, self.mappings, {**self.acquisition, "projects": 66})))
        ids, cursor = [], 0
        for _ in range(3):
            page = self.reader.projects(self.query + f"&after={cursor}")
            self.assertEqual(page["total"], 66)
            ids.extend(row["id"] for row in page["projects"])
            cursor = page["next_after"]
        self.assertEqual(ids, list(range(1, 67)))
        self.assertFalse(page["has_more"])
        self.assertEqual(self.reader.projects(self.query + "&after=100")["next_after"], 100)
        summary = self.reader.summary("")
        self.assertEqual(summary["pairs"][0]["id"], PAIR)
        self.assertEqual(summary["pairs"][0]["counts"]["disagree"], len(ids))

    def test_bad_queries_corrupt_artifact_and_recovery(self):
        for query in ("population=none", "confidence=0", "confidence=4", "reuse=bad", "unknown=1", "confidence=1&confidence=3"):
            with self.assertRaises(ValueError):
                self.reader.summary(query)
        for query in ("pair=missing", self.query + "&outcome=bad", self.query + "&source_status=bad", self.query + "&after=-1"):
            with self.assertRaises(ValueError):
                self.reader.projects(query)
        self.path.unlink()
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")
        for data in ({}, {**self.data, "format_version": 2}):
            self.path.write_text(json.dumps(data))
            with self.assertRaises(FindingsUnavailable):
                self.reader.summary("")
        corrupt = copy.deepcopy(self.data)
        corrupt["pairs"][0]["statistics"]["baseline"]["cells"][0][0] += 1
        with self.assertRaisesRegex(ValueError, "reconcile"):
            validate_artifact(corrupt)
        duplicated = copy.deepcopy(self.data)
        duplicated["pairs"].append(copy.deepcopy(duplicated["pairs"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate mapping pair"):
            validate_artifact(duplicated)
        self.path.write_text(json.dumps(self.data))
        self.assertEqual(self.reader.summary("")["population"]["selected"], 10)

    def test_reproducible_gzip_reports_hashes_and_snapshot_validation(self):
        snapshot = self.root / "projects.json"
        snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in self.records) + "\n]\n")
        acquisition = snapshot.with_name("acquisition.json")
        acquisition.write_text(json.dumps(self.acquisition))
        output = self.root / "generated.json.gz"
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(snapshot, self.root, output, self.root / "reports")
        self.acquisition["sha256"] = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        acquisition.write_text(json.dumps(self.acquisition))
        self.root.joinpath("reports").mkdir(exist_ok=True)
        self.root.joinpath("reports/report.md").write_text("Obsolete generated prose")
        with patch("analyze_mappings.load_sources", return_value=(self.criteria, self.mappings, {}, {})):
            analyze(snapshot, self.root, output, self.root / "reports")
            first = {path.name: path.read_bytes() for path in [output, *self.root.joinpath("reports").iterdir()]}
            analyze(snapshot, self.root, output, self.root / "reports")
            second = {path.name: path.read_bytes() for path in [output, *self.root.joinpath("reports").iterdir()]}
        self.assertEqual(first, second)
        self.assertEqual(json.loads(gzip.decompress(first["generated.json.gz"]))["snapshot"]["projects"], 12)
        summary = json.loads(first["summary.json"])
        self.assertEqual(summary["population"], {"projects": 12, "baseline_projects": 10})
        self.assertEqual(summary["mapping_pairs"], 2)
        self.assertEqual(summary["default_project_mapping_counts"]["disagree"], 3)
        self.assertEqual(summary["default_project_mapping_counts"]["comparable"], 7)
        self.assertNotIn("report.md", first)
        self.assertNotIn(b"snapshot_sha256", first["rankings.csv"])
        self.assertNotIn("Recorded source", json.dumps(summary))
        self.assertEqual(MappingFindings(output).summary("")["population"]["selected"], 10)

    def test_both_http_adapters_query_parity_head_and_retry(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, mapping_findings_path=self.path)
        with SearchServer(database, 0, mapping_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, query, expected in [("/api/mapping-findings", "", 200),
                                              ("/api/mapping-pair", self.query + "&confidence=3", 200),
                                              ("/api/mapping-finding-projects", self.query, 200),
                                              ("/api/mapping-finding-projects", self.query + "&outcome=all&source_status=%3F", 200),
                                              ("/api/mapping-findings", "reuse=bad", 400),
                                              ("/api/mapping-pair", "pair=bad", 400)]:
                    status, body, _headers = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/mapping-pair?{self.query}", method="HEAD")) as response:
                    self.assertEqual(response.read(), b"")
                self.path.write_text("{}")
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/mapping-findings"})[0], 503)
                self.path.write_text(json.dumps(self.data))
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/mapping-findings"})[0], 200)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
