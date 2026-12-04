import hashlib
import io
import json
import sys
import tempfile
import unittest
from email.message import Message
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_project_count as checker


def feed(entries):
    parts = ['<feed xmlns="http://www.w3.org/2005/Atom">']
    for identifier, published, updated in entries:
        parts.append(f'<entry><id>tag:www.bestpractices.dev,2005:Project/{identifier}</id>'
                     f'<title>Project {identifier}</title><published>{published}</published>'
                     f'<updated>{updated}</updated></entry>')
    return ("".join(parts) + "</feed>").encode()


class CountCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.snapshot = Path(self.temp.name) / "projects.json"
        self.records = [{"id": 1, "updated_at": "2026-12-01T04:05:40.728Z"},
                        {"id": 2, "updated_at": "2026-12-01T03:00:00Z"}]
        self.write_snapshot()
        self.sleep = patch.object(checker.time, "sleep").start()
        self.addCleanup(patch.stopall)

    def write_snapshot(self):
        self.snapshot.write_text('[\n' + ',\n'.join(json.dumps(p) for p in self.records) + '\n]\n')
        self.metadata = {"source": checker.SOURCE_URL, "started_at": "2026-12-01T04:02:11Z",
                         "completed_at": "2026-12-01T04:18:33Z", "projects": len(self.records),
                         "sha256": hashlib.sha256(self.snapshot.read_bytes()).hexdigest()}
        self.write_metadata()

    def write_metadata(self):
        self.snapshot.with_name("acquisition.json").write_text(json.dumps(self.metadata))

    def run_check(self, count, entries=None, final=None):
        observations = [{"count": count, "observed_at": "2026-12-01T05:00:00Z", "url": checker.PROJECTS_URL}]
        if entries is not None:
            observations.append({**observations[0], "count": count if final is None else final})
        with patch.object(checker, "observe_public_count", side_effect=observations), patch.object(
                checker, "fetch_bytes", return_value=feed(entries or [])) as fetch:
            result = checker.check(self.snapshot)
        return result, fetch

    def normal_feed(self):
        return [(3, "2026-12-01T04:28:23Z", "2026-12-01T04:36:52Z"),
                (1, "2026-11-29T02:30:34Z", "2026-12-01T04:32:40Z"),
                (2, "2026-11-28T02:30:34Z", "2026-12-01T03:00:00Z")]

    def test_matching_count_does_not_request_feed(self):
        result, fetch = self.run_check(2)
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["downloaded_projects"], 2)
        self.assertEqual(result["snapshot_sha256"], self.metadata["sha256"])
        fetch.assert_not_called()

    def test_addition_explains_positive_drift_but_update_does_not(self):
        before = self.snapshot.read_bytes()
        result, _ = self.run_check(3, self.normal_feed())
        self.assertEqual(result["status"], "reconciled")
        self.assertEqual([p["id"] for p in result["explained_additions"]], [3])
        self.assertTrue(result["feed_covers_boundary"])
        self.assertEqual(self.snapshot.read_bytes(), before)
        self.assertEqual(result["public_count_after_feed"]["count"], 3)

    def test_boundary_comparison_allows_atom_truncated_subseconds(self):
        entries = self.normal_feed()
        entries[1] = (1, "2026-11-29T02:30:34Z", "2026-12-01T04:05:40Z")
        result, _ = self.run_check(3, entries)
        self.assertEqual(result["status"], "reconciled")

    def test_updated_existing_project_does_not_account_for_count_increase(self):
        result, _ = self.run_check(3, self.normal_feed()[1:])
        self.assertEqual(result["status"], "failed")
        self.assertIn("exactly explain", result["reason"])

    def test_old_missing_project_cannot_be_called_new(self):
        entries = self.normal_feed()
        entries[0] = (3, "2026-11-30T04:28:23Z", "2026-12-01T04:36:52Z")
        result, _ = self.run_check(3, entries)
        self.assertEqual(result["status"], "failed")
        self.assertIn("not demonstrably", result["reason"])

    def test_addition_before_acquisition_start_is_not_explanation(self):
        self.records[0]["updated_at"] = "2026-12-01T03:05:40Z"
        self.write_snapshot()
        entries = self.normal_feed()
        entries[0] = (3, "2026-12-01T03:28:23Z", "2026-12-01T04:36:52Z")
        result, _ = self.run_check(3, entries)
        self.assertEqual(result["status"], "failed")

    def test_insufficient_feed_history_fails(self):
        result, _ = self.run_check(3, self.normal_feed()[:2])
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["feed_covers_boundary"])

    def test_negative_difference_fails_without_feed(self):
        result, fetch = self.run_check(1)
        self.assertEqual(result["status"], "failed")
        self.assertIn("deletions", result["reason"])
        fetch.assert_not_called()

    def test_count_changes_during_reconciliation_fail(self):
        result, _ = self.run_check(3, self.normal_feed(), final=4)
        self.assertEqual(result["status"], "failed")
        self.assertIn("changed during", result["reason"])

    def test_excess_and_insufficient_additions_fail(self):
        result, _ = self.run_check(4, self.normal_feed())
        self.assertEqual(result["status"], "failed")
        entries = [(4, "2026-12-01T04:40:00Z", "2026-12-01T04:40:00Z"), *self.normal_feed()]
        result, _ = self.run_check(3, entries)
        self.assertEqual(result["status"], "failed")

    def test_invalid_acquisition_fails_without_network(self):
        for key, value in [("sha256", "bad"), ("source", "https://other.example"),
                           ("projects", 3), ("projects", True), ("completed_at", None),
                           ("started_at", "2026-12-02T00:00:00Z"),
                           ("completed_at", "2026-12-01T04:03:00Z")]:
            with self.subTest(key=key, value=value):
                self.write_snapshot()
                self.metadata[key] = value
                self.write_metadata()
                with patch.object(checker, "observe_public_count") as observe:
                    self.assertEqual(checker.check(self.snapshot)["status"], "failed")
                    observe.assert_not_called()

    def test_duplicate_invalid_or_missing_dates_fail(self):
        for records in [[self.records[0], self.records[0]], [{"id": True, "updated_at": "2026-11-30T00:00:00Z"}],
                        [{"id": 1}], [{"id": 1, "updated_at": "2026-11-30T00:00:00"}], []]:
            with self.subTest(records=records):
                self.records = records
                self.write_snapshot()
                self.assertEqual(checker.check(self.snapshot)["status"], "failed")

    def test_network_failure_is_reported(self):
        with patch.object(checker, "observe_public_count", side_effect=URLError("offline")):
            result = checker.check(self.snapshot)
        self.assertEqual(result["status"], "failed")
        self.assertIn("offline", result["reason"])

    def test_pre_download_observation_is_retained(self):
        self.metadata["public_count_before"] = {"count": 2, "observed_at": "2026-12-01T04:02:10Z"}
        self.write_metadata()
        result, _ = self.run_check(2)
        self.assertEqual(result["public_count_before"], self.metadata["public_count_before"])

    def test_truncated_response_is_reported(self):
        with patch.object(checker, "observe_public_count", side_effect=IncompleteRead(b"part")):
            self.assertEqual(checker.check(self.snapshot)["status"], "failed")

    def test_cli_cannot_overwrite_inputs(self):
        for destination in [self.snapshot, self.snapshot.with_name("acquisition.json")]:
            with self.subTest(destination=destination), patch("sys.argv", ["check_project_count", "--snapshot",
                    str(self.snapshot), "--report", str(destination)]), patch("sys.stderr", new_callable=io.StringIO), patch.object(
                    checker, "check") as check, self.assertRaises(SystemExit) as error:
                checker.main()
            self.assertEqual(error.exception.code, 2)
            check.assert_not_called()

    def test_cli_writes_success_and_failure_reports_and_exit_status(self):
        for status, expected in [("matched", 0), ("failed", 1)]:
            with self.subTest(status=status), patch.object(checker, "check", return_value={"status": status}), patch(
                    "sys.argv", ["check_project_count", "--snapshot", str(self.snapshot)]), patch("builtins.print"):
                self.assertEqual(checker.main(), expected)
                report = json.loads(self.snapshot.with_name("count-check.json").read_text())
                self.assertEqual(report["status"], status)


class ParsingTests(unittest.TestCase):
    def test_public_count_formats_and_nested_text(self):
        for text in ("14663", "14,663", "14 663", "14&nbsp;663"):
            body = f'<h2><strong>{text}</strong> Projects</h2>'.encode()
            self.assertEqual(checker.parse_public_count(body), 14663)

    def test_ambiguous_missing_zero_and_malformed_counts_fail(self):
        for body in (b'<h2>3 Projects</h2><h2>3 Projects</h2>', b'<h2>Projects</h2>', b'<h2>0 Projects</h2>',
                     b'<h2>14,66 Projects</h2>', b'<h2>4 Projects', b'<h2><h2>4 Projects</h2></h2>'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                checker.parse_public_count(body)

    def test_observation_records_source_and_time(self):
        with patch.object(checker, "fetch_bytes", return_value=b'<h2>3 Projects</h2>'):
            value = checker.observe_public_count()
        self.assertEqual(value["count"], 3)
        self.assertEqual(value["url"], checker.PROJECTS_URL)
        self.assertIsNotNone(checker.parse_time(value["observed_at"]).tzinfo)

    def test_invalid_feed_structures_fail(self):
        entry = (1, "2026-12-01T01:00:00Z", "2026-12-01T02:00:00Z")
        invalid = [b'<html/>', feed([]), feed([entry, entry]), b'<!DOCTYPE x><feed/>',
                   feed([(1, "2026-12-01T03:00:00Z", "2026-12-01T02:00:00Z")]),
                   feed([entry, (2, "2026-12-01T01:00:00Z", "2026-12-01T03:00:00Z")]),
                   feed([entry]).replace(b'Project/1', b'Project/nope')]
        for body in invalid:
            with self.subTest(body=body), self.assertRaises(ValueError):
                checker.parse_feed(body)

    def test_response_size_limit(self):
        with patch.object(checker, "MAX_RESPONSE_BYTES", 4), patch.object(
                checker, "urlopen", return_value=io.BytesIO(b'12345')), self.assertRaisesRegex(ValueError, 'size limit'):
            checker.fetch_bytes(checker.FEED_URL)

    def test_network_retries_are_bounded(self):
        with patch.object(checker, "urlopen", side_effect=URLError("offline")) as fetch, patch.object(
                checker.time, "sleep") as sleep, self.assertRaises(URLError):
            checker.fetch_bytes(checker.FEED_URL)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_transient_http_retries_and_honors_retry_after(self):
        headers = Message()
        headers['Retry-After'] = '3'
        error = HTTPError(checker.FEED_URL, 429, "rate limited", headers, None)
        with patch.object(checker, "urlopen", side_effect=[error, io.BytesIO(b'ok')]), patch.object(
                checker.time, "sleep") as sleep:
            self.assertEqual(checker.fetch_bytes(checker.FEED_URL), b'ok')
        sleep.assert_called_once_with(3)

    def test_permanent_http_and_excessive_delay_fail(self):
        headers = Message()
        headers['Retry-After'] = '31'
        for status, expected in [(404, HTTPError), (429, ValueError)]:
            with self.subTest(status=status), patch.object(checker, "urlopen", side_effect=HTTPError(
                    checker.FEED_URL, status, "failure", headers, None)) as fetch, self.assertRaises(expected):
                checker.fetch_bytes(checker.FEED_URL)
            self.assertEqual(fetch.call_count, 1)


if __name__ == '__main__':
    unittest.main()
