"""Advanced predicates preserve scope, response/count parity, and literal text semantics."""

import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from advanced_filters import ADVANCED_PROPERTIES, parse_advanced_filters, validate_advanced_filters
from build_index import insert_project
from response_features import text_features
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary, search


class AdvancedFilterTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        self.texts = ["", "abcd", "abcde", "https://example.org", "HTTP://example.org", "http://localhost", "// https://example.org", "a    ", "前言 https://x.y"]
        for project_id, text in enumerate(self.texts, 1):
            insert_project(self.connection, {"id": project_id, "name": f"Project {project_id}",
                                            "warnings_strict_status": "Met", "warnings_strict_justification": text})
        self.connection.executescript(INDEX_SCHEMA)

    def ids(self, flags, **filters):
        advanced = parse_advanced_filters(flags)
        result, after = [], 0
        while True:
            page = search(self.connection, "", limit=2, after=after, include_empty=True, advanced=advanced, **filters)
            result.extend(row["project_id"] for row in page["rows"])
            if not page["has_more"]:
                break
            after = page["next_after"]
        summary = count_summary(self.connection, "", include_empty=True, advanced=advanced, **filters)
        self.assertEqual(summary, {"total": len(result), "projects_total": len(set(result))})
        return result

    def test_nested_text_properties_and_pagination(self):
        self.assertEqual(self.ids("justification_present=0"), [1, 7])
        self.assertEqual(self.ids("justification_present=1"), [2, 3, 4, 5, 6, 8, 9])
        self.assertEqual(self.ids("justification_present=1&justification_length=0"), [2])
        self.assertEqual(self.ids("justification_present=1&justification_length=1"), [3, 4, 5, 6, 8, 9])
        self.assertEqual(self.ids("justification_present=1&justification_length=1&justification_url=1"), [4, 9])
        self.assertEqual(self.ids("justification_present=1&justification_length=1&justification_url=0"), [3, 5, 6, 8])
        self.assertEqual(self.ids("justification_url=0"), [1, 2, 3, 5, 6, 7, 8])
        self.assertEqual(self.ids("justification_length=0"), [1, 2, 7])

    def test_single_project_and_multi_project_paths_agree(self):
        for project_id in (1, 2, 4, 7):
            for flags in ("justification_present=0", "justification_present=1&justification_url=0", "justification_url=1"):
                with self.subTest(project_id=project_id, flags=flags):
                    self.assertEqual(self.ids(flags, project_id=project_id), self.ids(flags, project_id=(project_id,)))

    def test_properties_must_match_one_selected_level(self):
        self.connection.execute("UPDATE catalog_levels SET na_allowed=0,met_url_required=0 WHERE criterion_id='warnings_strict'")
        self.connection.execute("UPDATE catalog_levels SET na_allowed=1 WHERE criterion_id='warnings_strict' AND level='passing'")
        self.connection.execute("UPDATE catalog_levels SET met_url_required=1 WHERE criterion_id='warnings_strict' AND level='silver'")
        self.assertEqual(self.ids("na_allowed=1&met_url_required=1"), [])
        self.assertEqual(self.ids("met_url_required=1", series_levels=("passing", "none")), [])
        self.assertEqual(self.ids("met_url_required=1", series_levels=("silver", "none")), list(range(1, 10)))
        self.assertEqual(self.ids("na_allowed=0&met_url_required=1", track="metal", level="silver"), list(range(1, 10)))
        self.assertEqual(self.ids("met_url_required=1", series_levels=("none", "all")), [])
        self.assertEqual(self.ids("met_url_required=1", series_levels=("none", "none")), [])
        self.assertEqual(self.ids("met_url_required=1", project_id=4, level="passing"), [])

    def test_property_flags_intersect_status_and_search_text(self):
        advanced = parse_advanced_filters("met_url_required=1&justification_present=1&justification_url=0")
        self.connection.execute("UPDATE catalog_levels SET met_url_required=1 WHERE criterion_id='warnings_strict'")
        filters = {"advanced": advanced, "include_empty": True, "statuses": ("Met",)}
        self.assertEqual([row["project_id"] for row in search(self.connection, "localhost", **filters)["rows"]], [6])
        self.assertEqual(count_summary(self.connection, "localhost", **filters), {"total": 1, "projects_total": 1})
        self.assertEqual(count_matches(self.connection, "localhost", distinct_projects=True, **filters), 1)
        self.assertEqual(search(self.connection, "localhost", **{**filters, "statuses": ("Unmet",)})["rows"], [])

    def test_all_criterion_flags_and_aliases(self):
        self.connection.execute("INSERT INTO catalog_aliases VALUES ('custom_alias','warnings_strict')")
        self.connection.execute("UPDATE justifications SET criterion='custom_alias' WHERE project_id=4")
        self.connection.execute("UPDATE criterion_statuses SET criterion='custom_alias' WHERE project_id=4")
        for key in ADVANCED_PROPERTIES[:4]:
            with self.subTest(key=key):
                self.connection.execute(f"UPDATE catalog_levels SET {key}=1 WHERE criterion_id='warnings_strict'")
                self.assertEqual(self.ids(f"{key}=1"), list(range(1, 10)))
                self.assertEqual(self.ids(f"{key}=0"), [])

    def test_negative_counts_include_populated_responses_without_status_rows(self):
        self.connection.execute("DELETE FROM criterion_statuses WHERE project_id IN (2,4,7)")
        self.assertEqual(self.ids("justification_url=0"), [1, 2, 3, 5, 6, 7, 8])
        self.assertEqual(self.ids("justification_present=0"), [1, 7])
        self.assertEqual(self.ids("justification_length=0"), [1, 2, 7])
        self.assertEqual(self.ids("justification_url=0", project_id=(2, 4)), [2])
        self.assertEqual(self.ids("justification_present=0", project_id=(2, 4)), [])
        self.assertEqual(self.ids("justification_length=0&justification_url=0"), [1, 2, 7])

    def test_comment_marker_applies_only_to_the_start_of_the_whole_response(self):
        cases = [
            ("// https://example.org", False),
            ("// comment\nReal rationale https://example.org", False),
            (" // https://example.org", True),
            ("\n// https://example.org", True),
            ("//https://example.org", True),
            ("//\thttps://example.org", True),
            ("Rationale // https://example.org", True),
            ("Rationale\n// https://example.org", True),
            ("https://example.org", True),
        ]
        for text, eligible in cases:
            self.connection.execute("UPDATE justifications SET text=? WHERE project_id=7", (text,))
            self.connection.execute("UPDATE response_features SET justification_present=?,justification_length=?,justification_url=? WHERE project_id=7", text_features(text))
            for selection in (7, (7,)):
                for key in ADVANCED_PROPERTIES[4:7]:
                    for value in (False, True):
                        with self.subTest(text=text, project=selection, key=key, value=value):
                            expected = [7] if value == eligible else []
                            self.assertEqual(self.ids(f"{key}={int(value)}", project_id=selection), expected)

    def test_comments_remain_searchable_and_visible_without_qualifying_as_evidence(self):
        text = self.texts[6]
        for selection in (7, (7,)):
            for include_empty in (False, True):
                filters = {"project_id": selection, "include_empty": include_empty,
                           "advanced": parse_advanced_filters(
                               "justification_present=0&justification_length=0&justification_url=0")}
                with self.subTest(project=selection, include_empty=include_empty):
                    page = search(self.connection, "https", **filters)
                    self.assertEqual([row["text"] for row in page["rows"]], [text])
                    self.assertFalse(page["has_more"])
                    self.assertEqual(count_summary(self.connection, "https", **filters),
                                     {"total": 1, "projects_total": 1})
                    self.assertEqual(count_matches(self.connection, "https", **filters), 1)
                    self.assertEqual(count_matches(self.connection, "https", distinct_projects=True, **filters), 1)
                    filters["advanced"] = parse_advanced_filters("justification_url=1")
                    self.assertEqual(search(self.connection, "https", **filters)["rows"], [])
                    self.assertEqual(count_summary(self.connection, "https", **filters),
                                     {"total": 0, "projects_total": 0})

    def test_invalid_and_conflicting_parameters(self):
        self.assertIsNone(parse_advanced_filters("q=test"))
        for key in ADVANCED_PROPERTIES:
            for value in ("yes", "", "2", "1&" + key + "=0"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    parse_advanced_filters(f"{key}={value}")
        for flags in ("justification_present=0&justification_length=1", "justification_present=0&justification_url=1", "justification_length=0&justification_url=1"):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                parse_advanced_filters(flags)
        for values in ((), (1,) * 7, [None] * 7):
            with self.assertRaises(ValueError):
                validate_advanced_filters(values)


class MixedResponseCountTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        # Project 2 has only URLs, so every negative text predicate excludes it.
        # Fields without a status exercise populated responses absent from criterion_statuses.
        records = [
            {"id": 1, "empty_a_status": "Met", "empty_a_justification": "",
             "empty_b_status": "Unmet", "empty_b_justification": " ",
             "short_status": "Met", "short_justification": "abcd",
             "long_status": "Met", "long_justification": "No link here",
             "linked_status": "Met", "linked_justification": "https://example.org",
             "orphan_short_justification": "abc", "orphan_long_justification": "Evidence without link",
             "orphan_link_justification": "https://example.org"},
            {"id": 2, "linked_status": "Met", "linked_justification": "https://example.org",
             "orphan_link_justification": "https://example.org"},
            {"id": 3, "empty_status": "?", "empty_justification": "",
             "short_status": "Met", "short_justification": "a",
             "long_status": "Met", "long_justification": "No URL in this answer",
             "orphan_short_justification": "ab"},
        ]
        for record in records:
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)

    def paged_keys(self, **filters):
        keys, after = [], 0
        for _ in range(20):
            page = search(self.connection, "", limit=2, after=after, include_empty=True, **filters)
            keys.extend((row["project_id"], row["criterion"]) for row in page["rows"])
            if not page["has_more"]:
                self.assertEqual(len(keys), len(set(keys)), "Pagination must not repeat a response")
                return sorted(keys)
            self.assertGreater(page["next_after"], after)
            after = page["next_after"]
        self.fail("Pagination did not terminate for the small fixture")

    def test_negative_filters_count_responses_and_distinct_projects(self):
        empty = [(1, "empty_a"), (1, "empty_b"), (3, "empty")]
        short = [*empty, (1, "short"), (1, "orphan_short"), (3, "short"), (3, "orphan_short")]
        without_urls = [*short, (1, "long"), (1, "orphan_long"), (3, "long")]
        cases = [
            ("justification_present=0", None, empty, 3),
            ("justification_length=0", None, short, 7),
            ("justification_url=0", None, without_urls, 10),
            ("justification_length=0&justification_url=0", None, short, 7),
            ("justification_url=0", ("No status",),
             [(1, "orphan_short"), (1, "orphan_long"), (3, "orphan_short")], 3),
            ("justification_url=0", ("Met",),
             [(1, "empty_a"), (1, "short"), (1, "long"), (3, "short"), (3, "long")], 5),
        ]
        for flags, statuses, expected, total in cases:
            filters = {"advanced": parse_advanced_filters(flags), "statuses": statuses}
            with self.subTest(flags=flags, statuses=statuses):
                self.assertEqual(self.paged_keys(**filters), sorted(expected))
                self.assertEqual(count_summary(self.connection, "", include_empty=True, **filters),
                                 {"total": total, "projects_total": 2})
                self.assertEqual(count_matches(self.connection, "", include_empty=True, **filters), total)
                self.assertEqual(count_matches(self.connection, "", include_empty=True,
                                               distinct_projects=True, **filters), 2)
                for project_id in (1, 2, 3):
                    project_keys = sorted(key for key in expected if key[0] == project_id)
                    for selection in (project_id, (project_id,)):
                        self.assertEqual(self.paged_keys(project_id=selection, **filters), project_keys)
                        self.assertEqual(count_summary(self.connection, "", project_id=selection,
                                                       include_empty=True, **filters),
                                         {"total": len(project_keys), "projects_total": int(bool(project_keys))})
