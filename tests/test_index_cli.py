"""Migration command lines upgrade real legacy databases using the supplied paths."""

import io
import json
import runpy
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

MIGRATIONS = (
    "index_dates", "index_languages", "index_project_details", "index_statuses", "index_tiered", "index_tracks",
)
RECORDS = [
    {"id": 7, "created_at": "2020-01-01T00:30:00+01:00", "updated_at": "2026-12-01T18:00:00Z",
     "implementation_languages": "Python, python, C++", "tiered_percentage": 250,
     "baseline_tiered_percentage": 140, "badge_percentage_baseline_1": 100,
     "badge_percentage_baseline_2": 40, "badge_percentage_baseline_3": 0,
     "test_status": 3, "OSPS-AC-01.01_status": "Unmet"},
    {"id": 12, "implementation_languages": "-", "test_status": None, "OSPS-AC-01.01_status": "?"},
]


class IndexCommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="migration cli ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "legacy search.sqlite"
        self.snapshot = self.root / "source projects.json"
        self.snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in RECORDS) + "\n]\n")
        # These are the pre-migration tables; the commands must create their own additions.
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.executescript("""
                CREATE TABLE projects (id INTEGER PRIMARY KEY);
                INSERT INTO projects VALUES (7), (12);
                CREATE TABLE justifications (id INTEGER PRIMARY KEY, project_id INTEGER, criterion TEXT);
                INSERT INTO justifications VALUES (1, 7, 'test'), (2, 12, 'test');
            """)

    def run_cli(self, name, arguments):
        with patch.object(sys, "argv", [str(SCRIPTS / f"{name}.py"), *arguments]), redirect_stdout(io.StringIO()) as output:
            runpy.run_path(str(SCRIPTS / f"{name}.py"), run_name="__main__")
        return output.getvalue()

    def arguments(self, name, database=None):
        arguments = ["--database", str(database or self.database)]
        if name != "index_statuses":
            arguments.extend(["--snapshot", str(self.snapshot)])
        return arguments

    def rows(self, query):
        with closing(sqlite3.connect(self.database)) as connection:
            return connection.execute(query).fetchall()

    def test_cli_migrations_create_and_repopulate_expected_records(self):
        # Assessment import precedes status normalization, just as the documented migration order requires.
        for repetition in range(2):
            for name in MIGRATIONS:
                with self.subTest(command=name, repetition=repetition):
                    output = self.run_cli(name, self.arguments(name))
                    self.assertIn("2 projects", output)
            self.assertEqual(self.rows("SELECT * FROM project_dates ORDER BY project_id"),
                             [(7, "2019-12-31", "2026-12-01"), (12, None, None)])
            self.assertEqual(self.rows("SELECT project_id,language,label,position FROM project_languages ORDER BY project_id,position"),
                             [(7, "python", "Python", 0), (7, "c++", "C++", 1)])
            self.assertEqual(self.rows("SELECT project_id,raw,state FROM project_language_records ORDER BY project_id"),
                             [(7, "Python, python, C++", "reported"), (12, "-", "none")])
            assessments = [(project_id, json.loads(statuses)) for project_id, statuses in self.rows(
                "SELECT * FROM project_assessments ORDER BY project_id")]
            self.assertEqual(assessments, [(7, {"test": 3, "OSPS-AC-01.01": "Unmet"}),
                                          (12, {"test": None, "OSPS-AC-01.01": "?"})])
            self.assertEqual(self.rows("SELECT * FROM criterion_statuses ORDER BY project_id,criterion"),
                             [(7, "OSPS-AC-01.01", "Unmet"), (7, "test", "Met"),
                              (12, "OSPS-AC-01.01", "?"), (12, "test", "No status")])
            self.assertEqual(self.rows("SELECT * FROM default_search_counts ORDER BY include_empty"),
                             [(0, 2, 2), (1, 4, 2)])
            self.assertEqual(self.rows("SELECT * FROM project_progress ORDER BY project_id"), [(7, 250), (12, None)])
            self.assertEqual(self.rows("SELECT * FROM baseline_progress ORDER BY project_id"),
                             [(7, 140, 100, 40, 0, 1), (12, None, None, None, None, 0)])
            self.assertEqual([row[2] for row in self.rows("PRAGMA index_info(justifications_project)")],
                             ["project_id", "id"])

    def test_cli_requires_inputs_before_opening_database(self):
        original = self.database.read_bytes()
        for name in MIGRATIONS:
            arguments = [] if name == "index_statuses" else ["--database", str(self.database)]
            missing = "--database" if name == "index_statuses" else "--snapshot"
            with self.subTest(command=name), redirect_stderr(io.StringIO()) as error:
                with self.assertRaises(SystemExit) as raised:
                    self.run_cli(name, arguments)
                self.assertEqual(raised.exception.code, 2)
                self.assertIn(missing, error.getvalue())
                self.assertEqual(self.database.read_bytes(), original)

    def test_cli_does_not_create_database_at_a_mistyped_path(self):
        missing = self.root / "mistyped.sqlite"
        for name in MIGRATIONS:
            with self.subTest(command=name), self.assertRaises(sqlite3.OperationalError):
                self.run_cli(name, self.arguments(name, missing))
            self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
