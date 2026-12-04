import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from dataset_metadata import read_dataset_metadata
from search_core import INDEX_SCHEMA, SCHEMA
from serve import SearchServer
from service import SearchApplication


class DatasetMetadataTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "search.sqlite"
        with sqlite3.connect(self.database) as connection:
            connection.executescript(SCHEMA)
            insert_project(connection, {
                "id": 1, "name": "Example", "dynamic_analysis_status": "Met",
                "dynamic_analysis_justification": "We use fuzzing.",
            })
            connection.executescript(INDEX_SCHEMA)

    def store_metadata(self, metadata):
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE dataset_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            connection.execute("INSERT INTO dataset_metadata VALUES ('dataset', ?)",
                               (json.dumps(metadata),))

    def test_legacy_index_has_unknown_provenance(self):
        self.assertEqual(read_dataset_metadata(self.database), {})
        self.assert_routes({})

    def test_metadata_routes_expose_dataset_identity_without_internal_fields(self):
        metadata = {
            "snapshot_sha256": "a" * 64,
            "builder_fingerprint": "b" * 64,
            "acquired_at": "2026-12-01T02:30:00+00:00",
            "checked_at": "2026-12-02T02:30:00+00:00",
            "acquisition_started_at": "2026-12-01T02:00:00+00:00",
            "acquisition_completed_at": "2026-12-01T02:30:00+00:00",
            "source": "https://www.bestpractices.dev/projects.json",
            "projects": 1,
        }
        self.store_metadata({**metadata, "internal_path": "/private/build/search.sqlite"})
        self.assertEqual(read_dataset_metadata(self.database), metadata)
        self.assert_routes(metadata)

    def test_missing_database_is_not_created(self):
        missing = self.database.with_name("missing.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            read_dataset_metadata(missing)
        self.assertFalse(missing.exists())

    def test_malformed_metadata_does_not_claim_legacy_provenance(self):
        self.store_metadata(["not an object"])
        with self.assertRaisesRegex(ValueError, "must be an object"):
            read_dataset_metadata(self.database)

    def assert_routes(self, expected):
        application = SearchApplication(self.database)
        status = []
        body = b"".join(application(
            {"PATH_INFO": "/api/dataset", "QUERY_STRING": "", "REQUEST_METHOD": "GET"},
            lambda value, headers: status.append(int(value.split()[0])),
        ))
        self.assertEqual(status, [200])
        self.assertEqual(json.loads(body), expected)
        with SearchServer(self.database, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/dataset") as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.load(response), expected)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
