import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from index_project_details import index_project_details
from project_query import project_search
from search_core import INDEX_SCHEMA, SCHEMA, search
from service import SearchApplication


class ProjectAttributionTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        self.attribution = '  Entry by Zoë <author@example.org> & contributors.\n'
        for project_id, attribution in ((1, self.attribution), (2, None), (3, "")):
            insert_project(self.connection, {
                "id": project_id, "name": f"Project {project_id}",
                "project_entry_attribution": attribution,
                "description_good_status": "Met", "description_good_justification": "Security overview",
                "interact_status": "Met",
            })
        self.connection.executescript(INDEX_SCHEMA)

    def test_every_response_search_path_preserves_exact_attribution(self):
        for query, filters in (
            ("security", {}), ("se", {}), ("", {}),
            ("security", {"project_id": 1}), ("", {"project_id": 1, "include_empty": True}),
            ("", {"include_empty": True}), ("security", {"project_id": (1, 2)}),
        ):
            with self.subTest(query=query, filters=filters):
                result = search(self.connection, query, **filters)
                self.assertTrue(result["rows"])
                expected = {1: self.attribution, 2: None, 3: ""}
                for row in result["rows"]:
                    self.assertEqual(row["project_entry_attribution"], expected[row["project_id"]])
        self.assertEqual(search(self.connection, "absent")["rows"], [])

    def test_project_condition_evidence_includes_attribution(self):
        result = project_search(self.connection, (("description_good", "Met", "Security"),))
        for project in result["projects"]:
            expected = {1: self.attribution, 2: None, 3: ""}[project["id"]]
            self.assertEqual(project["project_entry_attribution"], expected)
            self.assertEqual(project["evidence"][0]["project_entry_attribution"], expected)

    def test_missing_attribution_stays_unknown_and_invalid_types_are_rejected(self):
        insert_project(self.connection, {"id": 4, "description_good_justification": "Without attribution"})
        self.assertIsNone(search(self.connection, "", project_id=4)["rows"][0]["project_entry_attribution"])
        with self.assertRaisesRegex(ValueError, "attribution must be text or null"):
            insert_project(self.connection, {"id": 5, "project_entry_attribution": ["Author"]})

    def test_existing_artifact_requires_attribution_index_and_can_be_upgraded(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "search.sqlite"
            snapshot = Path(directory) / "projects.json"
            self.connection.commit()
            with sqlite3.connect(database) as connection:
                self.connection.backup(connection)
                connection.execute("DROP TABLE project_attributions")
            with self.assertRaisesRegex(sqlite3.OperationalError, "project_attributions"):
                SearchApplication(database)
            snapshot.write_text('[\n{"id":999}\n]\n')
            with self.assertRaisesRegex(ValueError, "projects differ"):
                index_project_details(database, snapshot)
            with self.assertRaisesRegex(sqlite3.OperationalError, "project_attributions"):
                SearchApplication(database)
            snapshot.write_text("[\n" + ",\n".join(json.dumps(
                {"id": project_id, "project_entry_attribution": self.attribution if project_id == 1 else None})
                for project_id in (1, 2, 3)) + "\n]\n", encoding="utf-8")
            index_project_details(database, snapshot)
            index_project_details(database, snapshot)
            result = SearchApplication(database).search_response("q=security")
            self.assertEqual(result["rows"][0]["project_entry_attribution"], self.attribution)
            snapshot.write_text('[\n{"id":999,"project_entry_attribution":"Wrong capture"}\n]\n')
            with self.assertRaisesRegex(ValueError, "projects differ"):
                index_project_details(database, snapshot)
            self.assertEqual(SearchApplication(database).search_response("q=security")["rows"][0]["project_entry_attribution"], self.attribution)
