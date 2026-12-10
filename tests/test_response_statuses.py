"""Recorded-status filtering agrees across search, counts, pages, and servers."""

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from response_statuses import parse_response_statuses, validate_statuses
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary, matching_ids, search
from search_requests import parse_search
from serve import SearchServer
from service import SearchApplication

RAW_STATUSES = [3, "Met", 1, "Unmet", 2, "N/A", 0, "?", None, "", "No status", "Odd"]
EXPECTED = {"Met": {1, 2, 13, 18}, "Unmet": {3, 4, 14}, "N/A": {5, 6, 15},
            "?": {7, 8, 16}, "No status": {9, 10, 11, 17}}


def populate(connection):
    connection.executescript(SCHEMA)
    for project_id, status in enumerate([*RAW_STATUSES, "Met", "Unmet", "N/A", "?", None], start=1):
        insert_project(connection, {
            "id": project_id, "name": f"Project {project_id}", "tiered_percentage": 100 + project_id,
            "test_status": status, "test_justification": "Shared response" if project_id <= 12 else "",
            "static_analysis_status": "Met", "static_analysis_justification": "Another response",
        })
    insert_project(connection, {"id": 18, "name": "Response without a status index entry", "tiered_percentage": 118})
    connection.execute("""INSERT INTO justifications (project_id,criterion,status,text,search_text)
        VALUES (18,'test','3','Shared response','shared response')""")
    connection.executescript(INDEX_SCHEMA)


class ResponseStatusSearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        populate(self.connection)

    def pages(self, query="", **filters):
        rows, after = [], 0
        while True:
            page = search(self.connection, query, after=after, limit=2, **filters)
            rows.extend(page["rows"])
            if not page["has_more"]:
                self.assertEqual(search(self.connection, query, after=page["next_after"], limit=2, **filters)["rows"], [])
                break
            self.assertGreater(page["next_after"], after)
            after = page["next_after"]
        return rows

    def test_each_status_matches_numeric_and_text_values_with_count_and_page_agreement(self):
        for status, projects in EXPECTED.items():
            for include_empty in (False, True):
                with self.subTest(status=status, include_empty=include_empty):
                    expected = projects if include_empty else projects & {*range(1, 13), 18}
                    filters = {"criterion": "test", "statuses": (status,), "include_empty": include_empty}
                    rows = self.pages(**filters)
                    self.assertEqual({row["project_id"] for row in rows}, expected)
                    self.assertEqual(len(rows), len(expected))
                    self.assertEqual({row["status_label"] for row in rows}, {status})
                    self.assertEqual(count_summary(self.connection, "", **filters), {"total": len(expected), "projects_total": len(expected)})
                    self.assertEqual(count_matches(self.connection, "", **filters), len(expected))

    def test_status_unions_intersect_text_criterion_scope_and_project_filters(self):
        filters = {"statuses": ("Unmet", "?"), "criterion": "test", "tiered_range": (103, 107)}
        rows = self.pages("shared", **filters)
        self.assertEqual([row["project_id"] for row in rows], [3, 4, 7])
        self.assertEqual(count_summary(self.connection, "shared", **filters), {"total": 3, "projects_total": 3})
        self.assertEqual(count_summary(self.connection, "shared", **filters, project_id=(3, 8)), {"total": 1, "projects_total": 1})
        self.assertEqual(search(self.connection, "", statuses=("Met",), criterion="static_analysis", series_levels=("none", "all"))["rows"], [])

    def test_trigram_and_scan_paths_preserve_status_matching(self):
        for indexed in (False, True):
            rows = search(self.connection, "shared", indexed=indexed, statuses=("Unmet", "?"))["rows"]
            self.assertEqual([row["project_id"] for row in rows], [3, 4, 7, 8])
            self.assertEqual(matching_ids(self.connection, "shared", indexed=indexed, statuses=("Unmet", "?")), [row["id"] for row in rows])
            self.assertEqual(count_matches(self.connection, "shared", statuses=("Unmet", "?")), 4)
        self.assertEqual(search(self.connection, "sha", statuses=("Met",))["strategy"], "trigram")
        self.assertEqual(search(self.connection, "sh", statuses=("Met",))["strategy"], "scan")

    def test_single_project_path_includes_blank_answers_only_when_requested(self):
        self.assertEqual(search(self.connection, "", project_id=16, statuses=("?",))["rows"], [])
        rows = self.pages(project_id=16, statuses=("?",), include_empty=True)
        self.assertEqual([(row["criterion"], row["text"], row["status_label"]) for row in rows], [("test", "", "?")])
        self.assertEqual(count_summary(self.connection, "", project_id=16, statuses=("?",), include_empty=True), {"total": 1, "projects_total": 1})
        self.assertEqual(search(self.connection, "shared", project_id=16, statuses=("?",), include_empty=True)["rows"], [])
        self.assertEqual(count_matches(self.connection, "", project_id=16, statuses=("Unmet",), include_empty=True, distinct_projects=True), 0)

    def test_project_group_intersects_explicit_projects_and_never_broadens_empty_selection(self):
        for include_empty in (False, True):
            for project_id in (None, 3, (3, 4, 7)):
                with self.subTest(include_empty=include_empty, project_id=project_id):
                    filters = {"criterion": "test", "statuses": ("Unmet", "?"), "include_empty": include_empty, "project_id": project_id}
                    rows = self.pages(project_group=(3, 7), **filters)
                    expected = {3} if project_id == 3 else {3, 7}
                    self.assertEqual({row["project_id"] for row in rows}, expected)
                    self.assertEqual(count_summary(self.connection, "", project_group=(3, 7), **filters)["total"], len(expected))
                    self.assertEqual(search(self.connection, "", project_group=(), **filters)["rows"], [])
                    self.assertEqual(count_summary(self.connection, "", project_group=(), **filters), {"total": 0, "projects_total": 0})
        self.assertEqual(search(self.connection, "", project_id=4, project_group=(3, 7))["rows"], [])

    def test_validation_and_canonical_selection_order(self):
        self.assertIsNone(parse_response_statuses("q=shared"))
        self.assertEqual(parse_response_statuses("status=%3F&status=Unmet&status=%3F"), ("Unmet", "?"))
        for value in ("", "met", "3", "Met,Unmet", "Unknown", "bad\x00status"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_search(urlencode({"status": value}))
        for statuses in ([], (), "Met", (None,), ("Bogus",), ([],)):
            with self.subTest(statuses=statuses), self.assertRaises(ValueError):
                validate_statuses(statuses)
        for group in ([], (True,), (-1,), "3"):
            with self.subTest(group=group), self.assertRaises(ValueError):
                search(self.connection, "", project_group=group)


class ResponseStatusServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.database = Path(directory.name) / "search.sqlite"
        with sqlite3.connect(cls.database) as connection:
            populate(connection)
        cls.server = SearchServer(cls.database, 0)
        cls.addClassCleanup(cls.server.server_close)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.stop_server)

    @classmethod
    def stop_server(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        if cls.thread.is_alive():
            raise AssertionError("Status test server did not stop")

    def request(self, path, params):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET", path + "?" + urlencode(params, doseq=True))
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_local_http_search_count_and_invalid_statuses(self):
        params = {"criterion": "test", "status": ["Unmet", "?"], "include_empty": "1"}
        status, page = self.request("/api/search", params)
        self.assertEqual(status, 200)
        self.assertEqual({row["project_id"] for row in page["rows"]}, EXPECTED["Unmet"] | EXPECTED["?"])
        status, counts = self.request("/api/count", params)
        self.assertEqual((status, counts["total"], counts["projects_total"]), (200, 6, 6))
        for path in ("/api/search", "/api/count"):
            self.assertEqual(self.request(path, {"status": "Invalid"})[0], 400)

    def test_wsgi_search_and_count_cache_distinguish_normalized_status_selections(self):
        app = SearchApplication(self.database)
        met = "criterion=test&status=Met&include_empty=1"
        unmet = "criterion=test&status=Unmet&include_empty=1"
        self.assertEqual(app.count_response(met)["total"], 4)
        self.assertEqual(app.count_response(unmet)["total"], 3)
        self.assertEqual(len(app.search_response(unmet)["rows"]), 3)
        self.assertEqual(len(app.count_cache), 2)
        self.assertEqual(app.count_response(met + "&status=Met")["total"], 4)
        self.assertEqual(len(app.count_cache), 2)
        for path in ("/api/search", "/api/count"):
            self.assertEqual(app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": "status=Invalid"})[0], 400)

    def test_group_handoff_intersects_status_and_explicit_project_filters_in_both_servers(self):
        data = {"snapshot": {"sha256": "snapshot"}}
        cohort = {"ranking": [{"criterion": "test"}], "members": [
            {"id": 3, "failures": {"test": "unmet_required"}},
            {"id": 4, "failures": {"static_analysis": "unmet_required"}},
            {"id": 7, "failures": {"test": "unanswered"}},
        ]}
        findings = Mock()
        findings.selected.return_value = (data, cohort)
        params = {"response_group": "requirements", "group_level": "silver", "group_remaining": "1",
                  "group_criterion": "test", "group_generation": "a" * 64,
                  "criterion": "test", "status": ["Unmet", "?"], "include_empty": "1"}
        app = SearchApplication(self.database)
        app.findings = findings
        app.dataset_metadata = {"snapshot_sha256": "snapshot"}
        with patch.object(self.server.application, "findings", findings), patch.object(self.server.application, "dataset_metadata", app.dataset_metadata):
            for project in (None, "3", "4"):
                selected = {**params, **({"project": project} if project else {})}
                expected = {3, 7} if project is None else {3} if project == "3" else set()
                query = urlencode(selected, doseq=True)
                self.assertEqual({row["project_id"] for row in app.search_response(query)["rows"]}, expected)
                self.assertEqual(app.count_response(query)["total"], len(expected))
                status, page = self.request("/api/search", selected)
                self.assertEqual(status, 200)
                self.assertEqual({row["project_id"] for row in page["rows"]}, expected)
                self.assertEqual(self.request("/api/count", selected)[1]["total"], len(expected))
            for path in ("/api/search", "/api/count"):
                self.assertEqual(self.request(path, {"response_group": "requirements"})[0], 400)
            data["snapshot"]["sha256"] = "different-snapshot"
            for path in ("/api/search", "/api/count"):
                self.assertEqual(self.request(path, params)[0], 503)
                self.assertEqual(app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": urlencode(params, doseq=True)})[0], 503)
