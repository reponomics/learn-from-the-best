"""Descriptive criterion and justification filters for response search."""

import re
from urllib.parse import parse_qs

from assessment_tracks import LEVEL_TRACKS, single_parameter, validate_scope

CRITERION_PROPERTIES = (
    "na_allowed", "na_justification_required", "met_justification_required", "met_url_required",
)
JUSTIFICATION_PROPERTIES = ("justification_present", "justification_length", "justification_url")
ADVANCED_PROPERTIES = CRITERION_PROPERTIES + JUSTIFICATION_PROPERTIES
URL_PATTERN = re.compile(r"https?://[^/. ]+\.[^ ]")


def parse_advanced_filters(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    values = []
    for key in ADVANCED_PROPERTIES:
        value = single_parameter(params, key)
        if value not in {None, "0", "1"}:
            raise ValueError(f"Use {key}=0 or 1, or omit it.")
        values.append(None if value is None else value == "1")
    result = tuple(values) if any(value is not None for value in values) else None
    validate_advanced_filters(result)
    return result


def validate_filter_values(filters):
    if not isinstance(filters, tuple) or len(filters) != len(ADVANCED_PROPERTIES):
        raise ValueError("Provide boolean criterion and justification filters, or omit them.")
    if any(value is not None and type(value) is not bool for value in filters):
        raise ValueError("Provide boolean criterion and justification filters, or omit them.")


def validate_advanced_filters(filters):
    if filters is None:
        return
    validate_filter_values(filters)
    present, length, url = filters[4:]
    if (present is False and (length is True or url is True)) or (length is False and url is True):
        raise ValueError("URL-like text requires at least five characters and a justification.")


def selected_levels(track="all", level=None, series_levels=None):
    validate_scope(track, level, series_levels)
    if series_levels is not None:
        return [key for key, series in LEVEL_TRACKS.items()
                if series_levels[series == "baseline"] == "all"
                or key in series_levels[series == "baseline"].split(",")]
    return [key for key, series in LEVEL_TRACKS.items()
            if (track == "all" or series == track) and (level is None or level == key)]


def criterion_properties_predicate(filters, track="all", level=None, series_levels=None, column="j.criterion"):
    validate_advanced_filters(filters)
    if filters is None or all(value is None for value in filters[:4]):
        return "1=1", []
    levels = selected_levels(track, level, series_levels)
    terms = [f"c.level IN ({','.join('?' for _ in levels)})"]
    values = list(levels)
    for key, value in zip(CRITERION_PROPERTIES, filters[:4], strict=True):
        if value is not None:
            terms.append(f"c.{key}=?")
            values.append(int(value))
    return (f"{column} IN (SELECT a.alias FROM catalog_aliases a JOIN catalog_levels c "
            f"ON c.criterion_id=a.criterion_id WHERE {' AND '.join(terms)})", values)


def justification_predicate(filters, assessments=False):
    validate_advanced_filters(filters)
    if filters is None or all(value is None for value in filters[4:]):
        return "1=1", []
    text = ("coalesce((SELECT e.text FROM justifications e WHERE e.project_id=j.project_id "
            "AND e.criterion=j.criterion LIMIT 1),'')") if assessments else "j.text"
    # BadgeApp treats the entire field as a generic comment only at this exact prefix.
    rationale = f"substr({text},1,3) <> '// '"
    expressions = (f"{rationale} AND length({text}) > 0",
                   f"{rationale} AND length({text}) >= 5", f"{rationale} AND has_url({text})")
    terms, values = [], []
    for expression, value in zip(expressions, filters[4:], strict=True):
        if value is not None:
            terms.append(f"({expression})=?")
            values.append(int(value))
    return " AND ".join(terms), values


def register_advanced_functions(connection, filters):
    validate_advanced_filters(filters)
    if filters is not None and filters[6] is not None:
        connection.create_function("has_url", 1, lambda text: bool(URL_PATTERN.search(text or "")), deterministic=True)


def needs_populated_responses(filters):
    return filters is not None and any(value is True for value in filters[4:])


def filter_advanced_rows(connection, rows, filters, track="all", level=None, series_levels=None):
    validate_advanced_filters(filters)
    if filters is None:
        return rows
    clause, values = criterion_properties_predicate(filters, track, level, series_levels, "a.alias")
    keys = {row[0] for row in connection.execute(f"SELECT a.alias FROM catalog_aliases a WHERE {clause}", values)} if clause != "1=1" else None
    return [row for row in rows if (keys is None or row["criterion"] in keys) and matches_justification(row["text"], filters)]


def matches_justification(text, filters):
    if text.startswith("// "):
        text = ""
    actual = (bool(text), len(text) >= 5, bool(URL_PATTERN.search(text)))
    return all(expected is None or expected == value for expected, value in zip(filters[4:], actual, strict=True))
