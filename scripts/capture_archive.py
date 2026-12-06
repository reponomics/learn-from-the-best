"""Package the search database's captured source for authenticated operational reuse."""

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from provenance import acquisition_fields
from snapshot_reader import read_snapshot

ARCHIVE_FILES = {"projects.json.gz", "acquisition.json"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def metadata_identity(acquisition):
    count = acquisition["projects"]
    expected = acquisition["sha256"]
    if type(count) is not int or count < 1:
        raise ValueError("Capture must contain a positive project count")
    if not isinstance(expected, str) or re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        raise ValueError("Capture must have a SHA-256 checksum")
    return {"snapshot_sha256": expected, "projects": count, "source": acquisition["source"],
            **acquisition_fields(acquisition)}


def capture_identity(snapshot):
    acquisition = json.loads(snapshot.with_name("acquisition.json").read_bytes())
    identity = metadata_identity(acquisition)
    if digest(snapshot) != identity["snapshot_sha256"]:
        raise ValueError("Capture checksum does not match acquisition.json")
    seen = set()
    for record in read_snapshot(snapshot):
        project_id = record.get("id")
        if type(project_id) is not int or project_id <= 0 or project_id in seen:
            raise ValueError("Capture project IDs must be distinct positive integers")
        seen.add(project_id)
    if len(seen) != identity["projects"]:
        raise ValueError("Capture project count does not match acquisition.json")
    if "bytes" in acquisition and acquisition["bytes"] != snapshot.stat().st_size:
        raise ValueError("Capture size does not match acquisition.json")
    return identity


def validate_database_capture(database, identity):
    # Restoration precedes catalog generation; do not import the application schema here.
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        row = connection.execute("SELECT value FROM dataset_metadata WHERE key = 'dataset'").fetchone()
    if row is None:
        raise ValueError("Database has no acquisition identity")
    metadata = json.loads(row[0])
    if any(metadata.get(key) != value for key, value in identity.items()):
        raise ValueError("Database and raw capture have different acquisition identities")
    manifest = json.loads(database.with_suffix(".refresh.json").read_bytes())
    if manifest["database_sha256"] != digest(database) or manifest["dataset"] != metadata:
        raise ValueError("Database refresh manifest does not match the database")
    return manifest


def compress_snapshot(snapshot, destination, expected):
    checksum = hashlib.sha256()
    with snapshot.open("rb") as source, destination.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed:
            while chunk := source.read(1024 * 1024):
                compressed.write(chunk)
                checksum.update(chunk)
    if checksum.hexdigest() != expected:
        raise ValueError("Capture changed during compression")


def publish_archive(staged, destination):
    backup = staged.parent / "previous"
    existed = destination.exists()
    if existed:
        destination.rename(backup)
    try:
        staged.rename(destination)
    except OSError:
        if existed:
            backup.rename(destination)
        raise


def package_capture(snapshot, database, output_dir=Path("data/capture")):
    snapshot, database, output_dir = Path(snapshot), Path(database), Path(output_dir).absolute()
    if output_dir.is_symlink() or (output_dir.exists() and not output_dir.is_dir()):
        raise ValueError("Capture archive destination must be a regular directory")
    if output_dir.exists() and {path.name for path in output_dir.iterdir()} - ARCHIVE_FILES:
        raise ValueError("Capture archive directory contains unrelated files")
    identity = capture_identity(snapshot)
    validate_database_capture(database, identity)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".capture-", dir=output_dir.parent) as temporary:
        staged = Path(temporary) / "capture"
        staged.mkdir()
        compress_snapshot(snapshot, staged / "projects.json.gz", identity["snapshot_sha256"])
        acquisition = snapshot.with_name("acquisition.json").read_bytes()
        if metadata_identity(json.loads(acquisition)) != identity:
            raise ValueError("Acquisition metadata changed during packaging")
        (staged / "acquisition.json").write_bytes(acquisition)
        publish_archive(staged, output_dir)
    return identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("data/capture"))
    args = parser.parse_args(argv)
    try:
        identity = package_capture(args.snapshot, args.database, args.output_dir)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        print(f"Capture packaging failed: {error}", file=sys.stderr)
        return 1
    print(f"Packaged {identity['projects']:,} projects from capture {identity['snapshot_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
