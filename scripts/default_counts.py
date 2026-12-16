"""Default browse totals prepared with the immutable search index."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

DEFAULT_COUNTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS default_search_counts (
    include_empty INTEGER PRIMARY KEY CHECK (include_empty IN (0, 1)),
    total INTEGER NOT NULL CHECK (total >= 0),
    projects_total INTEGER NOT NULL CHECK (projects_total >= 0 AND projects_total <= total)
);
CREATE TABLE IF NOT EXISTS criterion_search_counts (
    criterion TEXT PRIMARY KEY,
    populated_total INTEGER NOT NULL,
    total INTEGER NOT NULL
);
"""

# Count status keys plus populated responses without a corresponding status.
# Keep parity with search_core.count_summary under offline validation.
POPULATE_DEFAULT_COUNTS_SQL = """
INSERT INTO default_search_counts (include_empty, total, projects_total)
SELECT 0, count(*), count(DISTINCT project_id) FROM justifications
UNION ALL
SELECT 1,
    (SELECT count(*) FROM criterion_statuses) +
    (SELECT count(*) FROM justifications j WHERE NOT EXISTS (
        SELECT 1 FROM criterion_statuses s
        WHERE s.project_id=j.project_id AND s.criterion=j.criterion)),
    (SELECT count(*) FROM projects p WHERE
        EXISTS (SELECT 1 FROM criterion_statuses s WHERE s.project_id=p.id)
        OR EXISTS (SELECT 1 FROM justifications j WHERE j.project_id=p.id));
"""


POPULATE_CRITERION_COUNTS_SQL = """
INSERT INTO criterion_search_counts (criterion, populated_total, total)
WITH counts AS (
    SELECT criterion, count(*) AS populated_total, 0 AS total
    FROM justifications GROUP BY criterion
    UNION ALL
    SELECT criterion, 0, count(*) FROM criterion_statuses GROUP BY criterion
    UNION ALL
    SELECT j.criterion, 0, count(*) FROM justifications j
    WHERE NOT EXISTS (SELECT 1 FROM criterion_statuses s
        WHERE s.project_id=j.project_id AND s.criterion=j.criterion)
    GROUP BY j.criterion
)
SELECT criterion, sum(populated_total), sum(total) FROM counts GROUP BY criterion;
"""


def prepared_scope_count(connection, condition, parameters, include_empty):
    """Count criterion-only selections without scanning every recorded response.

    Legacy snapshots fall back to the regular query until their counts are refreshed.
    Project existence probes preserve distinct counts across overlapping criteria.
    """
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='criterion_search_counts'").fetchone():
        return None
    if not connection.execute("SELECT 1 FROM criterion_search_counts LIMIT 1").fetchone():
        return None
    field = "total" if include_empty else "populated_total"
    total = connection.execute(
        f"SELECT coalesce(sum({field}),0) FROM criterion_search_counts j WHERE {condition}", parameters
    ).fetchone()[0]
    if not total:
        return {"total": 0, "projects_total": 0}
    exists = f"EXISTS (SELECT 1 FROM justifications j WHERE j.project_id=p.id AND {condition})"
    values = parameters
    if include_empty:
        exists = f"EXISTS (SELECT 1 FROM criterion_statuses j WHERE j.project_id=p.id AND {condition}) OR {exists}"
        values = parameters * 2
    projects = connection.execute(f"SELECT count(*) FROM projects p WHERE {exists}", values).fetchone()[0]
    return {"total": total, "projects_total": projects}


def refresh_default_counts(connection: sqlite3.Connection) -> None:
    """Prepare totals within the caller's index-update transaction."""
    for statement in DEFAULT_COUNTS_SCHEMA.split(";"):
        if statement.strip():
            connection.execute(statement)
    connection.execute("DELETE FROM default_search_counts")
    connection.execute(POPULATE_DEFAULT_COUNTS_SQL)
    connection.execute("DELETE FROM criterion_search_counts")
    connection.execute(POPULATE_CRITERION_COUNTS_SQL)


def valid_count_row(mode: int, total: int, projects: int) -> bool:
    """Require integer counts and at least one project for nonempty results."""
    return (all(type(value) is int for value in (mode, total, projects))
            and 0 <= projects <= total and (total == 0 or projects > 0))


def read_default_counts(connection: sqlite3.Connection) -> dict[bool, dict[str, int]]:
    """Read two prepared rows without scanning response or project tables."""
    message = "Missing or invalid default search counts; run make refresh-index."
    try:
        rows = connection.execute(
            "SELECT include_empty, total, projects_total FROM default_search_counts"
        ).fetchall()
    except sqlite3.OperationalError as error:
        raise ValueError(message) from error
    if len(rows) != 2 or {row[0] for row in rows} != {0, 1}:
        raise ValueError(message)
    counts = {}
    for mode, total, projects in rows:
        if not valid_count_row(mode, total, projects):
            raise ValueError(message)
        counts[bool(mode)] = {"total": total, "projects_total": projects}
    if any(counts[False][key] > counts[True][key] for key in ("total", "projects_total")):
        raise ValueError(message)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            refresh_default_counts(connection)
