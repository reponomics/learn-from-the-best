import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from assessment_tracks import parse_track_filters
from build_index import insert_project
from criterion_text import load_criteria
from index_tracks import index_tracks
from project_query import project_count, project_search
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search
from search_requests import load_criterion_options, suggest_criteria
from serve import SearchServer
from service import SearchApplication

RECORDS = [
    {"id": 1, "name": "One", "tiered_percentage": 300, "baseline_tiered_percentage": 0,
     "badge_percentage_baseline_1": 0, "badge_percentage_baseline_2": 100, "badge_percentage_baseline_3": 0,
     "contribution_requirements_status": "Met", "contribution_requirements_justification": "Shared evidence",
     "OSPS-AC-01.01_status": "?", "OSPS-AC-01.01_justification": "Baseline evidence",
     "OSPS-XX-99.99_status": "N/A", "OSPS-XX-99.99_justification": "Uncatalogued evidence"},
    {"id": 2, "name": "Two", "tiered_percentage": 100, "baseline_tiered_percentage": 300,
     "badge_percentage_baseline_1": 100, "badge_percentage_baseline_2": 100, "badge_percentage_baseline_3": 100,
     "contribution_requirements_status": "Met", "contribution_requirements_justification": "Other evidence",
     "OSPS-AC-01.01_status": 3, "OSPS-AC-01.01_justification": "Account evidence",
     "OSPS-AC-02.01_status": 2, "OSPS-AC-02.01_justification": ""},
    {"id": 3, "name": "Three", "tiered_percentage": 300, "baseline_tiered_percentage": 0,
     "OSPS-AC-01.01_status": "?", "OSPS-AC-01.01_justification": "Unanswered evidence"},
    {"id": 4, "name": "Four", "contribution_requirements_status": "Met",
     "contribution_requirements_justification": "Unknown progress evidence"},
]


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "search.sqlite"
        self.connection = sqlite3.connect(self.database)
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.executescript(SCHEMA)
        for record in RECORDS:
            insert_project(self.connection, record)
        self.connection.executescript(INDEX_SCHEMA)
        self.app = SearchApplication(self.database)

    def test_scope_partition_shared_levels_uncatalogued_and_pagination(self):
        all_ids = matching_ids(self.connection, "evidence")
        metal = matching_ids(self.connection, "evidence", track="metal")
        baseline = matching_ids(self.connection, "evidence", track="baseline")
        self.assertEqual(sorted(metal + baseline), all_ids)
        self.assertFalse(set(metal) & set(baseline))
        self.assertEqual(len(baseline), 4)
        first = search(self.connection, "", track="baseline", limit=2)
        second = search(self.connection, "", track="baseline", limit=2, after=first["next_after"])
        self.assertEqual([r["id"] for r in first["rows"] + second["rows"]], baseline)
        self.assertEqual(count_matches(self.connection, "", track="baseline"), 4)
        self.assertEqual(count_matches(self.connection, "", level="passing"), 3)
        self.assertEqual(count_matches(self.connection, "", track="metal", level="silver"), 3)
        self.assertEqual(count_matches(self.connection, "", level="gold"), 0)
        uncatalogued = next(row for row in first["rows"] if row["criterion"] == "OSPS-XX-99.99")
        self.assertEqual(uncatalogued["track"], "baseline")
        self.assertEqual(uncatalogued["levels"], [])
        self.assertEqual(count_matches(self.connection, "", level="baseline-1"), 3)

    def test_independent_series_levels_union_and_keep_other_filters_intersected(self):
        cases = [(('silver', 'baseline-1'), 6), (('gold', 'all'), 4),
                 (('silver', 'none'), 3), (('all', 'none'), 3),
                 (('none', 'all'), 4), (('none', 'none'), 0), (('all', 'all'), 7)]
        for scope, expected in cases:
            with self.subTest(scope=scope):
                rows = search(self.connection, "evidence", series_levels=scope)["rows"]
                self.assertEqual(len(rows), expected)
                self.assertEqual(count_matches(self.connection, "evidence", series_levels=scope), expected)
                self.assertEqual(matching_ids(self.connection, "evidence", series_levels=scope), [r['id'] for r in rows])
        scope = ('silver', 'baseline-1')
        self.assertEqual(count_matches(self.connection, 'Shared', series_levels=scope), 1)
        self.assertEqual(count_matches(self.connection, 'evidence', series_levels=scope,
                                       tiered_range=(300, 300), baseline_range=(0, 0)), 3)
        self.assertEqual(count_matches(self.connection, 'evidence', series_levels=scope,
                                       criterion='contribution_requirements'), 3)
        first = search(self.connection, '', series_levels=scope, limit=2)
        second = search(self.connection, '', series_levels=scope, limit=2, after=first['next_after'])
        third = search(self.connection, '', series_levels=scope, limit=2, after=second['next_after'])
        ids = [r['id'] for page in (first, second, third) for r in page['rows']]
        self.assertEqual(ids, matching_ids(self.connection, 'evidence', series_levels=scope))
        self.assertEqual(len(set(ids)), 6)  # Shared Metal criteria appear once.
        self.assertFalse(third['has_more'])

    def test_independent_series_scope_preserves_uncatalogued_criteria_and_project_blanks(self):
        rows = search(self.connection, '', project_id=1, series_levels=('all', 'all'))['rows']
        self.assertIn('OSPS-XX-99.99', [r['criterion'] for r in rows])
        self.assertEqual(len(rows), 3)
        scope = ('silver', 'baseline-1')
        rows = search(self.connection, '', project_id=2, include_empty=True, series_levels=scope)['rows']
        self.assertEqual(len(rows), 3)
        self.assertIn('', [r['text'] for r in rows])
        self.assertEqual(count_matches(self.connection, '', project_id=2, include_empty=True, series_levels=scope), 3)
        self.assertEqual(search(self.connection, '', project_id=2, series_levels=('none', 'none'))['rows'], [])
        options = load_criterion_options(self.database, load_criteria()[0])
        self.assertTrue(suggest_criteria(options, 'OSPS-XX-99.99', series_levels=('none', 'all'))['criteria'])
        self.assertFalse(suggest_criteria(options, 'OSPS-XX-99.99', series_levels=scope)['criteria'])
        self.assertEqual(len(suggest_criteria(options, 'contribution', series_levels=scope)['criteria']), 1)

    def test_independent_series_scope_normalization_validation_and_count_cache(self):
        self.assertEqual(parse_track_filters('metal_level=silver')['series_levels'], ('silver', 'all'))
        self.assertEqual(parse_track_filters('baseline_level=none')['series_levels'], ('all', 'none'))
        cases = [('metal_level=silver&baseline_level=baseline-1', 6),
                 ('metal_level=gold&baseline_level=all', 4),
                 ('metal_level=none&baseline_level=none', 0),
                 ('metal_level=all&baseline_level=all', 7)]
        for scope, expected in cases:
            self.assertEqual(self.app.count_response('q=evidence&' + scope)['total'], expected)
        self.assertEqual(len(self.app.count_cache), len(cases))
        for scope, expected in cases:
            self.assertEqual(self.app.count_response('q=evidence&' + scope)['total'], expected)
        self.assertEqual(len(self.app.count_cache), len(cases))
        for scope in (('silver',), ('silver', 'gold'), ['all', 'all'], ('all', None)):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                count_matches(self.connection, 'evidence', series_levels=scope)

    def test_multiple_levels_union_deduplicates_shared_criteria_and_paginates(self):
        keys = ("description_good", "achieve_passing", "achieve_silver",
                "OSPS-AC-01.01", "OSPS-AC-04.01", "OSPS-AC-04.02")
        insert_project(self.connection, {"id": 5, "name": "Five",
                                        **{key + "_justification": "Level evidence" for key in keys}})
        self.connection.execute("INSERT INTO substrings(substrings) VALUES ('rebuild')")
        scope = ('passing,gold', 'baseline-1,baseline-3')
        expected = set()
        for level in ('passing', 'gold', 'baseline-1', 'baseline-3'):
            expected.update(matching_ids(self.connection, 'evidence', level=level))
        actual = matching_ids(self.connection, 'evidence', series_levels=scope)
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), 10)
        self.assertEqual(count_matches(self.connection, 'evidence', series_levels=scope), len(actual))
        pages, after = [], 0
        while True:
            page = search(self.connection, 'evidence', series_levels=scope, limit=3, after=after)
            pages.extend(row['id'] for row in page['rows'])
            if not page['has_more']:
                break
            after = page['next_after']
        self.assertEqual(pages, actual)
        rows = search(self.connection, '', project_id=5, series_levels=scope)['rows']
        self.assertEqual({row['criterion'] for row in rows},
                         {'description_good', 'achieve_silver', 'OSPS-AC-01.01', 'OSPS-AC-04.02'})
        self.assertEqual(count_matches(self.connection, '', project_id=5, series_levels=scope), 4)
        self.assertEqual(count_matches(self.connection, 'Shared', series_levels=('passing,silver', 'none')), 1)

    def test_multiple_levels_normalize_order_for_count_cache_and_reject_invalid_lists(self):
        query = 'metal_level=gold,passing&baseline_level=baseline-3,baseline-1'
        self.assertEqual(parse_track_filters(query)['series_levels'], ('passing,gold', 'baseline-1,baseline-3'))
        self.assertEqual(self.app.count_response('q=evidence&' + query)['total'], 6)
        canonical = 'metal_level=passing,gold&baseline_level=baseline-1,baseline-3'
        self.assertEqual(self.app.count_response('q=evidence&' + canonical)['total'], 6)
        self.assertEqual(len(self.app.count_cache), 1)
        for scope in (('passing,all', 'none'), ('gold,none', 'all'), ('silver,silver', 'all'),
                      ('passing,', 'all'), ('all', 'baseline-1,gold'), ('all', 'baseline-1,,baseline-2')):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                count_matches(self.connection, 'evidence', series_levels=scope)

    def test_progress_participation_are_independent_and_preserve_recorded_levels(self):
        self.assertEqual(count_matches(self.connection, "", baseline_answered=True), 5)
        self.assertEqual(count_matches(self.connection, "", baseline_range=(299, 300)), 2)
        self.assertEqual(count_matches(self.connection, "", baseline_range=(0, 1), baseline_answered=True), 3)
        self.assertEqual(count_matches(self.connection, "", tiered_range=(299, 300), baseline_range=(299, 300)), 0)
        self.assertEqual(count_matches(self.connection, "", track="metal", baseline_answered=True), 2)
        self.assertEqual(count_matches(self.connection, "", baseline_range=(0, 300)), 6)
        result = search(self.connection, "", project_id=1)
        progress = result["project"]["progress"]
        self.assertEqual(progress["metal"]["tiered_percentage"], 300)
        self.assertEqual(progress["baseline"]["tiered_percentage"], 0)
        self.assertEqual(progress["baseline"]["level_2_percentage"], 100)
        self.assertIs(progress["baseline"]["has_answered"], True)

    def test_project_browse_scope_and_empty_answers(self):
        rows = search(self.connection, "", project_id=2, include_empty=True, track="baseline")["rows"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(count_matches(self.connection, "", project_id=2, include_empty=True, track="baseline"), 2)
        self.assertEqual(search(self.connection, "", project_id=2, baseline_range=(0, 1))["rows"], [])
        self.assertEqual(search(self.connection, "", project_id=3, baseline_answered=True)["rows"], [])
        self.assertEqual(count_matches(self.connection, "", project_id=1, include_empty=True, level="silver"), 1)

    def test_exact_baseline_progress_excludes_adjacent_values_and_unknowns(self):
        self.connection.execute("UPDATE baseline_progress SET tiered_percentage=299 WHERE project_id=1")
        for bounds, expected in [((0, 0), [3]), ((299, 299), [1]), ((300, 300), [2])]:
            with self.subTest(bounds=bounds):
                rows = search(self.connection, "", baseline_range=bounds)["rows"]
                self.assertEqual(sorted({row["project_id"] for row in rows}), expected)
                self.assertEqual(count_matches(self.connection, "", baseline_range=bounds), len(rows))
                self.assertEqual([p["id"] for p in project_search(self.connection, (), baseline_range=bounds)["projects"]], expected)

    def test_no_baseline_answers_and_filter_only_projects(self):
        self.assertEqual(count_matches(self.connection, "", baseline_answered=False), 2)
        self.assertEqual(count_matches(self.connection, "evidence"), 7)
        self.assertEqual(project_count(self.connection, (), baseline_answered=False), 2)
        first = project_search(self.connection, (), baseline_answered=False, limit=1)
        second = project_search(self.connection, (), baseline_answered=False, limit=1, after=first["next_after"])
        self.assertEqual([first["projects"][0]["id"], second["projects"][0]["id"]], [3, 4])
        self.assertEqual(first["projects"][0]["evidence"], [])
        gold = project_search(self.connection, (), tiered_range=(300, 300), baseline_answered=False)
        self.assertEqual([p["id"] for p in gold["projects"]], [3])
        self.assertEqual(self.app.count_response("q=evidence")["total"], 7)
        self.assertEqual(self.app.count_response("q=evidence&baseline_answered=0")["total"], 2)
        self.assertEqual(self.app.count_response("q=evidence&baseline_answered=1")["total"], 5)
        self.assertEqual(len(self.app.count_cache), 3)
        for value, expected in [(None, None), ("0", False), ("1", True)]:
            query = "" if value is None else "baseline_answered=" + value
            self.assertIs(parse_track_filters(query)["baseline_answered"], expected)

    def test_cross_track_conditions_and_filter_cache_separation(self):
        conditions = (("contribution_requirements", "Met", ""), ("OSPS-AC-01.01", "Met", ""))
        result = project_search(self.connection, conditions, baseline_range=(299, 300))
        self.assertEqual([row["id"] for row in result["projects"]], [2])
        self.assertEqual([e["track"] for e in result["projects"][0]["evidence"]], ["metal", "baseline"])
        self.assertEqual(project_count(self.connection, conditions, tiered_range=(299, 300)), 0)
        query = urlencode({"conditions": json.dumps([{"criterion": c, "status": s} for c, s, _ in conditions])})
        self.assertEqual(self.app.project_count_response(query + "&baseline_gteq=299&baseline_lteq=300")["total"], 1)
        self.assertEqual(self.app.project_count_response(query + "&baseline_gteq=0&baseline_lteq=1")["total"], 0)
        self.assertEqual(self.app.count_response("q=evidence&track=metal")["total"], 3)
        self.assertEqual(self.app.count_response("q=evidence&track=baseline")["total"], 4)
        self.assertEqual(self.app.count_response("q=evidence&track=baseline&baseline_answered=1")["total"], 3)
        self.assertEqual(self.app.count_response("q=evidence&level=baseline-1")["total"], 3)
        self.assertEqual(len(self.app.count_cache), 6)

    def test_picker_scope_and_shared_metadata(self):
        options = load_criterion_options(self.database, load_criteria()[0])
        shared = suggest_criteria(options, "contribution_requirements", track="metal", level="silver")["criteria"]
        self.assertEqual(shared[0]["levels"], ["passing", "silver"])
        self.assertEqual(suggest_criteria(options, "contribution", track="baseline")["criteria"], [])
        uncatalogued = suggest_criteria(options, "OSPS-XX-99.99", track="baseline")["criteria"]
        self.assertEqual(uncatalogued[0]["track"], "baseline")
        self.assertEqual(suggest_criteria(options, "OSPS-XX-99.99", level="baseline-1")["criteria"], [])

    def test_both_http_adapters_and_invalid_scope(self):
        server = SearchServer(self.database, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        conditions = urlencode({"conditions": json.dumps([{"criterion": "contribution_requirements", "status": "Met"}])})
        valid = [("/api/search", ""), ("/api/count", ""),
                 ("/api/search", "q=&track=all&after=2"),
                 ("/api/count", "metal_level=all&baseline_level=all"),
                 ("/api/project-search", "conditions=[]&gteq=300&lteq=300&baseline_answered=0"),
                 ("/api/project-count", "conditions=[]&baseline_answered=0"),
                 ("/api/count", "baseline_answered=0"),
                 ("/api/search", "gteq=300&lteq=300"),
                 ("/api/count", "baseline_gteq=300&baseline_lteq=300"),
                 ("/api/project-count", "conditions=[]&baseline_gteq=0&baseline_lteq=0"),
                 ("/api/search", "baseline_answered=0"),
                 ("/api/criteria", "q=osps_ac_01_01&track=baseline"),
                 ("/api/project-search", conditions + "&baseline_gteq=299&baseline_lteq=300"),
                 ("/api/project-count", conditions + "&baseline_answered=1"),
                 ("/api/search", "track=baseline&baseline_answered=1"),
                 ("/api/count", "project=2&include_empty=1&level=baseline-1"),
                 ("/api/criteria", "q=contribution&track=metal&level=silver"),
                 ("/api/search", "metal_level=silver&baseline_level=baseline-1"),
                 ("/api/search", "metal_level=passing,gold&baseline_level=baseline-1,baseline-3"),
                 ("/api/count", "metal_level=passing,gold&baseline_level=baseline-1,baseline-3"),
                 ("/api/criteria", "q=contribution&metal_level=passing,silver&baseline_level=none"),
                 ("/api/search", "metal_level=none&baseline_level=none"),
                 ("/api/count", "metal_level=gold&baseline_level=all"),
                 ("/api/search", "project=2&include_empty=1&metal_level=silver&baseline_level=baseline-1"),
                 ("/api/count", "project=2&include_empty=1&metal_level=silver&baseline_level=baseline-1"),
                 ("/api/criteria", "q=osps&metal_level=none&baseline_level=baseline-1"),
                 ("/api/search", "q=evidence&track=all&metal_level=all&baseline_level=all")]
        for path, query in valid:
            with self.subTest(path=path):
                with urlopen(base + path + "?" + query) as response:
                    local = json.load(response)
                hosted = self.app.routes[path](query)
                for key in ("query_ms", "count_ms"):
                    local.pop(key, None)
                    hosted.pop(key, None)
                self.assertEqual(local, hosted)
        for query in ["track=unknown", "track=metal&level=baseline-1", "track=baseline&track=metal",
                      "level=unknown", "level=", "baseline_gteq=1", "baseline_gteq=300&baseline_lteq=299",
                      "baseline_answered=true", "baseline_answered=1&baseline_answered=0",
                      "metal_level=baseline-1", "baseline_level=gold", "metal_level=", "baseline_level=unknown",
                      "metal_level=all&metal_level=none", "baseline_level=all&baseline_level=none",
                      "track=metal&metal_level=all", "level=gold&baseline_level=all",
                      "metal_level=all,gold", "metal_level=passing,passing", "baseline_level=baseline-1,",
                      "baseline_level=none,baseline-2"]:
            for path in ("/api/search", "/api/count"):
                with self.subTest(query=query, path=path):
                    with self.assertRaises(HTTPError) as context:
                        urlopen(base + path + "?q=evidence&" + query)
                    self.assertEqual(context.exception.code, 400)
                    status, _, _ = self.app.safe_dispatch({"PATH_INFO": path, "QUERY_STRING": "q=evidence&" + query})
                    self.assertEqual(status, 400)

    def test_migration_idempotence_and_rollback(self):
        snapshot = Path(self.directory.name) / "projects.json"
        snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in RECORDS) + "\n]\n")
        index_tracks(self.database, snapshot)
        before = list(self.connection.execute("SELECT * FROM baseline_progress ORDER BY project_id"))
        index_tracks(self.database, snapshot)
        self.assertEqual(list(self.connection.execute("SELECT * FROM baseline_progress ORDER BY project_id")), before)
        for records in [[{"id": 99}], [RECORDS[0], RECORDS[0]], [dict(RECORDS[0], baseline_tiered_percentage=999)]]:
            snapshot.write_text("[\n" + ",\n".join(json.dumps(record) for record in records) + "\n]\n")
            with self.assertRaises(ValueError):
                index_tracks(self.database, snapshot)
            self.assertEqual(list(self.connection.execute("SELECT * FROM baseline_progress ORDER BY project_id")), before)
        self.connection.execute("DROP TABLE baseline_progress")
        self.connection.commit()
        with self.assertRaises(ValueError):
            index_tracks(self.database, snapshot)
        self.assertIsNone(self.connection.execute("SELECT name FROM sqlite_master WHERE name='baseline_progress'").fetchone())


if __name__ == "__main__":
    unittest.main()
