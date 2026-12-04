import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from project_finder import load_project_options, suggest_projects
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


class ProjectFinderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "search.sqlite"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA)
            connection.executemany("INSERT INTO projects VALUES (?, ?, ?)", [
                (1, "alpha", "https://example.org/a"),
                (2, "ALPHA library", "https://example.org/b"),
                (3, "a wrapper", "https://github.com/org/alpha-engine"),
                (4, "Straße", "https://example.org/Straße"),
                (5, "literal *%_[x]", None),
                (6, None, "https://example.org/unnamed"),
                (7, "alpha", "https://example.org/duplicate"),
                *[(20 + index, f"Library {index:02}", "https://example.org/lib") for index in range(10)],
            ])
            connection.executescript(INDEX_SCHEMA)
        self.options = load_project_options(self.database)

    def test_name_and_repository_literal_matches_with_stable_ranking(self):
        result = suggest_projects(self.options, " ALPHA ")
        self.assertEqual([item["id"] for item in result["projects"]], [1, 7, 2, 3])
        self.assertEqual(result["total"], 4)
        self.assertFalse(result["has_more"])
        self.assertEqual(suggest_projects(self.options, "org/alpha-engine")["projects"][0]["id"], 3)
        self.assertEqual(suggest_projects(self.options, "*%_[x]")["projects"][0]["id"], 5)
        self.assertEqual(suggest_projects(self.options, "unnamed")["projects"][0]["name"], None)
        self.assertEqual(set(result["projects"][0]), {"id", "name", "repo_url"})

    def test_unicode_casefolding_and_result_limit(self):
        self.assertEqual(suggest_projects(self.options, "STRASSE")["projects"][0]["id"], 4)
        result = suggest_projects(self.options, "library")
        self.assertEqual(result["total"], 11)
        self.assertTrue(result["has_more"])
        self.assertEqual([item["id"] for item in result["projects"]], list(range(20, 28)))
        self.assertEqual(suggest_projects(self.options, "not present"),
                         {"projects": [], "total": 0, "has_more": False})

    def test_invalid_queries(self):
        for query in ("", " ", "x", " x ", "x" * 201, "valid\x00query"):
            with self.subTest(query=query):
                with self.assertRaises(ValueError):
                    suggest_projects(self.options, query)

    def test_local_http_route_and_validation(self):
        with SearchServer(self.database, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/api/projects?"
                with urlopen(url + urlencode({"q": "STRASSE"})) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.load(response)["projects"][0]["id"], 4)
                with self.assertRaises(HTTPError) as context:
                    urlopen(url + "q=x")
                self.assertEqual(context.exception.code, 400)
                context.exception.close()
            finally:
                server.shutdown()
                thread.join()

    def test_wsgi_route_validation_and_head(self):
        application = SearchApplication(self.database)
        for query, method, expected in (("q=alpha", "GET", 200), ("q=x", "GET", 400),
                                        ("q=alpha", "HEAD", 200)):
            with self.subTest(query=query, method=method):
                response = {}

                def start_response(status, headers, response=response):
                    response.update(status=int(status.split()[0]), headers=dict(headers))

                body = b"".join(application({"PATH_INFO": "/api/projects", "QUERY_STRING": query,
                                            "REQUEST_METHOD": method}, start_response))
                self.assertEqual(response["status"], expected)
                if method == "HEAD":
                    self.assertEqual(body, b"")
                elif expected == 200:
                    self.assertEqual(json.loads(body)["total"], 4)


if __name__ == "__main__":
    unittest.main()
