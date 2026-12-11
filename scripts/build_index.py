"""Build a replaceable local search index from the downloader's JSON layout."""

import argparse
import json
import platform
import resource
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from assessment_tracks import insert_baseline_progress
from criterion_text import criterion_order, display_metadata
from project_attribution import insert_attribution
from project_dates import insert_dates
from project_languages import insert_languages
from project_query import insert_statuses
from response_features import insert_response_features
from retired_criteria import is_retired_criterion
from search_core import INDEX_SCHEMA, SCHEMA
from snapshot_reader import read_snapshot


def insert_project(connection, record):
    connection.execute("INSERT INTO projects VALUES (?, ?, ?)", (
        record["id"], record.get("name"), record.get("repo_url")))
    insert_assessment(connection, record)
    insert_statuses(connection, record["id"], assessment_statuses(record))
    insert_response_features(connection, record, assessment_statuses(record))
    insert_progress(connection, record)
    insert_baseline_progress(connection, record)
    insert_dates(connection, record)
    insert_languages(connection, record)
    rows = []
    for field, value in record.items():
        if field.endswith("_justification") and isinstance(value, str) and value.strip():
            criterion = field.removesuffix("_justification")
            if is_retired_criterion(criterion):
                continue
            rows.append((record["id"], criterion, str(record.get(criterion + "_status", "")),
                         value, value.casefold()))
    # Row IDs drive global search cursors, so establish presentation order here.
    rows.sort(key=lambda row: (display_metadata(row[1])["position"], row[1]))
    connection.executemany("""INSERT INTO justifications
        (project_id, criterion, status, text, search_text) VALUES (?, ?, ?, ?, ?)""", rows)
    return len(rows)


def assessment_statuses(record):
    """Retain recorded criterion statuses, excluding unrelated *_status metadata."""
    known = criterion_order()
    result = {}
    for field, value in record.items():
        if not field.endswith("_status"):
            continue
        key = field.removesuffix("_status")
        if key in {"homepage_url", "report_url"} or is_retired_criterion(key):
            continue
        if key in known or key + "_justification" in record:
            result[key] = value
    return result


def insert_assessment(connection, record):
    insert_attribution(connection, record)
    statuses = assessment_statuses(record)
    connection.execute("INSERT OR REPLACE INTO project_assessments VALUES (?, ?)",
                       (record["id"], json.dumps(statuses, ensure_ascii=False)))


def insert_progress(connection, record):
    value = record.get("tiered_percentage")
    if value is not None and (type(value) is not int or not 0 <= value <= 300):
        raise ValueError("Invalid recorded tiered_percentage.")
    connection.execute("INSERT OR REPLACE INTO project_progress VALUES (?, ?)", (record["id"], value))


def prepare_destination(database):
    if database.exists():
        raise FileExistsError(f"Index already exists: {database}; remove it explicitly to rebuild")
    database.parent.mkdir(parents=True, exist_ok=True)
    partial = database.with_suffix(".partial.sqlite")
    if partial.exists():
        raise FileExistsError(f"Unfinished build exists: {partial}")
    return partial


def load_projects(connection, snapshot):
    project_count = justification_count = 0
    for record in read_snapshot(snapshot):
        justification_count += insert_project(connection, record)
        project_count += 1
        if project_count % 1000 == 0:
            connection.commit()
            print(f"Loaded {project_count:,} projects", flush=True)
    connection.commit()
    return project_count, justification_count


def create_index(connection):
    started = time.perf_counter()
    connection.executescript(INDEX_SCHEMA)
    connection.execute("INSERT INTO substrings(substrings, rank) VALUES ('integrity-check', 1)")
    connection.commit()
    index_seconds = time.perf_counter() - started
    connection.execute("VACUUM")
    assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    return index_seconds


def build(snapshot, database):
    partial = prepare_destination(database)
    started = time.perf_counter()
    connection = sqlite3.connect(partial)
    try:
        connection.execute("PRAGMA cache_size=-8192")
        connection.executescript(SCHEMA)
        project_count, justification_count = load_projects(connection, snapshot)
        load_seconds = time.perf_counter() - started
        base_bytes = partial.stat().st_size
        index_seconds = create_index(connection)
    finally:
        connection.close()
    partial.rename(database)
    metadata = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "snapshot": snapshot.name,
        "snapshot_bytes": snapshot.stat().st_size,
        "projects": project_count, "justifications": justification_count,
        "load_seconds": load_seconds, "index_seconds": index_seconds,
        "total_seconds": time.perf_counter() - started,
        "base_database_bytes": base_bytes, "database_bytes": database.stat().st_size,
        "index_increment_bytes": database.stat().st_size - base_bytes,
        "peak_build_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if platform.system() == "Darwin" else 1024),
        "normalization": "Python str.casefold; no accent normalization",
    }
    database.with_suffix(".build.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    arguments = parser.parse_args()
    build(arguments.snapshot, arguments.database)
