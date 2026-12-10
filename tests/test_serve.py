import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from search_core import SCHEMA
from search_requests import load_criterion_options, parse_search, suggest_criteria


class FilterRequestTests(unittest.TestCase):
    def test_exact_criterion_and_prefix_precede_description_matches(self):
        keys = [*[f"other_{i}" for i in range(10)], "build_common_tools", "build"]
        options = [{"id": key, "description": "Build wording", "search_text": key + " build wording"}
                   for key in keys]
        result = suggest_criteria(options, "BUILD")
        self.assertEqual([row["id"] for row in result["criteria"][:2]], ["build", "build_common_tools"])
        self.assertTrue(result["has_more"])

    def test_filter_and_empty_query_contract(self):
        self.assertEqual(parse_search('q=security&criterion=test&after=12'), ('security', 12, 'test'))
        self.assertEqual(parse_search('criterion=test'), ('', 0, 'test'))
        self.assertEqual(parse_search('q=security'), ('security', 0, None))
        for query in ['', 'q=', 'q=&track=all', 'q=&after=12']:
            self.assertEqual(parse_search(query), ('', 12 if 'after' in query else 0, None))
        for params in [{'q': 'ab', 'criterion': 'test'}, {'criterion': 'x' * 101},
                       {'criterion': 'bad\x00key'}, {'q': 'bad\x00query'},
                       {'q': 'security', 'after': '-1'}]:
            with self.subTest(params=params):
                with self.assertRaises(ValueError):
                    parse_search(urlencode(params))

    def test_picker_only_includes_snapshot_keys_and_caps_results(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'search.sqlite'
            connection = sqlite3.connect(database)
            connection.executescript(SCHEMA)
            keys = ['OSPS-AC-01.01', 'retired_key', *[f'key_{i}' for i in range(10)]]
            connection.executemany("""INSERT INTO justifications
                (project_id,criterion,status,text,search_text) VALUES (1,?,'Met','text','text')""",
                [(key,) for key in keys])
            connection.commit()
            connection.close()
            catalog = {
                'OSPS-AC-01.01': [{'description': 'Require multifactor authentication'}],
                'osps_ac_01_01': [{'description': 'Require multifactor authentication'}],
                'key_1': [{'description': 'Original wording'}, {'description': 'Reproducible builds'}],
            }
            options = load_criterion_options(database, catalog)
        self.assertEqual([r['id'] for r in suggest_criteria(options, 'AUTHENTICATION')['criteria']], ['OSPS-AC-01.01'])
        for spelling in ['osps_ac_01_01', 'OSPS-AC-01.01', 'OsPs_Ac_01']:
            self.assertEqual([r['id'] for r in suggest_criteria(options, spelling)['criteria']], ['OSPS-AC-01.01'])
        self.assertEqual(suggest_criteria(options, 'osps_ac_01_01', track='metal')['criteria'], [])
        self.assertEqual([r['id'] for r in suggest_criteria(options, 'reproducible')['criteria']], ['key_1'])
        self.assertEqual(suggest_criteria(options, ''), {'criteria': [], 'has_more': False})
        results = suggest_criteria(options, 'key')
        self.assertEqual(len(results['criteria']), 8)
        self.assertTrue(results['has_more'])
        self.assertEqual(suggest_criteria(options, 'retired')['criteria'][0]['id'], 'retired_key')
