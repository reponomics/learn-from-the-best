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
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_coupling import analyze, load_catalog, marked_pairs, package, write_bundle
from coupling_findings import CouplingFindings, binary_statistics, validate_artifact
from findings_store import FindingsUnavailable, digest_bytes, encoded, make_manifest
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


def fixture():
    definitions = [{"id": "alpha", "label": "Alpha", "description": "First test criterion", "levels": ["passing", "silver"], "track": "metal", "aliases": []},
                   {"id": "beta", "label": "Beta", "description": "Second test criterion", "levels": ["gold"], "track": "metal", "aliases": []},
                   {"id": "gamma", "label": "Gamma", "description": "Other silver criterion", "levels": ["silver"], "track": "metal", "aliases": []},
                   {"id": "osps_te_01_01", "label": "OSPS-TE-01.01", "description": "Baseline test criterion", "levels": ["baseline-1"], "track": "baseline", "aliases": ["OSPS-TE-01.01"]}]
    statuses = [("Met", "Met"), ("Met", "Met"), ("Met", "Met"), ("Met", "Unmet"), ("Met", "Unmet"),
                ("Unmet", "Met"), ("Unmet", "Unmet"), ("Unmet", "Unmet"), ("Unmet", "Unmet"), ("Unmet", "Unmet"),
                ("N/A", "Met"), ("Met", "?"), ("?", "Unmet"), ("N/A", "N/A"), ("?", "?"), ("Unmet", "N/A")]
    records = [{"id": i, "name": f"Project {i}", "tiered_percentage": 100 if i % 2 else 80,
                "alpha_status": a, "alpha_justification": "Original first explanation",
                "beta_status": b, "beta_justification": "A justified Unmet SHOULD remains Unmet",
                "gamma_status": a, "OSPS-TE-01.01_status": b,
                "project_entry_license": "CC-BY-3.0+", "project_entry_attribution": "Contributors"}
               for i, (a, b) in enumerate(statuses, 1)]
    records[0]["alpha_justification"] = "Copied answer [beta]"
    records[6]["beta_justification"] = "Reused source [alpha]"
    records[13]["alpha_justification"] = "Applicability [beta]"
    records[2]["gamma_justification"] = "Recorded baseline [OSPS-TE-01.01]"
    acquisition = {"sha256": "a" * 64, "completed_at": "2026-12-01T04:18:33Z", "projects": len(records),
                   "source": "https://www.bestpractices.dev/projects.json", "attribution": "Contributors",
                   "license_note": "CC-BY-3.0+", "limitation": "Paginated acquisition"}
    return definitions, records, acquisition


class CouplingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.definitions, self.records, self.acquisition = fixture()
        self.path = self.root / "coupling.json.gz"
        self.data = package(iter(self.records), self.definitions, self.acquisition, self.root / "evidence.jsonl.gz")
        write_bundle(self.data, self.path)
        self.reader = CouplingFindings(self.path)
        self.query = "pair=alpha:beta&min_n=1&min_state=1"

    def replace(self, records):
        self.data = package(iter(records), self.definitions, {**self.acquisition, "projects": len(records)}, self.root / "evidence.jsonl.gz")
        write_bundle(self.data, self.path)

    def test_phi_handles_base_rates_inverse_and_constant_answers(self):
        self.assertEqual(binary_statistics([7, 0, 0, 3])["phi"], 1)
        self.assertEqual(binary_statistics([0, 3, 7, 0])["phi"], -1)
        high_agreement = binary_statistics([90, 5, 5, 0])
        self.assertEqual(high_agreement["agreement_percent"], 90)
        self.assertLess(high_agreement["phi"], 0)
        self.assertIsNone(binary_statistics([100, 0, 0, 0])["phi"])
        self.assertIsNone(binary_statistics([0, 0, 0, 0])["agreement_percent"])
        asymmetric = binary_statistics([427, 68, 0, 54])["conditional"]
        self.assertEqual(asymmetric["a_met_given_b_met"], 100)
        self.assertLess(asymmetric["b_met_given_a_met"], 87)

    def test_binary_and_full_status_counts_credit_and_conditional_rates(self):
        detail = self.reader.detail(self.query)
        row = detail["pair"]
        self.assertEqual(detail["population"], {"all": 16, "badge": 8, "in_progress": 8, "selected": 16})
        self.assertEqual(row["cells"], [3, 2, 1, 4])
        self.assertEqual((row["n"], row["population"], row["excluded"]), (10, 16, 6))
        self.assertEqual(row["agreement_percent"], 70)
        self.assertEqual(row["conditional"]["b_unmet_given_a_unmet"], 80)
        self.assertEqual(row["a_definition"]["levels"], ["passing", "silver"])
        evidence = self.reader.projects(self.query + "&a_status=Unmet&b_status=Unmet")
        self.assertEqual(evidence["total"], 4)
        self.assertEqual(evidence["projects"][1]["b"]["status"], "Unmet")
        self.assertIn("justified Unmet SHOULD", evidence["projects"][1]["b"]["text"])
        self.assertEqual(evidence["projects"][1]["project_entry_attribution"], "Contributors")

    def test_every_matrix_cell_reconciles_for_population_and_reuse(self):
        for population in ("all", "badge", "in-progress"):
            for reuse in ("all", "unmarked"):
                query = self.query + f"&population={population}&reuse={reuse}"
                matrix = self.reader.detail(query)["pair"]["matrix"]
                for i, a in enumerate(matrix["statuses"]):
                    for j, b in enumerate(matrix["statuses"]):
                        params = urlencode({"a_status": a, "b_status": b})
                        evidence = self.reader.projects(query + "&" + params)
                        self.assertEqual(evidence["total"], matrix["cells"][i][j])
                        self.assertTrue(all(row["a"]["status"] == a and row["b"]["status"] == b for row in evidence["projects"]))

    def test_cross_reference_sensitivity_preserves_nonbinary_exclusions(self):
        row = self.reader.detail(self.query + "&reuse=unmarked")["pair"]
        self.assertEqual((row["marked"], row["marked_excluded"], row["population"]), (3, 3, 13))
        self.assertEqual(row["cells"], [2, 2, 1, 3])
        self.assertEqual(row["excluded"], 5)
        self.assertEqual(marked_pairs({"alpha": ["Met", "[beta] [BETA] [alpha] [unknown]"]}, {"alpha": "alpha", "beta": "beta"}), ["alpha:beta"])
        self.assertIn("gamma:osps_te_01_01", self.data["projects"][2]["markers"])

    def test_support_scope_search_order_and_limits(self):
        self.assertEqual(self.reader.summary("")["eligible_pairs"], 0)
        query = "min_n=1&min_state=1"
        all_rows = self.reader.summary(query)
        self.assertEqual(all_rows["eligible_pairs"], 6)
        self.assertEqual(all_rows["total_pairs"], 6)
        self.assertEqual(all_rows["pairs"][0]["id"], "alpha:gamma")
        self.assertEqual(len(self.reader.summary(query + "&scope=within-level")["pairs"]), 1)
        self.assertEqual(len(self.reader.summary(query + "&scope=cross-level")["pairs"]), 2)
        self.assertEqual(len(self.reader.summary(query + "&scope=cross-track")["pairs"]), 3)
        self.assertEqual(len(self.reader.summary(query + "&track=metal")["pairs"]), 3)
        self.assertEqual(len(self.reader.summary(query + "&track=baseline")["pairs"]), 0)
        self.assertEqual(len(self.reader.summary(query + "&q=First+test")["pairs"]), 3)
        self.assertEqual(self.reader.summary(query + "&limit=1")["eligible_pairs"], 6)
        self.assertEqual(len(self.reader.summary(query + "&limit=1")["pairs"]), 1)
        self.assertEqual(len(self.reader.summary(query + "&limit=all")["pairs"]), 6)
        for sort in ("inverse", "agreement", "support"):
            self.assertEqual(len(self.reader.summary(query + "&sort=" + sort)["pairs"]), 6)

    def test_unordered_input_and_pagination_preserve_ids_and_original_text(self):
        records = [{**self.records[3], "id": i, "alpha_justification": f"Original {i}"} for i in range(1, 67)]
        self.replace(list(reversed(records)))
        ids, cursor = [], 0
        for _ in range(3):
            page = self.reader.projects(self.query + f"&outcome=disagree&after={cursor}")
            self.assertEqual(page["total"], 66)
            self.assertTrue(all(row["a"]["text"] == f"Original {row['id']}" for row in page["projects"]))
            ids.extend(row["id"] for row in page["projects"])
            cursor = page["next_after"]
        self.assertEqual(ids, list(range(1, 67)))
        self.assertFalse(page["has_more"])
        self.assertEqual(self.reader.projects(self.query + "&outcome=agree")["total"], 0)
        self.assertEqual(self.reader.projects(self.query + "&after=100")["next_after"], 100)

    def test_bad_input_and_query_validation(self):
        invalid = ("min_n=0", "min_state=-1", "min_n=1000001", "limit=0", "limit=1001", "sort=nope",
                   "scope=gold", "population=silver", "track=unknown", "reuse=bad", "q=" + "a" * 201,
                   "min_n=1&min_n=2", "unknown=1", "generation=oops")
        for query in invalid:
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.summary(query)
        for query in ("pair=missing", self.query + "&outcome=bad", self.query + "&a_status=other", self.query + "&after=-1"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.projects(query)
        for changed in ({"id": True}, {"id": 0}, {"tiered_percentage": 400}, {"tiered_percentage": True},
                        {"alpha_status": "bad"}, {"alpha_justification": False}, {"OSPS-TE-01.01_status": "Met", "osps_te_01_01_status": "Unmet"}):
            with self.subTest(record=changed), self.assertRaises(ValueError):
                package([{**self.records[0], **changed}], self.definitions, {**self.acquisition, "projects": 1}, self.root / "bad.gz")
        with self.assertRaises(ValueError):
            package([self.records[0], self.records[0]], self.definitions, self.acquisition, self.root / "bad.gz")
        with self.assertRaisesRegex(ValueError, "count"):
            package([], self.definitions, self.acquisition, self.root / "bad.gz")

    def test_catalog_deduplicates_shared_ids_and_excludes_prerequisites(self):
        rows = [{"criterion_id": "alpha", "aliases": [], "description": "Description", "level": level,
                 "met_url_required": level == "silver"} for level in ("passing", "silver")]
        rows += [{"criterion_id": key, "aliases": [], "description": "Prerequisite", "level": "gold"} for key in ("achieve_passing", "achieve_silver")]
        self.root.joinpath("criteria.json").write_text(json.dumps({"criteria": rows}))
        source = {"revision": "32447ea1c63d44c6b8bb749779979d5781d5a773", "catalog_sha256": digest_bytes(self.root.joinpath("criteria.json").read_bytes())}
        self.root.joinpath("source.json").write_text(json.dumps(source))
        definitions, _ = load_catalog(self.root)
        self.assertEqual([item["id"] for item in definitions], ["alpha"])
        self.assertEqual(definitions[0]["levels"], ["passing", "silver"])
        self.assertEqual(definitions[0]["wording"], [
            {"level": "passing", "description": "Description", "met_url_required": False},
            {"level": "silver", "description": "Description", "met_url_required": True},
        ])
        self.assertIs(definitions[0]["met_url_required"], False)
        self.root.joinpath("source.json").write_text(json.dumps({**source, "revision": "wrong"}))
        with self.assertRaisesRegex(ValueError, "reviewed"):
            load_catalog(self.root)

    def test_corrupted_matrix_status_vector_and_auxiliary_are_rejected(self):
        mutations = [lambda data: data["pairs"][0]["statistics"]["all"].__setitem__(0, 999),
                     lambda data: data["projects"][0].__setitem__("statuses", "012"),
                     lambda data: data["projects"][0].__setitem__("markers", [False]),
                     lambda data: data["projects"][0].__setitem__("evidence_index", 999),
                     lambda data: data["snapshot"].__setitem__("badge_holders", 100),
                     lambda data: data.__setitem__("auxiliary_files", {"../outside": "a" * 64}),
                     lambda data: data["criteria"].append(copy.deepcopy(data["criteria"][0]))]
        for mutate in mutations:
            bad = copy.deepcopy(self.data)
            mutate(bad)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                validate_artifact(bad)
        self.root.joinpath("evidence.jsonl.gz").write_bytes(b"corrupt")
        with self.assertRaises(FindingsUnavailable):
            self.reader.projects(self.query)
        self.path.unlink()
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")

    def test_reproducible_outputs_and_source_integrity(self):
        snapshot = self.root / "projects.json"
        snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in self.records) + "\n]\n")
        acquisition = snapshot.with_name("acquisition.json")
        acquisition.write_text(json.dumps(self.acquisition))
        report_dir = self.root / "reports"
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(snapshot, self.root, self.path, report_dir)
        acquisition.write_text(json.dumps({**self.acquisition, "sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest()}))
        report_dir.mkdir(exist_ok=True)
        (report_dir / "report.md").write_text("Obsolete generated prose")
        with patch("analyze_coupling.load_catalog", return_value=(self.definitions, {})):
            analyze(snapshot, self.root, self.path, report_dir)
            first = {path.name: path.read_bytes() for path in [self.path, self.root / "evidence.jsonl.gz", *report_dir.iterdir()]}
            analyze(snapshot, self.root, self.path, report_dir)
            second = {path.name: path.read_bytes() for path in [self.path, self.root / "evidence.jsonl.gz", *report_dir.iterdir()]}
        self.assertEqual(first, second)
        summary = json.loads(first["summary.json"])
        self.assertEqual(summary["population"], {"projects": 16, "badge_holders": 8})
        self.assertEqual((summary["criteria"], summary["pairs"], summary["default_eligible_pairs"]), (4, 6, 0))
        self.assertEqual(summary["highest_phi_pairs"], [])
        self.assertNotIn("report.md", first)
        self.assertNotIn(b"snapshot_sha256", first["rankings.csv"])
        self.assertNotIn("Original first explanation", json.dumps(summary))
        self.assertEqual(self.reader.detail(self.query)["pair"]["cells"], [3, 2, 1, 4])

    def test_generation_pin_keeps_original_auxiliary_after_publication_changes(self):
        # Build a full-shaped manifest; only this study is loaded by this reader.
        from findings_store import STUDY_FILES, snapshot_identity
        content = self.path.read_bytes()
        hashes = {study: digest_bytes(content) for study in STUDY_FILES}
        snapshot = snapshot_identity(self.data["snapshot"])
        first = make_manifest(snapshot, hashes)
        folder = self.root / "generations" / first["generation"]
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_bytes(encoded(first))
        bundle = self.root / first["studies"]["coupling"]["path"]
        bundle.parent.mkdir()
        bundle.write_bytes(content)
        bundle.with_name("evidence.jsonl.gz").write_bytes(self.root.joinpath("evidence.jsonl.gz").read_bytes())
        self.root.joinpath("current.json").write_bytes(encoded(first))
        self.reader.summary("")
        # Simulate a later current pointer; explicit old generation must resolve its own sidecar.
        self.root.joinpath("current.json").write_bytes(encoded({**first, "generation": "f" * 64}))
        self.root.joinpath("evidence.jsonl.gz").write_bytes(b"different standalone evidence")
        page = self.reader.projects(self.query + "&generation=" + first["generation"])
        self.assertEqual(page["total"], 16)
        self.assertEqual(page["projects"][0]["id"], 1)

    def test_http_adapters_summary_detail_evidence_errors_head_and_retry(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, coupling_findings_path=self.path)
        with SearchServer(database, 0, coupling_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                routes = [("/api/coupling-findings", "min_n=1&min_state=1", 200),
                          ("/api/coupling-pair", self.query, 200),
                          ("/api/coupling-finding-projects", self.query + "&a_status=%3F", 200),
                          ("/api/coupling-findings", "min_n=0", 400),
                          ("/api/coupling-pair", "pair=missing", 400)]
                for path, query, expected in routes:
                    status, body, _ = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/coupling-pair?{self.query}", method="HEAD")) as response:
                    self.assertEqual(response.read(), b"")
                self.path.write_bytes(b"bad bundle")
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/coupling-findings"})[0], 503)
                write_bundle(self.data, self.path)
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/coupling-findings"})[0], 200)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
