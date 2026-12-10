import copy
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
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings import Findings, FindingsUnavailable
from publish_findings import collect_evidence, package, publish, validate_cohort
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


def fixture():
    projects = [{"project_id": index, "percentage": 96 if index % 2 == 0 else 95,
                 "failures": {"access_continuity": "unanswered"} if index % 2 == 0 else
                 {"access_continuity": "unmet_required", "assurance_case": "met_missing_url"}}
                for index in range(1, 36)]
    ranking = [
        {"criterion": "access_continuity", "description": "Keep <em>access</em> &amp; keys", "projects": 35,
         "percent_of_cohort": 100, "sole_remaining": 17, "reasons": {"unanswered": 17, "unmet_required": 18}},
        {"criterion": "assurance_case", "description": "Provide a case", "projects": 18,
         "percent_of_cohort": 51.43, "sole_remaining": 0, "reasons": {"met_missing_url": 18}},
    ]
    cohort = {"level": "silver", "minimum_percentage": 95, "maximum_remaining": 3, "verified": 35,
              "in_score_band": 38, "prerequisite_excluded": 2, "score_mismatch_excluded": 1,
              "ranking": ranking, "projects": projects}
    analysis = {"project_count": 35,
                "cohorts": [{**cohort, "level": level, "minimum_percentage": value}
                            for level in ("passing", "silver", "gold") for value in (90, 95, 98)],
                "remaining_cohorts": [{**cohort, "level": level, "maximum_remaining": value}
                                      for level in ("passing", "silver", "gold") for value in (1, 3, 5)], "provenance": {
        "snapshot_sha256": "frozen-sha", "catalog_revision": "pinned-catalog", "acquisition": {
            "completed_at": "2026-12-01T04:18:33Z", "attribution": "Badge contributors", "license_note": "CC-BY-3.0+",
            "source": "https://www.bestpractices.dev/projects.json"},
    }}
    records = [{"id": index, "name": f"Project {index}", "repo_url": f"https://example.org/repo/{index}",
                "created_at": "2025-01-01T00:00:00Z", "project_entry_license": "CC-BY-3.0+",
                "project_entry_attribution": "Original author", "access_continuity_status": "?" if index % 2 == 0 else "Unmet",
                "access_continuity_justification": None if index % 2 == 0 else "Original frozen explanation",
                "assurance_case_status": "Met", "assurance_case_justification": "No URL here"}
               for index in range(1, 36)]
    return analysis, records


class FindingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "hurdles.json"
        self.analysis, self.records = fixture()
        self.data = package(self.analysis, iter(self.records))
        self.path.write_text(json.dumps(self.data))
        self.findings = Findings(self.path)
        self.query = "level=silver&mode=remaining&value=3"

    def test_summary_is_frozen_and_description_is_plain_text(self):
        result = self.findings.summary(self.query)
        self.assertEqual(result["snapshot"]["sha256"], "frozen-sha")
        self.assertEqual(result["cohort"], {"level": "silver", "mode": "remaining", "value": 3,
                                          "denominator": 35, "candidates": 38, "prerequisite_excluded": 2,
                                          "score_mismatch_excluded": 1, "criteria_count": 2})
        self.assertEqual(result["ranking"][0]["description"], "Keep access & keys")
        self.assertNotIn("members", result)
        self.assertEqual(self.findings.summary("level=silver&mode=percentage&value=95")["ranking"], result["ranking"])

    def test_rule_metadata_matches_publication_revision_and_badge_level(self):
        silver_rules = {"requirement": "MUST", "na_allowed": False, "na_justification_required": False,
                        "met_justification_required": True, "met_url_required": True}
        gold_rules = {**silver_rules, "requirement": "SHOULD", "na_allowed": True, "met_url_required": False}
        criteria = {"access_continuity": [{"level": "silver", **silver_rules}, {"level": "gold", **gold_rules}]}
        with patch("findings.load_criteria", return_value=(criteria, {"revision": "pinned-catalog"})):
            findings = Findings(self.path)
        silver = findings.summary(self.query)
        self.assertEqual(silver["ranking"][0]["rules"], silver_rules)
        self.assertNotIn("rules", silver["ranking"][1])
        self.assertEqual(findings.summary("level=gold")["ranking"][0]["rules"], gold_rules)
        self.assertNotIn("rules", findings.summary("level=passing")["ranking"][0])
        # Serving metadata does not modify the frozen artifact or cached catalog.
        self.assertNotIn("rules", findings.load()["cohorts"]["silver:remaining:3"]["ranking"][0])
        silver["ranking"][0]["rules"]["met_url_required"] = False
        self.assertTrue(findings.summary(self.query)["ranking"][0]["rules"]["met_url_required"])
        findings.catalog_revision = "another-revision"
        self.assertNotIn("rules", findings.summary(self.query)["ranking"][0])
        findings.catalog_revision = None
        self.assertNotIn("rules", findings.summary(self.query)["ranking"][0])

    def test_exact_evidence_pagination_filters_and_empty_justifications(self):
        query = self.query + "&criterion=access_continuity"
        first = self.findings.projects(query)
        second = self.findings.projects(query + "&after=" + str(first["next_after"]))
        self.assertEqual([p["id"] for p in first["projects"] + second["projects"]], list(range(1, 36)))
        self.assertTrue(first["has_more"])
        self.assertFalse(second["has_more"])
        self.assertEqual(first["total"], 35)
        row = first["projects"][0]
        self.assertEqual((row["status"], row["text"], row["remaining"]), ("Unmet", "Original frozen explanation", 2))
        self.assertEqual(row["project_entry_attribution"], "Original author")
        self.assertEqual(first["projects"][1]["text"], "")
        self.assertEqual(self.findings.projects(query + "&sole=1")["total"], 17)
        self.assertEqual(self.findings.projects(query + "&reason=unmet_required")["total"], 18)
        self.assertEqual(self.findings.projects(query + "&reason=unmet_required&sole=1")["total"], 0)
        end = self.findings.projects(query + "&after=999")
        self.assertEqual((end["projects"], end["total"], end["next_after"]), ([], 35, 999))

    def test_validation_and_missing_artifact_can_recover(self):
        for query in ("level=baseline-1", "mode=bogus", "value=2", "value=-1", "value=١", "level=gold&level=silver", "extra=1"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.findings.summary(query)
        for suffix in ("", "&criterion=bad", "&criterion=access_continuity&reason=bad", "&criterion=access_continuity&sole=2",
                       "&criterion=access_continuity&after=-1", "&criterion=access_continuity&after=9223372036854775808"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                self.findings.projects(self.query + suffix)
        missing = self.root / "missing.json"
        reader = Findings(missing)
        with self.assertRaises(FindingsUnavailable):
            reader.summary(self.query)
        missing.write_text("{}")
        with self.assertRaises(FindingsUnavailable):
            reader.summary(self.query)
        missing.write_text(json.dumps({"format_version": 1, "cohorts": {}, "projects": {}, "snapshot": {}}))
        with self.assertRaises(FindingsUnavailable):
            reader.summary(self.query)
        broken = copy.deepcopy(self.data)
        del broken["projects"]["1"]["answers"]["access_continuity"]
        missing.write_text(json.dumps(broken))
        with self.assertRaises(FindingsUnavailable):
            reader.projects(self.query + "&criterion=access_continuity")
        missing.write_text(self.path.read_text())
        self.assertEqual(reader.summary(self.query)["cohort"]["denominator"], 35)

    def test_publisher_rejects_inconsistent_evidence_and_checksums(self):
        cohort = self.data["cohorts"]["silver:remaining:3"]
        broken = copy.deepcopy(cohort["ranking"])
        broken[0]["projects"] -= 1
        with self.assertRaisesRegex(ValueError, "reconcile"):
            validate_cohort(cohort["cohort"], broken, cohort["members"])
        with self.assertRaisesRegex(ValueError, "denominator"):
            validate_cohort(cohort["cohort"], cohort["ranking"], cohort["members"][:-1])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            collect_evidence([self.records[0], self.records[0]], {}, 2)
        with self.assertRaisesRegex(ValueError, "cover"):
            collect_evidence([], {1: {"access_continuity"}}, 1)
        raw = self.root / "projects.json"
        raw.write_text("[\n" + ",\n".join(json.dumps(row) for row in self.records) + "\n]\n")
        results = self.root / "results.json"
        results.write_text(json.dumps(self.analysis))
        with self.assertRaisesRegex(ValueError, "checksum"):
            publish(results, raw, self.root / "published/hurdles.json")
        self.analysis["provenance"]["snapshot_sha256"] = hashlib.sha256(raw.read_bytes()).hexdigest()
        results.write_text(json.dumps(self.analysis))
        destination = self.root / "published/hurdles.json"
        publish(results, raw, destination)
        first = destination.read_bytes()
        publish(results, raw, destination)
        self.assertEqual(destination.read_bytes(), first)

    def test_both_http_adapters_agree_on_results_errors_and_head(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, findings_path=self.path)
        with SearchServer(database, 0, findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, query, expected in [
                    ("/api/findings", self.query, 200),
                    ("/api/finding-projects", self.query + "&criterion=access_continuity", 200),
                    ("/api/finding-projects", self.query + "&criterion=access_continuity&sole=1&reason=unanswered", 200),
                    ("/api/findings", "value=12", 400),
                    ("/api/finding-projects", self.query + "&criterion=unknown", 400),
                ]:
                    statuses = []
                    body = b"".join(app({"PATH_INFO": path, "QUERY_STRING": query},
                                        lambda status, headers, statuses=statuses: statuses.append(int(status.split()[0]))))
                    self.assertEqual(statuses, [expected])
                    url = f"http://127.0.0.1:{server.server_port}{path}?{query}"
                    try:
                        response = urlopen(url)
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), json.loads(body))
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/findings?{self.query}", method="HEAD")) as response:
                    self.assertEqual(response.read(), b"")
                app.findings = Findings(self.root / "unavailable")
                app.routes["/api/findings"] = app.findings.summary
                server.application.routes["/api/findings"] = app.findings.summary
                status, body, headers = app.safe_dispatch({"PATH_INFO": "/api/findings"})
                self.assertEqual(status, 503)
                self.assertIn(("Retry-After", "1"), headers)
                with self.assertRaises(HTTPError) as captured:
                    urlopen(f"http://127.0.0.1:{server.server_port}/api/findings")
                self.assertEqual(captured.exception.code, 503)
                unavailable = self.root / "unavailable"
                unavailable.write_text(json.dumps({"format_version": 1, "cohorts": {}, "projects": {}, "snapshot": {}}))
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/findings"})[0], 503)
                unavailable.write_text(self.path.read_text())
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/findings", "QUERY_STRING": self.query})[0], 200)
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/findings?{self.query}") as response:
                    self.assertEqual(json.load(response)["cohort"]["denominator"], 35)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
