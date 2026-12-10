import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import assessment_statuses, insert_project
from criterion_text import criterion_order
from index_project_details import index_project_details
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, search, status_label
from search_requests import parse_project_filter, parse_search
from service import SearchApplication


class ProjectSearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        # Deliberately place Gold before Passing in snapshot field order.
        insert_project(self.connection, {
            "id": 1, "name": "One", "repo_url": "https://example.org/one",
            "build_reproducible_status": "Unmet", "build_reproducible_justification": "Build security evidence",
            "description_good_status": "Met", "description_good_justification": "Security overview",
            "documentation_achievements_status": "Met", "documentation_achievements_justification": "Security badge",
            "interact_status": "Met", "interact_justification": "   ",
            "contribution_status": None, "contribution_justification": None,
            "OSPS-AC-01.01_status": "Met", "OSPS-AC-01.01_justification": "Account evidence",
            "OSPS-XX-99.99_status": "N/A", "OSPS-XX-99.99_justification": "Uncatalogued response",
            "random_status": 7,
        })
        insert_project(self.connection, {"id": 2, "name": "Two", "repo_url": "https://example.org/two",
                                        "description_good_status": "Met", "description_good_justification": "Security elsewhere"})
        self.connection.executescript(INDEX_SCHEMA)

    def tearDown(self):
        self.connection.close()

    def test_project_filter_combines_query_and_criterion(self):
        result = search(self.connection, "SECURITY", project_id=1)
        self.assertEqual(len(result["rows"]), 3)
        self.assertTrue(all(row["project_id"] == 1 for row in result["rows"]))
        self.assertEqual({key: result["project"][key] for key in ("id", "name", "repo_url")}, {"id": 1, "name": "One", "repo_url": "https://example.org/one"})
        selected = search(self.connection, "security", criterion="build_reproducible", project_id=1)
        self.assertEqual([row["criterion"] for row in selected["rows"]], ["build_reproducible"])
        self.assertEqual(count_matches(self.connection, "security", project_id=1), 3)
        self.assertEqual(count_matches(self.connection, "security", project_id=2), 1)
        self.assertEqual(search(self.connection, "", project_id=999)["rows"], [])

    def test_badge_order_aliases_shared_criteria_and_offset_pages(self):
        first = search(self.connection, "", project_id=1, limit=2)
        second = search(self.connection, "", project_id=1, limit=2, after=first["next_after"])
        third = search(self.connection, "", project_id=1, limit=2, after=second["next_after"])
        rows = first["rows"] + second["rows"] + third["rows"]
        self.assertEqual([row["criterion"] for row in rows], ["description_good", "documentation_achievements",
                         "build_reproducible", "OSPS-AC-01.01", "OSPS-XX-99.99"])
        self.assertEqual(first["next_after"], 2)
        self.assertTrue(first["has_more"])
        self.assertFalse(third["has_more"])
        self.assertEqual(rows[0]["level_label"], "Passing")
        self.assertEqual(rows[1]["level_label"], "Silver")
        self.assertEqual(rows[2]["level_label"], "Gold")
        self.assertEqual(rows[3]["level_label"], "Baseline 1")
        self.assertEqual(rows[4]["level"], "unknown")
        self.assertEqual(first["order"], "badge_criterion")
        shared = next(value for value in criterion_order().values() if value["also_levels"])
        self.assertNotIn(shared["level_label"], shared["also_levels"])

    def test_empty_justifications_are_opt_in_and_do_not_match_text(self):
        self.assertEqual(count_matches(self.connection, "", project_id=1), 5)
        self.assertEqual(count_matches(self.connection, "", project_id=1, include_empty=True), 7)
        result = search(self.connection, "", project_id=1, include_empty=True)
        rows = {row["criterion"]: row for row in result["rows"]}
        self.assertEqual(rows["interact"]["text"], "")
        self.assertEqual(rows["interact"]["status"], "Met")
        self.assertIsNone(rows["contribution"]["status"])
        self.assertNotIn("random", rows)
        self.assertEqual(count_matches(self.connection, "security", project_id=1, include_empty=True), 3)
        self.assertEqual(count_matches(self.connection, "", criterion="interact", project_id=1, include_empty=True), 1)
        self.assertEqual(count_matches(self.connection, "", True, project_id=1, include_empty=True), 1)

    def test_shared_response_is_displayed_once_at_its_first_level(self):
        self.connection.execute("""INSERT INTO justifications (project_id,criterion,status,text,search_text)
                                   VALUES (1,'contribution_requirements','3','One shared response','one shared response')""")
        rows = search(self.connection, "", project_id=1)["rows"]
        shared = [row for row in rows if row["criterion"] == "contribution_requirements"]
        self.assertEqual(len(shared), 1)
        self.assertEqual(shared[0]["level_label"], "Passing")
        self.assertEqual(shared[0]["also_levels"], ["Silver"])
        self.assertEqual(shared[0]["status"], "3")
        self.assertEqual(shared[0]["status_label"], "Met")

    def test_project_parameter_validation(self):
        self.assertEqual(parse_search("project=1"), ("", 0, None))
        self.assertEqual(parse_project_filter("project=2&include_empty=1"), (2, True))
        for query in ["project=0", "project=-1", "project=1.5", "project=abc", "project=١",
                      "project=9223372036854775808", "include_empty=2", "project=1&include_empty=true"]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                parse_project_filter(query)
        for project in [0, -1, True, "1"]:
            with self.subTest(project=project), self.assertRaises(ValueError):
                search(self.connection, "security", project_id=project)
        self.assertEqual(parse_project_filter("include_empty=1"), (None, True))
        self.assertEqual(count_matches(self.connection, "security", include_empty=True), 4)


class ProjectStorageTests(unittest.TestCase):
    def test_status_import_recognizes_catalog_alias_and_uncatalogued_pair(self):
        result = assessment_statuses({"description_good_status": None, "OSPS-AC-01.01_status": "Met",
                                      "uncatalogued_status": "Unmet", "uncatalogued_justification": "",
                                      "badge_status": 100, "unrelated_status": "ok",
                                      "homepage_url_status": 3, "homepage_url_justification": "",
                                      "report_url_status": 3, "report_url_justification": ""})
        self.assertEqual(result, {"description_good": None, "OSPS-AC-01.01": "Met", "uncatalogued": "Unmet"})

    def test_status_enum_labels_preserve_unrecognized_values(self):
        self.assertEqual([status_label(value) for value in [0, "1", 2, "3", "Met", None, "", 99]],
                         ["?", "Unmet", "N/A", "Met", "Met", "No status", "No status", "99"])

    def test_migration_is_repeatable_and_rejects_different_project_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            snapshot = Path(directory) / "projects.json"
            connection = sqlite3.connect(database)
            connection.executescript(SCHEMA)
            insert_project(connection, {"id": 1, "name": "One"})
            connection.commit()
            connection.close()
            snapshot.write_text('[\n{"id":1,"description_good_status":"Met"}\n]\n')
            index_project_details(database, snapshot)
            index_project_details(database, snapshot)
            snapshot.write_text('[\n{"id":2,"description_good_status":"Unmet"}\n]\n')
            with self.assertRaises(ValueError):
                index_project_details(database, snapshot)
            with sqlite3.connect(database) as connection:
                self.assertEqual(connection.execute("SELECT project_id,statuses FROM project_assessments").fetchall(),
                                 [(1, '{"description_good": "Met"}')])

    def test_service_count_cache_separates_project_and_empty_filters(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with sqlite3.connect(database) as connection:
                connection.executescript(SCHEMA)
                insert_project(connection, {"id": 1, "name": "One", "description_good_status": "Met",
                                            "description_good_justification": "security", "interact_status": "Met"})
                insert_project(connection, {"id": 2, "name": "Two", "description_good_status": "Met"})
                connection.executescript(INDEX_SCHEMA)
            app = SearchApplication(database)
            self.assertEqual(app.count_response("project=1")["total"], 1)
            self.assertEqual(app.count_response("project=1&include_empty=1")["total"], 2)
            self.assertEqual(app.count_response("project=2&include_empty=1")["total"], 1)
            self.assertEqual(app.count_response("q=security")["total"], 1)
            self.assertEqual(len(app.count_cache), 4)
            self.assertEqual(app.search_response("project=1&include_empty=1")["include_empty"], True)


if __name__ == "__main__":
    unittest.main()
