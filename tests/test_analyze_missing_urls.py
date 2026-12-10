import copy
import csv
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from advanced_filters import parse_advanced_filters
from analyze_hurdles import evaluate
from analyze_missing_urls import analyze, main, summarize
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA, count_summary, search
from test_analyze_hurdles import criterion


class MissingUrlTests(unittest.TestCase):
    def setUp(self):
        self.definitions = [[criterion("prior")], [
            criterion("first", met_url_required=True, met_justification_required=True),
            criterion("second", met_url_required=True, met_justification_required=True),
            criterion("ordinary")], [criterion("gold")]]

    def record(self, **overrides):
        record = {"id": 1, "name": "Example", "prior_status": "Met", "first_status": "Met",
                  "first_justification": "See the governance document", "second_status": "Met",
                  "second_justification": "See the security documentation", "ordinary_status": "Met",
                  "gold_status": "?", **overrides}
        _, scores = evaluate(record, self.definitions)
        record.update({f"badge_percentage_{i}": score for i, score in enumerate(scores)})
        return record

    def test_only_url_conditions_and_counterfactual_match_full_rescoring(self):
        record = self.record()
        rows, counts = analyze([record], self.definitions, ("silver",))
        summary, ranking = summarize(rows, counts)
        summary = summary["levels"][0]
        self.assertEqual(summary["matching_responses"], 2)
        self.assertEqual(summary["matching_assessments"], 1)
        self.assertEqual(summary["assessments_with_only_qualified_url_conditions"], 1)
        self.assertEqual([row["criterion"] for row in ranking], ["first", "second"])
        amended = copy.deepcopy(record)
        for row in rows:
            amended[row["criterion"] + "_justification"] += " https://example.org/evidence"
            self.assertNotIn("justification", row)
            self.assertNotIn("See the governance document", str(row))
        self.assertEqual(rows[0]["percentage_after_qualified_urls"], evaluate(amended, self.definitions)[1][1])
        self.assertEqual(rows[0]["percentage_after_qualified_urls"], 100)

    def test_filters_empty_answers_and_recognized_urls_but_keeps_short_or_hint_explanations_separate(self):
        for text, matches, qualifies in [(None, 0, 0), ("   ", 0, 0), ("https://example.org", 0, 0),
                                          ("tiny", 1, 0), ("// https://example.org", 1, 0),
                                          ("HTTPS://example.org", 1, 1)]:
            with self.subTest(text=text):
                record = self.record(first_justification=text, second_justification="https://example.org")
                rows, counts = analyze([record], self.definitions, ("silver",))
                summary, _ = summarize(rows, counts)
                summary = summary["levels"][0]
                self.assertEqual(summary["matching_responses"], matches)
                self.assertEqual(summary["justification_qualified_responses"], qualifies)
                self.assertEqual(summary["assessments_with_only_qualified_url_conditions"], qualifies)

    def test_scope_score_reconciliation_and_unmet_status(self):
        records = [self.record(id=1, prior_status="Unmet"),
                   self.record(id=2, first_justification="https://example.org", second_justification="https://example.org"),
                   self.record(id=3), self.record(id=4, first_status="Unmet"),
                   self.record(id=5, ordinary_status="Unmet")]
        records[2]["badge_percentage_1"] = 95
        rows, counts = analyze(records, self.definitions, ("silver",))
        self.assertEqual({key: counts[key] for key in ("source_assessments", "levels")}, {"source_assessments": 5, "levels": {"silver": {"eligible_assessments": 3,
                                  "score_mismatch_excluded": 1, "verified_assessments": 2}}})
        self.assertEqual([(r["project_id"], r["criterion"]) for r in rows], [(4, "second"), (5, "first"), (5, "second")])
        self.assertTrue(all(row["other_remaining_conditions"] == 1 for row in rows))
        self.assertEqual(rows[-1]["percentage"], 0)

    def test_missing_link_ranking_matches_search_within_badge_range_without_score_verification(self):
        definitions = [[criterion("warnings_strict", met_url_required=index == 1,
                                  met_justification_required=index == 1)] for index in range(3)]
        texts = ["", "      ", "abcd", "abcde", "https://example.org", "HTTPS://example.org",
                 "http://localhost", "// Generated hint", "a    ", " // comment", "Missing evidence"]
        records = [{"id": index, "warnings_strict_status": "Unmet" if index == 11 else "Met",
                    "warnings_strict_justification": text, "badge_percentage_0": 0,
                    "badge_percentage_1": 100, "badge_percentage_2": 100,
                    "tiered_percentage": 150} for index, text in enumerate(texts, 1)]
        rows, counts = analyze(records, definitions)
        self.assertEqual(rows, [])  # None qualifies for the next-badge completion subset.
        summary, _ = summarize(rows, counts)
        self.assertEqual(summary["missing_link_rankings"], [
            {"level": "silver", "criterion": "warnings_strict", "assessments": 5}])
        with sqlite3.connect(":memory:") as connection:
            connection.row_factory = sqlite3.Row
            connection.executescript(SCHEMA)
            connection.execute("UPDATE catalog_levels SET met_url_required=0 WHERE criterion_id='warnings_strict'")
            connection.execute("UPDATE catalog_levels SET met_url_required=1,met_justification_required=1 "
                               "WHERE criterion_id='warnings_strict' AND level='silver'")
            for record in records:
                insert_project(connection, record)
            connection.executescript(INDEX_SCHEMA)
            filters = {"criterion": "warnings_strict", "statuses": ("Met",),
                       "series_levels": ("silver", "none"), "tiered_range": (100, 199),
                       "advanced": parse_advanced_filters("met_url_required=1&met_justification_required=1&"
                                    "justification_present=1&justification_length=1&justification_url=0")}
            expected = count_summary(connection, "", **filters)
            self.assertEqual(expected, {"total": 5, "projects_total": 5})
            self.assertEqual(summary["missing_link_rankings"][0]["assessments"], expected["projects_total"])
            self.assertEqual([row["project_id"] for row in search(connection, "", **filters)["rows"]],
                             [4, 6, 7, 9, 10])

    def test_missing_link_rankings_and_search_share_all_three_progress_boundaries(self):
        keys = ("report_process", "external_dependencies", "test_invocation")
        levels = ("passing", "silver", "gold")
        definitions = [[criterion(key, met_url_required=True, met_justification_required=True)] for key in keys]
        records = [{"id": index, "tiered_percentage": progress,
                    **{f"badge_percentage_{i}": 100 for i in range(3)},
                    **{f"{key}_status": "Met" for key in keys},
                    **{f"{key}_justification": "No supporting link" for key in keys}}
                   for index, progress in enumerate((0, 99, 100, 199, 200, 299, 300, None, None), 1)]
        del records[-1]["tiered_percentage"]
        rows, counts = analyze(records, definitions)
        self.assertEqual(rows, [])  # Recorded complete scores disagree with the missing URLs.
        rankings = counts["missing_link_rankings"]
        self.assertEqual(rankings, [{"level": level, "criterion": key, "assessments": 2}
                                    for level, key in zip(levels, keys, strict=True)])
        with sqlite3.connect(":memory:") as connection:
            connection.row_factory = sqlite3.Row
            connection.executescript(SCHEMA)
            for key in keys:
                connection.execute("UPDATE catalog_levels SET met_url_required=1,met_justification_required=1 "
                                   "WHERE criterion_id=?", (key,))
            for record in records:
                insert_project(connection, record)
            connection.executescript(INDEX_SCHEMA)
            for index, (level, key) in enumerate(zip(levels, keys, strict=True)):
                filters = {"criterion": key, "statuses": ("Met",), "series_levels": (level, "none"),
                           "tiered_range": (index * 100, index * 100 + 99),
                           "advanced": parse_advanced_filters("met_url_required=1&met_justification_required=1&"
                                        "justification_present=1&justification_length=1&justification_url=0")}
                with self.subTest(level=level):
                    self.assertEqual(count_summary(connection, "", **filters), {"total": 2, "projects_total": 2})
                    self.assertEqual([row["project_id"] for row in search(connection, "", **filters)["rows"]],
                                     [index * 2 + 1, index * 2 + 2])

    def test_missing_link_rankings_reject_progress_that_the_search_index_cannot_store(self):
        for value in (-1, 301, True, 100.0, "100"):
            with self.subTest(progress=value), self.assertRaisesRegex(ValueError, "tiered_percentage"):
                analyze([self.record(tiered_percentage=value)], self.definitions)

    def test_rejects_duplicate_assessment_ids(self):
        with self.assertRaisesRegex(ValueError, "distinct integers"):
            analyze([self.record(), self.record()], self.definitions)

    def test_all_levels_require_completed_prior_levels_and_reconcile_prior_scores(self):
        self.definitions[0][0].update(met_url_required=True, met_justification_required=True)
        self.definitions[2][0].update(met_url_required=True, met_justification_required=True)
        passing = self.record(id=1, prior_justification="Prior explanation")
        silver = self.record(id=2, prior_justification="https://example.org")
        gold = self.record(id=3, prior_justification="https://example.org",
                           first_justification="https://example.org", second_justification="https://example.org",
                           gold_status="Met", gold_justification="Gold explanation")
        mismatch = copy.deepcopy(gold)
        mismatch.update(id=4, prior_justification="URL removed")
        rows, counts = analyze(iter([passing, silver, gold, mismatch]), self.definitions)
        summary, _ = summarize(rows, counts)
        self.assertEqual([(row["level"], row["project_id"]) for row in rows],
                         [("passing", 1), ("silver", 2), ("silver", 2), ("gold", 3)])
        self.assertEqual([item["score_mismatch_excluded"] for item in summary["levels"]], [0, 0, 1])
        self.assertEqual([item["only_url_responses"] for item in summary["levels"]], [1, 2, 1])
        self.assertEqual([item["only_url_condition_count_distribution"] for item in summary["levels"]],
                         [{1: 1}, {2: 1}, {1: 1}])
        self.assertEqual([item["justification_qualified_assessments"] for item in summary["levels"]], [1, 1, 1])
        self.assertTrue(rows[0]["assessment_url"].endswith("/passing#prior"))
        self.assertTrue(rows[-1]["assessment_url"].endswith("/gold#gold"))

    def test_shared_criterion_uses_level_specific_url_requirement(self):
        self.definitions = [[criterion("shared")],
                            [criterion("shared", met_url_required=True, met_justification_required=True)],
                            [criterion("shared")]]
        record = {"id": 1, "shared_status": "Met", "shared_justification": "Existing explanation",
                  "badge_percentage_0": 100, "badge_percentage_1": 0, "badge_percentage_2": 100}
        rows, counts = analyze([record], self.definitions)
        self.assertEqual([(row["level"], row["criterion"]) for row in rows], [("silver", "shared")])
        self.assertEqual(counts["levels"]["silver"]["verified_assessments"], 1)

    def run_export(self, directory, records, *options):
        provenance = {"acquisition": {"sha256": "a" * 64, "projects": len(records), "started_at": "2026-12-01T04:02:11+00:00",
                                      "completed_at": "2026-12-01T04:18:33+00:00"}, "code_sha256": {},
                      "snapshot_sha256": "a" * 64, "catalog_revision": "b" * 40}
        with patch("analyze_missing_urls.load_inputs", return_value=(self.definitions, provenance)), \
             patch("analyze_missing_urls.read_snapshot", return_value=iter(records)), redirect_stdout(io.StringIO()):
            main(["--snapshot", "unused.json", "--output-dir", str(directory), *options])

    def test_public_exports_omit_individual_data_and_private_exports_preserve_response_fields(self):
        record = self.record(name="Unique individual project", first_justification='=Original, "quoted"\ntext',
                             project_entry_license="CC-BY-3.0+", project_entry_attribution="Credit Unique Contributor")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            public, private = root / "public", root / "private"
            self.run_export(public, [record], "--aggregate-only")
            self.assertEqual({path.name for path in public.iterdir()}, {"summary.json", "rankings.csv", "missing-link-rankings.csv", "provenance.json"})
            for path in public.iterdir():
                content = path.read_text()
                for value in (record["name"], record["first_justification"], record["project_entry_attribution"],
                              '"project_id"', "assessment_url"):
                    self.assertNotIn(value, content)
            self.run_export(private, [record], "--include-responses")
            originals = json.loads((private / "responses.json").read_text())
            self.assertEqual(originals[0]["justification"], record["first_justification"])
            self.assertEqual(originals[0]["project_entry_attribution"], record["project_entry_attribution"])
            self.assertEqual(originals[0]["project_entry_license"], record["project_entry_license"])
            with (private / "candidates.csv").open(newline="") as stream:
                spreadsheet = list(csv.DictReader(stream))
            self.assertEqual(spreadsheet[0]["justification"], "'" + record["first_justification"])
            manifest = json.loads((private / "provenance.json").read_text())
            self.assertIn("responses.json", manifest["files_sha256"])
            self.assertTrue(manifest["includes_responses"])

    def test_aggregate_mode_rejects_existing_individual_outputs_and_conflicting_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("candidates.csv", "responses.json"):
                path = root / name
                path.write_text("existing private material")
                with self.assertRaisesRegex(ValueError, "already contains individual outputs"):
                    self.run_export(root, [], "--aggregate-only")
                self.assertEqual(path.read_text(), "existing private material")
                path.unlink()
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), patch("sys.stderr", new=io.StringIO()):
                self.run_export(root, [], "--aggregate-only", "--include-responses")

    def test_empty_candidate_export_keeps_headers_and_zero_counts_for_selected_level(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.run_export(root, [], "--level", "gold")
            summary = json.loads((root / "summary.json").read_text())
            self.assertEqual(summary["source_assessments"], 0)
            self.assertEqual(len(summary["levels"]), 1)
            self.assertEqual(summary["levels"][0]["level"], "gold")
            self.assertEqual(summary["levels"][0]["matching_assessments"], 0)
            self.assertTrue((root / "candidates.csv").read_text().startswith("level,project_id,"))
            self.assertEqual((root / "rankings.csv").read_text().splitlines(),
                             ["level,criterion,assessments,justification_qualified,only_url_assessments"])

    def test_export_requires_matching_acquisition_before_writing_outputs(self):
        record = {"id": 1, **{f"badge_percentage_{i}": 0 for i in range(3)}}
        snapshot_text = "[\n" + json.dumps(record) + "\n]\n"
        acquisition = {"sha256": hashlib.sha256(snapshot_text.encode()).hexdigest(), "projects": 1,
                       "started_at": "2026-12-01T04:02:11+00:00", "completed_at": "2026-12-01T04:18:33+00:00"}
        cases = [
            (None, "acquisition.json"),
            ({key: value for key, value in acquisition.items() if key != "sha256"}, "checksum"),
            ({**acquisition, "sha256": "incorrect"}, "checksum"),
            ({**acquisition, "projects": True}, "project count"),
            ({**acquisition, "projects": -1}, "project count"),
            ({**acquisition, "projects": 2}, "project count"),
            ({**acquisition, "completed_at": "2026-12-01T04:00:00+00:00"}, "later than completion"),
        ]
        for metadata, message in cases:
            with self.subTest(metadata=metadata), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                snapshot, output = root / "projects.json", root / "output"
                snapshot.write_text(snapshot_text, encoding="utf-8")
                manifest = root / "acquisition.json"
                if metadata is not None:
                    manifest.write_text(json.dumps(metadata), encoding="utf-8")
                args = ["--snapshot", str(snapshot), "--output-dir", str(output), "--aggregate-only"]
                with self.assertRaisesRegex(ValueError, message):
                    main(args)
                self.assertFalse(output.exists())
                manifest.write_text(json.dumps(acquisition), encoding="utf-8")
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(main(args), 0)
                provenance = json.loads((output / "provenance.json").read_text())
                self.assertEqual(provenance["acquisition"], acquisition)
                self.assertEqual(json.loads((output / "summary.json").read_text())["source_assessments"], 1)

    def test_runtime_artifact_requires_all_levels_and_contains_only_aggregates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for options in (("--runtime",), ("--runtime", "--aggregate-only", "--level", "silver")):
                with self.subTest(options=options), self.assertRaisesRegex(ValueError, "requires --aggregate-only"):
                    self.run_export(root, [self.record()], *options)
            self.run_export(root, [self.record()], "--aggregate-only", "--runtime")
            artifact = json.loads((root / "missing-urls.json").read_text())
            self.assertEqual(set(artifact), {"format_version", "snapshot", "levels", "rankings", "missing_link_rankings"})
            self.assertEqual(artifact["levels"][1]["only_url_condition_count_distribution"], {"2": 1})
            self.assertEqual(artifact["rankings"][0]["only_url_assessments"], 1)
            self.assertNotIn("project_id", json.dumps(artifact))


if __name__ == "__main__":
    unittest.main()
