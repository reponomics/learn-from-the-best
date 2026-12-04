"""Time a small warm-query matrix for cross-criterion project searches."""

import argparse
import json
import math
import statistics
import time
from contextlib import closing
from pathlib import Path
from typing import NotRequired, TypedDict

from project_query import project_count, project_search
from search_core import connect_database


class BenchmarkCase(TypedDict):
    name: str
    conditions: tuple[tuple[str, str | None, str], ...]
    tiered_range: NotRequired[tuple[int, int]]
    date_filter: NotRequired[tuple[str, str | None, str | None]]


CASES: list[BenchmarkCase] = [
    {"name": "fuzzing_and_reproducible", "conditions": (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", ""))},
    {"name": "ci_without_added_tests", "conditions": (("test_continuous_integration", "Met", ""), ("tests_are_added", "Unmet", ""))},
    {"name": "build_na_with_common_tools", "conditions": (("build", "N/A", ""), ("build_common_tools", "Met", ""))},
    {"name": "multiple_passing_statuses", "conditions": (("test", "Met", ""), ("license_location", "Met", ""), ("repo_public", "Met", ""))},
    {"name": "two_unanswered_baseline", "conditions": (("OSPS-AC-01.01", "?", ""), ("OSPS-AC-02.01", "?", ""))},
    {"name": "contradictory_statuses", "conditions": (("build_reproducible", "Met", ""), ("build_reproducible", "Unmet", ""))},
    {"name": "filtered_fuzzing", "conditions": (("dynamic_analysis", None, "fuzz"), ("build_reproducible", "Met", "")),
     "tiered_range": (200, 300), "date_filter": ("updated_at", "2020-01-01", None)},
    {"name": "status_and_substring", "conditions": (("dynamic_analysis", "Met", "sanitizer"), ("test", "Met", ""))},
]


def query_options(case):
    return {key: case[key] for key in ("tiered_range", "date_filter") if key in case}


def timing_summary(values):
    ordered = sorted(values)
    return {"median_ms": round(statistics.median(values), 3),
            "p95_ms": round(ordered[math.ceil(len(ordered) * .95) - 1], 3)}


def measure_case(connection, case, rounds):
    options = query_options(case)
    # Exercise both operations before collecting warm-connection measurements.
    first = project_search(connection, case["conditions"], **options)
    matching = project_count(connection, case["conditions"], **options)
    pages, counts = [], []
    for _ in range(rounds):
        started = time.perf_counter()
        project_search(connection, case["conditions"], **options)
        pages.append((time.perf_counter() - started) * 1000)
        started = time.perf_counter()
        project_count(connection, case["conditions"], **options)
        counts.append((time.perf_counter() - started) * 1000)
    return {**case, "matching_projects": matching,
            "first_page_projects": len(first["projects"]),
            "first_page_with_evidence": timing_summary(pages), "exact_count": timing_summary(counts)}


def benchmark(database, output, rounds):
    if rounds < 1:
        raise ValueError("Run at least one measurement round.")
    with closing(connect_database(database)) as connection:
        reports = [measure_case(connection, case, rounds) for case in CASES]
        statuses = connection.execute("SELECT count(*) FROM criterion_statuses").fetchone()[0]
    report = {"rounds": rounds, "database_bytes": database.stat().st_size,
              "recorded_status_rows": statuses,
              "method": "Timings use one warm connection after an untimed page and count per case; no service count cache. p95 uses nearest rank. These are local spot checks, not capacity measurements.",
              "cases": reports}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=10)
    args = parser.parse_args()
    benchmark(args.database, args.output, args.rounds)
