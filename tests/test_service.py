import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from search_core import INDEX_SCHEMA, SCHEMA
from service import SearchApplication


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "search.sqlite"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA)
            connection.execute("INSERT INTO projects VALUES (1, 'Example', 'https://example.org')")
            connection.executemany("""INSERT INTO justifications
                (project_id,criterion,status,text,search_text) VALUES (1,?,'Met',?,?)""",
                [("build_reproducible", "Security is useful.", "security is useful."),
                 ("other", "Security evidence.", "security evidence.")])
            connection.executescript(INDEX_SCHEMA)
        self.application = SearchApplication(self.database, count_cache_size=2)

    def request(self, path, query="", method="GET"):
        response = {}

        def start_response(status, headers):
            response.update(status=int(status.split()[0]), headers=dict(headers))

        body = b"".join(self.application({"PATH_INFO": path, "QUERY_STRING": query,
                                         "REQUEST_METHOD": method}, start_response))
        response["body"] = body
        if body and response["headers"]["Content-Type"].startswith("application/json"):
            response["json"] = json.loads(body)
        return response

    def test_search_filter_and_count_contract(self):
        result = self.request("/api/search", "q=security")
        self.assertEqual(result["status"], 200)
        self.assertEqual([row["id"] for row in result["json"]["rows"]], [1, 2])
        filtered = self.request("/api/search", "criterion=build_reproducible")
        self.assertEqual([row["id"] for row in filtered["json"]["rows"]], [1])
        count = self.request("/api/count", "q=security&criterion=other")
        self.assertEqual(count["json"]["total"], 1)
        self.assertEqual(count["json"]["projects_total"], 1)
        self.assertEqual(set(count["json"]), {"query", "criterion", "total", "projects_total", "count_ms"})

    def test_unfiltered_browse_and_count_cache(self):
        result = self.request('/api/search')
        self.assertEqual(result['status'], 200)
        self.assertEqual([row['id'] for row in result['json']['rows']], [1, 2])
        self.assertEqual(result['json']['strategy'], 'browse')
        self.assertFalse(result['json']['has_more'])
        self.assertEqual(self.request('/api/search', 'q=&after=1')['json']['rows'][0]['id'], 2)
        self.assertEqual(self.request('/api/count')['json']['total'], 2)
        with patch('service.count_summary', side_effect=AssertionError('Browse count must be cached')):
            self.assertEqual(self.request('/api/count', 'q=&track=all')['json']['total'], 2)

    def test_page_head_and_reference_routes(self):
        page = self.request("/")
        head = self.request("/", method="HEAD")
        self.assertIn(b"<html", page["body"])
        self.assertEqual(head["body"], b"")
        self.assertEqual(head["headers"]["Content-Length"], page["headers"]["Content-Length"])
        policy = page["headers"]["Content-Security-Policy"]
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", policy)
        self.assertIn("style-src 'self' 'unsafe-inline'", policy)
        criterion = self.request("/api/criterion", "id=build_reproducible")["json"]
        self.assertTrue(criterion["variants"])
        suggestions = self.request("/api/criteria", "q=reproducible")["json"]
        self.assertEqual([item["id"] for item in suggestions["criteria"]], ["build_reproducible"])

    def test_validation_errors_and_unavailable_database(self):
        for path, query, method, expected in [
            ("/missing", "", "GET", 404), ("/", "", "POST", 405),
            ("/api/search", "q=ab", "GET", 400),
            ("/api/search", "q=security&after=-1", "GET", 400),
            ("/api/criterion", "id=bad%00key", "GET", 400),
            ("/", "q=" + "x" * 4096, "GET", 414),
        ]:
            with self.subTest(path=path, query=query[:30], method=method):
                self.assertEqual(self.request(path, query, method)["status"], expected)
        self.assertEqual(self.request("/healthz")["json"], {"status": "ok"})
        self.database.unlink()
        failed = self.request("/healthz")
        self.assertEqual(failed["status"], 503)
        self.assertNotIn(self.directory.name, failed["body"].decode())
        self.assertFalse(self.database.exists())

    def test_count_cache_casefold_filter_and_lru_bound(self):
        first = self.request("/api/count", "q=security")
        self.assertEqual(first["json"]["total"], 2)
        with patch("service.count_summary", side_effect=AssertionError("Unexpected recomputation")):
            cached = self.request("/api/count", "q=SECURITY")
        self.assertEqual(cached["status"], 200)
        self.assertEqual(cached["json"]["query"], "SECURITY")
        self.assertEqual(cached["json"]["total"], 2)
        self.assertEqual(cached["json"]["projects_total"], 1)
        self.request("/api/count", "q=security&criterion=other")
        self.request("/api/count", "q=absent")
        self.assertEqual(list(self.application.count_cache), [("security", "other", None, False, None, None, "all", None, None, None, None, None, None, None, None), ("absent", None, None, False, None, None, "all", None, None, None, None, None, None, None, None)])
        with patch("service.count_summary", side_effect=AssertionError("Zero must be cached")):
            self.assertEqual(self.request("/api/count", "q=absent")["json"]["total"], 0)

    def test_busy_count_preserves_search_health_and_cached_counts(self):
        self.request("/api/count", "q=security")
        with self.application.count_slot:
            busy = self.request("/api/count", "q=uncached")
            self.assertEqual(busy["status"], 503)
            self.assertEqual(busy["headers"]["Retry-After"], "1")
            self.assertEqual(self.request("/api/count", "q=security")["status"], 200)
            self.assertEqual(self.request("/api/search", "q=security")["status"], 200)
            self.assertEqual(self.request("/healthz")["status"], 200)

    def test_failed_count_releases_slot_without_caching_error(self):
        with patch("service.count_summary", side_effect=sqlite3.OperationalError("interrupted")):
            self.assertEqual(self.request("/api/count", "q=security")["status"], 503)
        self.assertEqual(len(self.application.count_cache), 0)
        self.assertEqual(self.request("/api/count", "q=security")["json"]["total"], 2)

    def test_date_filters_reach_search_count_and_cache(self):
        with sqlite3.connect(self.database) as connection:
            connection.execute("INSERT INTO project_dates VALUES (1, '2020-01-01', '2026-11-30')")
        updated = "date_field=updated_at&date_from=2026-11-30&date_to=2026-11-30"
        created = updated.replace("updated_at", "created_at")
        self.assertEqual(len(self.request("/api/search", updated)["json"]["rows"]), 2)
        self.assertEqual(self.request("/api/search", created)["json"]["rows"], [])
        self.assertEqual(self.request("/api/count", updated)["json"]["total"], 2)
        self.assertEqual(self.request("/api/count", created)["json"]["total"], 0)
        self.assertEqual(len(self.application.count_cache), 2)
        with patch("service.count_summary", side_effect=AssertionError("Dates must be cached")):
            self.assertEqual(self.request("/api/count", updated)["json"]["total"], 2)
        for invalid in ["date_field=updated_at", "date_field=updated_at&date_to=2026-02-30",
                        "date_field=updated_at&date_from=2026-11-30&date_to=2020-01-01"]:
            with self.subTest(query=invalid):
                self.assertEqual(self.request("/api/search", invalid)["status"], 400)
                self.assertEqual(self.request("/api/count", invalid)["status"], 400)


if __name__ == "__main__":
    unittest.main()
