import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_progress, insert_project
from index_tiered import index_tiered
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search
from serve import count_response, parse_search, parse_tiered_filter
from service import SearchApplication


def populate(connection):
    connection.executescript(SCHEMA)
    for project_id, percentage in enumerate([0, 1, 2, 99, 100, 200, 299, 300, None], 1):
        insert_project(connection, {
            "id": project_id, "name": f"Project {project_id}", "tiered_percentage": percentage,
            "description_good_status": "Met", "description_good_justification": "Security overview",
            "interact_status": "Met", "interact_justification": "Security contact",
            "contribution_status": "Met", "contribution_justification": "",
        })
    connection.executescript(INDEX_SCHEMA)


class TieredSearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        populate(self.connection)
        self.addCleanup(self.connection.close)

    def test_inclusive_endpoints_and_unknown_progress(self):
        for bounds, expected in [((0, 1), [1, 2]), ((299, 300), [7, 8]), ((100, 200), [5, 6]), ((0, 0), [1]), ((100, 100), [5]), ((299, 299), [7]), ((300, 300), [8])]:
            with self.subTest(bounds=bounds):
                rows = search(self.connection, "security", tiered_range=bounds)["rows"]
                self.assertEqual(sorted({row["project_id"] for row in rows}), expected)
                self.assertEqual(count_matches(self.connection, "security", tiered_range=bounds), len(expected) * 2)
                self.assertEqual(count_matches(self.connection, "security", True, tiered_range=bounds), len(expected))
        self.assertEqual(count_matches(self.connection, "security"), 18)
        self.assertEqual(count_matches(self.connection, "security", tiered_range=(0, 300)), 16)

    def test_range_only_pagination_and_count_agree(self):
        rows, after = [], 0
        while True:
            result = search(self.connection, "", limit=3, after=after, tiered_range=(0, 100))
            rows.extend(result["rows"])
            after = result["next_after"]
            if not result["has_more"]:
                break
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(ids, matching_ids(self.connection, "", tiered_range=(0, 100)))
        self.assertEqual(len(ids), count_matches(self.connection, "", tiered_range=(0, 100)))
        self.assertEqual(result["gteq"], 0)
        self.assertEqual(result["lteq"], 100)

    def test_text_criterion_and_project_combine_with_range(self):
        result = search(self.connection, "overview", criterion="description_good", tiered_range=(299, 300))
        self.assertEqual([row["project_id"] for row in result["rows"]], [7, 8])
        self.assertEqual(matching_ids(self.connection, "security", tiered_range=(299, 300)),
                         matching_ids(self.connection, "security", indexed=False, tiered_range=(299, 300)))
        inside = search(self.connection, "", project_id=8, include_empty=True, tiered_range=(299, 300))
        self.assertEqual(len(inside["rows"]), 3)
        outside = search(self.connection, "", project_id=8, include_empty=True, tiered_range=(0, 1))
        self.assertEqual(outside["rows"], [])
        self.assertEqual(outside["project"]["id"], 8)
        self.assertEqual(count_matches(self.connection, "", project_id=8, include_empty=True, tiered_range=(0, 1)), 0)
        self.assertEqual(count_matches(self.connection, "security", project_id=8, criterion="interact", tiered_range=(299, 300)), 1)

    def test_strict_range_validation_and_empty_query_rules(self):
        self.assertIsNone(parse_tiered_filter("q=security"))
        self.assertEqual(parse_tiered_filter("gteq=0&lteq=1"), (0, 1))
        self.assertEqual(parse_tiered_filter("gteq=300&lteq=300"), (300, 300))
        self.assertEqual(parse_search("gteq=299&lteq=300"), ("", 0, None))
        for query in ["gteq=0", "lteq=1", "gteq=&lteq=1", "gteq=2&lteq=1",
                      "gteq=-1&lteq=300", "gteq=0&lteq=301", "gteq=0.5&lteq=1",
                      "gteq=0&gteq=1&lteq=2", "gteq=١&lteq=2", "gteq=true&lteq=300"]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                parse_tiered_filter(query)
        for bounds in [(True, 300), (0, 300.0), (1, 0), (-1, 300), (1,), [0, 300]]:
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                search(self.connection, "security", tiered_range=bounds)
        self.assertEqual(parse_search(""), ("", 0, None))
        with self.assertRaises(ValueError):
            parse_search("q=ab&gteq=0&lteq=300")


class TieredStorageTests(unittest.TestCase):
    def test_migration_repeatable_and_rolls_back_invalid_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            snapshot = Path(directory) / "projects.json"
            with sqlite3.connect(database) as connection:
                populate(connection)
            records = [{"id": i, "tiered_percentage": i} for i in range(1, 10)]

            def write(values):
                snapshot.write_text("[\n" + ",\n".join(json.dumps(value) for value in values) + "\n]\n")

            write(records)
            index_tiered(database, snapshot)
            index_tiered(database, snapshot)
            for values in [records[:-1] + [{"id": 10, "tiered_percentage": 100}],
                           records[:-1] + [records[0]],
                           records[:-1] + [{"id": 9, "tiered_percentage": 301}]]:
                write(values)
                with self.assertRaises(ValueError):
                    index_tiered(database, snapshot)
                with sqlite3.connect(database) as connection:
                    self.assertEqual(connection.execute("SELECT project_id,tiered_percentage FROM project_progress ORDER BY project_id").fetchall(),
                                     [(i, i) for i in range(1, 10)])

    def test_missing_percentage_is_null_and_invalid_values_rejected(self):
        with sqlite3.connect(":memory:") as connection:
            connection.executescript(SCHEMA)
            insert_progress(connection, {"id": 1})
            self.assertIsNone(connection.execute("SELECT tiered_percentage FROM project_progress").fetchone()[0])
            for value in [False, "0", -1, 301, 1.5]:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    insert_progress(connection, {"id": 1, "tiered_percentage": value})

    def test_count_cache_separates_range_and_server_contracts_agree(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            with sqlite3.connect(database) as connection:
                populate(connection)
                local = count_response(connection, "security", tiered_range=(0, 1))
            application = SearchApplication(database)
            low = application.count_response("q=security&gteq=0&lteq=1")
            high = application.count_response("q=security&gteq=0&lteq=2")
            self.assertEqual((low["total"], high["total"]), (4, 6))
            self.assertEqual(low["total"], local["total"])
            self.assertEqual(len(application.count_cache), 2)
            self.assertEqual((low["gteq"], low["lteq"]), (0, 1))
            self.assertNotIn("gteq", application.count_response("q=security"))
            self.assertEqual(len(application.search_response("gteq=299&lteq=300")["rows"]), 4)


if __name__ == "__main__":
    unittest.main()
