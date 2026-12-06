"""Intersect recorded criterion conditions and return their project-level evidence."""

import json
import time
from urllib.parse import parse_qs

from assessment_tracks import baseline_predicate
from criterion_text import display_metadata
from project_attribution import attribute_rows
from project_dates import date_predicate, validate_date_filter
from project_languages import language_predicate

STATUS_SCHEMA = """
CREATE TABLE IF NOT EXISTS criterion_statuses (
    project_id INTEGER NOT NULL, criterion TEXT NOT NULL, status TEXT NOT NULL,
    PRIMARY KEY (project_id, criterion)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS criterion_statuses_lookup
    ON criterion_statuses(criterion, status, project_id);
"""
STATUSES = frozenset({"Met", "Unmet", "N/A", "?", "No status"})
CONDITION_FIELDS = frozenset({"criterion", "status", "text"})


def canonical_status(value):
    if value is None or value == "":
        return "No status"
    return {"0": "?", "1": "Unmet", "2": "N/A", "3": "Met"}.get(str(value), str(value))


def insert_statuses(connection, project_id, statuses):
    if not isinstance(statuses, dict):
        raise ValueError("Recorded statuses must be an object.")
    connection.execute("DELETE FROM criterion_statuses WHERE project_id=?", (project_id,))
    connection.executemany("INSERT INTO criterion_statuses VALUES (?, ?, ?)",
                          [(project_id, key, canonical_status(value)) for key, value in statuses.items()])


def validate_criterion(criterion):
    if not isinstance(criterion, str) or not 1 <= len(criterion) <= 100:
        raise ValueError("Choose a criterion for each condition.")
    if not criterion.strip() or "\x00" in criterion:
        raise ValueError("Invalid criterion.")
    validate_utf8(criterion)


def validate_utf8(value):
    """Reject unpaired JSON surrogates before SQLite parameter binding."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("Text must contain valid Unicode characters.") from error


def validate_condition(condition):
    if not isinstance(condition, tuple) or len(condition) != 3:
        raise ValueError("Invalid criterion condition.")
    criterion, status, text = condition
    validate_criterion(criterion)
    if status is not None and (not isinstance(status, str) or status not in STATUSES):
        raise ValueError("Choose a supported recorded status.")
    validate_response_text(text)
    if status is None and not text:
        raise ValueError("Each condition needs a recorded status or a response substring.")


def validate_response_text(text):
    if not isinstance(text, str) or "\x00" in text:
        raise ValueError("Invalid response substring.")
    if text and not 3 <= len(text) <= 200:
        raise ValueError("Response substrings must contain between 3 and 200 characters.")
    validate_utf8(text)


def validate_conditions(conditions):
    if not isinstance(conditions, tuple) or not 0 <= len(conditions) <= 6:
        raise ValueError("Provide up to six criterion conditions.")
    for condition in conditions:
        validate_condition(condition)


def parse_condition(value):
    if not isinstance(value, dict) or not set(value) <= CONDITION_FIELDS:
        raise ValueError("Conditions support only criterion, status, and text.")
    condition = (value.get("criterion"), value.get("status"), value.get("text", ""))
    validate_condition(condition)
    return condition


def parse_conditions(query_string):
    values = parse_qs(query_string, keep_blank_values=True).get("conditions", [])
    if len(values) != 1:
        raise ValueError("Provide conditions once as a JSON array.")
    try:
        decoded = json.loads(values[0])
    except (ValueError, RecursionError) as error:
        raise ValueError("Conditions must be a valid JSON array.") from error
    if not isinstance(decoded, list) or not 0 <= len(decoded) <= 6:
        raise ValueError("Provide up to six criterion conditions.")
    return tuple(parse_condition(value) for value in decoded)


def condition_predicates(condition):
    criterion, status, text = condition
    clauses: list[str] = []
    parameters: list[str] = []
    if status is not None:
        clauses.append("p.id IN (SELECT project_id FROM criterion_statuses WHERE criterion=? AND status=?)")
        parameters.extend((criterion, status))
    if text:
        clauses.append("p.id IN (SELECT project_id FROM justifications WHERE criterion=? AND instr(search_text, ?) > 0)")
        parameters.extend((criterion, text.casefold()))
    return clauses, parameters


def validate_project_selection(conditions, project_id=None, tiered_range=None, date_filter=None,
                               baseline_range=None, baseline_answered=None, language=None):
    if not conditions and not any((project_id is not None, tiered_range is not None,
                                   date_filter is not None, baseline_range is not None,
                                   baseline_answered is not None, language is not None)):
        raise ValueError("Choose a project filter or at least one criterion condition.")


def project_predicate(conditions, project_id=None, tiered_range=None, date_filter=None, baseline_range=None, baseline_answered=None, language=None):
    # Import lazily: search_core includes STATUS_SCHEMA in its build schema.
    from search_core import facet_values, validate_project_filter, validate_tiered_range

    validate_conditions(conditions)
    validate_project_filter(project_id, False)
    validate_tiered_range(tiered_range)
    validate_date_filter(date_filter)
    validate_project_selection(conditions, project_id, tiered_range, date_filter, baseline_range, baseline_answered, language)
    clauses: list[str] = []
    parameters: list[str | int] = []
    for condition in conditions:
        terms, values = condition_predicates(condition)
        clauses.extend(terms)
        parameters.extend(values)
    if project_id is not None:
        projects = facet_values(project_id)
        clauses.append("p.id IN (" + ",".join("?" for _ in projects) + ")")
        parameters.extend(projects)
    if tiered_range is not None:
        clauses.append("p.id IN (SELECT project_id FROM project_progress WHERE tiered_percentage BETWEEN ? AND ?)")
        parameters.extend(tiered_range)
    if date_filter is not None:
        dates, values = date_predicate(date_filter)
        clauses.append(f"p.id IN (SELECT project_id FROM project_dates WHERE {dates})")
        parameters.extend(values)
    baseline, values = baseline_predicate(baseline_range, baseline_answered, "p.id")
    clauses.append(baseline)
    parameters.extend(values)
    languages, values = language_predicate(language, "p.id")
    clauses.append(languages)
    parameters.extend(values)
    return " AND ".join(clauses), parameters


def condition_evidence(connection, project_id, condition):
    criterion, _status, text = condition
    status_row = connection.execute(
        "SELECT status FROM criterion_statuses WHERE project_id=? AND criterion=?",
        (project_id, criterion),
    ).fetchone()
    response = connection.execute("""SELECT status, text FROM justifications
        WHERE project_id=? AND criterion=? AND instr(search_text, ?) > 0 ORDER BY id LIMIT 1""",
        (project_id, criterion, text.casefold()),
    ).fetchone()
    status = status_row[0] if status_row else (response[0] if response else None)
    return {"criterion": criterion, "status": status, "status_label": canonical_status(status),
            "text": response[1] if response else "",
            **{key: value for key, value in display_metadata(criterion).items() if key != "position"}}


def project_evidence(connection, project, conditions):
    return {**dict(project), "evidence": [{**condition_evidence(connection, project["id"], condition),
                                            "project_entry_attribution": project["project_entry_attribution"]}
                                         for condition in conditions]}


def validate_page(after, limit):
    if type(after) is not int or not 0 <= after < 2**63:
        raise ValueError("The page cursor must be a nonnegative integer.")
    if type(limit) is not int or not 1 <= limit <= 30:
        raise ValueError("Project pages contain between 1 and 30 projects.")


def project_search(connection, conditions, after=0, limit=10, project_id=None,
                   tiered_range=None, date_filter=None, baseline_range=None, baseline_answered=None, language=None):
    validate_page(after, limit)
    where, parameters = project_predicate(conditions, project_id, tiered_range, date_filter, baseline_range, baseline_answered, language)
    started = time.perf_counter()
    rows = connection.execute(f"""SELECT p.id,p.name,p.repo_url FROM projects p
        WHERE {where} AND p.id > ? ORDER BY p.id LIMIT ?""",
        [*parameters, after, limit + 1]).fetchall()
    projects = [project_evidence(connection, row, conditions)
                for row in attribute_rows(connection, rows[:limit], id_key="id")]
    return {"projects": projects, "has_more": len(rows) > limit,
            "next_after": projects[-1]["id"] if projects else after,
            "query_ms": (time.perf_counter() - started) * 1000}


def project_count(connection, conditions, project_id=None, tiered_range=None, date_filter=None, baseline_range=None, baseline_answered=None, language=None):
    where, parameters = project_predicate(conditions, project_id, tiered_range, date_filter, baseline_range, baseline_answered, language)
    return connection.execute(f"SELECT count(*) FROM projects p WHERE {where}", parameters).fetchone()[0]
