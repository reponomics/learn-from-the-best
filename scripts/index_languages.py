"""Add recorded language lists and exact membership to an existing snapshot index."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from build_index import read_snapshot
from project_languages import LANGUAGE_SCHEMA, insert_languages


def index_languages(database, snapshot):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("BEGIN")
            for statement in LANGUAGE_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            connection.execute("DELETE FROM project_languages")
            connection.execute("DELETE FROM project_language_records")
            for record in read_snapshot(snapshot):
                if record["id"] in observed:
                    raise ValueError("Duplicate project in snapshot.")
                insert_languages(connection, record)
                observed.add(record["id"])
            if observed != expected:
                raise ValueError("Snapshot and database projects differ; use the matching snapshot.")
        print(f"Indexed language records for {len(observed):,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    index_languages(args.database, args.snapshot)
