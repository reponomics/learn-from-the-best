import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from criterion_text import criterion_search_key


class CriterionAliasTests(unittest.TestCase):
    def test_catalog_baseline_aliases_have_one_search_key(self):
        catalog = Path(__file__).resolve().parents[1] / "catalog/criteria.json"
        criteria = json.loads(catalog.read_text())["criteria"]
        for criterion in criteria:
            if not criterion["criterion_id"].startswith("osps_"):
                continue
            expected = criterion_search_key(criterion["criterion_id"])
            for alias in criterion["aliases"]:
                with self.subTest(alias=alias):
                    self.assertEqual(criterion_search_key(alias), expected)

    def test_partial_and_retired_identifiers(self):
        for display, internal in [("OSPS-", "osps_"), ("OSPS-AC-", "osps_ac_"),
                                  ("OSPS-AC-01.", "osps_ac_01_"),
                                  (" OSPS-BR-01.02 ", "osps_br_01_02")]:
            with self.subTest(display=display):
                self.assertEqual(criterion_search_key(display), internal)
        self.assertTrue(criterion_search_key("OSPS-AC-01.01").startswith(criterion_search_key("osps_ac_01")))

    def test_non_baseline_identifier_and_prose_punctuation_preserved(self):
        self.assertEqual(criterion_search_key(" Dynamic_Analysis "), "dynamic_analysis")
        self.assertEqual(criterion_search_key("TLS 1.2"), "tls 1.2")
        self.assertEqual(criterion_search_key("code-review"), "code-review")


if __name__ == "__main__":
    unittest.main()
