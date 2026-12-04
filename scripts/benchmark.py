"""Reproducible local query experiment; no machine-specific metadata."""

import argparse
import concurrent.futures
import json
import math
import random
import statistics
import time
from datetime import date
from pathlib import Path

from search_core import connect_database, count_matches, result_sql, search

QUERIES = [
    "the", "https", "security", "test", "sanit", "sanitizer", "fuzz",
    "two reviewers", "github.com", "C++", "100%", "_", "[", "a", "zz",
    "qz", "qzxneverpresent9", "SECURITY", "license", "not applicable",
]


def milliseconds(function):
    started = time.perf_counter()
    value = function()
    return (time.perf_counter() - started) * 1000, value


def summary(values):
    ordered = sorted(values)
    return {"median_ms": round(statistics.median(values), 3),
            "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
            "max_ms": round(max(values), 3), "samples": len(values)}


def fresh_connection_queries(database):
    results = {}
    for query in QUERIES:
        connection = connect_database(database)
        try:
            elapsed, _ = milliseconds(lambda c=connection, q=query: search(c, q))
            results[query] = round(elapsed, 3)
        finally:
            connection.close()
    return results


def repeated_queries(connection, repeats, results):
    samples: dict[tuple[str, str], list[float]] = {(query, operation): [] for query in QUERIES for operation in
               ("indexed_page", "scan_page", "count", "distinct_projects")}
    operations = {
        "indexed_page": lambda q: search(connection, q),
        "scan_page": lambda q: search(connection, q, indexed=False),
        "count": lambda q: count_matches(connection, q),
        "distinct_projects": lambda q: count_matches(connection, q, True),
    }
    # Warm every measured operation once, outside the measurement samples.
    for query, operation in samples:
        operations[operation](query)
    schedule = list(samples) * repeats
    random.Random(42).shuffle(schedule)
    for query, operation in schedule:
        elapsed, _ = milliseconds(lambda op=operation, q=query: operations[op](q))
        samples[query, operation].append(elapsed)
    for (query, operation), values in samples.items():
        results[query][operation] = summary(values)


def concurrent_request(database, query, submitted):
    connection = connect_database(database)
    try:
        payload = json.dumps(search(connection, query)).encode()
        return (time.perf_counter() - submitted) * 1000, len(payload)
    finally:
        connection.close()


def concurrency_probe(database):
    queries = [q for q in QUERIES if len(q) >= 3] * 4
    random.Random(43).shuffle(queries)
    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(concurrent_request, database, query, time.perf_counter())
                   for query in queries]
        values = [future.result() for future in futures]
    elapsed = time.perf_counter() - started
    return {"workers": 4, "requests": len(queries), "seconds": round(elapsed, 3),
            "requests_per_second": round(len(queries) / elapsed, 1),
            "queued_request_latency": summary([value[0] for value in values]),
            "max_payload_bytes": max(value[1] for value in values),
            "note": "Finite simultaneous burst, including executor queue, connection and JSON serialization; no HTTP."}


def collect_results(database, repeats):
    # Run before explicit warmups; the OS cache is still uncontrolled after index build.
    fresh = fresh_connection_queries(database)
    connection = connect_database(database)
    try:
        results = {query: {"matches": count_matches(connection, query)} for query in QUERIES}
        repeated_queries(connection, repeats, results)
        for query, result in results.items():
            result["fresh_connection_ms"] = fresh[query]
            result["strategy"] = search(connection, query)["strategy"]
        sql, parameters, _ = result_sql("sanit")
        plan = [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql, [*parameters, 0, 31])]
        return results, plan
    finally:
        connection.close()


def print_results(results):
    print("query | matches | page median/p95 ms | scan median ms | count median ms")
    for query, result in results.items():
        page = result["indexed_page"]
        print(f"{query!r} | {result['matches']} | {page['median_ms']}/{page['p95_ms']} | "
              f"{result['scan_page']['median_ms']} | {result['count']['median_ms']}")


def run(database, output, repeats):
    if repeats < 2:
        raise ValueError("At least two repetitions required")
    results, plan = collect_results(database, repeats)
    build = json.loads(database.with_suffix(".build.json").read_text())
    report = {
        "date": date.today().isoformat(), "repetitions": repeats,
        "method": "Shuffled query/operation order, 30 visible rows + 1 lookahead, ordered by justification ID. Timings include SQLite fetch of full result rows; repeated timings follow one untimed warmup per query/operation and exclude connection/HTTP/JSON. Fresh connection is not cold disk; OS cache uncontrolled. 8 MiB SQLite page cache per connection.",
        "build": {key: build[key] for key in ("projects", "justifications", "load_seconds", "index_seconds", "total_seconds", "database_bytes", "base_database_bytes", "index_increment_bytes", "peak_build_rss_bytes")},
        "query_plan_sanit": plan, "queries": results,
        "concurrency": concurrency_probe(database),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Saved measurements to {output}")
    print_results(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=30)
    arguments = parser.parse_args()
    run(arguments.database, arguments.output, arguments.repeats)
