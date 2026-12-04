"""Compare accepted HTTP criterion conditions with a literal in-memory oracle."""

import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlencode

import atheris

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
with atheris.instrument_imports(include=["project_query"]):
    from project_query import condition_predicates, parse_conditions, validate_conditions

# Entirely synthetic records: this target never reads a captured assessment or catalog.
RECORDS = (
    (1, "dynamic_analysis", "Met", "We fuzz Straße with [abc]*? and 'quotes'."),
    (1, "build_reproducible", "Met", "Our synthetic build uses fixed toolchain inputs."),
    (2, "dynamic_analysis", "Unmet", "Case-folded STRASSE and café; literal % signs."),
    (3, "build_reproducible", "N/A", "Builds use a reproducible toolchain."),
    (4, "test_policy", "No status", "An unanswered example: ? and \\\nnewlines."),
)
CONNECTION = sqlite3.connect(":memory:")
CONNECTION.executescript("""
CREATE TABLE projects (id INTEGER PRIMARY KEY);
CREATE TABLE criterion_statuses (project_id INTEGER, criterion TEXT, status TEXT);
CREATE TABLE justifications (project_id INTEGER, criterion TEXT, search_text TEXT);
""")
CONNECTION.executemany("INSERT INTO projects VALUES (?)", ((project_id,) for project_id in {row[0] for row in RECORDS}))
CONNECTION.executemany("INSERT INTO criterion_statuses VALUES (?,?,?)", (row[:3] for row in RECORDS))
CONNECTION.executemany("INSERT INTO justifications VALUES (?,?,?)",
                       ((row[0], row[1], row[3].casefold()) for row in RECORDS))


def expected_projects(conditions):
    result = {row[0] for row in RECORDS}
    for criterion, status, text in conditions:
        matches = {project_id for project_id, key, answer, response in RECORDS
                   if key == criterion and (status is None or answer == status)
                   and text.casefold() in response.casefold()}
        result &= matches
    return sorted(result)


@atheris.instrument_func
def test_one_input(data):
    try:
        conditions = parse_conditions(data.decode("utf-8", errors="replace"))
    except ValueError:
        # Malformed HTTP/JSON input is rejected by the public parser contract.
        return
    # Accepted input must satisfy the internal contract, survive serialization,
    # and execute as bound SQL parameters without changing literal semantics.
    validate_conditions(conditions)
    serialized = [{"criterion": criterion, "status": status, "text": text}
                  for criterion, status, text in conditions]
    assert parse_conditions(urlencode({"conditions": json.dumps(serialized)})) == conditions
    clauses, parameters = [], []
    for condition in conditions:
        terms, values = condition_predicates(condition)
        clauses.extend(terms)
        parameters.extend(values)
    where = " AND ".join(clauses) or "1=1"
    actual = [row[0] for row in CONNECTION.execute(
        f"SELECT p.id FROM projects p WHERE {where} ORDER BY p.id", parameters)]
    assert actual == expected_projects(conditions), (conditions, actual)


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
