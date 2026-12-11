"""Precompute response evidence flags and level-specific scoring outcomes."""

from criterion_scoring import contains_url, failure_reason, good_justification
from project_query import canonical_status

FEATURE_SCHEMA = """
CREATE TABLE response_features (
    project_id INTEGER NOT NULL REFERENCES projects(id), criterion TEXT NOT NULL,
    justification_present INTEGER NOT NULL, justification_length INTEGER NOT NULL,
    justification_url INTEGER NOT NULL, PRIMARY KEY (project_id, criterion)
) WITHOUT ROWID;
CREATE TABLE response_points (
    project_id INTEGER NOT NULL REFERENCES projects(id), criterion TEXT NOT NULL,
    level TEXT NOT NULL, received_points INTEGER,
    PRIMARY KEY (project_id, criterion, level)
) WITHOUT ROWID;
"""


def text_features(text):
    return (bool(text) and not text.startswith("// "), good_justification(text), contains_url(text))


def feature_rows(record, keys):
    rows = []
    for key in keys:
        text = record.get(key + "_justification")
        if text is not None and not isinstance(text, str):
            continue
        # Preserve the existing omission until whitespace-only indexing is addressed.
        rows.append((record["id"], key, *text_features(text if text and text.strip() else None)))
    return rows


def points_row(record, definition):
    alias, level, requirement, na, met, url = definition
    status = canonical_status(record.get(alias + "_status"))
    if status in {"No status", "None"}:
        status = None
    criterion = {"requirement": requirement, "na_justification_required": na,
                 "met_justification_required": met, "met_url_required": url,
                 "status_field": "status", "justification_field": "text"}
    answer = {"status": status, "text": record.get(alias + "_justification")}
    # Preserve unexpected source statuses for browsing without claiming a score.
    received = failure_reason(criterion, answer) is None if status in {None, "?", "Met", "Unmet", "N/A"} else None
    return (record["id"], alias, level, received)


def insert_response_features(connection, record, statuses):
    """Keep raw scoring semantics; the text index still omits whitespace-only text."""
    keys = set(statuses) | {field.removesuffix("_justification") for field in record
                            if field.endswith("_justification")}
    definitions = connection.execute("""SELECT a.alias,c.level,c.requirement,
        c.na_justification_required,c.met_justification_required,c.met_url_required
        FROM catalog_aliases a JOIN catalog_levels c ON a.criterion_id=c.criterion_id""").fetchall()
    point_rows = [points_row(record, definition) for definition in definitions if definition[0] in keys]
    connection.executemany("INSERT INTO response_features VALUES (?,?,?,?,?)", feature_rows(record, keys))
    connection.executemany("INSERT INTO response_points VALUES (?,?,?,?)", point_rows)


def validate_response_features(connection):
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"response_features", "response_points"} <= tables:
        raise ValueError("Response scoring index is missing; run make refresh-index.")
