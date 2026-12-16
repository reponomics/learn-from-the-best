"""Multi-select facets and justification-independent browsing agree end to end."""

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from default_counts import refresh_default_counts
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary, filtered_predicate, search
from search_requests import parse_project_filter, parse_search
from serve import SearchServer
from service import SearchApplication


class ResponseFacetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "facets.sqlite"
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.executescript(SCHEMA)
            for project_id in range(1, 37):
                insert_project(connection, {
                    "id": project_id, "name": f"Project {project_id}",
                    "implementation_languages": "Python, Rust" if project_id % 2 else "Go",
                    "tiered_percentage": 100,
                    "description_good_status": 3,
                    "description_good_justification": "Security evidence" if project_id % 3 else "",
                    "interact_status": "Unmet", "interact_justification": "Other evidence",
                    "contribution_status": None,
                    "OSPS-AC-01.01_status": "Met", "OSPS-AC-01.01_justification": "Baseline evidence",
                })
            connection.executescript(INDEX_SCHEMA)
        self.connection = sqlite3.connect(self.database)
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.app = SearchApplication(self.database)

    def test_facets_are_unions_within_each_group_and_intersections_between_groups(self):
        filters = {"criterion": ("description_good", "interact"), "project_id": (1, 2, 3, 4),
                   "language": ("python", "rust")}
        page = search(self.connection, "evidence", **filters)
        pairs = [(row["project_id"], row["criterion"]) for row in page["rows"]]
        self.assertEqual(pairs, [(1, "description_good"), (1, "interact"), (3, "interact")])
        self.assertEqual(count_summary(self.connection, "evidence", **filters), {"total": 3, "projects_total": 2})
        self.assertEqual(count_matches(self.connection, "evidence", True, **filters), 2)
        self.assertEqual(search(self.connection, "", project_id=(999, 1000))["rows"], [])
        # One project may have both selected languages, without duplicate responses.
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_global_inclusion_returns_populated_and_blank_criteria_across_all_pages(self):
        expected = {(project, criterion) for project in range(1, 37)
                    for criterion in ("description_good", "interact", "contribution", "OSPS-AC-01.01")}
        rows, after = [], 0
        while True:
            page = search(self.connection, "", include_empty=True, limit=17, after=after)
            rows.extend(page["rows"])
            after = page["next_after"]
            if not page["has_more"]:
                break
        self.assertEqual({(row["project_id"], row["criterion"]) for row in rows}, expected)
        self.assertEqual(len(rows), len(expected))
        self.assertTrue(any(row["text"] for row in rows))
        self.assertTrue(any(not row["text"] for row in rows))
        self.assertEqual(count_summary(self.connection, "", include_empty=True), {"total": 144, "projects_total": 36})
        self.assertEqual(search(self.connection, "", include_empty=True, after=after)["rows"], [])
        self.assertEqual(count_matches(self.connection, "security", include_empty=True), 24)

    def test_inclusion_still_applies_all_selected_facets_and_assessment_scope(self):
        filters = {"include_empty": True, "criterion": ("description_good", "contribution", "OSPS-AC-01.01"),
                   "project_id": (1, 2, 3, 4), "language": ("python", "rust"), "track": "metal"}
        rows = search(self.connection, "", **filters)["rows"]
        self.assertEqual({(row["project_id"], row["criterion"]) for row in rows},
                         {(1, "description_good"), (1, "contribution"), (3, "description_good"), (3, "contribution")})
        self.assertEqual(count_summary(self.connection, "", **filters), {"total": 4, "projects_total": 2})
        self.assertEqual(count_matches(self.connection, "", True, **filters), 2)

    def test_both_adapters_support_repeated_facets_counts_and_pagination(self):
        server = SearchServer(self.database, 0)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        def stop():
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
        self.addCleanup(stop)
        params = {"criterion": ["description_good", "contribution"], "language": ["python", "go"],
                  "project": list(range(1, 37)), "include_empty": "1"}
        query = urlencode(params, doseq=True)
        for path in ("/api/search", "/api/count"):
            with urlopen(f"http://127.0.0.1:{server.server_port}{path}?{query}", timeout=5) as response:
                local = json.load(response)
            hosted = json.loads(json.dumps(self.app.routes[path](query)))
            for result in (local, hosted):
                result.pop("query_ms", None)
                result.pop("count_ms", None)
            self.assertEqual(local, hosted)
        self.assertEqual(self.app.count_response(query)["total"], 72)
        self.assertEqual(self.app.count_response(query)["projects_total"], 36)
        first = self.app.search_response(query)
        second = self.app.search_response(query + "&after=" + str(first["next_after"]))
        first_pairs = {(row["project_id"], row["criterion"]) for row in first["rows"]}
        self.assertFalse(first_pairs.intersection((row["project_id"], row["criterion"]) for row in second["rows"]))
        self.assertEqual(self.app.count_response(query.replace("include_empty=1", "include_empty=0"))["total"], 24)

    def test_project_condition_endpoints_accept_project_and_language_unions(self):
        conditions = json.dumps([{"criterion": "interact", "status": "Unmet"}])
        query = urlencode({"conditions": conditions, "project": [1, 2, 3], "language": ["python", "rust"]}, doseq=True)
        projects = self.app.project_search_response(query)["projects"]
        self.assertEqual([project["id"] for project in projects], [1, 3])
        self.assertEqual(self.app.project_count_response(query)["total"], 2)

    def test_optional_pages_match_reference_order_including_unusual_statuses(self):
        insert_project(self.connection, {
            "id": 37, "name": "Sparse", "implementation_languages": "Python",
            "description_good_status": None,
            "interact_status": "Unexpected upstream value",
            "orphan_justification": "Populated without a recorded status",
        })
        self.connection.execute("UPDATE justifications SET status=NULL WHERE project_id=1 AND criterion='interact'")
        refresh_default_counts(self.connection)
        # Deliberately perturb unordered SQLite scans; pagination must retain its
        # explicit project/criterion order independently of the query planner.
        self.connection.execute("PRAGMA reverse_unordered_selects=ON")
        reference = """(WITH present AS MATERIALIZED (SELECT project_id,criterion FROM justifications)
            SELECT id,project_id,criterion,status,text,search_text FROM justifications
            UNION ALL SELECT NULL,s.project_id,s.criterion,s.status,'','' FROM criterion_statuses s
            WHERE NOT EXISTS (SELECT 1 FROM present e
                WHERE e.project_id=s.project_id AND e.criterion=s.criterion)) j"""
        for filters in ({}, {"language": ("python", "rust")}, {"project_id": (1, 37)},
                        {"criterion": ("description_good", "orphan")}, {"track": "baseline"},
                        {"tiered_range": (100, 100)}, {"project_id": (999, 1000)}):
            with self.subTest(filters=filters):
                _source, condition, parameters, _strategy = filtered_predicate("", include_empty=True, **filters)
                expected = [dict(row) for row in self.connection.execute(
                    f"SELECT j.id,j.project_id,j.criterion,j.status,j.text FROM {reference} "
                    f"WHERE {condition} ORDER BY j.project_id,j.criterion,j.id", parameters)]
                actual, after = [], 0
                while True:
                    page = search(self.connection, "", include_empty=True, limit=7, after=after, **filters)
                    actual.extend({key: row[key] for key in ("id", "project_id", "criterion", "status", "text")}
                                  for row in page["rows"])
                    after = page["next_after"]
                    if not page["has_more"]:
                        break
                self.assertEqual(actual, expected)
                self.assertEqual(count_summary(self.connection, "", include_empty=True, **filters),
                                 {"total": len(expected), "projects_total": len({row["project_id"] for row in expected})})

    def test_each_repeated_value_is_validated_and_duplicates_are_collapsed(self):
        self.assertEqual(parse_search("criterion=interact&criterion=contribution&criterion=interact")[2],
                         ("interact", "contribution"))
        self.assertEqual(parse_project_filter("project=1&project=2&project=1"), ((1, 2), False))
        for query in ("criterion=interact&criterion=", "criterion=interact&criterion=x%00y",
                      "project=1&project=-2", "language=python&language=", "include_empty=1&include_empty=0"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.app.search_response(query)
        for filters in ({"project_id": ()}, {"project_id": (1, True)}, {"criterion": ()}, {"language": ()}):
            with self.subTest(filters=filters), self.assertRaises(ValueError):
                search(self.connection, "", **filters)
