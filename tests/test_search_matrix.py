"""Indexed and scanned query results agree with an independent literal reference."""

import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search

# Keep correctness scenarios independent of the benchmark's workload configuration.
QUERIES = [
    "the", "https", "security", "test", "sanit", "sanitizer", "fuzz",
    "two reviewers", "github.com", "C++", "100%", "_", "[", "a", "zz",
    "qz", "qzxneverpresent9", "SECURITY", "license", "not applicable",
    "STRASSE", "ÉCOLE", "中文测试",
]


class SearchMatrixTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        self.texts = [
            "The SECURITY test uses sanitizer and fuzz; two reviewers check https://github.com/example. "
            "C++ 100% foo_bar [literal] license not applicable; qz Straße ÉCOLE 中文测试"
        ] * 35 + [
            "the security TEST has a license at https://example.org; fuzzing and sanitization zz"
        ] * 31 + ["100x fooXbar C-- ordinary", "unrelated response"]
        for project_id, text in enumerate(self.texts, start=1):
            insert_project(self.connection, {
                "id": project_id, "name": f"Project {project_id}",
                "test_status": "Met", "test_justification": text,
            })
        self.connection.executescript(INDEX_SCHEMA)

    def assert_pages(self, query, indexed, expected):
        cursor = 0
        for start in range(0, max(1, len(expected)), 30):
            page = search(self.connection, query, indexed=indexed, after=cursor)
            ids = [row["id"] for row in page["rows"]]
            self.assertEqual(ids, expected[start:start + 30])
            self.assertEqual(page["has_more"], start + 30 < len(expected))
            self.assertEqual(page["next_after"], ids[-1] if ids else cursor)
            cursor = page["next_after"]
        self.assertEqual(search(self.connection, query, indexed=indexed, after=cursor)["rows"], [])

    def test_complete_ids_counts_and_pages_against_literal_reference(self):
        for query in QUERIES:
            with self.subTest(query=query):
                expected = [index for index, text in enumerate(self.texts, start=1)
                            if query.casefold() in text.casefold()]
                self.assertEqual(matching_ids(self.connection, query), expected)
                self.assertEqual(matching_ids(self.connection, query, indexed=False), expected)
                self.assertEqual(count_matches(self.connection, query), len(expected))
                self.assertEqual(count_matches(self.connection, query, distinct_projects=True), len(expected))
                self.assert_pages(query, True, expected)
                self.assert_pages(query, False, expected)


if __name__ == "__main__":
    unittest.main()
