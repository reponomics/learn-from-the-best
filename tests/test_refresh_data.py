import io
import json
import runpy
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from dataset_metadata import read_dataset_metadata
from default_counts import read_default_counts
from refresh_data import PROJECT_TABLES, builder_fingerprint, file_sha256, refresh, validate_database


class RefreshTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.snapshot = self.root / "projects.json"
        self.database = self.root / "search.sqlite"
        self.records = [{"id": 1, "name": "Linux example", "repo_url": "https://example.org",
                         "build_reproducible_status": "Met",
                         "build_reproducible_justification": "Use a sanitizer.",
                         "implementation_languages": "Python"}]
        self.write_acquisition()
        quiet = redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def write_acquisition(self, completed="2026-11-30T07:30:00+00:00", count=None, started="2026-11-30T07:00:00+00:00"):
        self.snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in self.records) + "\n]\n")
        metadata = {"started_at": started, "completed_at": completed, "projects": len(self.records) if count is None else count,
                    "sha256": file_sha256(self.snapshot), "source": "https://www.bestpractices.dev/projects.json"}
        (self.root / "acquisition.json").write_text(json.dumps(metadata))

    def run_refresh(self, **kwargs):
        return refresh(self.snapshot, self.database, **kwargs)

    def test_fresh_build_contains_all_indexes_and_provenance(self):
        result = self.run_refresh()
        self.assertTrue(result["rebuilt"])
        self.assertEqual(result["database_sha256"], file_sha256(self.database))
        self.assertEqual(result["dataset"], read_dataset_metadata(self.database))
        self.assertEqual(result["dataset"]["checked_at"], result["dataset"]["acquired_at"])
        validate_database(self.database, 1)
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM criterion_statuses").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT language FROM project_languages").fetchone()[0], "python")
            self.assertEqual(read_default_counts(connection), {
                False: {"total": 1, "projects_total": 1}, True: {"total": 1, "projects_total": 1},
            })

    def test_invalid_prepared_counts_are_rejected_and_rebuilt_even_with_matching_checksum(self):
        damages = [
            "DROP TABLE default_search_counts",
            "DELETE FROM default_search_counts WHERE include_empty=1",
            "UPDATE default_search_counts SET total=99 WHERE include_empty=1",
        ]
        for damage in damages:
            with self.subTest(damage=damage):
                self.run_refresh()
                with sqlite3.connect(self.database) as connection:
                    connection.execute(damage)
                with self.assertRaises(ValueError):
                    validate_database(self.database, 1)
                manifest_path = self.database.with_suffix(".refresh.json")
                manifest = json.loads(manifest_path.read_text())
                manifest["database_sha256"] = file_sha256(self.database)
                manifest_path.write_text(json.dumps(manifest))
                self.assertTrue(self.run_refresh()["rebuilt"])
                validate_database(self.database, 1)

    def test_failed_count_validation_preserves_published_artifacts(self):
        self.run_refresh()
        artifacts = {path: path.read_bytes() for path in self.root.glob("search.*")}
        self.records[0]["build_reproducible_justification"] = "Changed evidence"
        self.write_acquisition()
        with patch("refresh_data.count_summary", side_effect=sqlite3.OperationalError("count validation failed")):
            with self.assertRaisesRegex(sqlite3.OperationalError, "count validation failed"):
                self.run_refresh()
        for path, contents in artifacts.items():
            self.assertEqual(path.read_bytes(), contents)
        self.assertEqual(list(self.root.glob(".refresh-*")), [])

    def test_unchanged_data_reuses_index_and_publishes_latest_check(self):
        original = self.run_refresh()
        self.write_acquisition(completed="2026-12-01T07:30:00+00:00", started="2026-12-01T07:00:00+00:00")
        with patch("refresh_data.build", side_effect=AssertionError("Unexpected rebuild")):
            result = self.run_refresh()
        self.assertFalse(result["rebuilt"])
        self.assertEqual(result["dataset"], {**original["dataset"], "checked_at": "2026-12-01T07:30:00+00:00",
                                            "acquired_at": "2026-12-01T07:30:00+00:00",
                                            "acquisition_started_at": "2026-12-01T07:00:00+00:00",
                                            "acquisition_completed_at": "2026-12-01T07:30:00+00:00"})
        self.assertEqual(result["checked_at"], "2026-12-01T07:30:00+00:00")
        self.assertEqual(result["dataset"], read_dataset_metadata(self.database))
        self.assertEqual(result["cache_key"], original["cache_key"])
        self.assertEqual(result["database_sha256"], file_sha256(self.database))
        self.assertNotEqual(result["database_sha256"], original["database_sha256"])
        self.assertEqual(json.loads(self.database.with_suffix(".refresh.json").read_text())["dataset"], result["dataset"])
        self.assertFalse(self.run_refresh()["rebuilt"])

    def test_repeating_same_acquisition_does_not_rewrite_database(self):
        original = self.run_refresh()
        modified = self.database.stat().st_mtime_ns
        with patch("refresh_data.shutil.copyfile", side_effect=AssertionError("Unexpected copy")):
            result = self.run_refresh()
        self.assertFalse(result["rebuilt"])
        self.assertEqual(result["database_sha256"], original["database_sha256"])
        self.assertEqual(self.database.stat().st_mtime_ns, modified)

    def test_acquisition_start_correction_updates_provenance_without_rebuilding(self):
        original = self.run_refresh()
        self.write_acquisition(started="2026-11-30T07:10:00+00:00")
        with patch("refresh_data.build", side_effect=AssertionError("Unexpected rebuild")):
            corrected = self.run_refresh()
        self.assertFalse(corrected["rebuilt"])
        self.assertEqual(corrected["cache_key"], original["cache_key"])
        self.assertEqual(read_dataset_metadata(self.database)["acquisition_started_at"], "2026-11-30T07:10:00+00:00")

    def test_missing_legacy_start_is_unknown_and_invalid_intervals_are_rejected(self):
        self.write_acquisition(started=None)
        original = self.run_refresh()
        self.assertNotIn("acquisition_started_at", original["dataset"])
        for started in ("2026-12-01T07:00:00Z", "2026-11-30T07:00:00", "not a date"):
            self.write_acquisition(started=started)
            with self.subTest(started=started), self.assertRaises(ValueError):
                self.run_refresh()
            self.assertEqual(read_dataset_metadata(self.database), original["dataset"])

    def test_failed_metadata_refresh_preserves_published_artifacts(self):
        original = self.run_refresh()
        artifacts = {path: path.read_bytes() for path in self.root.glob("search.*")}
        self.write_acquisition(completed="2026-12-01T07:30:00+00:00")
        with patch("refresh_data.validate_database", side_effect=[None, ValueError("Candidate rejected")]):
            with self.assertRaisesRegex(ValueError, "Candidate rejected"):
                self.run_refresh()
        for path, contents in artifacts.items():
            self.assertEqual(path.read_bytes(), contents)
        self.assertEqual(read_dataset_metadata(self.database), original["dataset"])
        self.assertEqual(list(self.root.glob(".refresh-*")), [])

    def test_changed_source_rebuilds_and_removes_deleted_projects(self):
        original = self.run_refresh()
        self.records[0]["id"] = 2
        self.write_acquisition()
        result = self.run_refresh()
        self.assertTrue(result["rebuilt"])
        self.assertNotEqual(original["cache_key"], result["cache_key"])
        with sqlite3.connect(self.database) as connection:
            self.assertEqual(connection.execute("SELECT id FROM projects").fetchall(), [(2,)])

    def test_builder_change_and_force_both_rebuild(self):
        self.run_refresh()
        with patch("refresh_data.builder_fingerprint", return_value="changed-indexer"):
            changed = self.run_refresh()
            forced = self.run_refresh(force=True)
        self.assertTrue(changed["rebuilt"])
        self.assertTrue(forced["rebuilt"])

    def test_missing_or_corrupt_cache_is_rebuilt(self):
        for damage in ("database", "manifest", "checksum", "metadata"):
            with self.subTest(damage=damage):
                self.run_refresh()
                if damage == "database":
                    self.database.write_bytes(b"broken SQLite")
                elif damage == "manifest":
                    self.database.with_suffix(".refresh.json").unlink()
                elif damage == "checksum":
                    self.database.with_suffix(".refresh.json").write_text("{}")
                else:
                    self.database.with_suffix(".refresh.json").write_text("not JSON")
                self.assertTrue(self.run_refresh()["rebuilt"])
                validate_database(self.database, 1)

    def test_failed_build_preserves_published_artifacts(self):
        original = self.run_refresh()
        self.records.append(dict(self.records[0]))
        self.write_acquisition()
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_refresh()
        self.assertEqual(file_sha256(self.database), original["database_sha256"])
        self.assertEqual(json.loads(self.database.with_suffix(".refresh.json").read_text())["cache_key"], original["cache_key"])
        self.assertEqual(list(self.root.glob(".refresh-*")), [])

    def test_incomplete_empty_mismatched_and_count_incorrect_acquisitions_fail(self):
        original = self.run_refresh()
        for damage in ("incomplete", "empty", "checksum", "count"):
            with self.subTest(damage=damage):
                self.write_acquisition()
                path = self.root / "acquisition.json"
                metadata = json.loads(path.read_text())
                if damage == "incomplete":
                    metadata["completed_at"] = None
                elif damage == "empty":
                    metadata["projects"] = 0
                elif damage == "checksum":
                    metadata["sha256"] = "bad"
                else:
                    metadata["projects"] = 2
                path.write_text(json.dumps(metadata))
                with self.assertRaises((ValueError, TypeError)):
                    self.run_refresh(force=True)
                self.assertEqual(file_sha256(self.database), original["database_sha256"])

    def test_missing_index_is_rejected(self):
        self.run_refresh()
        with sqlite3.connect(self.database) as connection:
            connection.execute("DROP INDEX project_languages_lookup")
        with self.assertRaisesRegex(ValueError, "indexes are missing"):
            validate_database(self.database, 1)

    def test_timezone_required_before_replacing_published_database(self):
        self.run_refresh()
        artifacts = {path: path.read_bytes() for path in self.root.glob("search.*")}
        self.write_acquisition(completed="2026-12-01T07:30:00")
        with self.assertRaisesRegex(ValueError, "completion must have a timezone"):
            self.run_refresh(force=True)
        for path, contents in artifacts.items():
            self.assertEqual(path.read_bytes(), contents)

    def test_sqlite_integrity_failure_is_rejected(self):
        self.run_refresh()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("CREATE TABLE integrity_probe (value INTEGER CHECK (value > 0))")
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("INSERT INTO integrity_probe VALUES (-1)")
        with self.assertRaisesRegex(ValueError, "SQLite integrity check failed"):
            validate_database(self.database, 1)

    def test_sqlite_foreign_key_failure_is_rejected(self):
        self.run_refresh()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("CREATE TABLE foreign_key_probe (project_id INTEGER REFERENCES projects(id))")
            connection.execute("INSERT INTO foreign_key_probe VALUES (999)")
        with self.assertRaisesRegex(ValueError, "SQLite foreign key check failed"):
            validate_database(self.database, 1)

    def test_each_project_table_requires_exact_project_coverage(self):
        for table in PROJECT_TABLES:
            for damage in ("missing", "wrong_project", "extra_project"):
                with self.subTest(table=table, damage=damage):
                    self.run_refresh(force=True)
                    with closing(sqlite3.connect(self.database)) as connection, connection:
                        if damage == "missing":
                            connection.execute(f"DELETE FROM {table}")
                        elif damage == "wrong_project":
                            connection.execute(f"UPDATE {table} SET project_id=999")
                        else:
                            columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
                            values = ["999" if column == "project_id" else column for column in columns]
                            connection.execute(f"INSERT INTO {table} SELECT {','.join(values)} FROM {table}")
                    with self.assertRaisesRegex(ValueError, f"Incomplete project coverage in {table}"):
                        validate_database(self.database, 1)

    def test_missing_cached_provenance_cannot_replace_published_artifacts(self):
        self.run_refresh()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("DELETE FROM dataset_metadata WHERE key='dataset'")
        manifest_path = self.database.with_suffix(".refresh.json")
        manifest = json.loads(manifest_path.read_text())
        manifest["database_sha256"] = file_sha256(self.database)
        manifest_path.write_text(json.dumps(manifest))
        artifacts = {path: path.read_bytes() for path in self.root.glob("search.*")}
        self.write_acquisition(completed="2026-12-01T07:30:00+00:00")
        with self.assertRaisesRegex(ValueError, "Cached database has no dataset metadata"):
            self.run_refresh()
        for path, contents in artifacts.items():
            self.assertEqual(path.read_bytes(), contents)
        self.assertEqual(list(self.root.glob(".refresh-*")), [])

    def invoke_cli(self, *arguments):
        script = Path(__file__).resolve().parents[1] / "scripts" / "refresh_data.py"
        output = io.StringIO()
        with patch.object(sys, "argv", [str(script), *map(str, arguments)]), redirect_stdout(output):
            runpy.run_path(str(script), run_name="__main__")
        return output.getvalue()

    def test_cache_key_cli_is_read_only_and_accepts_explicit_acquisition(self):
        report = self.root / "reports" / "refresh.json"
        default = self.invoke_cli("--snapshot", self.snapshot, "--database", self.database,
                                  "--report", report, "--print-cache-key")
        acquisition = self.root / "custom-acquisition.json"
        (self.root / "acquisition.json").rename(acquisition)
        explicit = self.invoke_cli("--snapshot", self.snapshot, "--acquisition", acquisition,
                                   "--database", self.database, "--report", report, "--print-cache-key")
        self.assertEqual(default, explicit)
        self.assertRegex(default.strip(), r"^index-v1-[a-f0-9]{64}-[a-f0-9]{64}$")
        self.assertFalse(self.database.exists())
        self.assertFalse(report.parent.exists())
        self.assertEqual(list(self.root.glob(".refresh-*")), [])

    def test_refresh_cli_publishes_report_and_honors_force(self):
        report = self.root / "reports" / "refresh.json"
        acquisition = self.root / "custom-acquisition.json"
        (self.root / "acquisition.json").rename(acquisition)
        arguments = ("--snapshot", self.snapshot, "--acquisition", acquisition,
                     "--database", self.database, "--report", report)
        for options, rebuilt in (((), True), ((), False), (("--force",), True)):
            with self.subTest(options=options, rebuilt=rebuilt):
                output = self.invoke_cli(*arguments, *options)
                result = json.loads(report.read_text())
                self.assertEqual(result["rebuilt"], rebuilt)
                self.assertEqual(result["dataset"], read_dataset_metadata(self.database))
                self.assertEqual(result["database_sha256"], file_sha256(self.database))
                self.assertTrue(output.endswith(json.dumps(result, indent=2) + "\n"))
                validate_database(self.database, 1)

    def test_fingerprint_tracks_modules_catalog_and_runtime(self):
        (self.root / "scripts").mkdir()
        (self.root / "catalog").mkdir()
        module = self.root / "scripts" / "builder.py"
        catalog = self.root / "catalog" / "criteria.json"
        module.write_text("original")
        catalog.write_text("{}")
        initial = builder_fingerprint(self.root)
        module.write_text("changed")
        changed_code = builder_fingerprint(self.root)
        catalog.write_text('{"new": 1}')
        changed_catalog = builder_fingerprint(self.root)
        with patch("refresh_data.platform.python_version", return_value="different"):
            changed_runtime = builder_fingerprint(self.root)
        self.assertEqual(len({initial, changed_code, changed_catalog, changed_runtime}), 4)

    def test_catalog_check_metadata_does_not_invalidate_index_but_content_does(self):
        (self.root / "catalog").mkdir()
        catalog = self.root / "catalog" / "criteria.json"
        source = self.root / "catalog" / "source.json"
        catalog.write_text('{"criteria": []}')
        source.write_text('{"revision": "first", "checked_at": "2026-12-01"}')
        original = builder_fingerprint(self.root)
        source.write_text('{"revision": "second", "checked_at": "2026-12-02"}')
        self.assertEqual(builder_fingerprint(self.root), original)
        catalog.write_text('{"criteria": [{"description": "Updated wording"}]}')
        self.assertNotEqual(builder_fingerprint(self.root), original)


if __name__ == "__main__":
    unittest.main()
