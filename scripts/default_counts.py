"""Default browse totals prepared with the immutable search index."""

import sqlite3

DEFAULT_COUNTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS default_search_counts (
    include_empty INTEGER PRIMARY KEY CHECK (include_empty IN (0, 1)),
    total INTEGER NOT NULL CHECK (total >= 0),
    projects_total INTEGER NOT NULL CHECK (projects_total >= 0 AND projects_total <= total)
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


def refresh_default_counts(connection: sqlite3.Connection) -> None:
    """Prepare totals within the caller's index-update transaction."""
    connection.execute(DEFAULT_COUNTS_SCHEMA)
    connection.execute("DELETE FROM default_search_counts")
    connection.execute(POPULATE_DEFAULT_COUNTS_SQL)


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
