"""Diagnostics preserve the reported query and distinguish SQL interruption from busy counts."""

import argparse
import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import diagnose_timeouts as diagnostic


class DiagnosticConfigurationTests(unittest.TestCase):
    def test_user_url_is_replayed_locally_without_browser_only_search_flag(self):
        url = "https://best.reponomics.org/#responses?search=1&q=&metal_level=all&baseline_level=baseline-1%2Cbaseline-2&include_empty=1"
        actual = diagnostic.query_string(url)
        self.assertEqual(parse_qs(actual, keep_blank_values=True), {
            "q": [""], "metal_level": ["all"], "baseline_level": ["baseline-1,baseline-2"], "include_empty": ["1"]})
        self.assertEqual(actual, diagnostic.scenarios()["unchecked_baseline_3"])

    def test_each_default_scenario_unchecks_one_level_in_one_series(self):
        cases = diagnostic.scenarios()
        self.assertEqual(len(cases), 6)
        for name, query in cases.items():
            params = parse_qs(query, keep_blank_values=True)
            changed = "baseline_level" if "baseline" in name else "metal_level"
            unchanged = "metal_level" if "baseline" in name else "baseline_level"
            self.assertEqual(len(params[changed][0].split(",")), 2)
            self.assertEqual(params[unchanged], ["all"])
            self.assertEqual(params["include_empty"], ["1"])

    def test_query_parser_accepts_plain_query_and_preserves_duplicate_values(self):
        self.assertEqual(diagnostic.query_string("q=&criterion=a&criterion=b"), "q=&criterion=a&criterion=b")
        self.assertEqual(diagnostic.query_string("?q=hello"), "q=hello")
        with self.assertRaises(argparse.ArgumentTypeError):
            diagnostic.query_string("https://example.test/#responses")

    def test_cpu_matrix_rejects_nonfinite_and_nonpositive_limits(self):
        self.assertEqual(diagnostic.cpu_values("1,0.5,0.25"), [1, .5, .25])
        for value in ("0", "-1", "nan", "inf", "1,", "invalid", "0.001"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                diagnostic.cpu_values(value)

    def test_container_is_loopback_only_and_has_explicit_resource_limits(self):
        args = diagnostic.parse_args([])
        command = diagnostic.container_command(args, "test", Path("/scripts"), "volume-mount", .5)
        self.assertIn("127.0.0.1::8080", command)
        self.assertEqual(command[command.index("--memory") + 1], "512m")
        self.assertEqual(command[command.index("--memory-swap") + 1], "512m")
        self.assertEqual(command[command.index("--cpus") + 1], "0.5")
        self.assertIn("--read-only", command)
        self.assertIn(diagnostic.ENTRYPOINT, command)


class DiagnosticEvidenceTests(unittest.TestCase):
    def test_generic_503_is_not_claimed_as_timeout(self):
        body = {"error": "Search could not complete. Try a more specific substring."}
        self.assertEqual(diagnostic.classify(503, body, []), "http_error")
        self.assertEqual(diagnostic.classify(503, body, [{"code": sqlite3.SQLITE_ERROR}]), "http_error")
        self.assertEqual(diagnostic.classify(503, body, [{"code": sqlite3.SQLITE_INTERRUPT}]), "sql_timeout")
        self.assertEqual(diagnostic.classify(503, {"code": "count_busy"}, []), "count_busy")
        self.assertEqual(diagnostic.classify(None, {}, []), "transport_error")

    def test_expected_timeout_requires_sqlite_interruption_and_no_other_failures(self):
        for outcome, expected in (("success", (False, 1)), ("http_error", (False, 1)), ("sql_timeout", (True, 0))):
            report = {"cases": [{"records": [{"outcome": outcome}]}]}
            self.assertEqual(diagnostic.report_status(report, True), expected)
        report = {"cases": [{"harness_error": "failed", "records": [{"outcome": "sql_timeout"}]}]}
        self.assertEqual(diagnostic.report_status(report, True), (True, 1))

    def test_logs_extract_only_instrumented_sqlite_events(self):
        event = {"code": 9, "name": "SQLITE_INTERRUPT"}
        logs = "ordinary service log\n" + diagnostic.ERROR_MARKER + json.dumps(event) + "\n"
        self.assertEqual(diagnostic.sqlite_events(logs), [event])

    def test_failure_after_container_creation_still_removes_owned_container(self):
        args = diagnostic.parse_args([])
        inspection = SimpleNamespace(returncode=0, stdout=json.dumps([{"State": {"Running": False}}]))
        with patch.object(diagnostic, "docker") as docker, patch.object(diagnostic, "wait_ready", side_effect=RuntimeError("startup failed")), patch.object(diagnostic.subprocess, "run", return_value=inspection):
            docker.side_effect = ["container-id", "127.0.0.1:1234", "removed"]
            result = diagnostic.run_case(args, Path("/scripts"), "mount", 1, "case", "q=")
        self.assertEqual(result["harness_error"], "startup failed")
        self.assertEqual(docker.call_args.args[1:3], ("rm", "-f"))
        self.assertTrue(docker.call_args.args[3].startswith("query-diagnostic-"))

    def test_volume_is_removed_when_seeding_fails(self):
        args = diagnostic.parse_args([])
        with patch.object(diagnostic, "docker") as docker:
            docker.side_effect = ["volume", subprocess.CalledProcessError(1, ["docker", "run"]), "removed"]
            with self.assertRaises(subprocess.CalledProcessError), diagnostic.database_mount(args):
                self.fail("Failed seeding must not yield a mount")
        self.assertEqual(docker.call_args.args[1:3], ("volume", "rm"))


if __name__ == "__main__":
    unittest.main()
