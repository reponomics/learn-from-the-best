"""Filter recorded response statuses across enum and textual source values."""

from urllib.parse import parse_qs

from project_query import canonical_status

STATUS_VALUES = {
    "Met": ("Met", "3"),
    "Unmet": ("Unmet", "1"),
    "N/A": ("N/A", "2"),
    "?": ("?", "0"),
    "No status": ("No status", "", "None"),
}


def validate_statuses(statuses):
    if statuses is None:
        return
    if (not isinstance(statuses, tuple) or not statuses
            or any(not isinstance(value, str) or value not in STATUS_VALUES for value in statuses)):
        raise ValueError("Choose supported answer statuses: Met, Unmet, N/A, ?, or No status.")


def parse_response_statuses(query_string):
    values = parse_qs(query_string, keep_blank_values=True).get("status")
    if values is None:
        return None
    validate_statuses(tuple(values))
    # Stable order makes equivalent selections share a count-cache entry.
    return tuple(value for value in STATUS_VALUES if value in values)


def status_predicate(statuses, column="j.status"):
    validate_statuses(statuses)
    if statuses is None:
        return "1=1", []
    values = [raw for value in statuses for raw in STATUS_VALUES[value]]
    placeholders = ",".join("?" for _ in values)
    return f"coalesce(CAST({column} AS TEXT),'') IN ({placeholders})", values


def matches_status(value, statuses):
    return statuses is None or canonical_status(None if value == "None" else value) in statuses
