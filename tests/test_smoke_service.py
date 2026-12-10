import io
import json
import runpy
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from wsgiref.simple_server import WSGIRequestHandler, make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings_store import STUDY_FILES, make_manifest
from refresh_data import file_sha256, refresh
from service import SearchApplication
from smoke_service import (
    USER_AGENT,
    check_assets,
    check_findings,
    check_origin_access,
    fetch,
    fetch_json,
    require_forbidden,
    smoke,
    wait_for_health,
)


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class SmokeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        snapshot = root / "projects.json"
        self.database = root / "search.sqlite"
        snapshot.write_text('[\n{"id":1,"name":"Linux example","implementation_languages":"Python",'
                            '"build_reproducible_status":"Met","build_reproducible_justification":"Use a sanitizer."}\n]\n')
        (root / "acquisition.json").write_text(json.dumps({
            "projects": 1, "sha256": file_sha256(snapshot),
            "source": "https://www.bestpractices.dev/projects.json",
            "completed_at": "2026-11-30T07:30:00+00:00",
        }))
        with redirect_stdout(io.StringIO()):
            dataset = refresh(snapshot, self.database)["dataset"]
        identity = {"sha256": dataset["snapshot_sha256"], "projects": dataset["projects"],
                    "acquired_at": dataset["acquired_at"], "acquisition_completed_at": dataset["acquisition_completed_at"]}
        self.findings_snapshot = identity
        self.manifest = make_manifest(identity, dict.fromkeys(STUDY_FILES, "a" * 64))
        # Study-reader tests validate full artifacts; this HTTP fixture supplies the
        # generation identity that the smoke checker compares on each endpoint.
        for name in ("smoke_service.read_manifest", "findings_store.read_manifest"):
            stub = patch(name, return_value=self.manifest)
            stub.start()
            self.addCleanup(stub.stop)
        application = SearchApplication(self.database)
        for endpoint in ("/api/findings", "/api/baseline-findings", "/api/language-findings", "/api/mapping-findings",
                         "/api/coupling-findings", "/api/mention-findings", "/api/missing-url-findings"):
            application.routes[endpoint] = lambda _query: {"snapshot": {**self.findings_snapshot, "generation": self.manifest["generation"]}}
        server = make_server("127.0.0.1", 0, application, handler_class=QuietHandler)
        self.base_url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def test_checks_real_wsgi_assets_dataset_and_search(self):
        with redirect_stdout(io.StringIO()):
            smoke(self.base_url, self.database, attempts=1)

    def test_rejects_deployment_with_unrestricted_origin(self):
        with self.assertRaisesRegex(ValueError, "Origin permits unauthenticated"):
            smoke(self.base_url, self.database, attempts=1, origin_url=self.base_url)

    def test_checks_newer_search_database_with_older_findings(self):
        older = {"sha256": "b" * 64, "projects": 2, "acquired_at": "2026-11-23T07:30:00+00:00",
                 "acquisition_started_at": "2026-11-23T07:00:00+00:00",
                 "acquisition_completed_at": "2026-11-23T07:30:00+00:00"}
        # The expected local publication and served studies share the older capture,
        # while /api/dataset and search still serve the newer indexed capture.
        self.findings_snapshot = older
        self.manifest.clear()
        self.manifest.update(make_manifest(older, dict.fromkeys(STUDY_FILES, "a" * 64)))
        with redirect_stdout(io.StringIO()):
            smoke(self.base_url, self.database, attempts=1)

    def test_rejects_served_findings_that_differ_from_the_local_publication(self):
        self.findings_snapshot = {**self.findings_snapshot, "sha256": "b" * 64}
        with self.assertRaisesRegex(ValueError, "Unexpected Findings snapshot"):
            smoke(self.base_url, self.database, attempts=1)

    def test_cli_checks_running_service_against_local_database(self):
        output = io.StringIO()
        argv = ["smoke_service.py", "--base-url", self.base_url,
                "--database", str(self.database), "--attempts", "1"]
        with patch.object(sys, "argv", argv), redirect_stdout(output):
            runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/smoke_service.py"),
                           run_name="__main__")
        self.assertIn("Verified assets, dataset", output.getvalue())
        self.assertIn(self.base_url, output.getvalue())

    def test_rejects_a_healthy_service_with_the_wrong_dataset(self):
        with patch("smoke_service.read_dataset_metadata", return_value={"snapshot_sha256": "different"}):
            with self.assertRaisesRegex(ValueError, "expected dataset identity"):
                smoke(self.base_url, self.database, attempts=1)

    def test_rejects_mismatched_search_count(self):
        def wrong_count(base_url, path):
            if path == "/api/count?q=sanitizer":
                return {"total": 999}
            return fetch_json(base_url, path)
        with patch("smoke_service.fetch_json", side_effect=wrong_count):
            with self.assertRaisesRegex(ValueError, "Search/count results differ"):
                smoke(self.base_url, self.database, attempts=1)

    def test_rejects_a_service_with_a_different_catalog_revision_or_wording(self):
        for field, replacement in (("source", {"revision": "different"}), ("variants", [])):
            def wrong_catalog(base_url, path, field=field, replacement=replacement):
                result = fetch_json(base_url, path)
                if path.startswith("/api/criterion?"):
                    result[field] = replacement
                return result
            with self.subTest(field=field), patch("smoke_service.fetch_json", side_effect=wrong_catalog):
                with self.assertRaisesRegex(ValueError, "expected criterion catalog"):
                    smoke(self.base_url, self.database, attempts=1)

    def test_rejects_invalid_project_and_language_lookup_shapes(self):
        for endpoint, key in (("/api/projects?q=linux", "projects"),
                              ("/api/languages?q=python", "languages")):
            def wrong_lookup(base_url, path, endpoint=endpoint, key=key):
                if path == endpoint:
                    return {key: {"unexpected": "object instead of list"}}
                return fetch_json(base_url, path)
            with self.subTest(endpoint=endpoint), patch("smoke_service.fetch_json", side_effect=wrong_lookup):
                with self.assertRaisesRegex(ValueError, "Invalid lookup response"):
                    smoke(self.base_url, self.database, attempts=1)


class OriginSmokeTests(unittest.TestCase):
    def test_public_and_origin_requests_identify_smoke_client(self):
        with patch("smoke_service.urlopen") as open_url:
            fetch("https://public.example", "/healthz")
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), USER_AGENT)
        self.assertEqual(request.full_url, "https://public.example/healthz")

        error = HTTPError("https://origin.example/", 403, "Forbidden", {}, io.BytesIO())
        with patch("smoke_service.urlopen", side_effect=error) as open_url:
            require_forbidden("https://origin.example/", {"Host": "public.example"})
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), USER_AGENT)
        self.assertEqual(request.get_header("Host"), "public.example")

    def test_origin_checks_health_then_rejects_application_with_either_host(self):
        calls = []

        def application(environ, start_response):
            path = environ["PATH_INFO"]
            calls.append((path, environ.get("HTTP_HOST")))
            if path == "/healthz":
                start_response("200 OK", [("Content-Type", "application/json")])
                return [b'{"status":"ok"}']
            start_response("403 Forbidden", [("Content-Type", "application/json")])
            return [b'{"error":"Forbidden"}']

        server = make_server("127.0.0.1", 0, application, handler_class=QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        public_host = "public.example"
        origin_host = f"127.0.0.1:{server.server_port}"
        asset = "/assets/test-build.js"
        check_origin_access(f"http://{origin_host}", f"https://{public_host}", [asset], attempts=1)
        self.assertEqual(calls[0], ("/healthz", origin_host))
        for host in (origin_host, public_host):
            for path in ("/", "/api/dataset", asset, "/licenses/best-practices/LICENSE.txt"):
                self.assertIn((path, host), calls)

    def test_non_forbidden_error_does_not_pass_as_restricted_origin(self):
        for status in (401, 404, 503):
            error = HTTPError("https://origin.example/", status, "error", {}, io.BytesIO())
            with self.subTest(status=status), patch("smoke_service.urlopen", side_effect=error):
                with self.assertRaisesRegex(ValueError, f"HTTP {status}, expected 403"):
                    require_forbidden("https://origin.example/", {})

    def test_unreachable_origin_does_not_pass_as_restricted(self):
        with patch("smoke_service.urlopen", side_effect=URLError("unreachable")):
            with self.assertRaises(URLError):
                require_forbidden("https://origin.example/", {})


class SmokeFailureTests(unittest.TestCase):
    def test_findings_checks_every_study_against_local_generation_and_snapshot(self):
        snapshot = {"sha256": "a" * 64, "acquired_at": "2026-12-01T00:00:00Z", "projects": 12,
                    "acquisition_started_at": "2026-11-30T23:30:00Z", "acquisition_completed_at": "2026-12-01T00:00:00Z"}
        analysis = {"started_at": "2026-12-03T12:00:00Z", "completed_at": "2026-12-03T12:01:00Z"}
        manifest = {"generation": "b" * 64, "snapshot": snapshot, "analysis": analysis}
        response = {**snapshot, "generation": "b" * 64, "analysis_started_at": analysis["started_at"],
                    "analysis_completed_at": analysis["completed_at"]}
        endpoints = ("/api/findings", "/api/baseline-findings", "/api/language-findings", "/api/mapping-findings",
                    "/api/coupling-findings", "/api/mention-findings", "/api/missing-url-findings")
        with patch("smoke_service.read_manifest", return_value=manifest):
            with patch("smoke_service.fetch_json", return_value={"snapshot": response}) as fetch:
                check_findings("http://service.invalid")
            self.assertEqual([call.args[1] for call in fetch.call_args_list], list(endpoints))
            for endpoint in endpoints:
                for field, value in (("generation", "c" * 64), ("sha256", "d" * 64), ("projects", 11),
                                     ("acquisition_started_at", "2026-11-30T23:00:00Z"),
                                     ("analysis_started_at", None), ("analysis_completed_at", "2026-12-03T12:02:00Z")):
                    def changed(base_url, path, endpoint=endpoint, field=field, value=value):
                        actual = dict(response)
                        if path == endpoint:
                            actual[field] = value
                        return {"snapshot": actual}
                    with self.subTest(endpoint=endpoint, field=field):
                        with patch("smoke_service.fetch_json", side_effect=changed):
                            with self.assertRaisesRegex(ValueError, "Unexpected Findings"):
                                check_findings("http://service.invalid")

    def test_health_retries_transient_failures_and_stops_when_ready(self):
        responses = [URLError("not listening"), OSError("connection reset"),
                     ValueError("invalid JSON"), {"status": "starting"}, {"status": "ok"}]
        with patch("smoke_service.fetch_json", side_effect=responses) as fetch:
            with patch("smoke_service.time.sleep") as sleep:
                wait_for_health("http://service.invalid", attempts=6)
        self.assertEqual(fetch.call_count, 5)
        self.assertEqual(sleep.call_count, 4)
        for call in fetch.call_args_list:
            self.assertEqual(call.args, ("http://service.invalid", "/healthz"))

    def test_health_exhaustion_has_bounded_retries_and_no_final_sleep(self):
        with patch("smoke_service.fetch_json", return_value={"status": "starting"}) as fetch:
            with patch("smoke_service.time.sleep") as sleep:
                with self.assertRaisesRegex(ValueError, "did not become healthy"):
                    wait_for_health("http://service.invalid", attempts=3)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_json_endpoint_rejects_html_and_malformed_json(self):
        responses = [(b'{"status":"ok"}', "text/html"), (b"not JSON", "application/json")]
        for response in responses:
            with self.subTest(response=response), patch("smoke_service.fetch", return_value=response):
                with self.assertRaises(ValueError):
                    fetch_json("http://service.invalid", "/healthz")

    def test_missing_local_dataset_identity_fails_before_contacting_service(self):
        with patch("smoke_service.read_dataset_metadata", return_value={}):
            with patch("smoke_service.fetch") as fetch:
                with self.assertRaisesRegex(ValueError, "no dataset identity"):
                    smoke("http://service.invalid", Path("unused.sqlite"), attempts=1)
        fetch.assert_not_called()

    def test_asset_checks_reject_invalid_page_or_missing_javascript(self):
        responses = [(b'<script src="/assets/app.js"></script>', "application/json"),
                     (b'<link href="/assets/app.css">', "text/html")]
        messages = ["did not return HTML", "no compiled JavaScript"]
        for response, message in zip(responses, messages, strict=True):
            with self.subTest(response=response), patch("smoke_service.fetch", return_value=response):
                with self.assertRaisesRegex(ValueError, message):
                    check_assets("http://service.invalid")

    def test_asset_checks_reject_empty_content_or_incorrect_mime_type(self):
        page = (b'<script src="/assets/app.js"></script><link href="/assets/app.css">', "text/html")
        assets = {"/": page, "/assets/app.js": (b"console.log('loaded')", "text/javascript"),
                  "/assets/app.css": (b"body { color: black; }", "text/css")}
        for path, invalid in [("/assets/app.js", (b"", "text/javascript")),
                              ("/assets/app.js", (b"script", "text/html")),
                              ("/assets/app.css", (b"", "text/css")),
                              ("/assets/app.css", (b"style", "text/plain"))]:
            responses = {**assets, path: invalid}
            with self.subTest(path=path, invalid=invalid):
                with patch("smoke_service.fetch", side_effect=lambda base_url, path, responses=responses: responses[path]):
                    with self.assertRaisesRegex(ValueError, "Invalid compiled asset"):
                        check_assets("http://service.invalid")


if __name__ == "__main__":
    unittest.main()
