"""Import BadgeApp record creation and update dates from the matching snapshot."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from build_index import read_snapshot
from project_dates import DATE_SCHEMA, insert_dates


def index_dates(database, snapshot):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        # Execute individual DDL statements: executescript would commit an open transaction.
        with connection:
            connection.execute("BEGIN")
            for statement in DATE_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            expected = {row[0] for row in connection.execute("SELECT id FROM projects")}
            observed = set()
            count = 0
            connection.execute("DELETE FROM project_dates")
            for record in read_snapshot(snapshot):
                insert_dates(connection, record)
                observed.add(record["id"])
                count += 1
            if observed != expected or count != len(expected):
                raise ValueError("Snapshot and database projects differ; use the matching snapshot.")
        print(f"Indexed assessment record dates for {count:,} projects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    index_dates(args.database, args.snapshot)
