"""Validate a completed acquisition and atomically publish or reuse its full index."""

import argparse
import hashlib
import json
import platform
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from build_index import build
from criterion_catalog import validate_catalog
from default_counts import read_default_counts
from provenance import acquisition_fields
from search_core import INDEX_SCHEMA, SCHEMA, connect_database, count_summary

ROOT = Path(__file__).resolve().parents[1]
PROJECT_TABLES = (
    "project_assessments", "project_progress", "baseline_progress",
    "project_dates", "project_language_records", "project_attributions",
)


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def builder_fingerprint(root=ROOT):
    """Conservatively invalidate for Python modules, catalog, and runtime changes."""
    digest = hashlib.sha256()
    digest.update(f"refresh-v2:{platform.python_version()}:{sqlite3.sqlite_version}".encode())
    # Check timestamps and upstream commits with identical content do not change index inputs.
    paths = sorted((root / "scripts").glob("*.py")) + [root / "catalog/criteria.json"]
    for path in paths:
        if path.is_file():
            digest.update(str(path.relative_to(root)).encode() + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def acquisition_identity(snapshot, acquisition):
    metadata = json.loads(acquisition.read_text(encoding="utf-8"))
    times = acquisition_fields(metadata)
    count = metadata["projects"]
    if type(count) is not int or count < 1:
        raise ValueError("Refusing an empty or invalid acquisition")
    snapshot_hash = file_sha256(snapshot)
    if snapshot_hash != metadata["sha256"]:
        raise ValueError("Snapshot checksum does not match its acquisition")
    return {
        "snapshot_sha256": snapshot_hash,
        "builder_fingerprint": builder_fingerprint(),
        **times,
        "checked_at": times["acquired_at"],
        "source": metadata["source"],
        "projects": count,
    }


def cache_key(identity):
    return f"index-v1-{identity['snapshot_sha256']}-{identity['builder_fingerprint']}"


def schema_objects(connection):
    return set(connection.execute("SELECT type, name FROM sqlite_master"))


def validate_database(database, expected_projects):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite foreign key check failed")
        count = connection.execute("SELECT count(*) FROM projects").fetchone()[0]
        if count != expected_projects or count < 1:
            raise ValueError("Indexed project count does not match the acquisition")
        for table in PROJECT_TABLES:
            missing = connection.execute(
                f"SELECT id FROM projects EXCEPT SELECT project_id FROM {table} LIMIT 1"
            ).fetchone()
            rows = connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if missing or rows != count:
                raise ValueError(f"Incomplete project coverage in {table}")
        with closing(sqlite3.connect(":memory:")) as expected:
            expected.executescript(SCHEMA + INDEX_SCHEMA)
            if not schema_objects(expected) <= schema_objects(connection):
                raise ValueError("Required search tables or indexes are missing")
        validate_catalog(connection)
        # rank=1 also checks the external-content table against the FTS index.
        connection.execute("INSERT INTO substrings(substrings, rank) VALUES ('integrity-check', 1)")
        connection.rollback()
    validate_default_counts(database)


def validate_default_counts(database):
    """Reconcile prepared totals offline, outside HTTP query deadlines."""
    with closing(connect_database(database)) as connection:
        for include_empty, stored in read_default_counts(connection).items():
            if stored != count_summary(connection, "", include_empty=include_empty):
                raise ValueError("Default search counts do not match the indexed responses; run make refresh-index.")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def cached_manifest(database, identity):
    try:
        manifest = json.loads(database.with_suffix(".refresh.json").read_text(encoding="utf-8"))
        if manifest["cache_key"] != cache_key(identity):
            return None
        if manifest["database_sha256"] != file_sha256(database):
            return None
        validate_database(database, identity["projects"])
        return manifest
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return None


def build_candidate(snapshot, database, identity):
    build(snapshot, database)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("CREATE TABLE dataset_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT INTO dataset_metadata VALUES ('dataset', ?)", (json.dumps(identity),))
        connection.commit()
    validate_database(database, identity["projects"])
    build_metadata = json.loads(database.with_suffix(".build.json").read_text(encoding="utf-8"))
    build_metadata["database_bytes"] = database.stat().st_size
    build_metadata["index_increment_bytes"] = database.stat().st_size - build_metadata["base_database_bytes"]
    write_json(database.with_suffix(".build.json"), build_metadata)
    return {
        "cache_key": cache_key(identity),
        "dataset": identity,
        "database_sha256": file_sha256(database),
        "build": build_metadata,
    }


def reuse_candidate(database, candidate, manifest, identity):
    """Refresh provenance on a copy without rebuilding the validated search indexes."""
    shutil.copyfile(database, candidate)
    dataset = identity
    with closing(sqlite3.connect(candidate)) as connection:
        updated = connection.execute(
            "UPDATE dataset_metadata SET value = ? WHERE key = 'dataset'", (json.dumps(dataset),)
        )
        if updated.rowcount != 1:
            raise ValueError("Cached database has no dataset metadata")
        connection.commit()
    validate_database(candidate, dataset["projects"])
    build_metadata = {**manifest["build"], "database_bytes": candidate.stat().st_size}
    build_metadata["index_increment_bytes"] = build_metadata["database_bytes"] - build_metadata["base_database_bytes"]
    write_json(candidate.with_suffix(".build.json"), build_metadata)
    return {
        **manifest,
        "dataset": dataset,
        "database_sha256": file_sha256(candidate),
        "build": build_metadata,
    }


def refresh(snapshot, database, acquisition=None, force=False):
    catalog = json.loads((ROOT / "catalog" / "source.json").read_text(encoding="utf-8"))
    acquisition = acquisition or snapshot.parent / "acquisition.json"
    identity = acquisition_identity(snapshot, acquisition)
    manifest = None if force else cached_manifest(database, identity)
    rebuilt = manifest is None
    if manifest is None or manifest["dataset"] != identity:
        database.parent.mkdir(parents=True, exist_ok=True)
        # Same filesystem ensures that replacing the published database is atomic.
        with tempfile.TemporaryDirectory(prefix=".refresh-", dir=database.parent) as directory:
            candidate = Path(directory) / "search.sqlite"
            if manifest is None:
                manifest = build_candidate(snapshot, candidate, identity)
            else:
                manifest = reuse_candidate(database, candidate, manifest, identity)
            candidate_manifest = candidate.with_suffix(".refresh.json")
            write_json(candidate_manifest, manifest)
            candidate.replace(database)
            candidate_manifest.replace(database.with_suffix(".refresh.json"))
            candidate.with_suffix(".build.json").replace(database.with_suffix(".build.json"))
    assert manifest is not None  # A cache hit or validated build always supplies a manifest.
    return {
        "rebuilt": rebuilt,
        "checked_at": identity["checked_at"],
        "catalog": catalog,
        **manifest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--database", type=Path, default=Path("data/search.sqlite"))
    parser.add_argument("--acquisition", type=Path)
    parser.add_argument("--report", type=Path, default=Path("data/refresh-report.json"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--print-cache-key", action="store_true")
    args = parser.parse_args()
    if args.print_cache_key:
        print(cache_key(acquisition_identity(args.snapshot, args.acquisition or args.snapshot.parent / "acquisition.json")))
        return
    result = refresh(args.snapshot, args.database, args.acquisition, args.force)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.report, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
