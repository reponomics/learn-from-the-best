"""Relational criterion definitions, aliases, levels, and category filtering."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs

CATALOG = Path(__file__).resolve().parents[1] / "catalog/criteria.json"
CATALOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS catalog_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS catalog_categories (
    label TEXT NOT NULL, track TEXT NOT NULL, PRIMARY KEY (label, track)
);
CREATE TABLE IF NOT EXISTS catalog_criteria (
    criterion_id TEXT PRIMARY KEY, track TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_aliases (
    alias TEXT PRIMARY KEY, criterion_id TEXT NOT NULL REFERENCES catalog_criteria(criterion_id)
);
CREATE INDEX IF NOT EXISTS catalog_aliases_criterion ON catalog_aliases(criterion_id);
CREATE TABLE IF NOT EXISTS catalog_levels (
    criterion_id TEXT NOT NULL REFERENCES catalog_criteria(criterion_id),
    level TEXT NOT NULL, category TEXT NOT NULL, track TEXT NOT NULL,
    description TEXT NOT NULL, details TEXT, requirement TEXT NOT NULL,
    status_field TEXT NOT NULL, justification_field TEXT NOT NULL,
    na_allowed INTEGER NOT NULL, na_justification_required INTEGER NOT NULL,
    met_justification_required INTEGER NOT NULL, met_url_required INTEGER NOT NULL,
    position INTEGER NOT NULL, PRIMARY KEY (criterion_id, level),
    FOREIGN KEY (category, track) REFERENCES catalog_categories(label, track)
);
CREATE INDEX IF NOT EXISTS catalog_levels_category ON catalog_levels(category, criterion_id);
"""
TABLES = ("catalog_metadata", "catalog_levels", "catalog_aliases", "catalog_criteria", "catalog_categories")


def populate_catalog(connection, path=CATALOG):
    content = path.read_bytes()
    records = json.loads(content)["criteria"]
    for table in TABLES:
        connection.execute(f"DELETE FROM {table}")
    connection.execute("INSERT INTO catalog_metadata VALUES (?, ?)",
                       ("catalog_sha256", hashlib.sha256(content).hexdigest()))
    for position, record in enumerate(records):
        insert_definition(connection, record, position)


def insert_definition(connection, record, position):
    key, level = record["criterion_id"], record["level"]
    track = "baseline" if level.startswith("baseline-") else "metal"
    connection.execute("INSERT OR IGNORE INTO catalog_categories VALUES (?, ?)", (record["category"], track))
    connection.execute("INSERT OR IGNORE INTO catalog_criteria VALUES (?, ?)", (key, track))
    for alias in [key, *record["aliases"]]:
        connection.execute("INSERT OR IGNORE INTO catalog_aliases VALUES (?, ?)", (alias, key))
    fields = ("description", "details", "requirement", "status_field", "justification_field",
              "na_allowed", "na_justification_required", "met_justification_required", "met_url_required")
    connection.execute("INSERT INTO catalog_levels VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (key, level, record["category"], track, *(record[field] for field in fields), position))


def initialized_catalog_schema():
    """Include catalog data when callers initialize an index with SCHEMA."""
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.executescript(CATALOG_SCHEMA)
        populate_catalog(connection)
        inserts = [statement for statement in connection.iterdump() if statement.startswith("INSERT INTO")]
    inserts.sort(key=lambda statement: next(index for index, table in enumerate(reversed(TABLES)) if statement.startswith(f'INSERT INTO "{table}"')))
    return CATALOG_SCHEMA + "\n".join(inserts)


def index_catalog(database, catalog=CATALOG):
    """Replace catalog tables transactionally without rewriting project responses."""
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            for statement in CATALOG_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            reject_stale_points(connection, catalog)
            populate_catalog(connection, catalog)


def reject_stale_points(connection, catalog):
    """A catalog-only update cannot safely rescore the original raw responses."""
    exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='response_points' AND type='table'").fetchone()
    if exists is None:
        return
    current = connection.execute("SELECT value FROM catalog_metadata WHERE key='catalog_sha256'").fetchone()
    if current is None or current[0] != hashlib.sha256(catalog.read_bytes()).hexdigest():
        raise ValueError("Scoring metadata changed; run make refresh-index to rebuild received-points values.")


def validate_catalog(connection, path=CATALOG):
    row = connection.execute("SELECT value FROM catalog_metadata WHERE key='catalog_sha256'").fetchone()
    if row is None or row[0] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("The database criterion catalog is stale; run make index-catalog or make refresh.")


def validate_category(category):
    if category is None:
        return
    values = category if isinstance(category, tuple) else (category,)
    if not values or any(not isinstance(value, str) or not value.strip() or len(value) > 200 or "\x00" in value for value in values):
        raise ValueError("Choose nonempty category labels of at most 200 characters.")


def parse_category_filter(query_string):
    values = tuple(dict.fromkeys(parse_qs(query_string, keep_blank_values=True).get("category", [])))
    category = values[0] if len(values) == 1 else values or None
    validate_category(category)
    return category


def category_predicate(category, column="j.criterion"):
    validate_category(category)
    if category is None:
        return "1=1", []
    values = category if isinstance(category, tuple) else (category,)
    terms = [category_term(value) for value in values]
    condition = " OR ".join(term[0] for term in terms)
    parameters = [value for term in terms for value in term[1]]
    return (f"{column} IN (SELECT a.alias FROM catalog_aliases a JOIN catalog_levels c "
            f"ON c.criterion_id=a.criterion_id WHERE {condition})", parameters)


def category_term(value):
    track, separator, label = value.partition(":")
    if separator and track in {"metal", "baseline"}:
        return "(c.track=? AND c.category=?)", [track, label]
    return "c.category=?", [value]


def category_options(connection):
    return {"categories": [{"id": f"{row[1]}:{row[0]}", "label": row[0], "track": row[1]}
                           for row in connection.execute("SELECT label,track FROM catalog_categories ORDER BY track,label")]}


def matching_category_keys(connection, category):
    predicate, values = category_predicate(category, "a.alias")
    return {row[0] for row in connection.execute(f"SELECT a.alias FROM catalog_aliases a WHERE {predicate}", values)}


def filter_category_rows(connection, rows, category):
    if category is None:
        return rows
    keys = matching_category_keys(connection, category)
    return [row for row in rows if row["criterion"] in keys]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    index_catalog(args.database)
    print("Indexed criterion catalog.")
