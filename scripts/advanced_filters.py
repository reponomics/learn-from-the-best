"""Descriptive criterion and justification filters for response search."""

from urllib.parse import parse_qs

from assessment_tracks import LEVEL_TRACKS, single_parameter, validate_scope

CRITERION_PROPERTIES = (
    "na_allowed", "na_justification_required", "met_justification_required", "met_url_required",
)
JUSTIFICATION_PROPERTIES = ("justification_present", "justification_length", "justification_url")
ADVANCED_PROPERTIES = CRITERION_PROPERTIES + JUSTIFICATION_PROPERTIES + ("received_points",)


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
    present, length, url = filters[4:7]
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
    if filters is None or (all(value is None for value in filters[:4]) and filters[7] is None):
        return "1=1", []
    levels = selected_levels(track, level, series_levels)
    terms = [f"c.level IN ({','.join('?' for _ in levels)})"]
    values = list(levels)
    for key, value in zip(CRITERION_PROPERTIES, filters[:4], strict=True):
        if value is not None:
            terms.append(f"c.{key}=?")
            values.append(int(value))
    if filters[7] is not None:
        return received_points_predicate(filters, levels, terms, values, column)
    return (f"{column} IN (SELECT a.alias FROM catalog_aliases a JOIN catalog_levels c "
            f"ON c.criterion_id=a.criterion_id WHERE {' AND '.join(terms)})", values)


def received_points_predicate(filters, levels, terms, values, column):
    """Probe only this response's levels; prepare criterion properties once."""
    if any(value is not None for value in filters[:4]):
        scope = ("(rp.criterion,rp.level) IN (SELECT a.alias,c.level FROM catalog_aliases a "
                 f"JOIN catalog_levels c ON c.criterion_id=a.criterion_id WHERE {' AND '.join(terms)})")
    else:
        # Avoid one PK seek per selected level; inspect the few levels for this response.
        scope = f"+rp.level IN ({','.join('?' for _ in levels)})"
    return (f"EXISTS (SELECT 1 FROM response_points rp WHERE rp.project_id=j.project_id "
            f"AND rp.criterion={column} AND {scope} AND rp.received_points=?)", [*values, int(filters[7])])


def justification_predicate(filters):
    validate_advanced_filters(filters)
    if filters is None or all(value is None for value in filters[4:7]):
        return "1=1", []
    terms, values = [], []
    for key, value in zip(JUSTIFICATION_PROPERTIES, filters[4:7], strict=True):
        if value is not None:
            terms.append(f"coalesce((SELECT f.{key} FROM response_features f "
                         "WHERE f.project_id=j.project_id AND f.criterion=j.criterion),0)=?")
            values.append(int(value))
    return " AND ".join(terms), values


def needs_populated_responses(filters):
    return filters is not None and any(value is True for value in filters[4:7])


def filter_advanced_rows(connection, rows, filters, track="all", level=None, series_levels=None):
    validate_advanced_filters(filters)
    if filters is None:
        return rows
    properties, values = criterion_properties_predicate(filters, track, level, series_levels)
    justification, justification_values = justification_predicate(filters)
    projects = {row["project_id"] for row in rows}
    keys: set[tuple[int, str]] = set()
    for project in projects:
        keys.update((project, row[0]) for row in connection.execute(
            f"SELECT j.criterion FROM response_features j WHERE j.project_id=? AND {properties} AND {justification}",
            [project, *values, *justification_values]))
    return [row for row in rows if (row["project_id"], row["criterion"]) in keys]
