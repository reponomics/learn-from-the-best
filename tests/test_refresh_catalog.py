import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from email.utils import formatdate
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import refresh_catalog as refresh

SHA = "a" * 40
CHECKED = "2026-12-01T12:00:00+00:00"


def encoded(value):
    return (json.dumps(value) + "\n").encode()


def generated(revision=SHA, checked_at=CHECKED):
    catalog = encoded({"criteria": [{"level": level, "description": "A criterion"}
                                    for level in sorted(refresh.LEVELS)]})
    license_text = b"Upstream license\n"
    source = {"repository": refresh.UPSTREAM_URL, "revision": revision, "checked_at": checked_at,
              "catalog_sha256": refresh.digest(catalog), "files": {"LICENSE": refresh.digest(license_text)}}
    return {"criteria.json": catalog, "source.json": encoded(source), "LICENSE.txt": license_text}


class CatalogRefreshTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output = self.root / "catalog"
        self.client = Mock(spec=refresh.GitHub)
        self.client.production_revision.return_value = SHA

    def existing_catalog(self):
        content = generated()
        refresh.publish_catalog(content, self.output)
        return content

    def test_refresh_resolves_production_once_and_checks_before_publication(self):
        with patch("refresh_catalog.generate_snapshot", return_value=generated()) as generate:
            result = refresh.refresh_catalog(self.output, self.client, checked_at=CHECKED)
        self.client.production_revision.assert_called_once_with()
        args = generate.call_args.args
        self.assertEqual((args[0], args[1], args[3]), (self.client, SHA, CHECKED))
        self.assertEqual(result, refresh.check_catalog(self.output))
        self.assertEqual(list(self.root.glob(".catalog-*")), [])

    def test_explicit_revision_skips_production_resolution(self):
        with patch("refresh_catalog.generate_snapshot", return_value=generated("b" * 40)):
            result = refresh.refresh_catalog(self.output, self.client, revision="b" * 40)
        self.client.production_revision.assert_not_called()
        self.assertEqual(result["revision"], "b" * 40)

    def test_invalid_revision_fails_before_fetch(self):
        for revision in ("production", "a" * 39, "A" * 40, 123):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                refresh.refresh_catalog(self.output, self.client, revision=revision)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.client.mock_calls, [])

    def test_failed_fetch_or_generation_preserves_existing_catalog(self):
        previous = self.existing_catalog()
        for failure in (URLError("offline"), TimeoutError(), ValueError("Invalid YAML"), RuntimeError("Retries exhausted")):
            with self.subTest(failure=failure), patch("refresh_catalog.generate_snapshot", side_effect=failure):
                with self.assertRaises(type(failure)):
                    refresh.refresh_catalog(self.output, self.client)
            self.assertEqual({name: (self.output / name).read_bytes() for name in previous}, previous)

    def test_invalid_generated_artifacts_do_not_replace_any_published_files(self):
        previous = self.existing_catalog()
        invalid = {**generated("b" * 40), "criteria.json": b"{}"}
        with patch("refresh_catalog.generate_snapshot", return_value=invalid), self.assertRaises(ValueError):
            refresh.refresh_catalog(self.output, self.client)
        self.assertEqual({name: (self.output / name).read_bytes() for name in previous}, previous)
        self.assertEqual(list(self.root.glob(".catalog-*")), [])

    def test_unchanged_content_is_not_rewritten_when_check_time_changes(self):
        self.existing_catalog()
        catalog = self.output / "criteria.json"
        original_mtime = catalog.stat().st_mtime_ns
        content = generated(checked_at="2026-12-02T12:00:00+00:00")
        result = refresh.publish_catalog(content, self.output)
        self.assertEqual(catalog.stat().st_mtime_ns, original_mtime)
        self.assertEqual(result["checked_at"], "2026-12-02T12:00:00+00:00")

    def test_missing_catalog_has_actionable_error(self):
        with self.assertRaisesRegex(ValueError, "make catalog-refresh"):
            refresh.check_catalog(self.output)

    def test_offline_check_rejects_corrupt_catalog_license_and_provenance(self):
        for file, content in (("criteria.json", b"{}"), ("LICENSE.txt", b"changed"),
                              ("source.json", b"not JSON")):
            with self.subTest(file=file):
                self.existing_catalog()
                (self.output / file).write_bytes(content)
                with self.assertRaises(ValueError):
                    refresh.check_catalog(self.output)
        self.existing_catalog()
        source = json.loads((self.output / "source.json").read_bytes())
        source["repository"] = "https://example.com"
        (self.output / "source.json").write_bytes(encoded(source))
        with self.assertRaisesRegex(ValueError, "repository"):
            refresh.check_catalog(self.output)

    def test_valid_checksum_does_not_allow_an_empty_or_incomplete_catalog(self):
        for criteria in ([], [{"level": "passing"}], [{"level": "unknown"}]):
            with self.subTest(criteria=criteria):
                content = generated()
                content["criteria.json"] = encoded({"criteria": criteria})
                source = json.loads(content["source.json"])
                source["catalog_sha256"] = refresh.digest(content["criteria.json"])
                content["source.json"] = encoded(source)
                with self.assertRaisesRegex(ValueError, "six levels"):
                    refresh.publish_catalog(content, self.output)
                self.assertFalse(self.output.exists())

    def test_unexpected_output_names_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unexpected generated"):
            refresh.publish_catalog({**generated(), "unexpected": b"data"}, self.output)
        self.assertFalse(self.output.exists())

    def test_cli_check_is_offline_and_refresh_errors_return_failure(self):
        self.existing_catalog()
        with patch("refresh_catalog.GitHub", side_effect=AssertionError("Network forbidden")), redirect_stdout(io.StringIO()):
            self.assertEqual(refresh.main(["--check", "--output-dir", str(self.output)]), 0)
        with patch("refresh_catalog.refresh_catalog", side_effect=URLError("offline")), redirect_stderr(io.StringIO()):
            self.assertEqual(refresh.main(["--output-dir", str(self.output)]), 1)
        with patch("refresh_catalog.refresh_catalog", return_value={"revision": SHA}) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(refresh.main(["--output-dir", str(self.output), "--revision", SHA]), 0)
        run.assert_called_once_with(self.output, revision=SHA)

    def test_snapshot_fetches_only_four_files_at_one_commit_with_verified_manifest(self):
        self.client.source_file.side_effect = lambda revision, name: f"contents of {name}".encode()
        staging = self.root / "inputs"
        staging.mkdir()
        with patch("generate_catalog.catalog_content", return_value=generated()) as generate:
            result = refresh.generate_snapshot(self.client, SHA, staging, CHECKED)
        self.assertEqual(result, generated())
        self.assertEqual([call.args for call in self.client.source_file.call_args_list],
                         [(SHA, name) for name in refresh.SOURCE_FILES])
        manifest = json.loads((staging / "source.json").read_bytes())
        self.assertEqual(manifest["checked_at"], CHECKED)
        self.assertEqual(manifest["repository"], refresh.UPSTREAM_URL)
        self.assertEqual(manifest["revision"], SHA)
        self.assertEqual(manifest["files"], {name: hashlib.sha256((staging / name).read_bytes()).hexdigest()
                                             for name in refresh.SOURCE_FILES})
        generate.assert_called_once_with(staging)


class GitHubCatalogTests(unittest.TestCase):
    def test_token_is_only_sent_to_api_and_requests_are_paced_and_bounded(self):
        requests = []

        def respond(request, timeout):
            self.assertEqual(timeout, 30)
            requests.append(request)
            response = io.BytesIO(b"{}")
            response.headers = {"X-RateLimit-Remaining": "10"}
            return response

        with patch("refresh_catalog.urlopen", side_effect=respond), patch("refresh_catalog.time.sleep") as sleep:
            client = refresh.GitHub("token")
            client.request("https://api.github.com/example")
            client.source_file(SHA, "LICENSE")
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer token")
        self.assertIsNone(requests[1].get_header("Authorization"))
        self.assertEqual(requests[1].full_url, f"https://raw.githubusercontent.com/{refresh.UPSTREAM}/{SHA}/LICENSE")
        self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,), (0.5,)])

    def test_ref_validation_rejects_other_branches_non_commits_and_invalid_sha(self):
        valid = {"ref": "refs/heads/production", "object": {"type": "commit", "sha": SHA}}
        client = refresh.GitHub()
        with patch.object(client, "request", return_value=encoded(valid)):
            self.assertEqual(client.production_revision(), SHA)
        invalid = [{**valid, "ref": "refs/heads/main"}, {**valid, "object": {"type": "tag", "sha": SHA}},
                   {**valid, "object": {"type": "commit", "sha": "main"}}, {}]
        for ref in invalid:
            with self.subTest(ref=ref), patch.object(client, "request", return_value=encoded(ref)):
                with self.assertRaises((ValueError, KeyError)):
                    client.production_revision()

    def test_permanent_http_failures_report_the_url_without_retrying(self):
        for status in (401, 403, 404):
            failure = HTTPError("https://example.com", status, "failed", {}, None)
            with self.subTest(status=status), patch("refresh_catalog.urlopen", side_effect=failure) as fetch, \
                    patch("refresh_catalog.time.sleep") as sleep:
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}.*LICENSE.*attempt 1/3"):
                    refresh.GitHub().source_file(SHA, "LICENSE")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,)])

    def test_transient_http_errors_recover_with_backoff_and_visible_diagnostics(self):
        for status in (429, 500, 502, 503, 504):
            failures = [HTTPError("https://example.com", status, "failed", {}, None) for _ in range(2)]
            response = io.BytesIO(b"catalog source")
            response.headers = {}
            errors = io.StringIO()
            with self.subTest(status=status), patch("refresh_catalog.urlopen", side_effect=[*failures, response]) as fetch, \
                    patch("refresh_catalog.time.sleep") as sleep, redirect_stderr(errors):
                self.assertEqual(refresh.GitHub().source_file(SHA, "LICENSE"), b"catalog source")
            self.assertEqual(fetch.call_count, 3)
            self.assertTrue(all(call.args[0].full_url.endswith(f"/{SHA}/LICENSE") for call in fetch.call_args_list))
            self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,), (2,), (0.5,), (4,), (0.5,)])
            self.assertIn(f"HTTP {status}", errors.getvalue())
            self.assertIn("LICENSE", errors.getvalue())
            self.assertIn("attempt 2/3", errors.getvalue())

    def test_retry_after_seconds_and_http_date_are_respected(self):
        for value in ("7", formatdate(1_700_000_007, usegmt=True)):
            failure = HTTPError("https://example.com", 503, "busy", {"Retry-After": value}, None)
            response = io.BytesIO(b"source")
            response.headers = {}
            with self.subTest(value=value), patch("refresh_catalog.urlopen", side_effect=[failure, response]), \
                    patch("refresh_catalog.time.sleep") as sleep, patch("refresh_catalog.time.time", return_value=1_700_000_000), \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(refresh.GitHub().source_file(SHA, "LICENSE"), b"source")
            self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,), (7,), (0.5,)])

    def test_transient_failure_stops_after_three_attempts(self):
        failures = [HTTPError("https://example.com", 503, "Backend.max_conn reached", {}, None) for _ in range(3)]
        with patch("refresh_catalog.urlopen", side_effect=failures) as fetch, patch("refresh_catalog.time.sleep") as sleep, \
                redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503.*Backend.max_conn reached.*LICENSE.*attempt 3/3"):
                refresh.GitHub().source_file(SHA, "LICENSE")
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,), (2,), (0.5,), (4,), (0.5,)])

    def test_retry_after_exceeding_budget_fails_without_retrying_early(self):
        failure = HTTPError("https://example.com", 503, "busy", {"Retry-After": "120"}, None)
        with patch("refresh_catalog.urlopen", side_effect=failure) as fetch, patch("refresh_catalog.time.sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "LICENSE.*retry delay exceeds.*90s"):
                refresh.GitHub().source_file(SHA, "LICENSE")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,)])

    def test_elapsed_budget_and_network_errors_report_the_request(self):
        with patch("refresh_catalog.time.monotonic", side_effect=[0, 91]), patch("refresh_catalog.time.sleep"), \
                patch("refresh_catalog.urlopen") as fetch:
            with self.assertRaisesRegex(RuntimeError, "budget exhausted.*LICENSE"):
                refresh.GitHub().source_file(SHA, "LICENSE")
        fetch.assert_not_called()
        for failure in (URLError("offline"), TimeoutError("timed out")):
            with self.subTest(failure=failure), patch("refresh_catalog.urlopen", side_effect=failure) as fetch, \
                    patch("refresh_catalog.time.sleep"):
                with self.assertRaisesRegex(RuntimeError, "Network error fetching.*LICENSE"):
                    refresh.GitHub().source_file(SHA, "LICENSE")
            self.assertEqual(fetch.call_count, 1)

    def test_exhausted_rate_limit_and_oversized_response_fail(self):
        response = io.BytesIO(b"{}")
        response.headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "123"}
        with patch("refresh_catalog.urlopen", return_value=response), patch("refresh_catalog.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "reset 123"):
                refresh.GitHub().request("https://api.github.com/example")
        response = io.BytesIO(b"x" * 5_000_001)
        response.headers = {}
        with patch("refresh_catalog.urlopen", return_value=response), patch("refresh_catalog.time.sleep"):
            with self.assertRaisesRegex(ValueError, "5 MB"):
                refresh.GitHub().source_file(SHA, "LICENSE")


if __name__ == "__main__":
    unittest.main()
