import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from search_core import INDEX_SCHEMA, SCHEMA, count_matches, matching_ids, search


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        self.connection.execute("INSERT INTO projects VALUES (1, 'Example', 'https://example.org')")
        self.texts = [
            'Security 100% foo_bar C++ [abc] *literal? "quoted" \\path\nnext',
            'security 100x fooXbar [abx] ordinary',
            'Straße ÉCOLE école e\u0301cole 中文测试',
            'literal SQL OR 1=1; --',
        ]
        self.connection.executemany("""INSERT INTO justifications
            (project_id, criterion, status, text, search_text) VALUES (1,'test','Met',?,?)""",
            [(value, value.casefold()) for value in self.texts])
        self.connection.executescript(INDEX_SCHEMA)

    def tearDown(self):
        self.connection.close()

    def test_complete_results_against_python_literal_oracle(self):
        for query in ['security', '100%', 'foo_', 'C++', '[abc]', '*literal?', '"quoted"',
                      '\\path', '\nnext', 'STRASSE', 'ÉCOLE', 'éco', 'e\u0301co', '中文测试',
                      '*', '?', '[', '_', '%', 's', 'zz', 'nonexistent', 'OR 1=1; --']:
            with self.subTest(query=query):
                expected = [i + 1 for i, text in enumerate(self.texts)
                            if query.casefold() in text.casefold()]
                self.assertEqual(matching_ids(self.connection, query), expected)
                self.assertEqual(matching_ids(self.connection, query, False), expected)

    def test_cursor_is_justification_order(self):
        first = search(self.connection, 'security', limit=1)
        second = search(self.connection, 'security', limit=1, after=first['next_after'])
        self.assertEqual([row['id'] for row in first['rows']], [1])
        self.assertEqual([row['id'] for row in second['rows']], [2])
        self.assertTrue(first['has_more'])
        self.assertFalse(second['has_more'])

    def test_unfiltered_browse_pagination_and_count_agree(self):
        first = search(self.connection, '', limit=3)
        second = search(self.connection, '', limit=3, after=first['next_after'])
        ids = [row['id'] for page in (first, second) for row in page['rows']]
        self.assertEqual(ids, [1, 2, 3, 4])
        self.assertEqual(ids, matching_ids(self.connection, ''))
        self.assertEqual(first['strategy'], 'browse')
        self.assertTrue(first['has_more'])
        self.assertFalse(second['has_more'])
        self.assertEqual(count_matches(self.connection, ''), 4)
        self.assertEqual(count_matches(self.connection, '', distinct_projects=True), 1)
        self.assertEqual(search(self.connection, '', after=second['next_after'])['rows'], [])

    def test_invalid_inputs(self):
        for query, limit, after in [('x\x00x', 30, 0), ('a', 0, 0), ('a', 101, 0), ('a', 30, -1)]:
            with self.subTest(query=query, limit=limit, after=after):
                with self.assertRaises(ValueError):
                    search(self.connection, query, limit, after)

    def test_short_queries_fall_back_to_scan(self):
        self.assertEqual(search(self.connection, 'se')['strategy'], 'scan')
        self.assertEqual(search(self.connection, '[a]')['strategy'], 'scan')
        self.assertEqual(search(self.connection, 'sec')['strategy'], 'trigram')

    def test_filter_combines_exact_criterion_with_literal_query(self):
        self.connection.execute("UPDATE justifications SET criterion='other' WHERE id=2")
        self.assertEqual(matching_ids(self.connection, 'security', criterion='test'), [1])
        self.assertEqual(matching_ids(self.connection, 'security', False, criterion='other'), [2])
        self.assertEqual(count_matches(self.connection, 'security', criterion='test'), 1)
        self.assertEqual(count_matches(self.connection, '100%', criterion='other'), 0)
        self.assertEqual(count_matches(self.connection, 'security', criterion='tes'), 0)
        self.assertEqual(count_matches(self.connection, 'security', criterion="test' OR 1=1 --"), 0)

    def test_criterion_only_browse_and_cursor_count_agree(self):
        self.connection.execute("UPDATE justifications SET criterion='other' WHERE id=2")
        first = search(self.connection, '', limit=2, criterion='test')
        second = search(self.connection, '', limit=2, after=first['next_after'], criterion='test')
        self.assertEqual([row['id'] for row in first['rows']], [1, 3])
        self.assertEqual([row['id'] for row in second['rows']], [4])
        self.assertTrue(first['has_more'])
        self.assertFalse(second['has_more'])
        self.assertEqual(first['criterion'], 'test')
        self.assertEqual(first['strategy'], 'criterion')
        self.assertEqual(count_matches(self.connection, '', criterion='test'), 3)
        self.assertEqual(count_matches(self.connection, '', True, criterion='test'), 1)
        self.assertEqual(matching_ids(self.connection, '', criterion='test'), [1, 3, 4])
        self.assertEqual(search(self.connection, '', criterion='missing')['rows'], [])

    def test_invalid_criterion_rejected(self):
        for criterion in ['', 'x' * 101, 'bad\x00criterion']:
            with self.subTest(criterion=criterion):
                with self.assertRaises(ValueError):
                    search(self.connection, 'security', criterion=criterion)


if __name__ == '__main__':
    unittest.main()
