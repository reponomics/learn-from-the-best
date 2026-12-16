"""Measure warm local track queries; correctness is checked by the test suite."""

import argparse
import json
import time
from contextlib import closing
from pathlib import Path
from typing import TypedDict

from benchmark_projects import timing_summary
from search_core import connect_database, count_summary, search


class TrackCase(TypedDict):
    name: str
    query: str
    filters: dict[str, str | tuple[int, int] | tuple[str, str] | bool]


CASES: list[TrackCase] = [
    {"name": "unchecked_gold", "query": "", "filters": {"include_empty": True, "series_levels": ("passing,silver", "all")}},
    {"name": "unchecked_passing", "query": "", "filters": {"include_empty": True, "series_levels": ("silver,gold", "all")}},
    {"name": "unchecked_silver", "query": "", "filters": {"include_empty": True, "series_levels": ("passing,gold", "all")}},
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


def measure_case(connection, case, rounds):
    query, filters = case["query"], case["filters"]
    # Exercise both operations before measuring the reused connection.
    search(connection, query, **filters)
    matching = count_summary(connection, query, **filters)
    pages, counts = [], []
    for _ in range(rounds):
        started = time.perf_counter()
        search(connection, query, **filters)
        pages.append((time.perf_counter() - started) * 1000)
        started = time.perf_counter()
        count_summary(connection, query, **filters)
        counts.append((time.perf_counter() - started) * 1000)
    return {**case, "matching_responses": matching["total"], "matching_projects": matching["projects_total"],
            "first_page": timing_summary(pages), "exact_count": timing_summary(counts)}


def benchmark(database, output, rounds):
    if rounds < 1:
        raise ValueError("Run at least one measurement round.")
    with closing(connect_database(database)) as connection:
        cases = [measure_case(connection, case, rounds) for case in CASES]
    report = {"rounds": rounds,
              "method": "Warm connection after one unmeasured search and count per case, no service count cache. Correctness is checked separately by the integration test suite. Nearest-rank p95. Local timings are not hosted capacity measurements.",
              "cases": cases}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    benchmark(args.database, args.output, args.rounds)
