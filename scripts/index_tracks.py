"""Index Baseline progress and participation from the matching snapshot."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from assessment_tracks import TRACK_SCHEMA, insert_baseline_progress
from build_index import read_snapshot


def index_tracks(database, snapshot):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        # Explicit BEGIN keeps schema creation and replacement in one transaction.
        with connection:
            connection.execute("BEGIN")
            for statement in TRACK_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            connection.execute("DELETE FROM baseline_progress")
            for record in read_snapshot(snapshot):
                if record["id"] in observed:
                    raise ValueError("Duplicate project in snapshot.")
                insert_baseline_progress(connection, record)
                observed.add(record["id"])
            if observed != expected:
                raise ValueError("Snapshot and database projects differ; use the matching snapshot.")
        print(f"Indexed Baseline progress for {len(observed):,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    index_tracks(args.database, args.snapshot)
