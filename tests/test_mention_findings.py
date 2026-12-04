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
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_mentions import (
    analyze,
    collect_population,
    criterion_index,
    normalized_answer,
    project_responses,
    validate_evidence,
)
from findings_store import FindingsUnavailable
from mention_findings import MentionFindings, validate_artifact
from mention_matching import build_name_index, build_url_index, find_mentions, name_policy, resolve_url, url_identity
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


def project(project_id, name, score=0, **extra):
    return {"id": project_id, "name": name, "tiered_percentage": score, "repo_url": f"https://github.com/acme/project-{project_id}",
            "homepage_url": "", "project_entry_license": "CC-BY-3.0+", "project_entry_attribution": "Contributors", **extra}


def create_fixture(root, extra=None):
    records = [project(1, "WidgetTool", 100, repo_url="https://github.com/acme/widget",
                       review_justification="Our WidgetTool https://github.com/acme/widget", review_status="Unmet"),
               project(2, "Python", 200), project(3, "TwinTool", 300), project(4, "twintool")]
    records.extend(project(index, f"Source {index}", review_status="Unmet" if index % 2 else "Met",
                           review_justification="🚀 WidgetTool and WidgetTool; https://github.com/acme/widget/blob/main/LICENSE; https://github.com/acme/widget")
                   for index in range(10, 75))
    if extra:
        extra(records)
    snapshot = root / "projects.json"
    snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in records) + "\n]\n", encoding="utf-8")
    acquisition = {"sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(), "completed_at": "2026-12-01T04:18:33Z",
                   "projects": len(records), "source": "https://www.bestpractices.dev/projects.json", "attribution": "Contributors"}
    snapshot.with_name("acquisition.json").write_text(json.dumps(acquisition))
    catalog = root / "catalog"
    catalog.mkdir(exist_ok=True)
    (catalog / "criteria.json").write_text(json.dumps({"criteria": [{"criterion_id": "review", "aliases": ["REVIEW"],
                                                                   "level": "passing", "description": "Review SHOULD be used"}]}))
    aliases = root / "aliases.json"
    aliases.write_text(json.dumps({"format_version": 1, "projects": []}))
    output = root / "publication/mentions.json.gz"
    data = analyze(snapshot, catalog, output, output.parent, aliases)
    return data, output, snapshot, catalog, aliases


class MentionMatchingTests(unittest.TestCase):
    def test_url_boundaries_host_normalization_shared_identity_and_longest_path(self):
        targets = [project(1, "Parent", 100, homepage_url="https://example.org", repo_url="https://github.com/acme/widget.git"),
                   project(2, "Child", 100, homepage_url="https://example.org/child"),
                   project(3, "Duplicate", 100, homepage_url="https://example.org/child"),
                   project(4, "Account", 100, repo_url="https://github.com/acme")]
        aliases = build_url_index(targets)
        self.assertEqual(resolve_url("http://www.github.com/ACME/WIDGET/blob/main/LICENSE", aliases), 1)
        self.assertIsNone(resolve_url("https://github.com/acme/widget-extra", aliases))
        self.assertIsNone(resolve_url("https://github.com/acme/other", aliases))
        self.assertIsNone(resolve_url("https://example.org/child/docs", aliases))
        self.assertEqual(resolve_url("https://example.org/other", aliases), 1)
        self.assertEqual(resolve_url("https://www.bestpractices.dev/en/projects/2/badge", aliases), 2)
        self.assertIsNone(resolve_url("https://www.bestpractices.dev/en/projects/20", aliases))
        self.assertIsNone(resolve_url("https://example.org.attacker.invalid/", aliases))
        self.assertIsNone(resolve_url("https://user:password@example.org/", aliases))
        self.assertIsNone(url_identity("https://[invalid"))
        self.assertEqual(url_identity("https://example.org:8443/Abc"), ("example.org:8443", "/Abc"))
        self.assertIsNone(url_identity("mailto:user@example.org"))

    def test_names_skip_urls_match_word_boundaries_and_merge_nested_aliases(self):
        target = {**project(1, "Linux Kernel", 100), "name_policy": {"aliases": ["Linux", "Linux Kernel"]}}
        names = build_name_index([target])
        text = "Linux Kernel, linux; SuperLinux https://example.org/Linux Linuxish"
        matches = find_mentions(text, {}, names)
        self.assertEqual([span["value"] for span in matches[0]["spans"]], ["Linux Kernel", "linux"])
        self.assertEqual(find_mentions("https://example.org/Linux", {}, names), [])

    def test_name_policy_uses_all_assessment_collisions_and_reviewed_identity(self):
        target = project(1, "Widget", 100)
        policy = name_policy(target, {"widget": {1, 2}}, {})
        self.assertEqual(policy["status"], "excluded")
        for name in ("Go", "test", "Python", ""):
            self.assertEqual(name_policy(project(1, name, 100), {name.casefold(): {1}}, {})["aliases"], [])
        reviewed = {1: {"id": 1, "repo_url": target["repo_url"], "aliases": ["Widget"], "reason": "Reviewed repository"}}
        self.assertEqual(name_policy(target, {"widget": {1, 2}}, reviewed)["status"], "reviewed_candidate")
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            name_policy({**target, "repo_url": "https://other.invalid"}, {}, reviewed)

    def test_alias_collision_between_reviewed_and_new_target_fails_closed(self):
        targets = [{**project(1, "Node.js", 100), "name_policy": {"aliases": ["Node.js", "NodeJS"]}},
                   {**project(2, "nodejs", 100), "name_policy": {"aliases": ["nodejs"]}}]
        with self.assertRaisesRegex(ValueError, "multiple targets"):
            build_name_index(targets)
        targets[0]["name_policy"]["aliases"] = ["Node.js", "NODE.JS"]
        self.assertTrue(build_name_index(targets))

    def test_alias_response_deduplication_retired_fields_and_literal_numeric_status(self):
        criteria = criterion_index({"criteria": [{"criterion_id": "review", "aliases": ["REVIEW"]}]})
        record = {"id": 1, "review_justification": "Same", "REVIEW_justification": "Same", "retired_justification": "Literal", "retired_status": 0}
        rows = list(project_responses(record, criteria))
        self.assertEqual([(row["criterion_id"], row["status"]) for row in rows], [("retired", "0"), ("review", "?")])
        record["REVIEW_justification"] = "Different"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            list(project_responses(record, criteria))
        for value in (False, 0, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalized_answer({"review_justification": value}, "review_justification")
        self.assertIsNone(normalized_answer({"review_justification": None}, "review_justification"))
        with self.assertRaises(ValueError):
            normalized_answer({"review_justification": "text", "review_status": False}, "review_justification")

    def test_population_rejects_duplicate_ids_bad_scores_and_invalid_metadata(self):
        for records in ([project(1, "A", 100)] * 2, [project(1, "A", True)], [project(1, [], 100)], [project(0, "A", 100)]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                collect_population(records, {"projects": []})


class MentionFindingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data, self.path, self.snapshot, self.catalog, self.aliases = create_fixture(self.root)
        self.reader = MentionFindings(self.path)

    def test_counts_distinguish_response_frequency_occurrences_reach_and_self(self):
        summary = self.reader.summary("")
        row = summary["projects"][0]
        self.assertEqual(summary["selection"], {"mode": "url", "scope": "all"})
        self.assertEqual(row["id"], 1)
        self.assertEqual(row["counts"], {"responses": 66, "occurrences": 131, "projects": 66, "self_responses": 1, "external_responses": 65})
        self.assertEqual(summary["population"]["responses"], 66)
        self.assertEqual(summary["population"]["badge_holders"], 3)
        self.assertEqual(summary["population"]["excluded_names"], 2)
        combined = self.reader.summary("mode=combined&scope=external")["projects"][0]["counts"]
        self.assertEqual((combined["responses"], combined["occurrences"], combined["projects"]), (65, 260, 65))
        self.assertEqual(self.reader.summary("scope=self")["projects"][0]["counts"]["responses"], 1)
        detail = self.reader.detail("project=1&scope=external")
        self.assertEqual(len(detail["comparisons"]), 9)
        self.assertEqual(len(detail["sources"]), 20)
        self.assertEqual(detail["sources"][0]["id"], 10)

    def test_evidence_pagination_counts_original_text_licenses_and_utf16_offsets(self):
        ids, cursor = [], 0
        for _ in range(3):
            result = self.reader.responses(f"project=1&mode=combined&after={cursor}")
            ids.extend(row["id"] for row in result["responses"])
            cursor = result["next_after"]
        self.assertEqual(ids, list(range(1, 67)))
        self.assertEqual(result["total"], 66)
        self.assertFalse(result["has_more"])
        row = self.reader.responses("project=1&mode=name&scope=external")["responses"][0]
        self.assertEqual(row["matches"][0]["start"], 3)
        self.assertEqual(row["matches"][0]["value"], "WidgetTool")
        self.assertEqual(row["project"]["project_entry_attribution"], "Contributors")
        self.assertFalse(row["self"])
        self.assertEqual(row["status"], "Met")
        self.assertEqual(self.reader.responses("project=1&after=999")["next_after"], 999)

    def test_external_project_count_groups_multiple_responses_and_excludes_the_target(self):
        def add_responses(records):
            source = next(record for record in records if record["id"] == 10)
            source.update(extra_justification="WidgetTool WidgetTool", another_justification="WidgetTool")
            records[0]["extra_justification"] = "WidgetTool"

        create_fixture(self.root, extra=add_responses)
        counts = MentionFindings(self.path).summary("mode=name&scope=external")["projects"][0]["counts"]
        self.assertEqual(counts["responses"], 67)
        self.assertEqual(counts["occurrences"], 133)
        self.assertEqual(counts["projects"], 65)
        self.assertEqual(counts["self_responses"], 0)

    def test_empty_target_zero_counts_and_bad_parameters(self):
        self.assertEqual(self.reader.responses("project=2")["responses"], [])
        for query in ("mode=bad", "scope=bad", "x=1", "mode=url&mode=name", "generation=../bad"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.summary(query)
        for query in ("project=999", "project=0", "project=-1", "project=1&after=-1", "project=1&after=bad"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.responses(query)

    def test_response_sections_use_catalog_metadata_and_leave_unknown_sections_unspecified(self):
        def add_responses(records):
            records[0].update(osps_ac_01_01_justification="WidgetTool", build_reproducible_justification="WidgetTool",
                              retired_criterion_justification="WidgetTool")

        create_fixture(self.root, extra=add_responses)
        rows = self.reader.responses("project=1&mode=name&scope=self")["responses"]
        levels = {row["criterion_id"]: row["level"] for row in rows}
        self.assertEqual(levels["osps_ac_01_01"], "baseline-1")
        self.assertEqual(levels["build_reproducible"], "gold")
        self.assertIsNone(levels["retired_criterion"])

    def test_corrupt_main_counts_and_evidence_return_unavailable_and_recover(self):
        bad = copy.deepcopy(self.data)
        bad["targets"][0]["statistics"]["url"]["all"]["responses"] += 1
        with self.assertRaisesRegex(ValueError, "reconcile"):
            validate_artifact(bad)
        original = self.path.read_bytes()
        self.path.write_bytes(b"not gzip")
        with self.assertRaises(FindingsUnavailable):
            self.reader.summary("")
        self.path.write_bytes(original)
        evidence = self.path.with_name("evidence.jsonl.gz")
        saved = evidence.read_bytes()
        evidence.write_bytes(saved + b"changed")
        with self.assertRaises(FindingsUnavailable):
            self.reader.responses("project=1")
        evidence.write_bytes(saved)
        self.assertEqual(self.reader.responses("project=1")["total"], 66)
        evidence.unlink()
        with self.assertRaises(FindingsUnavailable):
            self.reader.responses("project=1")

    def test_reproducible_bundles_reports_and_source_checksum(self):
        first = {path.name: path.read_bytes() for path in self.path.parent.iterdir()}
        self.path.with_name("report.md").write_text("Obsolete generated prose")
        analyze(self.snapshot, self.catalog, self.path, self.path.parent, self.aliases)
        self.assertEqual(first, {path.name: path.read_bytes() for path in self.path.parent.iterdir()})
        acquisition_path = self.snapshot.with_name("acquisition.json")
        acquisition = json.loads(acquisition_path.read_text())
        acquisition["sha256"] = "a" * 64
        acquisition_path.write_text(json.dumps(acquisition))
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(self.snapshot, self.catalog, self.path, self.path.parent, self.aliases)
        summary = json.loads(first["summary.json"])
        self.assertEqual(summary["population"]["projects"], 69)
        self.assertEqual(summary["population"]["responses"], 66)
        self.assertEqual(summary["population"]["matching_responses"]["name"]["external"], 65)
        self.assertEqual(summary["ranked_targets"]["name"]["external"], 1)
        self.assertNotIn("report.md", first)
        self.assertNotIn(b"snapshot_sha256", first["rankings.csv"])
        self.assertNotIn("WidgetTool", json.dumps(summary))

    def test_evidence_reconciliation_rejects_wrong_span_or_counts(self):
        evidence = self.path.with_name("evidence.jsonl.gz")
        rows = [json.loads(line) for line in gzip.decompress(evidence.read_bytes()).decode().splitlines()]
        rows[0]["matches"][0]["spans"][0]["value"] = "not the original text"
        evidence.write_bytes(gzip.compress(("\n".join(json.dumps(row) for row in rows) + "\n").encode(), mtime=0))
        with self.assertRaisesRegex(ValueError, "span"):
            validate_evidence(self.data, evidence)

    def test_evidence_resolves_loaded_generation_when_current_pointer_changes(self):
        loaded = self.reader.load()
        with patch.object(self.reader, "_evidence_path", wraps=self.reader._evidence_path) as locate:
            self.reader.responses("project=1")
        self.assertEqual(locate.call_args.args[1], loaded["snapshot"]["generation"])

    def test_both_http_adapters_support_summary_detail_evidence_and_errors(self):
        database = self.root / "search.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(SCHEMA + INDEX_SCHEMA)
        app = SearchApplication(database, mention_findings_path=self.path)
        with SearchServer(database, 0, mention_findings_path=self.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path, query, expected in [("/api/mention-findings", "", 200), ("/api/mention-project", "project=1", 200),
                                              ("/api/mention-finding-responses", "project=1&mode=name&scope=external", 200),
                                              ("/api/mention-findings", "mode=bad", 400), ("/api/mention-project", "project=999", 400)]:
                    status, body, _ = app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})
                    self.assertEqual(status, expected)
                    try:
                        response = urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}")
                    except HTTPError as error:
                        response = error
                    with response:
                        self.assertEqual(response.status, expected)
                        self.assertEqual(json.load(response), body)
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/mention-project?project=1", method="HEAD")) as response:
                    self.assertEqual(response.read(), b"")
                self.path.unlink()
                self.assertEqual(app.safe_dispatch({"PATH_INFO": "/api/mention-findings"})[0], 503)
                with self.assertRaises(HTTPError) as caught:
                    urlopen(f"http://127.0.0.1:{server.server_port}/api/mention-findings")
                self.assertEqual(caught.exception.code, 503)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
