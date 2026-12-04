"""Independent raw-record expectations for track query integration tests."""

import json
from pathlib import Path
from typing import TypedDict

from build_index import read_snapshot
from retired_criteria import RETIRED_CRITERIA


class TrackCase(TypedDict):
    name: str
    query: str
    filters: dict[str, str | tuple[int, int] | bool]


CASES: list[TrackCase] = [
    {"name": "baseline_all", "query": "", "filters": {"track": "baseline"}},
    {"name": "metal_all", "query": "", "filters": {"track": "metal"}},
    {"name": "baseline_level_1", "query": "", "filters": {"track": "baseline", "level": "baseline-1"}},
    {"name": "baseline_security", "query": "security", "filters": {"track": "baseline"}},
    {"name": "shared_metal_gold", "query": "", "filters": {"track": "metal", "level": "gold", "criterion": "dynamic_analysis"}},
    {"name": "gold_projects_baseline_answers", "query": "", "filters": {"track": "baseline", "tiered_range": (299, 300)}},
    {"name": "baseline_progress_and_participation", "query": "", "filters": {"track": "baseline", "baseline_range": (100, 300), "baseline_answered": True}},
    {"name": "both_progress_filters", "query": "security", "filters": {"tiered_range": (200, 300), "baseline_range": (100, 300)}},
    {"name": "retired_baseline", "query": "", "filters": {"track": "baseline", "criterion": "OSPS-BR-01.02"}},
]


def catalog_metadata():
    catalog = Path(__file__).resolve().parents[1] / "catalog/criteria.json"
    result: dict[str, set[str]] = {}
    positions: dict[str, int] = {}
    for position, item in enumerate(json.loads(catalog.read_text())["criteria"]):
        for key in [item["criterion_id"], *item["aliases"]]:
            result.setdefault(key, set()).add(item["level"])
            positions.setdefault(key, position)
    return result, positions


def raw_in_range(record, field, bounds):
    value = record.get(field)
    return bounds is None or (value is not None and bounds[0] <= value <= bounds[1])


def eligible_project(record, filters):
    if not raw_in_range(record, "tiered_percentage", filters.get("tiered_range")):
        return False
    if not raw_in_range(record, "baseline_tiered_percentage", filters.get("baseline_range")):
        return False
    if filters.get("baseline_answered") is None:
        return True
    answered = any(key.lower().startswith(("osps-", "osps_")) and key.endswith("_status")
                   and str(value) in {"Met", "Unmet", "N/A", "1", "2", "3"}
                   for key, value in record.items())
    return answered == filters["baseline_answered"]


def eligible_answer(key, text, case, levels):
    filters = case["filters"]
    track = "baseline" if key.lower().startswith(("osps-", "osps_")) else "metal"
    return (filters.get("track", "all") in ("all", track)
            and (not filters.get("level") or filters["level"] in levels.get(key, set()))
            and (not filters.get("criterion") or filters["criterion"] == key)
            and case["query"].casefold() in text.casefold())


def ordered_answers(record, positions):
    answers = [(field.removesuffix("_justification"), text) for field, text in record.items()
               if field.endswith("_justification") and isinstance(text, str) and text.strip()
               and field.removesuffix("_justification").lower().replace("-", "_").replace(".", "_")
               not in RETIRED_CRITERIA]
    return sorted(answers, key=lambda answer: (positions.get(answer[0], 10_000), answer[0]))


def collect_oracle(snapshot):
    levels, positions = catalog_metadata()
    expected: dict[str, list[int]] = {case["name"]: [] for case in CASES}
    answer_id = 0
    for record in read_snapshot(snapshot):
        eligible = [case for case in CASES if eligible_project(record, case["filters"])]
        for key, text in ordered_answers(record, positions):
            answer_id += 1
            for case in eligible:
                if eligible_answer(key, text, case, levels):
                    expected[case["name"]].append(answer_id)
    return expected


