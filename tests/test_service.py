import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from default_counts import refresh_default_counts
from response_features import insert_response_features
from search_core import INDEX_SCHEMA, SCHEMA, connect_database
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
            insert_response_features(connection, {"id": 1,
                "build_reproducible_status": "Met", "build_reproducible_justification": "Security is useful.",
                "other_status": "Met", "other_justification": "Security evidence."},
                {"build_reproducible": "Met", "other": "Met"})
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

    def test_default_counts_are_ready_before_first_request_and_survive_eviction(self):
        with sqlite3.connect(self.database) as connection:
            connection.execute("INSERT INTO projects VALUES (2, 'No text', '')")
            connection.executemany("INSERT INTO criterion_statuses VALUES (?, ?, ?)",
                                   [(1, 'other', 'Met'), (2, 'build', '?')])
            refresh_default_counts(connection)
        self.application = SearchApplication(self.database, count_cache_size=1)
        # Evict ordinary cached counts before requesting either default total.
        for query in ('q=security', 'q=absent'):
            self.assertEqual(self.request('/api/count', query)['status'], 200)
        with self.application.count_slot, patch.object(
            self.application, 'connection', side_effect=AssertionError('Default counts must not query SQLite')
        ):
            for scope in ('', '&track=all', '&metal_level=all&baseline_level=all'):
                for include_empty, total, projects in ((0, 2, 1), (1, 3, 2)):
                    with self.subTest(scope=scope, include_empty=include_empty):
                        response = self.request('/api/count', f'q=&include_empty={include_empty}{scope}')
                        self.assertEqual(response['status'], 200)
                        self.assertEqual(response['json']['total'], total)
                        self.assertEqual(response['json']['projects_total'], projects)
            self.assertEqual(self.request('/api/count', 'criterion=other')['status'], 503)

    def test_new_service_loads_precomputed_zero_counts(self):
        with sqlite3.connect(self.database) as connection:
            connection.execute('DELETE FROM justifications')
            refresh_default_counts(connection)
        with patch('service.count_summary', side_effect=AssertionError('Zero must be prepared before startup')):
            self.application = SearchApplication(self.database)
            for query in ('', 'include_empty=1'):
                response = self.request('/api/count', query)
                self.assertEqual(response['status'], 200)
                self.assertEqual(response['json']['total'], 0)
                self.assertEqual(response['json']['projects_total'], 0)

    def test_startup_and_default_requests_never_execute_count_queries(self):
        def without_counts(database):
            connection = connect_database(database)
            connection.set_authorizer(
                lambda action, first, second, database, trigger:
                sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_FUNCTION and second == 'count'
                else sqlite3.SQLITE_OK
            )
            return connection

        with patch('service.connect_database', side_effect=without_counts), patch(
            'service.count_summary', side_effect=sqlite3.OperationalError('interrupted')
        ):
            self.application = SearchApplication(self.database)
            self.assertEqual(self.request('/healthz')['status'], 200)
            for scope in ('', '&track=all', '&metal_level=all&baseline_level=all'):
                for include_empty in (0, 1):
                    with self.subTest(scope=scope, include_empty=include_empty):
                        result = self.request('/api/count', f'include_empty={include_empty}{scope}')
                        self.assertEqual(result['status'], 200)
                        self.assertEqual(result['json']['total'], 2)
                        self.assertEqual(result['json']['projects_total'], 1)

    def test_missing_or_incomplete_precomputed_counts_require_refresh_without_recomputing(self):
        for damage in ('incomplete', 'missing'):
            with self.subTest(damage=damage):
                with sqlite3.connect(self.database) as connection:
                    if damage == 'incomplete':
                        connection.execute('DELETE FROM default_search_counts WHERE include_empty=1')
                    else:
                        connection.execute('DROP TABLE default_search_counts')
                with patch('service.count_summary', side_effect=AssertionError('No startup recomputation')):
                    with self.assertRaisesRegex(ValueError, 'make refresh-index'):
                        SearchApplication(self.database)

    def test_query_deadline_allows_nine_seconds_and_interrupts_after_ten(self):
        query = '''WITH RECURSIVE numbers(n) AS (
            VALUES(1) UNION ALL SELECT n+1 FROM numbers WHERE n<10000
        ) SELECT sum(n) FROM numbers'''
        with patch('query_deadline.monotonic', return_value=0) as clock:
            with closing(self.application.connection()) as connection:
                clock.return_value = 9
                self.assertEqual(connection.execute(query).fetchone()[0], 50005000)
                clock.return_value = 11
                with self.assertRaisesRegex(sqlite3.OperationalError, 'interrupted'):
                    connection.execute(query).fetchone()

    def test_advanced_filters_reach_search_counts_and_cache(self):
        for suffix, expected in (("justification_present=1", 2), ("justification_present=0", 0),
                                 ("justification_url=1", 0), ("justification_url=0", 2),
                                 ("met_url_required=1", 1), ("met_url_required=0", 0),
                                 ("received_points=1", 0), ("received_points=0", 1)):
            with self.subTest(suffix=suffix):
                query = "include_empty=1&" + suffix
                page = self.request("/api/search", query)
                self.assertEqual(page["status"], 200)
                self.assertEqual(len(page["json"]["rows"]), expected)
                count = self.request("/api/count", query)
                self.assertEqual(count["status"], 200)
                self.assertEqual(count["json"]["total"], expected)
                with patch("service.count_summary", side_effect=AssertionError("Must use cached filtered count")):
                    self.assertEqual(self.request("/api/count", query)["json"]["total"], expected)
        self.assertEqual(self.request("/api/count", "include_empty=1")["json"]["total"], 2)
        for path in ("/api/search", "/api/count", "/api/project-search", "/api/project-count"):
            self.assertEqual(self.request(path, "received_points=bad")["status"], 400)
        self.assertEqual(self.request("/api/project-search", "received_points=1")["status"], 400)
        query = "include_empty=1&q=useful&justification_present=1"
        self.assertEqual(len(self.request("/api/search", query)["json"]["rows"]), 1)
        self.assertEqual(self.request("/api/count", query)["json"]["total"], 1)
        for path in ("/api/search", "/api/count"):
            self.assertEqual(self.request(path, "justification_length=bad")["status"], 400)
            self.assertEqual(self.request(path, "justification_present=0&justification_url=1")["status"], 400)
        self.assertEqual(self.request("/api/project-search", "justification_url=1")["status"], 400)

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
        self.assertEqual(list(self.application.count_cache), [("security", "other", None, False, None, None, "all", None, None, None, None, None, None, None, None, None), ("absent", None, None, False, None, None, "all", None, None, None, None, None, None, None, None, None)])
        with patch("service.count_summary", side_effect=AssertionError("Zero must be cached")):
            self.assertEqual(self.request("/api/count", "q=absent")["json"]["total"], 0)

    def test_busy_count_preserves_search_health_and_cached_counts(self):
        self.request("/api/count", "q=security")
        with self.application.count_slot:
            busy = self.request("/api/count", "q=uncached")
            self.assertEqual(busy["status"], 503)
            self.assertEqual(busy["json"]["code"], "count_busy")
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
