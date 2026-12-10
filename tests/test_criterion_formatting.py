import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from criterion_text import load_criteria, reference_html, reference_url


class CriterionFormattingTests(unittest.TestCase):
    def test_links_keep_labels_and_resolve_upstream_cross_references(self):
        source = '<a href="https://example.org/tool?q=a&amp;b=c">Tool</a> and <a href="#test_policy">policy</a>'
        rendered = reference_html(source)
        self.assertEqual(rendered, '<a href="https://example.org/tool?q=a&amp;b=c" target="_blank" rel="noopener noreferrer">Tool</a> and '
                         '<a href="https://www.bestpractices.dev/en/criteria?details=true#test_policy" target="_blank" rel="noopener noreferrer">policy</a>')
        self.assertNotIn('(https://', rendered)

    def test_preserves_reference_structure_without_copying_source_attributes(self):
        source = '<p class="upstream">Use <tt>make test</tt>, <i>often</i>, <b>always</b>.</p><ol><li>First<br/>line</li></ol>'
        self.assertEqual(reference_html(source), '<p>Use <code>make test</code>, <em>often</em>, '
                         '<strong>always</strong>.</p><ol><li>First<br>line</li></ol>')

    def test_rejects_active_links_attributes_elements_and_hidden_content(self):
        source = ('<a href="javascript:alert(1)" onclick="evil()">Unsafe link</a>'
                  '<a href="https://example.org/&quot; onclick=&quot;evil()">Safe label</a>'
                  '<img src=x onerror="evil()"><svg onload="evil()"><text>Visible</text></svg>'
                  '<script>alert(1)</script><style>body{display:none}</style>'
                  '<iframe>hidden <strong>content</strong></iframe>'
                  '<p style="color:red" id="override">&lt;img src=x onerror=evil()&gt;</p>')
        result = reference_html(source)
        self.assertEqual(result, '<a>Unsafe link</a><a href="https://example.org/&quot; onclick=&quot;evil()" target="_blank" rel="noopener noreferrer">Safe label</a>'
                         'Visible<p>&lt;img src=x onerror=evil()&gt;</p>')
        for value in ('javascript:alert(1)', 'data:text/html,test', 'java\nscript:alert(1)', 'https://[bad', '', None):
            with self.subTest(value=value):
                self.assertIsNone(reference_url(value))

    def test_unclosed_hidden_content_is_not_emitted_and_null_is_empty(self):
        self.assertEqual(reference_html('before<template>hidden<script>also hidden</script>'), 'before')
        self.assertEqual(reference_html(None), '')
        self.assertEqual(reference_html('<custom>text</custom>'), 'text')

    def test_catalog_exposes_formatted_fields_and_retains_plain_text_for_consumers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'criteria.json').write_text(json.dumps({'criteria': [{
                'criterion_id': 'test', 'aliases': ['TEST'], 'level': 'passing',
                'description': 'Read <a href="https://example.org">the docs</a>.',
                'details': '<ul><li>Run <tt>make test</tt>.</li></ul>',
                'requirement': 'SHOULD', 'na_allowed': True, 'na_justification_required': False,
                'met_justification_required': True, 'met_url_required': False,
            }]}))
            (root / 'source.json').write_text('{}')
            criteria, _ = load_criteria(root)
        self.assertEqual(criteria['test'], criteria['TEST'])
        variant = criteria['test'][0]
        self.assertEqual(variant['description'], 'Read the docs (https://example.org).')
        self.assertEqual(variant['description_html'], 'Read <a href="https://example.org" target="_blank" rel="noopener noreferrer">the docs</a>.')
        self.assertEqual(variant['details_html'], '<ul><li>Run <code>make test</code>.</li></ul>')
        self.assertEqual(variant['requirement'], 'SHOULD')
        self.assertIs(variant['na_allowed'], True)
        self.assertIs(variant['na_justification_required'], False)
        self.assertIs(variant['met_justification_required'], True)
        self.assertIs(variant['met_url_required'], False)


if __name__ == '__main__':
    unittest.main()
