"""UTC calendar-day filters over BadgeApp record dates, not repository activity."""

import re
from datetime import date, datetime, timezone
from urllib.parse import parse_qs

DATE_FIELDS = frozenset({"created_at", "updated_at"})
DATE_PARAMETERS = frozenset({"date_field", "date_from", "date_to"})
DATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_dates (
    project_id INTEGER PRIMARY KEY, created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS project_dates_created ON project_dates(created_at, project_id);
CREATE INDEX IF NOT EXISTS project_dates_updated ON project_dates(updated_at, project_id);
"""


def validate_day(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("Dates must use YYYY-MM-DD.")
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("Provide a valid calendar date.") from error


def validate_date_filter(date_filter):
    if date_filter is None:
        return
    if not isinstance(date_filter, tuple) or len(date_filter) != 3:
        raise ValueError("Provide a date field and at least one date bound.")
    field, since, until = date_filter
    if not isinstance(field, str) or field not in DATE_FIELDS:
        raise ValueError("Date field must be created_at or updated_at.")
    validate_date_bounds(since, until)


def validate_date_bounds(since, until):
    bounds = [value for value in (since, until) if value is not None]
    if not bounds:
        raise ValueError("Provide at least one date bound.")
    for value in bounds:
        validate_day(value)
    if since is not None and until is not None and since > until:
        raise ValueError("The start date must be on or before the end date.")


def parse_date_filter(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    keys = {key for key in params if key.startswith("date_")}
    if not keys:
        return None
    if not keys <= DATE_PARAMETERS:
        raise ValueError("Unknown date filter parameter.")
    if any(len(params[key]) != 1 for key in keys):
        raise ValueError("Provide each date filter parameter once.")
    values = tuple(params.get(key, [""])[0] or None for key in ("date_field", "date_from", "date_to"))
    validate_date_filter(values)
    return values


def date_metadata(date_filter):
    if date_filter is None:
        return {}
    return dict(zip(("date_field", "date_from", "date_to"), date_filter, strict=True))


def date_predicate(date_filter):
    """Column names are whitelisted; all date values remain bound parameters."""
    validate_date_filter(date_filter)
    field, since, until = date_filter
    column = "created_at" if field == "created_at" else "updated_at"
    clauses, parameters = [], []
    for operator, value in ((">=", since), ("<=", until)):
        if value is not None:
            clauses.append(f"{column} {operator} ?")
            parameters.append(value)
    return " AND ".join(clauses), parameters


def project_in_dates(connection, project_id, date_filter):
    if date_filter is None:
        return True
    condition, parameters = date_predicate(date_filter)
    return connection.execute(
        f"SELECT 1 FROM project_dates WHERE project_id=? AND {condition}",
        [project_id, *parameters],
    ).fetchone() is not None


def utc_day(value):
    """Preserve unknown timestamps; reject ambiguous timestamps without a timezone."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Recorded dates must be timezone-aware ISO timestamps or null.")
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            raise ValueError("Missing timezone")
        return timestamp.astimezone(timezone.utc).date().isoformat()
    except (ValueError, OverflowError) as error:
        raise ValueError("Recorded dates must be timezone-aware ISO timestamps or null.") from error


def insert_dates(connection, record):
    connection.execute("INSERT OR REPLACE INTO project_dates VALUES (?, ?, ?)",
                       (record["id"], utc_day(record.get("created_at")), utc_day(record.get("updated_at"))))
