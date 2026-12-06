import gzip
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from capture_archive import capture_identity, digest, main, package_capture


def make_capture(root):
    root.mkdir(parents=True)
    snapshot = root / "projects.json"
    snapshot.write_text('[\n{"id":1,"name":"Example","license_justification":"Original response"}\n]\n')
    acquisition = {"started_at": "2026-12-01T00:00:00Z", "completed_at": "2026-12-01T00:05:00Z",
                   "projects": 1, "sha256": digest(snapshot), "bytes": snapshot.stat().st_size,
                   "source": "https://www.bestpractices.dev/projects.json", "attribution": "Contributors"}
    snapshot.with_name("acquisition.json").write_text(json.dumps(acquisition, indent=2) + "\n")
    identity = capture_identity(snapshot)
    database = root / "search.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE dataset_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT INTO dataset_metadata VALUES ('dataset', ?)", (json.dumps(identity),))
    database.with_suffix(".refresh.json").write_text(json.dumps({"dataset": identity, "database_sha256": digest(database)}))
    return snapshot, database


class CaptureArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.snapshot, self.database = make_capture(self.root / "source")
        self.output = self.root / "capture"

    def test_archive_preserves_bytes_and_metadata_and_is_deterministic(self):
        result = package_capture(self.snapshot, self.database, self.output)
        self.assertEqual(result, capture_identity(self.snapshot))
        archive = (self.output / "projects.json.gz").read_bytes()
        self.assertEqual(gzip.decompress(archive), self.snapshot.read_bytes())
        self.assertEqual((self.output / "acquisition.json").read_bytes(), self.snapshot.with_name("acquisition.json").read_bytes())
        package_capture(self.snapshot, self.database, self.output)
        self.assertEqual((self.output / "projects.json.gz").read_bytes(), archive)
        self.assertFalse(list(self.root.glob(".capture-*")))

    def test_invalid_capture_never_replaces_the_existing_archive(self):
        package_capture(self.snapshot, self.database, self.output)
        original = {p.name: p.read_bytes() for p in self.output.iterdir()}
        acquisition = self.snapshot.with_name("acquisition.json")
        metadata = json.loads(acquisition.read_bytes())
        for overrides in ({"sha256": "0" * 64}, {"sha256": "bad"}, {"projects": 2}, {"projects": 0},
                          {"started_at": "2026-12-02T00:00:00Z"}, {"bytes": 1}):
            with self.subTest(overrides=overrides):
                acquisition.write_text(json.dumps(metadata | overrides))
                with self.assertRaises(ValueError):
                    package_capture(self.snapshot, self.database, self.output)
                self.assertEqual({p.name: p.read_bytes() for p in self.output.iterdir()}, original)
        self.assertFalse(list(self.root.glob(".capture-*")))

    def test_duplicate_ids_and_nonproject_records_are_rejected(self):
        acquisition = self.snapshot.with_name("acquisition.json")
        metadata = json.loads(acquisition.read_bytes())
        for payload in ('[\n{"id":1},\n{"id":1}\n]\n', '[\n{"id":true}\n]\n', '[\n[]\n]\n'):
            self.snapshot.write_text(payload)
            acquisition.write_text(json.dumps(metadata | {"sha256": digest(self.snapshot), "bytes": self.snapshot.stat().st_size}))
            with self.assertRaises(ValueError):
                package_capture(self.snapshot, self.database, self.output)
        self.assertFalse(self.output.exists())

    def test_rejects_mismatched_database_and_manifest(self):
        manifest = self.database.with_suffix(".refresh.json")
        original = manifest.read_bytes()
        manifest.write_text(json.dumps({"dataset": capture_identity(self.snapshot), "database_sha256": "0" * 64}))
        with self.assertRaisesRegex(ValueError, "manifest"):
            package_capture(self.snapshot, self.database, self.output)
        manifest.write_bytes(original)
        with sqlite3.connect(self.database) as connection:
            connection.execute("UPDATE dataset_metadata SET value='{}'")
        with self.assertRaisesRegex(ValueError, "different acquisition"):
            package_capture(self.snapshot, self.database, self.output)
        self.assertFalse(self.output.exists())

    def test_refuses_unrelated_output_files_and_symlinks(self):
        self.output.mkdir()
        (self.output / "important").write_text("keep")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            package_capture(self.snapshot, self.database, self.output)
        alias = self.root / "alias"
        alias.symlink_to(self.output)
        with self.assertRaisesRegex(ValueError, "regular directory"):
            package_capture(self.snapshot, self.database, alias)
        self.assertEqual((self.output / "important").read_text(), "keep")

    def test_failed_publication_restores_previous_archive(self):
        package_capture(self.snapshot, self.database, self.output)
        original = (self.output / "projects.json.gz").read_bytes()
        rename = Path.rename

        def fail_staged(path, destination):
            if path.name == "capture" and path.parent.name.startswith(".capture-"):
                raise OSError("simulated publication failure")
            return rename(path, destination)

        with patch.object(Path, "rename", fail_staged), self.assertRaisesRegex(OSError, "publication failure"):
            package_capture(self.snapshot, self.database, self.output)
        self.assertEqual((self.output / "projects.json.gz").read_bytes(), original)
        self.assertFalse(list(self.root.glob(".capture-*")))

    def test_cli_success_and_failure(self):
        arguments = ["--snapshot", str(self.snapshot), "--database", str(self.database), "--output-dir", str(self.output)]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(arguments), 0)
        self.assertIn("Packaged 1 projects", output.getvalue())
        self.snapshot.unlink()
        with redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(arguments), 1)
        self.assertIn("Capture packaging failed", error.getvalue())
