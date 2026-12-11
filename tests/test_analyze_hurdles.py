import copy
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import analyze_hurdles as analysis
from hurdle_sensitivity import composition_sensitivity, repository_group


def criterion(key="example", **options):
    return {"criterion_id": key, "status_field": key + "_status",
            "justification_field": key + "_justification", "description": "Example requirement",
            "requirement": "MUST", "met_url_required": False, "met_justification_required": False,
            "na_justification_required": False, "na_allowed": False, **options}


def answer(status, text=None):
    return {"example_status": status, "example_justification": text}


def definitions():
    return [[criterion(f"level{level}_{index}") for index in range(20)] for level in range(3)]


def record(project_id, scores=(100, 100, 100)):
    result = {"id": project_id, **{f"badge_percentage_{index}": score for index, score in enumerate(scores)}}
    for level, score in enumerate(scores):
        for index in range(20):
            result[f"level{level}_{index}_status"] = "Met" if index < score // 5 else "Unmet"
    return result


class ScoringTests(unittest.TestCase):
    def test_should_and_suggested_unmet_can_satisfy(self):
        should = criterion(requirement="SHOULD")
        self.assertIsNone(analysis.failure_reason(should, answer("Unmet", "Valid rationale")))
        for text in (None, "", "1234", "// generated hint"):
            self.assertEqual(analysis.failure_reason(should, answer("Unmet", text)), "unmet_missing_justification")
        self.assertIsNone(analysis.failure_reason(should, answer("Unmet", "     ")))
        self.assertIsNone(analysis.failure_reason(criterion(requirement="SUGGESTED"), answer("Unmet")))
        self.assertEqual(analysis.failure_reason(criterion(), answer("Unmet", "Good reason")), "unmet_required")

    def test_met_and_na_evidence_rules(self):
        required = criterion(met_url_required=True, met_justification_required=True)
        for text in (None, "explanation", "HTTPS://example.org", "// https://example.org", "https://localhost"):
            self.assertEqual(analysis.failure_reason(required, answer("Met", text)), "met_missing_url")
        self.assertIsNone(analysis.failure_reason(required, answer("Met", "See https://example.org")))
        self.assertEqual(analysis.failure_reason(criterion(met_justification_required=True), answer("Met", "1234")),
                         "met_missing_justification")
        self.assertIsNone(analysis.failure_reason(criterion(), answer("Met")))
        self.assertEqual(analysis.failure_reason(criterion(na_justification_required=True), answer("N/A")),
                         "na_missing_justification")
        self.assertIsNone(analysis.failure_reason(criterion(na_justification_required=True), answer("N/A", "Not relevant")))
        # Match scoring, even though upstream separately disallows this input.
        self.assertIsNone(analysis.failure_reason(criterion(na_allowed=False), answer("N/A")))

    def test_unknown_is_not_unmet_and_invalid_input_fails(self):
        for value in ("?", None):
            self.assertEqual(analysis.failure_reason(criterion(), answer(value)), "unanswered")
        with self.assertRaisesRegex(ValueError, "Unexpected Metal status"):
            analysis.failure_reason(criterion(), answer("yes"))
        with self.assertRaisesRegex(ValueError, "text or null"):
            analysis.failure_reason(criterion(), answer("Met", 12345))

    def test_half_up_rounding_and_no_premature_completion(self):
        self.assertEqual(analysis.percentage(0, 20), 0)
        self.assertEqual(analysis.percentage(1, 8), 13)
        self.assertEqual(analysis.percentage(199, 200), 99)
        self.assertEqual(analysis.percentage(20, 20), 100)
        self.assertEqual(analysis.percentage(22, 23), 96)

    def test_shared_criterion_uses_level_specific_rules(self):
        by_level = [[criterion(requirement="SHOULD")], [criterion(requirement="MUST")], [criterion()]]
        failures, scores = analysis.evaluate(answer("Unmet", "explanation"), by_level)
        self.assertEqual(scores, [100, 0, 0])
        self.assertEqual(failures[0], {})
        self.assertEqual(failures[1], {"example": "unmet_required"})


class CohortTests(unittest.TestCase):
    def setUp(self):
        self.records = [record(1, (95, 0, 0)), record(2, (100, 95, 0)), record(3, (95, 95, 95)),
                        record(4, (100, 100, 95)), record(5)]
        mismatched = record(6, (100, 95, 0))
        mismatched["level1_19_status"] = "Met"
        self.records.append(mismatched)
        self.result = analysis.analyze(iter(self.records), definitions())

    def cohort(self, level, threshold=95):
        return next(c for c in self.result["cohorts"] if c["level"] == level and c["minimum_percentage"] == threshold)

    def test_prerequisites_score_audit_and_exclusions(self):
        silver = self.cohort("silver")
        self.assertEqual([silver[k] for k in ("in_score_band", "prerequisite_excluded", "eligible",
                                             "score_mismatch_excluded", "verified")], [3, 1, 2, 1, 1])
        self.assertEqual([p["project_id"] for p in silver["projects"]], [2])
        self.assertEqual([p["project_id"] for p in self.cohort("gold")["projects"]], [4])
        self.assertEqual(self.result["score_matches_by_level"], {"passing": 6, "silver": 5, "gold": 6})
        self.assertEqual(self.result["score_mismatches"], [{"project_id": 6, "recorded": [100, 95, 0],
                                                          "calculated": [100, 100, 0]}])

    def test_rankings_reconcile_to_project_evidence(self):
        passing = self.cohort("passing")
        first = passing["ranking"][0]
        self.assertEqual(first["criterion"], "level0_19")
        self.assertEqual((first["projects"], first["sole_remaining"], first["percent_of_cohort"]), (2, 2, 100))
        self.assertEqual(first["reasons"], {"unmet_required": 2})
        self.assertEqual(len(passing["ranking"]), 20)
        self.assertEqual(passing["remaining_count_distribution"], {1: 2})
        for cohort in self.result["cohorts"]:
            for row in cohort["ranking"]:
                self.assertEqual(row["projects"], sum(row["criterion"] in p["failures"] for p in cohort["projects"]))
        self.assertEqual(self.cohort("gold", 98)["verified"], 0)
        self.assertIsNone(self.cohort("gold", 98)["ranking"][0]["percent_of_cohort"])

    def test_remaining_count_cohorts_have_no_percentage_cutoff(self):
        result = analysis.analyze([record(7, (85, 0, 0)), record(8, (75, 0, 0))], definitions())
        cohorts = [c for c in result["remaining_cohorts"] if c["level"] == "passing"]
        self.assertEqual([c["verified"] for c in cohorts], [0, 1, 2])
        self.assertEqual([p["project_id"] for p in cohorts[1]["projects"]], [7])
        self.assertTrue(all(c["verified"] == 0 for c in result["cohorts"]))

    def test_duplicate_ids_missing_scores_and_reordering(self):
        self.assertEqual(self.result, analysis.analyze(reversed(self.records), definitions()))
        with self.assertRaisesRegex(ValueError, "distinct integers"):
            analysis.analyze([self.records[0], self.records[0]], definitions())
        bad = copy.deepcopy(self.records[0])
        del bad["badge_percentage_0"]
        with self.assertRaisesRegex(ValueError, "percentage"):
            analysis.analyze([bad], definitions())

    def test_output_files_are_deterministic_and_machine_readable(self):
        self.result["provenance"] = {"snapshot_sha256": "example"}
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            (destination / "report.md").write_text("Obsolete generated prose")
            analysis.write_outputs(self.result, destination)
            before = {p.name: p.read_bytes() for p in destination.iterdir()}
            analysis.write_outputs(self.result, destination)
            self.assertEqual(before, {p.name: p.read_bytes() for p in destination.iterdir()})
            parsed = json.loads((destination / "results.json").read_text())
            self.assertEqual(parsed["project_count"], 6)
            with (destination / "rankings.csv").open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 180)
            summary = json.loads((destination / "summary.json").read_text())
            self.assertEqual(summary["project_count"], 6)
            self.assertEqual(summary["score_mismatch_count"], 1)
            silver = next(row for row in summary["cohorts"] if row["level"] == "silver" and row["minimum_percentage"] == 95)
            self.assertEqual(silver["verified"], 1)
            self.assertNotIn("projects", silver)
            self.assertNotIn("project_id", json.dumps(summary))
            self.assertFalse((destination / "report.md").exists())

    def test_catalog_pin_and_acquisition_hash_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            snapshot = directory / "projects.json"
            snapshot.write_text("[]")
            with patch.object(analysis, "check_catalog", return_value={"revision": "different"}):
                with self.assertRaisesRegex(ValueError, "reviewed scoring rules"):
                    analysis.load_inputs(snapshot, directory)
            (directory / "criteria.json").write_text(json.dumps({"criteria": []}))
            (directory / "acquisition.json").write_text(json.dumps({"sha256": "wrong"}))
            with patch.object(analysis, "check_catalog", return_value={"revision": analysis.RULES_REVISION}):
                with self.assertRaisesRegex(ValueError, "checksum"):
                    analysis.load_inputs(snapshot, directory)

    def test_cli_rejects_wrong_acquisition_count_before_writing_outputs(self):
        with patch.object(analysis, "load_inputs", return_value=(definitions(), {"acquisition": {"projects": 5}})), \
                patch.object(analysis, "read_snapshot", return_value=self.records), \
                patch.object(analysis, "write_outputs") as write:
            with self.assertRaisesRegex(ValueError, "Acquisition project count"):
                analysis.main(["--snapshot", "projects.json"])
            write.assert_not_called()

    def test_composition_checks_preserve_denominators_and_unknowns(self):
        projects = [
            {"project_id": 1, "created_at": "2025-01-01T00:00:00Z", "repo_url": "https://github.com/Owner/a",
             "failures": {"assurance_case": "unmet_required"}},
            {"project_id": 2, "created_at": "2026-01-01T00:00:00+00:00", "repo_url": "https://github.com/owner/b",
             "failures": {"access_continuity": "unmet_required"}},
            {"project_id": 3, "created_at": None, "repo_url": None,
             "failures": {"access_continuity": "unanswered", "assurance_case": "unmet_required"}},
        ]
        self.assertEqual(repository_group(projects[0]), repository_group(projects[1]))
        self.assertEqual(repository_group(projects[2]), "project:3")
        result = composition_sensitivity([{"level": "silver", "minimum_percentage": 95, "projects": projects}])
        profiles = result["profiles"]
        self.assertEqual([p["projects"] for p in profiles], [3, 1, 1, 1, 1, 0])
        self.assertEqual(profiles[0]["access_continuity"], 2)
        self.assertEqual(profiles[0]["access_continuity_sole"], 1)
        self.assertEqual(profiles[4]["project_ids"], [3])

    def test_standalone_cli_does_not_import_app_or_require_default_catalog(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in ("analyze_hurdles.py", "criterion_scoring.py", "hurdle_sensitivity.py", "snapshot_reader.py", "refresh_catalog.py"):
                shutil.copyfile(analysis.ROOT / "scripts" / name, directory / name)
            process = subprocess.run([sys.executable, str(directory / "analyze_hurdles.py"), "--help"],
                                     capture_output=True, text=True, check=True)
            self.assertIn("--catalog-dir", process.stdout)


if __name__ == "__main__":
    unittest.main()
