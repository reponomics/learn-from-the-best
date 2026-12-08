"""Index all recorded criterion statuses from the matching assessment table."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from default_counts import refresh_default_counts
from project_query import STATUS_SCHEMA, insert_statuses


def index_statuses(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("BEGIN")
            for statement in STATUS_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            connection.execute("DELETE FROM criterion_statuses")
            for project_id, serialized in connection.execute("SELECT project_id,statuses FROM project_assessments"):
                insert_statuses(connection, project_id, json.loads(serialized))
                observed.add(project_id)
            if observed != expected:
                raise ValueError("Recorded assessments and projects differ; run index-projects with the matching snapshot.")
            total = connection.execute("SELECT count(*) FROM criterion_statuses").fetchone()[0]
            refresh_default_counts(connection)
        print(f"Indexed {total:,} recorded criterion statuses for {len(observed):,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    index_statuses(args.database)
