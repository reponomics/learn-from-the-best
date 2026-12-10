import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_baseline_hurdles import normalize_record, normalized_field, recorded_scores
from analyze_hurdles import percentage
from baseline_findings import BASELINE_LEVELS, BaselineFindings
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication

ROOT = Path(__file__).resolve().parents[1]


class BaselineHurdlesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        criteria = json.loads((ROOT / "findings/catalog/criteria.json").read_text())["criteria"]
        self.definitions = [[c for c in criteria if c["level"] == level] for level in BASELINE_LEVELS]

    def record(self, project_id, missing):
        record = {"id": project_id, "name": f"Project {project_id}"}
        for index, criteria in enumerate(self.definitions, 1):
            remaining = sum(c["criterion_id"] in missing for c in criteria)
            record[f"badge_percentage_baseline_{index}"] = percentage(len(criteria) - remaining, len(criteria))
            for criterion in criteria:
                alias = criterion["aliases"][0]
                record[alias + "_status"] = missing.get(criterion["criterion_id"], 3)
        return record

    def build(self):
        records = [self.record(1, {"osps_ac_03_01": 0}),
                   self.record(2, {"osps_br_06_01": 2}),
                   self.record(3, {"osps_qa_07_01": 1}),
                   self.record(4, {"osps_ac_03_01": 1, "osps_qa_07_01": 1}),
                   self.record(5, {"osps_qa_07_01": 1})]
        # A mismatch at a completed prerequisite excludes the assessment too.
        records[-1][self.definitions[0][0]["aliases"][0] + "_status"] = 0
        snapshot = self.root / "projects.json"
        snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in records) + "\n]\n")
        acquisition = {"sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(), "projects": len(records),
                       "completed_at": "2026-12-08T21:17:20Z", "attribution": "Contributors",
                       "license_note": "CDLA-Permissive-2.0", "source": "https://www.bestpractices.dev/projects.json"}
        (self.root / "acquisition.json").write_text(json.dumps(acquisition))
        self.output = self.root / "results"
        subprocess.run([sys.executable, str(ROOT / "findings/baseline-requirements/run.py"), "--snapshot", str(snapshot),
                        "--output-dir", str(self.output)], check=True, capture_output=True)
        self.path = self.output / "baseline-hurdles.json"
        return BaselineFindings(self.path)

    def test_normalizes_aliases_and_integer_statuses_without_changing_original(self):
        record = self.record(1, {"osps_qa_07_01": 1})
        normalized = normalize_record(record, self.definitions)
        self.assertEqual(normalized["osps_qa_07_01_status"], "Unmet")
        self.assertNotIn("osps_qa_07_01_status", record)
        criterion = self.definitions[0][0]
        record[criterion["criterion_id"] + "_status"] = "Met"
        self.assertEqual(normalized_field(record, criterion, "_status"), "Met")
        record[criterion["criterion_id"] + "_status"] = "Unmet"
        with self.assertRaisesRegex(ValueError, "Conflicting aliases"):
            normalized_field(record, criterion, "_status")
        self.assertIsNone(normalized_field({}, criterion, "_justification"))
        with self.assertRaisesRegex(ValueError, "Baseline percentage"):
            recorded_scores({"id": 1})

    def test_runner_reconciles_all_levels_and_publishes_normalized_evidence(self):
        findings = self.build()
        one = findings.summary("level=baseline-1")
        two = findings.summary("level=baseline-2")
        three = findings.summary("")
        self.assertEqual([result["cohort"]["criteria_count"] for result in (one, two, three)], [24, 19, 21])
        self.assertEqual([result["cohort"]["denominator"] for result in (one, two, three)], [2, 1, 1])
        self.assertEqual(three["cohort"]["prerequisite_excluded"], 1)
        self.assertEqual(three["cohort"]["score_mismatch_excluded"], 1)
        self.assertEqual(three["ranking"][0]["criterion"], "osps_qa_07_01")
        self.assertEqual(two["ranking"][0]["reasons"], {"na_missing_justification": 1})
        evidence = findings.projects("criterion=osps_qa_07_01")
        self.assertEqual([(p["id"], p["status"]) for p in evidence["projects"]], [(3, "Unmet")])
        self.assertEqual(json.loads((self.output / "summary.json").read_text())["study"], "baseline-requirements")
        self.assertTrue((self.output / "provenance.json").exists())
        with self.assertRaises(ValueError):
            findings.summary("level=gold")

    def test_both_http_adapters_expose_baseline_separately(self):
        findings = self.build()
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, baseline_findings_path=self.path)
        with SearchServer(database, 0, baseline_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, query, expected in (("/api/baseline-findings", "", 200),
                                               ("/api/baseline-finding-projects", "criterion=osps_qa_07_01", 200),
                                               ("/api/baseline-findings", "level=gold", 400)):
                    status, body, _headers = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                self.assertEqual(findings.summary("")["cohort"]["level"], "baseline-3")
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
