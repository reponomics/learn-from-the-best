"""Shared request parsing and explicit uncached count utilities."""

import time
from contextlib import closing
from urllib.parse import parse_qs

from advanced_filters import parse_advanced_filters
from assessment_tracks import (
    BASELINE_PARAMETERS,
    matches_scope,
    parse_baseline_filters,
    parse_track_filters,
    validate_scope,
)
from criterion_catalog import parse_category_filter
from criterion_text import criterion_search_key, display_metadata
from project_dates import date_metadata, parse_date_filter
from project_languages import parse_language_filter
from project_query import parse_conditions, project_count, validate_project_selection
from response_statuses import parse_response_statuses
from search_core import connect_database, count_summary, range_metadata, validate_project_query, validate_tiered_range

PROJECT_QUERY_PATHS = frozenset({"/api/project-search", "/api/project-count"})


def query_length_limit(path):
    return 24_576 if path in PROJECT_QUERY_PATHS else 4096


def parse_project_query(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    allowed = {"conditions", "after", "project", "gteq", "lteq", "date_field", "date_from", "date_to", "language"} | BASELINE_PARAMETERS
    if set(params) - allowed or any(len(values) != 1 for key, values in params.items() if key not in {"project", "language"}):
        raise ValueError("Use each supported project-query parameter once.")
    conditions = parse_conditions(query_string)
    after = parse_cursor(params.get("after", ["0"])[0])
    project_id, _empty = parse_project_filter(query_string)
    filters = {"project_id": project_id, "tiered_range": parse_tiered_filter(query_string),
               "date_filter": parse_date_filter(query_string), **parse_baseline_filters(query_string), "language": parse_language_filter(query_string)}
    validate_project_selection(conditions, **filters)
    return conditions, after, filters


def project_count_response(connection, conditions, filters):
    """Execute an uncached project count for direct callers and benchmarks."""
    started = time.perf_counter()
    total = project_count(connection, conditions, **filters)
    return {"total": total, "count_ms": (time.perf_counter() - started) * 1000}


def count_response(connection, query, criterion=None, project_id=None, include_empty=False, tiered_range=None, date_filter=None, **track_filters):
    """Execute an uncached response count for direct callers and benchmarks."""
    started = time.perf_counter()
    counts = count_summary(connection, query, criterion=criterion, project_id=project_id,
                          include_empty=include_empty, tiered_range=tiered_range, date_filter=date_filter, **track_filters)
    result = {"query": query, "criterion": criterion, **counts,
            "count_ms": (time.perf_counter() - started) * 1000, **range_metadata(tiered_range), **date_metadata(date_filter)}
    if project_id is not None:
        result.update(project_id=project_id, include_empty=include_empty)
    return result


def parse_cursor(value):
    try:
        after = int(value)
    except ValueError as error:
        raise ValueError("The page cursor must be a nonnegative integer.") from error
    if not 0 <= after < 2**63:
        raise ValueError("The page cursor is out of range.")
    return after


def parse_search(query_string: str) -> tuple[str, int, str | tuple[str, ...] | None]:
    params = parse_qs(query_string, keep_blank_values=True)
    query = params.get("q", [""])[0]
    criteria = tuple(dict.fromkeys(params.get("criterion", [])))
    criterion = criteria[0] if len(criteria) == 1 else criteria or None
    parse_project_filter(query_string)
    parse_tiered_filter(query_string)
    parse_date_filter(query_string)
    parse_track_filters(query_string)
    parse_language_filter(query_string)
    parse_category_filter(query_string)
    parse_response_statuses(query_string)
    parse_advanced_filters(query_string)
    validate_project_query(query, criterion)
    if query and not 3 <= len(query) <= 200:
        raise ValueError("Enter between 3 and 200 characters, or leave search text empty to browse.")
    return query, parse_cursor(params.get("after", ["0"])[0]), criterion


def parse_tiered_filter(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    if "gteq" not in params and "lteq" not in params:
        return None
    values = []
    for key in ("gteq", "lteq"):
        choices = params.get(key, [])
        if len(choices) != 1 or not choices[0].isascii() or not choices[0].isdecimal():
            raise ValueError("Provide one integer gteq and lteq for the tiered range.")
        values.append(int(choices[0]))
    result = tuple(values)
    validate_tiered_range(result)
    return result


def parse_project_filter(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    values = tuple(dict.fromkeys(params.get("project", [])))
    projects = []
    for value in values:
        if not value.isascii() or not value.isdecimal() or not 0 < int(value) < 2**63:
            raise ValueError("Invalid project ID.")
        projects.append(int(value))
    project_id = projects[0] if len(projects) == 1 else tuple(projects) or None
    empty = params.get("include_empty", ["0"])
    if len(empty) != 1 or empty[0] not in ("0", "1"):
        raise ValueError("Use include_empty=0 or 1.")
    return project_id, empty[0] == "1"


def load_criterion_options(database, catalog):
    with closing(connect_database(database)) as connection:
        keys = [row[0] for row in connection.execute(
            "SELECT criterion FROM justifications UNION SELECT criterion FROM criterion_statuses ORDER BY criterion")]
    options = []
    for key in keys:
        descriptions = [variant["description"] for variant in catalog.get(key, [])]
        options.append({"id": key, "description": descriptions[0] if descriptions else "Reference wording unavailable.",
                        "search_text": " ".join([key, *descriptions]).casefold(),
                        **{name: value for name, value in display_metadata(key).items() if name != "position"}})
    return options


def criterion_matches(option, term, normalized):
    return term in option["search_text"] or normalized in criterion_search_key(option["id"])


def suggest_criteria(options, query, track="all", level=None, series_levels=None, category_keys=None):
    validate_scope(track, level, series_levels)
    if len(query) > 200 or "\x00" in query:
        raise ValueError("Invalid criterion search.")
    term = query.strip().casefold()
    normalized = criterion_search_key(term)
    options = filter_category_options(options, category_keys)
    matches = [option for option in options if term
               and criterion_matches(option, term, normalized)
               and matches_scope(option["id"], track, level, series_levels)]
    matches.sort(key=lambda item: (criterion_search_key(item["id"]) != normalized,
                                  not criterion_search_key(item["id"]).startswith(normalized), item["id"].casefold()))
    return {"criteria": [{key: value for key, value in item.items() if key != "search_text"}
                         for item in matches[:8]], "has_more": len(matches) > 8}


def filter_category_options(options, category_keys):
    if category_keys is None:
        return options
    return [option for option in options if option["id"] in category_keys]
