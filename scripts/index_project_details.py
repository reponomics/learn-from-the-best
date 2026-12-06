"""Add project lookup, recorded statuses, and attribution to an existing search artifact."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from build_index import insert_assessment, read_snapshot
from project_attribution import ATTRIBUTION_SCHEMA


def index_project_details(database, snapshot):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("BEGIN")
            connection.execute(ATTRIBUTION_SCHEMA)
            connection.execute("CREATE INDEX IF NOT EXISTS justifications_project ON justifications(project_id,id)")
            connection.execute("CREATE TABLE IF NOT EXISTS project_assessments (project_id INTEGER PRIMARY KEY, statuses TEXT NOT NULL)")
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            connection.execute("DELETE FROM project_assessments")
            connection.execute("DELETE FROM project_attributions")
            count = 0
            for record in read_snapshot(snapshot):
                insert_assessment(connection, record)
                observed.add(record["id"])
                count += 1
            stored = connection.execute("SELECT count(*) FROM project_assessments").fetchone()[0]
            projects = connection.execute("SELECT count(*) FROM projects").fetchone()[0]
            if count != projects or stored != projects or observed != expected:
                raise ValueError("Snapshot and database projects differ; use the matching snapshot.")
        print(f"Indexed recorded statuses and attribution for {count:,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    index_project_details(args.database, args.snapshot)
