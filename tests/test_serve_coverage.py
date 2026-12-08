"""Local HTTP error contracts, cancelled responses, and startup lifecycle."""

import io
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import serve
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA
from web_assets import WebAssets


class LocalServerErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        root = Path(directory.name)
        cls.database = root / "search.sqlite"
        with closing(sqlite3.connect(cls.database)) as connection, connection:
            connection.executescript(SCHEMA)
            insert_project(connection, {
                "id": 1, "name": "Fixture project", "repo_url": "https://example.org/project",
                "test_status": "Met", "test_justification": "Security tests protect the parser.",
            })
            connection.executescript(INDEX_SCHEMA)
        assets = root / "dist"
        assets.mkdir()
        (assets / "index.html").write_text("<!doctype html><title>Fixture</title>")
        with patch("serve.WebAssets", return_value=WebAssets(assets)):
            cls.server = serve.SearchServer(cls.database, 0)
        cls.addClassCleanup(cls.server.server_close)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.stop_server)

    @classmethod
    def stop_server(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        if cls.thread.is_alive():
            raise AssertionError("Local HTTP test server did not stop")

    def request(self, path, query="", method="GET"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path + ("?" + query if query else ""))
            response = connection.getresponse()
            content = response.read()
            return response.status, dict(response.getheaders()), json.loads(content) if content else None
        finally:
            connection.close()

    def test_query_length_limits_reject_before_route_processing(self):
        for path, limit in [("/api/search", 4096), ("/api/project-search", 24_576)]:
            with self.subTest(path=path):
                status, headers, body = self.request(path, "q=" + "a" * limit)
                self.assertEqual(status, 414)
                self.assertEqual(body, {"error": "Request URL is too long."})
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
                status, head_headers, body = self.request(path, "q=" + "a" * limit, "HEAD")
                self.assertEqual(status, 414)
                self.assertIsNone(body)
                self.assertEqual(head_headers["Content-Length"], headers["Content-Length"])

    def test_criterion_reference_route_returns_catalog_or_empty_variants(self):
        for criterion in ("test", "not_a_criterion"):
            with self.subTest(criterion=criterion):
                status, _, body = self.request("/api/criterion", urlencode({"id": criterion}))
                self.assertEqual(status, 200)
                self.assertEqual(body["criterion"], criterion)
                self.assertEqual(body["variants"], self.server.criteria.get(criterion, []))
                self.assertEqual(body["source"], self.server.criterion_source)
        self.assertTrue(self.server.criteria["test"])

    def test_invalid_suggestion_requests_return_client_errors(self):
        for path in ("/api/criteria", "/api/languages", "/api/projects"):
            for query in ("x" * 201, "bad\x00input"):
                with self.subTest(path=path, query=query):
                    status, _, body = self.request(path, urlencode({"q": query}))
                    self.assertEqual(status, 400)
                    self.assertTrue(body["error"])
        status, _, body = self.request("/api/criteria", "q=test&track=invalid")
        self.assertEqual(status, 400)
        self.assertTrue(body["error"])

    def test_noninteger_and_out_of_range_cursors_return_client_errors(self):
        conditions = json.dumps([{"criterion": "test", "status": "Met"}])
        for path, query in (("/api/search", {"q": "security"}),
                            ("/api/project-search", {"conditions": conditions})):
            for cursor in ("not-an-integer", "-1", str(2**63)):
                with self.subTest(path=path, cursor=cursor):
                    status, _, body = self.request(path, urlencode({**query, "after": cursor}))
                    self.assertEqual(status, 400)
                    self.assertIn("cursor", body["error"])

    def test_database_failures_are_recoverable_service_errors(self):
        conditions = urlencode({"conditions": json.dumps([{"criterion": "test", "status": "Met"}])})
        routes = [("/api/search", "q=security"), ("/api/count", "q=security"),
                  ("/api/project-search", conditions), ("/api/project-count", conditions)]
        for path, query in routes:
            with self.subTest(path=path):
                with patch("serve.connect_database", side_effect=sqlite3.OperationalError("private database path")):
                    status, _, body = self.request(path, query)
                self.assertEqual(status, 503)
                self.assertIn("could not complete", body["error"])
                self.assertNotIn("private", body["error"])
                self.assertEqual(self.request(path, query)[0], 200)

    def test_all_query_routes_allow_nine_seconds_and_interrupt_after_ten(self):
        conditions = urlencode({"conditions": json.dumps([{"criterion": "test", "status": "Met"}])})
        routes = [("/api/search", "q=security", "search"),
                  ("/api/count", "q=security", "count_response"),
                  ("/api/project-search", conditions, "project_search"),
                  ("/api/project-count", conditions, "project_count_response")]
        sql = """WITH RECURSIVE numbers(n) AS (
            VALUES(1) UNION ALL SELECT n+1 FROM numbers WHERE n<10000
        ) SELECT sum(n) FROM numbers"""
        for path, query, operation in routes:
            for elapsed, expected_status in ((9, 200), (11, 503)):
                with self.subTest(path=path, elapsed=elapsed):
                    with patch("query_deadline.monotonic", return_value=0) as clock:
                        def execute(connection, *args, elapsed=elapsed, **kwargs):
                            clock.return_value = elapsed
                            return {"total": connection.execute(sql).fetchone()[0]}

                        with patch(f"serve.{operation}", side_effect=execute):
                            status, _, body = self.request(path, query)
                    self.assertEqual(status, expected_status)
                    if status == 200:
                        self.assertEqual(body["total"], 50005000)
                    else:
                        self.assertIn("could not complete", body["error"])


class LocalServerLifecycleTests(unittest.TestCase):
    def test_disconnected_clients_do_not_interrupt_response_handling(self):
        for error in (BrokenPipeError, ConnectionResetError):
            with self.subTest(error=error.__name__):
                handler = serve.SearchHandler.__new__(serve.SearchHandler)
                handler.command = "GET"
                handler.send_response = Mock()
                handler.send_header = Mock()
                handler.end_headers = Mock()
                handler.wfile = Mock()
                handler.wfile.write.side_effect = error("client cancelled request")
                handler.respond_json(200, {"rows": []})
                handler.send_response.assert_called_once_with(200)
                self.assertEqual(json.loads(handler.wfile.write.call_args.args[0]), {"rows": []})

    def test_main_validates_database_then_closes_server_on_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.executescript(SCHEMA)
            for port, interruption in ((None, None), (12345, KeyboardInterrupt)):
                with self.subTest(port=port):
                    argv = ["serve.py", "--database", str(database)]
                    if port is not None:
                        argv.extend(["--port", str(port)])
                    with patch.object(sys, "argv", argv), patch("serve.SearchServer") as factory:
                        server = factory.return_value.__enter__.return_value
                        server.server_port = port or 8765
                        server.serve_forever.side_effect = interruption
                        output = io.StringIO()
                        with redirect_stdout(output):
                            serve.main()
                        factory.assert_called_once_with(database, port or 8765)
                        server.serve_forever.assert_called_once_with()
                        factory.return_value.__exit__.assert_called_once_with(None, None, None)
                        self.assertIn(f"http://127.0.0.1:{port or 8765}", output.getvalue())

    def test_main_rejects_unusable_database_before_starting_server(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            empty = root / "empty.sqlite"
            with closing(sqlite3.connect(empty)):
                pass
            for database in (root / "missing.sqlite", empty):
                with self.subTest(database=database.name):
                    with patch.object(sys, "argv", ["serve.py", "--database", str(database)]), \
                            patch("serve.SearchServer") as factory:
                        with self.assertRaises(sqlite3.OperationalError):
                            serve.main()
                        factory.assert_not_called()
            self.assertFalse((root / "missing.sqlite").exists())


if __name__ == "__main__":
    unittest.main()
