import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings import Findings, FindingsUnavailable
from response_groups import resolve_response_group


class ResponseGroupTests(unittest.TestCase):
    def setUp(self):
        self.params = {"response_group": "requirements", "group_level": "silver", "group_remaining": "3",
                       "group_criterion": "access_continuity", "group_generation": "a" * 64}
        self.cohort = {"ranking": [{"criterion": "access_continuity"}, {"criterion": "assurance_case"},
                                   {"criterion": "zero_cases"}],
                       "members": [{"id": 3, "failures": {"access_continuity": "unmet_required"}},
                                   {"id": 9, "failures": {"access_continuity": "met_missing_url", "assurance_case": "unanswered"}},
                                   {"id": 20, "failures": {"assurance_case": "unanswered"}}]}
        self.findings = Mock(spec=Findings)
        self.findings.selected.return_value = ({"snapshot": {"sha256": "snapshot"}}, self.cohort)

    def resolve(self, **changes):
        return resolve_response_group(urlencode(self.params | changes), self.findings, "snapshot")

    def test_resolves_exact_criterion_failures_and_pins_generation_without_reading_text(self):
        self.assertEqual(self.resolve(), (3, 9))
        self.findings.selected.assert_called_once_with({"level": "silver", "mode": "remaining", "value": 3}, "a" * 64)
        self.findings.projects.assert_not_called()
        self.assertEqual(self.resolve(group_criterion="assurance_case"), (9, 20))

    def test_empty_group_is_distinct_from_no_group(self):
        self.assertEqual(self.resolve(group_criterion="zero_cases"), ())
        self.assertIsNone(resolve_response_group("q=review&status=Unmet", self.findings, None))

    def test_rejects_incomplete_duplicate_and_unknown_group_parameters(self):
        full = urlencode(self.params)
        for query in ["group_level=silver", full + "&group_level=gold", full + "&group_extra=1", "response_group="]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                resolve_response_group(query, self.findings, "snapshot")

    def test_rejects_invalid_group_values_and_unknown_criterion(self):
        for change in [{"response_group": "unknown"}, {"group_level": "baseline-1"}, {"group_remaining": "2"},
                       {"group_remaining": "01"}, {"group_generation": "old"}, {"group_criterion": "unknown"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.resolve(**change)

    def test_never_joins_a_finding_to_a_different_or_unidentified_search_snapshot(self):
        for snapshot in [None, {}, "different"]:
            with self.subTest(snapshot=snapshot), self.assertRaisesRegex(FindingsUnavailable, "different data snapshots"):
                resolve_response_group(urlencode(self.params), self.findings, snapshot)


if __name__ == "__main__":
    unittest.main()
