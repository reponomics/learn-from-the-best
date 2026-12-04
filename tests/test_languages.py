import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from index_languages import index_languages
from project_languages import load_language_options, parse_language_filter, parse_languages, suggest_languages
from project_query import project_count, project_search
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, search
from serve import SearchServer
from service import SearchApplication

VALUES = ["C, Python, python (CII estimate), JS", "C++", "-", None,
          "C/C++, Python (website), Bash, Shell", "PYTHON, javascript", "c, Go", "   "]


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "search.sqlite"
        self.connection = sqlite3.connect(self.database)
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        self.records = []
        for project_id, value in enumerate(VALUES, 1):
            record = {"id": project_id, "name": f"Project {project_id}", "implementation_languages": value,
                      "tiered_percentage": 300 if project_id < 3 else 200,
                      "updated_at": "2026-11-30T00:00:00Z", "baseline_tiered_percentage": 0,
                      "description_good_status": "Met", "description_good_justification": "Security evidence",
                      "OSPS-AC-01.01_status": "Met" if project_id == 1 else "?",
                      "OSPS-AC-01.01_justification": "Access evidence", "build_status": "Met"}
            self.records.append(record)
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)
        self.app = SearchApplication(self.database)

    def test_normalization_preserves_raw_annotations_and_ambiguous_tokens(self):
        state, languages, annotations = parse_languages(VALUES[0])
        self.assertEqual(state, "reported")
        self.assertEqual(languages, [{"id": "c", "label": "C"}, {"id": "python", "label": "Python"},
                                     {"id": "javascript", "label": "JavaScript"}])
        self.assertEqual(annotations, ["(CII estimate)"])
        ambiguous = parse_languages(VALUES[4])[1]
        self.assertEqual([item["id"] for item in ambiguous], ["c/c++", "python (website)", "bash", "shell"])
        metadata = search(self.connection, "", project_id=1)["project"]["implementation_languages"]
        self.assertEqual(metadata["raw"], VALUES[0])
        self.assertEqual(metadata["languages"], languages)
        self.assertEqual(metadata["annotations"], annotations)
        self.assertEqual(parse_languages("-")[0], "none")
        self.assertEqual(parse_languages(None)[0], "unknown")
        self.assertEqual(parse_languages("   ")[0], "unknown")

    def test_exact_membership_unknown_none_and_aliases(self):
        for language, ids in [("C", [1, 7]), ("c++", [2]), ("cpp", [2]), ("c/c++", [5]),
                              ("Python", [1, 6]), ("JS", [1, 6]), ("Shell", [5]),
                              ("@unknown", [4, 8]), ("@none", [3])]:
            with self.subTest(language=language):
                projects = project_search(self.connection, (), language=language)["projects"]
                self.assertEqual([p["id"] for p in projects], ids)
                self.assertEqual(project_count(self.connection, (), language=language), len(ids))
                self.assertEqual(count_matches(self.connection, "", language=language), len(ids) * 2)

    def test_filters_count_pagination_and_empty_project_responses(self):
        first = search(self.connection, "", language="python", limit=3)
        second = search(self.connection, "", language="python", limit=3, after=first["next_after"])
        rows = first["rows"] + second["rows"]
        self.assertEqual([r["project_id"] for r in rows], [1, 1, 6, 6])
        self.assertEqual(len(rows), count_matches(self.connection, "", language="python"))
        self.assertEqual(count_matches(self.connection, "evidence", language="python", track="baseline"), 2)
        self.assertEqual(count_matches(self.connection, "", language="python", baseline_answered=False), 2)
        self.assertEqual(project_count(self.connection, (), language="python", tiered_range=(300, 300)), 1)
        self.assertEqual(project_count(self.connection, (("description_good", "Met", "security"),), language="c++"), 1)
        self.assertEqual(count_matches(self.connection, "", project_id=1, include_empty=True, language="Python"), 3)
        self.assertEqual(search(self.connection, "", project_id=1, include_empty=True, language="C++")["rows"], [])
        self.assertEqual(count_matches(self.connection, "", language="python", date_filter=("updated_at", "2026-12-01", None)), 0)

    def test_suggestions_distinct_counts_short_queries_and_labels(self):
        options = load_language_options(self.database)
        python = suggest_languages(options, "py")["languages"][0]
        self.assertEqual(python, {"id": "python", "label": "Python", "count": 2})
        self.assertEqual(suggest_languages(options, "C")["languages"][0]["id"], "c")
        self.assertEqual(suggest_languages(options, "JS")["languages"][0]["id"], "javascript")
        self.assertEqual(suggest_languages(options, "unknown")["languages"][0]["count"], 2)
        empty = suggest_languages(options, "")
        self.assertEqual(len(empty["languages"]), 8)
        self.assertTrue(empty["has_more"])
        self.assertEqual(empty["total"], len(options))

    def test_validation_and_cache_separation(self):
        self.assertIsNone(parse_language_filter(""))
        self.assertEqual(parse_language_filter("language=JS"), "javascript")
        self.assertEqual(parse_language_filter("language=python&language=c&language=PYTHON"), ("python", "c"))
        for query in ["language=", "language=%20", "language=a%00b", "language=" + "x" * 201]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                parse_language_filter(query)
        self.assertEqual(self.app.count_response("language=python")["total"], 4)
        with patch("service.count_summary", side_effect=AssertionError("Same normalized language must be cached")):
            self.assertEqual(self.app.count_response("language=PYTHON")["total"], 4)
        self.assertEqual(self.app.count_response("language=c%2B%2B")["total"], 2)
        self.assertEqual(self.app.count_response("q=evidence")["total"], 16)
        self.assertEqual(self.app.project_count_response("conditions=[]&language=python")["total"], 2)
        self.assertEqual(self.app.project_count_response("conditions=[]&language=c%2B%2B")["total"], 1)
        self.assertEqual(len(self.app.count_cache), 5)

    def test_both_http_adapters(self):
        server = SearchServer(self.database, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        valid = [("/api/search", "language=C"), ("/api/count", "language=python&track=baseline"),
                 ("/api/search", "project=1&include_empty=1&language=python"),
                 ("/api/project-search", "conditions=[]&language=python&gteq=300&lteq=300"),
                 ("/api/project-count", "conditions=[]&language=%40unknown"),
                 ("/api/languages", "q=C"), ("/api/languages", "q=")]
        for path, query in valid:
            with self.subTest(path=path, query=query):
                with urlopen(base + path + "?" + query) as response:
                    local = json.load(response)
                hosted = self.app.routes[path](query)
                for key in ("query_ms", "count_ms"):
                    local.pop(key, None)
                    hosted.pop(key, None)
                self.assertEqual(local, hosted)
        for path in ("/api/project-search", "/api/project-count"):
            with self.subTest(path=path):
                query = "conditions=[]&language=c&language="
                with self.assertRaises(HTTPError) as context:
                    urlopen(base + path + "?" + query)
                self.assertEqual(context.exception.code, 400)
                self.assertEqual(self.app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": query})[0], 400)

    def test_migration_repeats_and_rolls_back_schema_and_data(self):
        snapshot = Path(self.directory.name) / "projects.json"
        def write(records):
            snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in records) + "\n]\n")
        write(self.records)
        index_languages(self.database, snapshot)
        before = [tuple(row) for row in self.connection.execute("SELECT * FROM project_languages ORDER BY project_id,language")]
        index_languages(self.database, snapshot)
        for records in [self.records[:-1], [self.records[0], self.records[0]], [{"id": 1, "implementation_languages": []}]]:
            write(records)
            with self.assertRaises(ValueError):
                index_languages(self.database, snapshot)
            self.assertEqual([tuple(row) for row in self.connection.execute("SELECT * FROM project_languages ORDER BY project_id,language")], before)
        self.connection.execute("DROP TABLE project_languages")
        self.connection.execute("DROP TABLE project_language_records")
        self.connection.commit()
        with self.assertRaises(ValueError):
            index_languages(self.database, snapshot)
        self.assertIsNone(self.connection.execute("SELECT name FROM sqlite_master WHERE name='project_languages'").fetchone())
        self.assertIsNone(self.connection.execute("SELECT name FROM sqlite_master WHERE name='project_language_records'").fetchone())


if __name__ == "__main__":
    unittest.main()
