"""Local HTTP must exercise the production application and count caches."""

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import service
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA, connect_database
from serve import SearchServer


class LocalServiceParityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "search.sqlite"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA)
            for project_id in (1, 2):
                insert_project(connection, {
                    "id": project_id, "name": f"Project {project_id}", "tiered_percentage": 200,
                    "build_reproducible_status": "Met",
                    "build_reproducible_justification": "Security evidence." if project_id == 1 else "Build evidence.",
                    "test_policy_status": "?",
                })
            connection.executescript(INDEX_SCHEMA)

    def start(self):
        server = SearchServer(self.database, 0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())

        self.addCleanup(stop)
        return server

    def request(self, server, path, query="", method="GET"):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.request(method, path + ("?" + query if query else ""))
            response = connection.getresponse()
            content = response.read()
            return response.status, dict(response.getheaders()), json.loads(content) if content else None
        finally:
            connection.close()

    def test_local_startup_and_default_counts_use_prepared_rows_without_count_queries(self):
        def without_counts(database):
            connection = connect_database(database)
            connection.set_authorizer(
                lambda action, first, second, database, trigger:
                sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_FUNCTION and second == "count"
                else sqlite3.SQLITE_OK
            )
            return connection

        with patch("service.connect_database", side_effect=without_counts), patch(
            "service.count_summary", side_effect=AssertionError("Must use prepared count")
        ):
            server = self.start()
            self.assertIsInstance(server.application, service.SearchApplication)
            self.assertIs(server.get_app(), server.application)
            self.assertEqual(server.server_address[0], "127.0.0.1")
            for query, total in (("", 2), ("include_empty=1", 4),
                                 ("include_empty=1&metal_level=all&baseline_level=all", 4)):
                with self.subTest(query=query):
                    status, _, result = self.request(server, "/api/count", query)
                    self.assertEqual(status, 200)
                    self.assertEqual((result["total"], result["projects_total"]), (total, 2))

    def test_missing_prepared_counts_fail_startup_instead_of_recomputing(self):
        with sqlite3.connect(self.database) as connection:
            connection.execute("DELETE FROM default_search_counts WHERE include_empty=1")
        with patch("service.count_summary", side_effect=AssertionError("No startup fallback")):
            with self.assertRaisesRegex(ValueError, "make refresh-index"):
                SearchServer(self.database, 0)

    def test_complex_response_and_project_counts_reuse_casefolded_cache_keys(self):
        server = self.start()
        query = ("criterion=build_reproducible&metal_level=gold&baseline_level=none"
                 "&gteq=100&lteq=299&status=Met&justification_url=0&q=")
        with patch("service.count_summary", wraps=service.count_summary) as compute:
            for text in ("security", "SECURITY"):
                status, _, result = self.request(server, "/api/count", query + text)
                self.assertEqual(status, 200)
                self.assertEqual((result["total"], result["projects_total"]), (1, 1))
            self.assertEqual(compute.call_count, 1)
        with patch("service.project_count", wraps=service.project_count) as compute:
            for text in ("security", "SECURITY"):
                query = urlencode({"conditions": json.dumps([
                    {"criterion": "build_reproducible", "status": "Met", "text": text}
                ]), "gteq": 100, "lteq": 299})
                status, _, result = self.request(server, "/api/project-count", query)
                self.assertEqual(status, 200)
                self.assertEqual(result["total"], 1)
            self.assertEqual(compute.call_count, 1)

    def test_concurrent_count_returns_production_retry_contract_without_blocking_search(self):
        server = self.start()
        entered, release = threading.Event(), threading.Event()
        original_count = service.count_summary
        result = []

        def delayed_count(*args, **kwargs):
            entered.set()
            if not release.wait(timeout=5):
                raise AssertionError("Test did not release count")
            return original_count(*args, **kwargs)

        with patch("service.count_summary", side_effect=delayed_count):
            thread = threading.Thread(target=lambda: result.append(self.request(server, "/api/count", "q=security")), daemon=True)
            thread.start()
            try:
                self.assertTrue(entered.wait(timeout=5))
                status, headers, body = self.request(server, "/api/count", "q=build")
                self.assertEqual(status, 503)
                self.assertEqual(headers["Retry-After"], "1")
                self.assertEqual(body["code"], "count_busy")
                self.assertEqual(self.request(server, "/api/count")[0], 200)
                self.assertEqual(self.request(server, "/api/search", "q=security")[0], 200)
            finally:
                release.set()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())
        self.assertEqual(result[0][0], 200)
        self.assertEqual(self.request(server, "/api/count", "q=build")[0], 200)


if __name__ == "__main__":
    unittest.main()
