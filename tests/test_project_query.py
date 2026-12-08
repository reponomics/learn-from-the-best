import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from default_counts import read_default_counts
from index_statuses import index_statuses
from project_query import parse_conditions, project_count, project_search
from search_core import INDEX_SCHEMA, SCHEMA


def populate(connection):
    connection.executescript(SCHEMA)
    for project_id, text, status in [
        (1, "We fuzz the parser with libFuzzer.", "Met"),
        (2, "We fuzz the decoder.", "Unmet"),
        (3, "AddressSanitizer checks memory.", "Met"),
        (4, "Straße [abc] literal checks", 3),
    ]:
        insert_project(connection, {
            "id": project_id, "name": f"Project {project_id}", "repo_url": f"https://example.org/{project_id}",
            "dynamic_analysis_status": "Met", "dynamic_analysis_justification": text,
            "build_reproducible_status": status, "build_reproducible_justification": "",
            "test_policy_status": 0 if project_id == 1 else None,
            "created_at": "2020-01-01T00:00:00Z", "updated_at": f"2026-11-{project_id:02d}T12:00:00Z",
            "tiered_percentage": project_id * 50,
        })
    insert_project(connection, {"id": 5, "name": "No recorded answers"})
    connection.executescript(INDEX_SCHEMA)


class ProjectQueryTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        populate(self.connection)
        self.addCleanup(self.connection.close)

    def test_cross_criterion_intersection_and_aligned_evidence(self):
        conditions = (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", ""))
        result = project_search(self.connection, conditions)
        self.assertEqual([project["id"] for project in result["projects"]], [1])
        evidence = result["projects"][0]["evidence"]
        self.assertEqual([item["criterion"] for item in evidence], [item[0] for item in conditions])
        self.assertIn("libFuzzer", evidence[0]["text"])
        self.assertEqual({key: evidence[1][key] for key in ("criterion", "status", "status_label", "text")}, {"criterion": "build_reproducible", "status": "Met", "status_label": "Met", "text": ""})
        self.assertEqual(project_count(self.connection, conditions), 1)

    def test_status_and_text_apply_to_same_criterion(self):
        self.assertEqual(project_count(self.connection, (("dynamic_analysis", "Unmet", "fuzz"),)), 0)
        self.assertEqual(project_count(self.connection, (("dynamic_analysis", "Met", "fuzz"),)), 2)
        conditions = (("dynamic_analysis", None, "fuzz"), ("dynamic_analysis", None, "parser"))
        result = project_search(self.connection, conditions)
        self.assertEqual([row["id"] for row in result["projects"]], [1])
        self.assertEqual(result["projects"][0]["evidence"][0], result["projects"][0]["evidence"][1])
        conflict = (("build_reproducible", "Met", ""), ("build_reproducible", "Unmet", ""))
        self.assertEqual(project_count(self.connection, conflict), 0)

    def test_explicit_unanswered_null_and_missing_are_distinct(self):
        unanswered = project_search(self.connection, (("test_policy", "?", ""),))
        no_status = project_search(self.connection, (("test_policy", "No status", ""),))
        self.assertEqual([row["id"] for row in unanswered["projects"]], [1])
        self.assertEqual([row["id"] for row in no_status["projects"]], [2, 3, 4])
        self.assertEqual(project_count(self.connection, (("never_recorded", "?", ""),)), 0)
        self.assertEqual(unanswered["projects"][0]["evidence"][0]["text"], "")

    def test_unicode_literal_punctuation_and_duplicate_responses(self):
        conditions = (("dynamic_analysis", None, "STRASSE [abc]"),)
        self.assertEqual([row["id"] for row in project_search(self.connection, conditions)["projects"]], [4])
        self.assertEqual(project_count(self.connection, (("dynamic_analysis", None, "[a*]"),)), 0)
        self.connection.execute("""INSERT INTO justifications(project_id,criterion,status,text,search_text)
            SELECT project_id,criterion,status,text,search_text FROM justifications WHERE project_id=1""")
        conditions = (("dynamic_analysis", None, "fuzz"),)
        self.assertEqual(project_count(self.connection, conditions), 2)
        self.assertEqual([row["id"] for row in project_search(self.connection, conditions)["projects"]], [1, 2])

    def test_stable_project_cursor_and_exact_counts(self):
        conditions = (("dynamic_analysis", "Met", ""),)
        ids, cursor = [], 0
        while True:
            result = project_search(self.connection, conditions, after=cursor, limit=2)
            ids.extend(row["id"] for row in result["projects"])
            cursor = result["next_after"]
            if not result["has_more"]:
                break
        self.assertEqual(ids, [1, 2, 3, 4])
        self.assertEqual(len(ids), project_count(self.connection, conditions))
        self.assertEqual(project_search(self.connection, conditions, after=cursor)["next_after"], cursor)

    def test_project_progress_and_date_filters_intersect(self):
        conditions = (("dynamic_analysis", "Met", ""),)
        selection = dict(tiered_range=(50, 150), date_filter=("updated_at", "2026-11-02", None))
        self.assertEqual([row["id"] for row in project_search(self.connection, conditions, **selection)["projects"]], [2, 3])
        self.assertEqual(project_count(self.connection, conditions, **selection), 2)
        self.assertEqual(project_count(self.connection, conditions, project_id=1, **selection), 0)
        self.assertEqual(project_count(self.connection, conditions, project_id=3, **selection), 1)

    def test_condition_strings_reject_unpaired_json_surrogates(self):
        for field in ("criterion", "text"):
            for surrogate in ("\ud800", "\udfff"):
                condition = {"criterion": "dynamic_analysis", "text": "fuzz"}
                condition[field] = "abc" + surrogate
                query = urlencode({"conditions": json.dumps([condition])})
                with self.subTest(field=field, surrogate=ascii(surrogate)):
                    with self.assertRaisesRegex(ValueError, "valid Unicode"):
                        parse_conditions(query)
        condition = {"criterion": "dynamic_analysis", "text": "fuzz \U0001f680"}
        parsed = parse_conditions(urlencode({"conditions": json.dumps([condition])}))
        self.assertEqual(project_count(self.connection, parsed), 0)

    def test_request_and_direct_validation(self):
        values = [{"criterion": "dynamic_analysis", "text": "fuzz"}, {"criterion": "build_reproducible", "status": "Met"}]
        self.assertEqual(parse_conditions(urlencode({"conditions": json.dumps(values)})),
                         (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", "")))
        invalid = [values * 4, {}, [1], [{"criterion": "x"}], [{"criterion": "x", "text": "ab"}],
                   [{"criterion": "x", "status": "met"}], [{"criterion": "x", "status": []}],
                   [{"criterion": "x", "text": True}], [{"criterion": "x", "status": "Met", "extra": 1}],
                   [{"criterion": "x\0", "status": "Met"}], [{"criterion": "x", "text": "a\0c"}]]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_conditions(urlencode({"conditions": json.dumps(value)}))
        for query in ["", "conditions=", "conditions=[", "conditions=[]&conditions=[]"]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                parse_conditions(query)
        for conditions in [[], (), (("x", None, ""),), (("x", "Met"),), (([], "Met", ""),)]:
            with self.subTest(conditions=conditions), self.assertRaises(ValueError):
                project_count(self.connection, conditions)
        valid = (("dynamic_analysis", "Met", ""),)
        for kwargs in [dict(after=-1), dict(after=True), dict(after=2**63), dict(limit=0), dict(limit=True), dict(project_id=True)]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                project_search(self.connection, valid, **kwargs)

    def test_maximum_unicode_conditions_parse_and_execute(self):
        conditions = [{"criterion": "x" * 100, "text": "𐐀" * 200} for _ in range(6)]
        parsed = parse_conditions(urlencode({"conditions": json.dumps(conditions, ensure_ascii=False)}))
        self.assertEqual(len(parsed), 6)
        self.assertEqual(project_count(self.connection, parsed), 0)


class StatusMigrationTests(unittest.TestCase):
    def test_status_rebuild_refreshes_prepared_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with sqlite3.connect(database) as connection:
                populate(connection)
                original = read_default_counts(connection)
                connection.execute("UPDATE project_assessments SET statuses=? WHERE project_id=5",
                                   (json.dumps({"test_policy": "Met"}),))
            index_statuses(database)
            with sqlite3.connect(database) as connection:
                prepared = read_default_counts(connection)
            self.assertEqual(prepared[False], original[False])
            self.assertEqual(prepared[True], {"total": original[True]["total"] + 1,
                                              "projects_total": original[True]["projects_total"] + 1})

    def test_repeatable_migration_and_coverage_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with sqlite3.connect(database) as connection:
                populate(connection)
                connection.execute("DROP TABLE criterion_statuses")
            index_statuses(database)
            index_statuses(database)
            with sqlite3.connect(database) as connection:
                expected = connection.execute("SELECT * FROM criterion_statuses ORDER BY project_id,criterion").fetchall()
                connection.execute("DELETE FROM project_assessments WHERE project_id=1")
            with self.assertRaises(ValueError):
                index_statuses(database)
            with sqlite3.connect(database) as connection:
                self.assertEqual(connection.execute("SELECT * FROM criterion_statuses ORDER BY project_id,criterion").fetchall(), expected)

    def test_invalid_json_and_first_migration_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with sqlite3.connect(database) as connection:
                populate(connection)
                connection.execute("DROP TABLE criterion_statuses")
                connection.execute("UPDATE project_assessments SET statuses='[]' WHERE project_id=1")
            with self.assertRaises(ValueError):
                index_statuses(database)
            with sqlite3.connect(database) as connection:
                self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='criterion_statuses'").fetchone())


if __name__ == "__main__":
    unittest.main()
