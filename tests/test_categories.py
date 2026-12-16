"""Relational categories constrain every response path without changing responses."""

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_index import insert_project
from criterion_catalog import CATALOG, category_options, index_catalog, parse_category_filter, validate_catalog
from default_counts import refresh_default_counts
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, count_summary, matching_ids, search
from serve import SearchServer
from service import SearchApplication


class CategoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "search.sqlite"
        self.connection = sqlite3.connect(self.database)
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript(SCHEMA)
        for project in range(1, 5):
            insert_project(self.connection, {
                "id": project, "name": f"Project {project}",
                "description_good_status": "Met", "description_good_justification": "Metal evidence",
                "OSPS-AC-01.01_status": "Met", "OSPS-AC-01.01_justification": "Alias evidence",
                "osps_ac_02_01_status": "Met", "osps_ac_02_01_justification": "",
                "osps_do_01_01_status": "Met", "osps_do_01_01_justification": "Documentation evidence",
                "uncatalogued_justification": "Other evidence",
            })
        self.connection.executescript(INDEX_SCHEMA)
        self.connection.commit()
        self.app = SearchApplication(self.database)
        self.metal_category = self.connection.execute(
            "SELECT category FROM catalog_levels WHERE criterion_id='description_good' LIMIT 1").fetchone()[0]

    def test_relational_definitions_preserve_catalog_and_aliases(self):
        catalog = json.loads(CATALOG.read_text())["criteria"]
        self.assertEqual(self.connection.execute("SELECT count(*) FROM catalog_levels").fetchone()[0], len(catalog))
        first = catalog[0]
        row = self.connection.execute("SELECT * FROM catalog_levels WHERE criterion_id=? AND level=?",
                                      (first["criterion_id"], first["level"])).fetchone()
        for field in ("description", "details", "category", "requirement", "status_field", "justification_field"):
            self.assertEqual(row[field], first[field])
        alias = self.connection.execute("SELECT criterion_id FROM catalog_aliases WHERE alias='OSPS-AC-01.01'").fetchone()[0]
        self.assertEqual(alias, 'osps_ac_01_01')
        self.assertEqual(self.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
        options = category_options(self.connection)["categories"]
        self.assertIn({"id": "baseline:Access Control", "label": "Access Control", "track": "baseline"}, options)
        self.assertIn({"id": f"metal:{self.metal_category}", "label": self.metal_category, "track": "metal"}, options)

    def test_categories_intersect_scopes_criteria_and_project_paths(self):
        for project, expected in ((None, 8), ((1, 2), 4), (1, 2)):
            filters = {"category": "Access Control", "project_id": project, "include_empty": True}
            rows = search(self.connection, "", **filters)["rows"]
            self.assertEqual(len(rows), expected)
            self.assertEqual({row['criterion'] for row in rows}, {'OSPS-AC-01.01', 'osps_ac_02_01'})
            self.assertEqual(count_summary(self.connection, "", **filters)["total"], expected)
            self.assertEqual(count_matches(self.connection, "", **filters), expected)
            self.assertEqual(search(self.connection, "", track="metal", **filters)["rows"], [])
            self.assertEqual(len(search(self.connection, "", criterion='OSPS-AC-01.01', **filters)["rows"]), expected // 2)
        self.assertEqual(count_matches(self.connection, "evidence", category=(self.metal_category, "Access Control")), 8)
        self.assertEqual(count_matches(self.connection, "", category="unknown"), 0)
        self.assertEqual(count_matches(self.connection, "", project_id=1, category="unknown"), 0)
        self.assertEqual(count_matches(self.connection, "", category="Access Control", series_levels=('none', 'baseline-1')), 4)
        ids = matching_ids(self.connection, "evidence", category="Access Control")
        self.assertEqual(len(ids), 4)
        self.assertEqual(len(set(ids)), 4)

    def test_shared_category_labels_are_scoped_by_series(self):
        insert_project(self.connection, {
            "id": 5, "name": "Quality",
            "test_justification": "Metal quality evidence",
            "osps_qa_01_01_justification": "Baseline quality evidence",
        })
        refresh_default_counts(self.connection)
        self.connection.commit()
        for project in (None, 5):
            for category, expected in (("metal:Quality", {"test"}),
                                       ("baseline:Quality", {"osps_qa_01_01"}),
                                       ("Quality", {"test", "osps_qa_01_01"}),
                                       (("metal:Quality", "baseline:Quality"), {"test", "osps_qa_01_01"})):
                with self.subTest(project=project, category=category):
                    rows = search(self.connection, "", category=category, project_id=project)["rows"]
                    self.assertEqual({row["criterion"] for row in rows}, expected)
                    self.assertEqual(count_summary(self.connection, "", category=category, project_id=project)["total"], len(expected))
        self.assertEqual(search(self.connection, "", category="metal:Quality", track="baseline")["rows"], [])

    def test_counts_pagination_cache_and_suggestions(self):
        query = urlencode({"category": "Access Control", "include_empty": 1})
        self.assertEqual(self.app.count_response(query)["total"], 8)
        self.assertEqual(self.app.count_response("")["total"], 16)
        # The unfiltered total is pinned separately; only the category uses LRU space.
        self.assertEqual(len(self.app.count_cache), 1)
        self.assertEqual(self.app.count_response(query)["projects_total"], 4)
        pairs, after = [], 0
        while True:
            page = search(self.connection, "", category="Access Control", include_empty=True, limit=3, after=after)
            pairs.extend((row['project_id'], row['criterion']) for row in page['rows'])
            if not page['has_more']:
                break
            after = page['next_after']
        self.assertEqual(len(pairs), 8)
        self.assertEqual(len(set(pairs)), 8)
        matching = self.app.criteria_response(urlencode({'q': 'osps', 'category': 'Access Control'}))['criteria']
        self.assertEqual({row['id'] for row in matching}, {'OSPS-AC-01.01', 'osps_ac_02_01'})
        self.assertEqual(self.app.criteria_response(urlencode({'q': 'osps', 'category': self.metal_category}))['criteria'], [])

    def test_http_adapters_agree_and_project_matching_rejects_category(self):
        server = SearchServer(self.database, 0)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        def stop():
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
        self.addCleanup(stop)
        query = urlencode({'category': ['Access Control', self.metal_category], 'include_empty': 1}, doseq=True)
        for path, params in (('/api/search', query), ('/api/count', query), ('/api/categories', ''),
                             ('/api/criteria', query + '&q=osps')):
            with urlopen(f'http://127.0.0.1:{server.server_port}{path}?{params}', timeout=5) as response:
                local = json.load(response)
            hosted = self.app.routes[path](params)
            for result in (local, hosted):
                result.pop('query_ms', None)
                result.pop('count_ms', None)
            self.assertEqual(local, hosted)
        for path in ('/api/project-search', '/api/project-count'):
            with self.assertRaises(ValueError):
                self.app.routes[path]('category=Access+Control')

    def test_stale_catalog_is_detected(self):
        validate_catalog(self.connection)
        self.connection.execute("UPDATE catalog_metadata SET value='stale'")
        self.connection.commit()
        with self.assertRaisesRegex(ValueError, "stale"):
            validate_catalog(self.connection)
        with self.assertRaisesRegex(ValueError, "stale"):
            SearchApplication(self.database)

    def test_validation_and_duplicate_normalization(self):
        self.assertEqual(parse_category_filter(''), None)
        self.assertEqual(parse_category_filter('category=Access+Control&category=Access+Control'), 'Access Control')
        self.assertEqual(parse_category_filter('category=A&category=B'), ('A', 'B'))
        for query in ('category=', 'category=%00', 'category=' + 'x' * 201):
            for path in ('/api/search', '/api/count', '/api/criteria'):
                with self.subTest(path=path, query=query), self.assertRaises(ValueError):
                    self.app.routes[path](query)
        for category in ((), 4, (None,)):
            with self.assertRaises(ValueError):
                search(self.connection, '', category=category)

    def test_catalog_upgrade_is_transactional_and_preserves_responses(self):
        self.connection.close()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            original = connection.execute('SELECT * FROM justifications').fetchall()
            # Simulate a legacy index created before catalog and scoring tables existed.
            connection.execute('DROP TABLE response_points')
            for table in ('catalog_metadata', 'catalog_levels', 'catalog_aliases', 'catalog_criteria', 'catalog_categories'):
                connection.execute(f'DROP TABLE {table}')
        bad = Path(self.directory.name) / 'bad.json'
        bad.write_text(json.dumps({'criteria': [{'criterion_id': 'broken'}]}))
        with self.assertRaises(KeyError):
            index_catalog(self.database, bad)
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'catalog_%'").fetchall(), [])
        index_catalog(self.database)
        index_catalog(self.database)
        with self.assertRaises(KeyError):
            index_catalog(self.database, bad)
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute('SELECT * FROM justifications').fetchall(), original)
            self.assertGreater(connection.execute('SELECT count(*) FROM catalog_levels').fetchone()[0], 0)
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])
