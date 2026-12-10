import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA
from search_requests import parse_project_query
from serve import SearchServer
from service import SearchApplication


class ProjectQueryHTTPTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "search.sqlite"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA)
            for project_id, status in [(1, "Met"), (2, "Unmet")]:
                insert_project(connection, {
                    "id": project_id, "name": f"Example {project_id}", "tiered_percentage": project_id * 100,
                    "created_at": "2020-01-01T00:00:00Z", "updated_at": "2026-11-30T00:00:00Z",
                    "dynamic_analysis_status": "Met", "dynamic_analysis_justification": "We use fuzzing.",
                    "build_reproducible_status": status, "build_reproducible_justification": "",
                    "test_policy_status": "?",
                })
            connection.executescript(INDEX_SCHEMA)
        self.application = SearchApplication(self.database)
        self.conditions = [{"criterion": "dynamic_analysis", "text": "fuzz"},
                           {"criterion": "build_reproducible", "status": "Met"}]

    def query(self, conditions=None, **filters):
        return urlencode({"conditions": json.dumps(conditions or self.conditions), **filters})

    def request(self, path, query):
        status = []
        body = b"".join(self.application({"PATH_INFO": path, "QUERY_STRING": query, "REQUEST_METHOD": "GET"},
                                         lambda value, headers: status.append(int(value.split()[0]))))
        return status[0], json.loads(body)

    def test_search_evidence_count_and_shared_filters(self):
        status, data = self.request("/api/project-search", self.query())
        self.assertEqual(status, 200)
        self.assertEqual([project["id"] for project in data["projects"]], [1])
        self.assertEqual([row["criterion"] for row in data["projects"][0]["evidence"]],
                         ["dynamic_analysis", "build_reproducible"])
        self.assertEqual(data["projects"][0]["evidence"][1]["text"], "")
        self.assertEqual(self.request("/api/project-count", self.query())[1]["total"], 1)
        for filters in [{"project": 2}, {"gteq": 199, "lteq": 300},
                        {"date_field": "created_at", "date_from": "2021-01-01"}]:
            with self.subTest(filters=filters):
                self.assertEqual(self.request("/api/project-count", self.query(**filters))[1]["total"], 0)
                self.assertEqual(self.request("/api/project-search", self.query(**filters))[1]["projects"], [])

    def test_count_cache_casefold_and_busy_slot(self):
        self.request("/api/project-count", self.query())
        upper = [{"criterion": "dynamic_analysis", "text": "FUZZ"}, self.conditions[1]]
        with patch("service.project_count", side_effect=AssertionError("Expected cached project count")):
            self.assertEqual(self.request("/api/project-count", self.query(upper))[1]["total"], 1)
        other = [{"criterion": "dynamic_analysis", "status": "Met"}]
        with self.application.count_slot:
            self.assertEqual(self.request("/api/project-count", self.query(other))[0], 503)
            self.assertEqual(self.request("/api/project-count", self.query())[0], 200)
            self.assertEqual(self.request("/api/project-search", self.query())[0], 200)
        self.assertEqual(self.request("/api/project-count", self.query(other))[1]["total"], 2)

    def test_validation_and_explicit_unanswered_picker(self):
        for suffix in ["&project=1&project=0", "&after=-1", "&q=fuzz", "&include_empty=1", "&date_field=updated_at"]:
            with self.subTest(suffix=suffix):
                self.assertEqual(self.request("/api/project-search", self.query() + suffix)[0], 400)
        with self.assertRaises(ValueError):
            parse_project_query("conditions=[]")
        options = self.request("/api/criteria", "q=test_policy")[1]["criteria"]
        self.assertEqual([option["id"] for option in options], ["test_policy"])
        unanswered = [{"criterion": "test_policy", "status": "?"}]
        self.assertEqual(self.request("/api/project-count", self.query(unanswered))[1]["total"], 2)

    def test_maximum_unicode_conditions_fit_bounded_route(self):
        conditions = [{"criterion": "😀" * 100, "text": "😀" * 200} for _ in range(6)]
        query = urlencode({"conditions": json.dumps(conditions, ensure_ascii=False)})
        self.assertGreater(len(query), 4096)
        self.assertEqual(self.request("/api/project-search", query)[0], 200)
        self.assertEqual(self.request("/api/project-search", "x=" + "x" * 24_576)[0], 414)

    def test_local_routes_agree_with_wsgi(self):
        with SearchServer(self.database, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                for path, field in [("/api/project-search", "projects"), ("/api/project-count", "total")]:
                    with urlopen(base + path + "?" + self.query()) as response:
                        self.assertEqual(json.load(response)[field], self.request(path, self.query())[1][field])
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
