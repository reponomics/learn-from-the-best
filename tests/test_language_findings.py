import copy
import hashlib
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
from analyze_languages import analyze, collect_projects, csv_text, main, package
from findings import FindingsUnavailable
from language_findings import LanguageFindings, build_summary, rank_counts, validate_artifact
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


def fixtures():
    values = [(100, "Python, python (CII estimate), JS"), (199, "C/C++, Python (website), Shell"),
              (200, "TypeScript, TypeScript., Batchfile"), (299, "batchfile, JavaScript"),
              (300, "JavaScript, Python, Shell"), (300, None), (100, "-"), (99, "Rust"),
              (0, None), (300, ""), (100, "Custom, custom, CUSTOM"), (100, "CUSTOM"),
              (300, "-(None)")]
    records = [{"id": index, "name": f"Project {index}", "tiered_percentage": score,
                "implementation_languages": raw, "repo_url": f"https://example.org/{index}",
                "project_entry_license": "CC-BY-3.0+", "project_entry_attribution": "Original author"}
               for index, (score, raw) in enumerate(values, 1)]
    acquisition = {"sha256": "sha", "completed_at": "2026-12-01T04:18:33Z", "projects": len(records),
                   "source": "https://www.bestpractices.dev/projects.json", "attribution": "Badge contributors",
                   "license_note": "CC-BY-3.0+", "limitation": "Paginated acquisition"}
    return records, acquisition


class LanguageFindingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.records, self.acquisition = fixtures()
        self.data = package(iter(self.records), self.acquisition)
        self.path = self.root / "languages.json"
        self.path.write_text(json.dumps(self.data))
        self.reader = LanguageFindings(self.path)

    def test_cohorts_membership_denominators_and_ties(self):
        summary = self.reader.summary("")
        self.assertEqual(summary["grouping"], "highest")
        self.assertEqual(summary["cohorts"]["passing"], {"projects": 5, "reported": 4, "unknown": 0, "none": 1, "labels": 6})
        self.assertEqual(summary["cohorts"]["gold"], {"projects": 4, "reported": 2, "unknown": 2, "none": 0, "labels": 4})
        rows = {row["id"]: row for row in summary["languages"]}
        self.assertNotIn("rust", rows)
        self.assertEqual(rows["python"]["levels"]["passing"], {"projects": 1, "percent": 20.0, "rank": 2})
        self.assertEqual(rows["javascript"]["levels"]["gold"], {"projects": 1, "percent": 25.0, "rank": 1})
        self.assertEqual(rows["custom"]["label"], "CUSTOM")
        self.assertEqual(rows["custom"]["levels"]["gold"], {"projects": 0, "percent": 0.0, "rank": None})
        self.assertEqual(rows["batchfile"]["levels"]["silver"]["projects"], 2)
        self.assertEqual(rank_counts({"a": 2, "b": 2, "c": 1}), {"a": 1, "b": 1, "c": 3})
        cumulative = self.reader.summary("grouping=cumulative")
        self.assertEqual([cumulative["cohorts"][level]["projects"] for level in ("passing", "silver", "gold")], [11, 6, 4])
        self.assertEqual(cumulative["cohorts"]["gold"], summary["cohorts"]["gold"])
        self.assertEqual(build_summary([], "highest")["cohorts"]["gold"]["projects"], 0)

    def test_evidence_raw_values_aliases_annotations_missingness(self):
        first = self.reader.projects("level=passing&language=python")["projects"][0]
        self.assertEqual(first["raw"], "Python, python (CII estimate), JS")
        self.assertEqual(first["annotations"], ["(CII estimate)"])
        self.assertEqual(first["languages"], [{"id": "python", "label": "Python"}, {"id": "javascript", "label": "JavaScript"}])
        self.assertEqual(first["project_entry_attribution"], "Original author")
        self.assertEqual(self.reader.projects("language=%40unknown")["total"], 2)
        self.assertEqual(self.reader.projects("level=passing&language=%40none")["total"], 1)
        self.assertEqual(self.reader.projects("language=-(none)")["projects"][0]["raw"], "-(None)")
        self.assertEqual(self.reader.projects("level=silver&language=typescript.")["total"], 1)
        self.assertEqual(self.reader.projects("level=gold&language=c%2Fc%2B%2B")["total"], 0)
        self.assertEqual(self.reader.projects("grouping=cumulative&level=passing&language=javascript")["total"], 3)

    def test_pagination_reconciles_distinct_sorted_ids(self):
        records = [{"id": index, "tiered_percentage": 300, "implementation_languages": "Python, Py"} for index in range(1, 67)]
        data = package(iter(reversed(records)), {**self.acquisition, "projects": len(records)})
        self.path.write_text(json.dumps(data))
        pages, cursor = [], 0
        for _ in range(3):
            result = self.reader.projects(f"language=python&after={cursor}")
            self.assertEqual(result["total"], 66)
            pages.extend(result["projects"])
            cursor = result["next_after"]
        self.assertEqual([row["id"] for row in pages], list(range(1, 67)))
        self.assertFalse(result["has_more"])
        end = self.reader.projects("language=python&after=999")
        self.assertEqual((end["projects"], end["next_after"], end["total"]), ([], 999, 66))

    def test_invalid_parameters_and_sources_fail_explicitly(self):
        for query in ("grouping=bad", "grouping=", "grouping=highest&grouping=cumulative", "level=gold"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.summary(query)
        for query in ("", "language=unknown", "language=python&level=baseline-1", "language=python&after=-1",
                      "language=python&after=١", "language=python&after=9223372036854775808", "language=python&extra=1",
                      "language=python&language=go", "language=a%00b", "language=" + "x" * 201):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.projects(query)
        for records in ([self.records[0], self.records[0]], [{"id": 1, "tiered_percentage": None}],
                        [{"id": True, "tiered_percentage": 100}], [{"id": 1, "tiered_percentage": 301}]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                collect_projects(records)
        with self.assertRaisesRegex(ValueError, "count"):
            package([], self.acquisition)

    def test_corrupt_artifact_recovers_and_validates_evidence_reconciliation(self):
        self.path.unlink()
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")
        for value in ("{", "{}", json.dumps({**self.data, "format_version": 2})):
            self.path.write_text(value)
            with self.assertRaises(FindingsUnavailable):
                self.reader.summary("")
        broken = copy.deepcopy(self.data)
        broken["analyses"]["highest"]["languages"][0]["levels"]["gold"]["projects"] += 1
        with self.assertRaisesRegex(ValueError, "reconcile"):
            validate_artifact(broken)
        broken = copy.deepcopy(self.data)
        broken["projects"][0]["languages"].append({"id": "c", "label": "C"})
        with self.assertRaisesRegex(ValueError, "normalization"):
            validate_artifact(broken)
        self.path.write_text(json.dumps(self.data))
        self.assertEqual(self.reader.summary("")["cohorts"]["gold"]["projects"], 4)

    def test_reproduction_hashes_csv_and_cli(self):
        raw = self.root / "projects.json"
        raw.write_text("[\n" + ",\n".join(json.dumps(row) for row in self.records) + "\n]\n")
        acquisition = self.root / "acquisition.json"
        acquisition.write_text(json.dumps(self.acquisition))
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(raw, self.path, self.root / "reports")
        self.acquisition["sha256"] = hashlib.sha256(raw.read_bytes()).hexdigest()
        acquisition.write_text(json.dumps(self.acquisition))
        args = ["--snapshot", str(raw), "--output", str(self.path), "--report-dir", str(self.root / "reports")]
        self.root.joinpath("reports").mkdir(exist_ok=True)
        self.root.joinpath("reports/report.md").write_text("Obsolete generated prose")
        self.assertEqual(main(args), 0)
        first = {path.name: path.read_bytes() for path in (self.path, *self.root.joinpath("reports").iterdir())}
        self.assertEqual(main(args), 0)
        second = {path.name: path.read_bytes() for path in (self.path, *self.root.joinpath("reports").iterdir())}
        self.assertEqual(first, second)
        manifest = json.loads(first["manifest.json"])
        self.assertEqual(manifest["artifact_sha256"], hashlib.sha256(first["languages.json"]).hexdigest())
        self.assertNotIn(b"snapshot_sha256", first["rankings.csv"])
        summary = json.loads(first["summary.json"])
        self.assertEqual(summary["population"], {"projects": 13, "badge_holders": 11, "in_progress": 2})
        self.assertEqual(summary["groupings"]["highest"]["cohorts"]["gold"],
                         {"projects": 4, "reported": 2, "unknown": 2, "none": 0, "labels": 4})
        self.assertNotIn("report.md", first)
        self.assertNotIn("raw", json.dumps(summary))
        self.assertIn(b"project_languages.py", first["languages.json"])
        self.assertIn(b"'-(None)", first["rankings.csv"])
        self.assertEqual(csv_text(" =1+1"), "' =1+1")
        self.assertEqual(csv_text("\tformula"), "'\tformula")
        self.assertEqual(csv_text("C++"), "C++")

    def test_both_http_adapters_results_errors_head_and_retry(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, language_findings_path=self.path)
        with SearchServer(database, 0, language_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                checks = [("/api/language-findings", "", 200),
                          ("/api/language-findings", "grouping=cumulative", 200),
                          ("/api/language-finding-projects", "language=python", 200),
                          ("/api/language-finding-projects", "language=%40unknown", 200),
                          ("/api/language-findings", "extra=1", 400),
                          ("/api/language-finding-projects", "language=invalid", 400)]
                for path, query, expected in checks:
                    status, body, _headers = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/language-findings", method="HEAD")) as response:
                    self.assertEqual(response.read(), b"")
                reader = LanguageFindings(self.root / "missing.json")
                app.routes["/api/language-findings"] = reader.summary
                server.application.routes["/api/language-findings"] = reader.summary
                status, _body, headers = app.safe_dispatch({"PATH_INFO": "/api/language-findings"})
                self.assertEqual(status, 503)
                self.assertIn(("Retry-After", "1"), headers)
                with self.assertRaises(HTTPError) as captured:
                    urlopen(f"http://127.0.0.1:{server.server_port}/api/language-findings")
                self.assertEqual(captured.exception.code, 503)
                reader.path.write_text(json.dumps(self.data))
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/language-findings"})[0], 200)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
