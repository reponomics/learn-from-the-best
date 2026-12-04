"""Add recorded metal-badge tiered percentages to the search artifact."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from build_index import insert_progress, read_snapshot


def index_tiered(database, snapshot):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("CREATE TABLE IF NOT EXISTS project_progress (project_id INTEGER PRIMARY KEY, tiered_percentage INTEGER)")
            connection.execute("CREATE INDEX IF NOT EXISTS project_progress_percentage ON project_progress(tiered_percentage, project_id)")
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            count = 0
            connection.execute("DELETE FROM project_progress")
            for record in read_snapshot(snapshot):
                insert_progress(connection, record)
                observed.add(record["id"])
                count += 1
            if observed != expected or count != len(expected):
                raise ValueError("Snapshot and database projects differ; use the matching snapshot.")
        print(f"Indexed tiered percentages for {count:,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    index_tiered(args.database, args.snapshot)
