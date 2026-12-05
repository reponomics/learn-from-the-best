import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from index_dates import index_dates
from project_dates import date_predicate, parse_date_filter, project_in_dates, utc_day, validate_date_filter
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search


def populate(connection):
    connection.executescript(SCHEMA)
    for project_id, stamp in enumerate([
        "2025-01-01T23:30:00-02:00", "2025-01-02T23:59:59Z", "2025-01-03T00:00:00Z", None,
    ], 1):
        insert_project(connection, {
            "id": project_id, "name": f"Project {project_id}", "tiered_percentage": project_id * 50,
            "created_at": "2020-01-01T00:00:00Z", "updated_at": stamp,
            "description_good_status": "Met", "description_good_justification": "Security overview",
            "interact_status": "Met", "interact_justification": "Security contact",
            "contribution_status": "Met", "contribution_justification": "",
        })
    connection.executescript(INDEX_SCHEMA)


class DateSearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        populate(self.connection)
        self.addCleanup(self.connection.close)

    def test_inclusive_dates_open_bounds_and_unknowns(self):
        cases = [
            (("updated_at", "2025-01-02", "2025-01-02"), [1, 2]),
            (("updated_at", None, "2025-01-02"), [1, 2]),
            (("updated_at", "2025-01-03", None), [3]),
            (("created_at", "2020-01-01", "2020-01-01"), [1, 2, 3, 4]),
        ]
        for dates, expected in cases:
            with self.subTest(dates=dates):
                rows = search(self.connection, "security", date_filter=dates)["rows"]
                self.assertEqual(sorted({row["project_id"] for row in rows}), expected)
                self.assertEqual(count_matches(self.connection, "security", date_filter=dates), len(expected) * 2)
                self.assertEqual(count_matches(self.connection, "security", True, date_filter=dates), len(expected))
        self.assertEqual(count_matches(self.connection, "security"), 8)

    def test_date_only_pagination_count_and_response_metadata(self):
        dates = ("updated_at", "2025-01-02", "2025-01-03")
        rows, after = [], 0
        while True:
            result = search(self.connection, "", limit=2, after=after, date_filter=dates)
            rows.extend(result["rows"])
            after = result["next_after"]
            if not result["has_more"]:
                break
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(ids, matching_ids(self.connection, "", date_filter=dates))
        self.assertEqual(len(ids), count_matches(self.connection, "", date_filter=dates))
        self.assertEqual((result["date_field"], result["date_from"], result["date_to"]), dates)
        self.assertNotIn("date_field", search(self.connection, "security"))

    def test_all_filters_intersect_and_empty_project_rows_respect_dates(self):
        dates = ("updated_at", "2025-01-02", "2025-01-02")
        selection = dict(criterion="description_good", tiered_range=(100, 200), date_filter=dates)
        result = search(self.connection, "overview", **selection)
        self.assertEqual([row["project_id"] for row in result["rows"]], [2])
        self.assertEqual(matching_ids(self.connection, "security", **selection),
                         matching_ids(self.connection, "security", indexed=False, **selection))
        self.assertEqual(count_matches(self.connection, "overview", **selection), 1)
        inside = search(self.connection, "", project_id=2, include_empty=True, date_filter=dates)
        self.assertEqual(len(inside["rows"]), 3)
        outside = search(self.connection, "", project_id=3, include_empty=True, date_filter=dates)
        self.assertEqual(outside["rows"], [])
        self.assertEqual(outside["project"]["id"], 3)
        self.assertEqual(count_matches(self.connection, "", project_id=3, include_empty=True, date_filter=dates), 0)
        self.assertEqual(count_matches(self.connection, "security", project_id=2, **selection), 1)

    def test_strict_validation(self):
        self.assertIsNone(parse_date_filter("q=security"))
        self.assertEqual(parse_date_filter("date_field=updated_at&date_from=2025-01-02&date_to="),
                         ("updated_at", "2025-01-02", None))
        bad_queries = [
            "date_field=updated_at", "date_from=2025-01-02", "date_field=repo_updated&date_from=2025-01-02",
            "date_field=created_at&date_from=2025-02-29", "date_field=created_at&date_from=20250102",
            "date_field=created_at&date_from=2025-1-02", "date_field=created_at&date_from=0000-01-02",
            "date_field=created_at&date_from=2025-01-03&date_to=2025-01-02",
            "date_field=created_at&date_from=2025-01-02&date_from=2025-01-03",
            "date_field=created_at&date_from=2025-01-02&date_field=updated_at",
            "date_field=created_at&date_before=2025-01-02",
            "date_field=created_at&date_from=2025-01-02T00:00:00Z",
        ]
        for query in bad_queries:
            with self.subTest(query=query), self.assertRaises(ValueError):
                parse_date_filter(query)
        for value in [("updated_at", None, None), ([], None, "2025-01-02"),
                      ("updated_at", True, None), ["updated_at", "2025-01-02", None]]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                search(self.connection, "security", date_filter=value)
        validate_date_filter(("created_at", "2024-02-29", None))

    def test_sql_shaped_date_fields_are_rejected_before_execution(self):
        for field in ("updated_at OR 1=1 --", "created_at); DROP TABLE projects; --"):
            with self.subTest(field=field):
                query = urlencode({"date_field": field, "date_from": "2025-01-01"})
                with self.assertRaisesRegex(ValueError, "Date field"):
                    parse_date_filter(query)
                connection = Mock()
                with self.assertRaisesRegex(ValueError, "Date field"):
                    project_in_dates(connection, 1, (field, "2025-01-01", None))
                connection.execute.assert_not_called()

    def test_date_bound_changes_do_not_change_sql(self):
        for field in ("created_at", "updated_at"):
            for first, second in (
                (("2024-01-01", None), ("2025-01-01", None)),
                ((None, "2024-12-31"), (None, "2025-12-31")),
                (("2024-01-01", "2024-12-31"), ("2025-01-01", "2025-12-31")),
            ):
                with self.subTest(field=field, first=first, second=second):
                    first_sql, first_parameters = date_predicate((field, *first))
                    second_sql, second_parameters = date_predicate((field, *second))
                    self.assertEqual(first_sql, second_sql)
                    self.assertEqual(first_parameters, [value for value in first if value is not None])
                    self.assertEqual(second_parameters, [value for value in second if value is not None])
                    for value in first_parameters + second_parameters:
                        self.assertNotIn(value, first_sql)


class DateStorageTests(unittest.TestCase):
    def test_utc_normalization_null_and_rejected_timestamps(self):
        self.assertIsNone(utc_day(None))
        self.assertEqual(utc_day("2025-01-01T23:30:00-02:00"), "2025-01-02")
        self.assertEqual(utc_day("2025-01-02T00:30:00+02:00"), "2025-01-01")
        self.assertEqual(utc_day("2025-01-02T23:59:59.999Z"), "2025-01-02")
        for value in ["", "2025-01-02", "2025-01-02T00:00:00", "2025-02-29T00:00:00Z", 0, False]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                utc_day(value)

    def test_migration_repeatable_and_transactional(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            snapshot = Path(directory) / "projects.json"
            with sqlite3.connect(database) as connection:
                populate(connection)
            records = [{"id": i, "created_at": "2021-01-01T00:00:00Z", "updated_at": None} for i in range(1, 5)]

            def write(values):
                snapshot.write_text("[\n" + ",\n".join(json.dumps(value) for value in values) + "\n]\n")

            write(records)
            index_dates(database, snapshot)
            index_dates(database, snapshot)
            for values in [records[:-1], records[:-1] + [{"id": 5}], records[:-1] + [records[0]],
                           records[:-1] + [{"id": 4, "updated_at": "not a date"}]]:
                write(values)
                with self.assertRaises(ValueError):
                    index_dates(database, snapshot)
                with sqlite3.connect(database) as connection:
                    self.assertEqual(connection.execute("SELECT * FROM project_dates ORDER BY project_id").fetchall(),
                                     [(i, "2021-01-01", None) for i in range(1, 5)])


if __name__ == "__main__":
    unittest.main()
