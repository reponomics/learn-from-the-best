"""Measure a bounded HTTP workload; this is not a sustained capacity test."""

import argparse
import json
import math
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

SCENARIOS = [
    ("common-word", "the", None),
    ("common-url", "https", None),
    ("github", "github.com", None),
    ("tool", "sanitizer", None),
    ("review", "code review", None),
    ("rare-phrase", "two reviewers", None),
    ("absent", "qzxneverpresent9", None),
    ("literal-punctuation", "[test]", None),
    ("applicability", "not applicable", None),
    ("filtered-tool", "sanitizer", "dynamic_analysis"),
    ("filtered-phrase", "timestamps", "build_reproducible"),
    ("criterion-only", "", "build_reproducible"),
]


def fetch(base_url, endpoint, query, criterion):
    params = {"q": query}
    if criterion:
        params["criterion"] = criterion
    started = time.perf_counter()
    record = {"endpoint": endpoint, "status": None, "bytes": 0}
    body = None
    try:
        try:
            response = urlopen(f"{base_url}/api/{endpoint}?{urlencode(params)}", timeout=15)
        except HTTPError as error:
            response = error
        with response:
            content = response.read(2_000_001)
            record.update(status=response.status, bytes=len(content))
            if len(content) > 2_000_000:
                raise ValueError("Response exceeds benchmark size limit")
            body = json.loads(content)
    except (URLError, TimeoutError, OSError, ValueError) as error:
        record["error"] = type(error).__name__
    record["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 3)
    return record, body


def search_details(body, query, criterion):
    rows = body["rows"]
    valid_rows = isinstance(rows, list) and len(rows) <= 30
    literal_matches = all(query.casefold() in row["text"].casefold() for row in rows)
    criterion_matches = all(criterion is None or row["criterion"] == criterion for row in rows)
    if not (valid_rows and literal_matches and criterion_matches):
        raise ValueError("Search result mismatch")
    return {"displayed": len(rows), "server_ms": body.get("query_ms")}


def count_details(body, displayed):
    total = body["total"]
    if type(total) is not int or total < (displayed or 0):
        raise ValueError("Count result mismatch")
    return {"total": total, "server_ms": body.get("count_ms")}


def validate(record, body, query, criterion, displayed=None):
    if record["status"] != 200 or record.get("error"):
        return
    try:
        if not isinstance(body, dict) or body.get("query") != query or body.get("criterion") != criterion:
            raise ValueError("Query echo mismatch")
        if record["endpoint"] == "search":
            record.update(search_details(body, query, criterion))
        else:
            record.update(count_details(body, displayed))
    except (ValueError, KeyError, TypeError, AttributeError):
        record["error"] = "ResponseContractMismatch"


def client_run(base_url, client, rounds):
    records = []
    scenarios = SCENARIOS[client:] + SCENARIOS[:client]
    for iteration in range(rounds):
        for name, query, criterion in scenarios:
            search_record, body = fetch(base_url, "search", query, criterion)
            validate(search_record, body, query, criterion)
            count_record, body = fetch(base_url, "count", query, criterion)
            validate(count_record, body, query, criterion, search_record.get("displayed"))
            for record in (search_record, count_record):
                record.update(client=client, iteration=iteration + 1, scenario=name)
                records.append(record)
    return records


def percentile(values, fraction):
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


def summarize(records, duration):
    good = [row for row in records if row["status"] == 200 and not row.get("error")]
    rejected = [row for row in records if row["status"] in (429, 503) and not row.get("error")]
    times = [row["elapsed_ms"] for row in good]
    return {
        "requests": len(records), "success": len(good), "rejected": len(rejected),
        "errors": len(records) - len(good) - len(rejected),
        "status_counts": dict(Counter(str(row["status"]) for row in records)),
        "success_p50_ms": statistics.median(times) if times else None,
        "success_p95_ms": percentile(times, .95),
        "all_p95_ms": percentile([row["elapsed_ms"] for row in records], .95),
        "successful_requests_per_second": len(good) / duration,
        "response_bytes": sum(row["bytes"] for row in records),
    }


def bounded_int(low, high):
    def parse(value):
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"Must be between {low} and {high}")
        return number
    return parse


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--clients", type=bounded_int(1, 8), default=1)
    parser.add_argument("--rounds", type=bounded_int(1, 10), default=2)
    args = parser.parse_args()
    url = urlsplit(args.base_url)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        parser.error("Use an HTTP(S) URL without credentials")
    if url.query or url.fragment:
        parser.error("Base URL must not include query parameters or a fragment")
    args.base_url = args.base_url.rstrip("/")
    return args


def main():
    args = parse_args()
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        futures = [pool.submit(client_run, args.base_url, client, args.rounds)
                   for client in range(args.clients)]
        records = [row for future in futures for row in future.result()]
    duration = time.perf_counter() - started
    report = {
        "base_url": args.base_url, "clients": args.clients, "rounds": args.rounds,
        "duration_seconds": duration,
        "methodology": "Finite closed-loop workload: each client requests a page then its count. No retries, think time, browser typing, or sustained capacity claim. Each request opens a new urllib connection. Iteration 1 is first seen by this client, not a guaranteed cold cache; other clients and prior runs may warm caches. Later iterations repeat scenarios. Hardware details are not captured.",
        "scenarios": [{"name": name, "query": query, "criterion": criterion}
                      for name, query, criterion in SCENARIOS],
        "summary": summarize(records, duration),
        "endpoints": {endpoint: summarize([row for row in records if row["endpoint"] == endpoint], duration)
                      for endpoint in ("search", "count")},
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"output": str(args.output), "duration_seconds": duration,
                      "summary": report["summary"], "endpoints": report["endpoints"]}, indent=2))
    return 1 if report["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
