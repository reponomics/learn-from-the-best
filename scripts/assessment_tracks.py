"""Separate assessment scope from independent project progress filters."""

from urllib.parse import parse_qs

from criterion_text import criterion_order, display_metadata

TRACK_SCHEMA = """
CREATE TABLE IF NOT EXISTS baseline_progress (
    project_id INTEGER PRIMARY KEY,
    tiered_percentage INTEGER,
    level_1_percentage INTEGER,
    level_2_percentage INTEGER,
    level_3_percentage INTEGER,
    has_answered INTEGER NOT NULL CHECK (has_answered IN (0, 1))
);
CREATE INDEX IF NOT EXISTS baseline_progress_percentage
    ON baseline_progress(tiered_percentage, project_id);
CREATE INDEX IF NOT EXISTS baseline_progress_answered
    ON baseline_progress(has_answered, project_id);
"""
LEVEL_TRACKS = {"passing": "metal", "silver": "metal", "gold": "metal",
                "baseline-1": "baseline", "baseline-2": "baseline", "baseline-3": "baseline"}
BASELINE_PARAMETERS = {"baseline_gteq", "baseline_lteq", "baseline_answered"}


def validate_scope(track="all", level=None, series_levels=None):
    if not isinstance(track, str) or track not in {"all", "metal", "baseline"}:
        raise ValueError("Choose all, metal, or baseline as the assessment track.")
    if level is not None and (not isinstance(level, str) or level not in LEVEL_TRACKS):
        raise ValueError("Choose a supported assessment level.")
    if level is not None and track not in {"all", LEVEL_TRACKS[level]}:
        raise ValueError("The assessment level must belong to the selected track.")

    validate_series_levels(series_levels)
    if series_levels is not None and (track != "all" or level is not None):
        raise ValueError("Do not mix series level filters with legacy track or level filters.")


def validate_series_levels(series_levels):
    if series_levels is None:
        return
    if not isinstance(series_levels, tuple) or len(series_levels) != 2:
        raise ValueError("Provide one level selection for each series.")
    for value, track in zip(series_levels, ("metal", "baseline"), strict=True):
        normalize_series_selection(value, track)


def normalize_series_selection(value, track):
    if not isinstance(value, str):
        raise ValueError("Choose supported levels, all, or none for each series.")
    if value in {"all", "none"}:
        return value
    choices = [level for level, level_track in LEVEL_TRACKS.items() if level_track == track]
    selected = value.split(",")
    if not set(selected).issubset(choices) or len(selected) != len(set(selected)):
        raise ValueError("Choose distinct supported levels, all, or none for each series.")
    return ",".join(level for level in choices if level in selected)


def single_parameter(params, key, default=None):
    values = params.get(key, [default])
    if len(values) != 1:
        raise ValueError(f"Provide {key} once.")
    return values[0]


def parse_scope(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    track = single_parameter(params, "track", "all")
    level = single_parameter(params, "level")
    series_levels = None
    if "metal_level" in params or "baseline_level" in params:
        series_levels = tuple(single_parameter(params, key, "all") for key in ("metal_level", "baseline_level"))
    validate_scope(track, level, series_levels)
    if series_levels is not None:
        series_levels = tuple(normalize_series_selection(value, series_track)
                              for value, series_track in zip(series_levels, ("metal", "baseline"), strict=True))
    return {"track": track, "level": level, "series_levels": series_levels}


def validate_baseline_filters(baseline_range=None, baseline_answered=None):
    if baseline_answered is not None and type(baseline_answered) is not bool:
        raise ValueError("Baseline participation must be a boolean or omitted.")
    if baseline_range is None:
        return
    if not isinstance(baseline_range, tuple) or len(baseline_range) != 2:
        raise ValueError("Provide a lower and upper Baseline percentage.")
    if any(type(value) is not int for value in baseline_range):
        raise ValueError("Baseline percentages must be integers.")
    if not 0 <= baseline_range[0] <= baseline_range[1] <= 300:
        raise ValueError("Use 0 <= lower <= upper <= 300 for the Baseline range.")


def parse_baseline_filters(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    answered = single_parameter(params, "baseline_answered")
    if answered not in {None, "0", "1"}:
        raise ValueError("Use baseline_answered=0 or 1.")
    bounds = None
    if "baseline_gteq" in params or "baseline_lteq" in params:
        values = [single_parameter(params, key, "") for key in ("baseline_gteq", "baseline_lteq")]
        if any(not value.isascii() or not value.isdecimal() for value in values):
            raise ValueError("Provide one integer baseline_gteq and baseline_lteq.")
        bounds = tuple(int(value) for value in values)
    result = {"baseline_range": bounds, "baseline_answered": None if answered is None else answered == "1"}
    validate_baseline_filters(**result)
    return result


def parse_track_filters(query_string):
    return {**parse_scope(query_string), **parse_baseline_filters(query_string)}


def has_track_filter(track="all", level=None, baseline_range=None, baseline_answered=None, series_levels=None):
    return any((track != "all", level is not None, baseline_range is not None, baseline_answered is not None,
                series_levels is not None and series_levels != ("all", "all")))


def matches_scope(key, track="all", level=None, series_levels=None):
    metadata = display_metadata(key)
    if series_levels is not None:
        selected = series_levels[metadata["track"] == "baseline"]
        return selected == "all" or bool(set(selected.split(",")) & set(metadata["levels"]))
    return (track == "all" or metadata["track"] == track) and (level is None or level in metadata["levels"])


def scope_predicate(track="all", level=None, column="j.criterion", series_levels=None):
    validate_scope(track, level, series_levels)
    if series_levels is not None:
        return series_predicate(series_levels, column)
    if level:
        keys = [key for key in criterion_order() if matches_scope(key, track, level)]
        return f"{column} IN ({','.join('?' for _ in keys)})", keys
    if track == "all":
        return "1=1", []
    baseline = f"(substr(lower({column}),1,5) IN ('osps-', 'osps_'))"
    return baseline if track == "baseline" else f"NOT {baseline}", []


def series_predicate(series_levels, column):
    if series_levels == ("all", "all"):
        return "1=1", []
    clauses, values = [], []
    for track, selection in zip(("metal", "baseline"), series_levels, strict=True):
        if selection == "none":
            continue
        for level in selection.split(","):
            clause, parameters = scope_predicate(track, None if level == "all" else level, column)
            clauses.append(clause)
            values.extend(parameters)
    return "(" + " OR ".join(clauses) + ")" if clauses else "0=1", values


def baseline_predicate(baseline_range=None, baseline_answered=None, project_column="j.project_id"):
    validate_baseline_filters(baseline_range, baseline_answered)
    terms, values = [], []
    if baseline_range is not None:
        terms.append("tiered_percentage BETWEEN ? AND ?")
        values.extend(baseline_range)
    if baseline_answered is not None:
        terms.append("has_answered=?")
        values.append(int(baseline_answered))
    if not terms:
        return "1=1", []
    return f"{project_column} IN (SELECT project_id FROM baseline_progress WHERE {' AND '.join(terms)})", values


def project_in_baseline(connection, project_id, baseline_range=None, baseline_answered=None):
    condition, values = baseline_predicate(baseline_range, baseline_answered, "id")
    return connection.execute(f"SELECT 1 FROM projects WHERE id=? AND {condition}", [project_id, *values]).fetchone() is not None


def recorded_percentage(record, field, maximum):
    value = record.get(field)
    if value is not None and (type(value) is not int or not 0 <= value <= maximum):
        raise ValueError(f"Invalid recorded {field}.")
    return value


def insert_baseline_progress(connection, record):
    percentages = [recorded_percentage(record, "baseline_tiered_percentage", 300)]
    percentages.extend(recorded_percentage(record, f"badge_percentage_baseline_{level}", 100) for level in (1, 2, 3))
    answered = any(key.lower().startswith(("osps-", "osps_")) and key.endswith("_status")
                   and str(value) in {"1", "2", "3", "Met", "Unmet", "N/A"}
                   for key, value in record.items())
    connection.execute("INSERT OR REPLACE INTO baseline_progress VALUES (?, ?, ?, ?, ?, ?)",
                       (record["id"], *percentages, int(answered)))


def project_progress(connection, project_id):
    metal = connection.execute("SELECT tiered_percentage FROM project_progress WHERE project_id=?", (project_id,)).fetchone()
    baseline = connection.execute("""SELECT tiered_percentage,level_1_percentage,level_2_percentage,
        level_3_percentage,has_answered FROM baseline_progress WHERE project_id=?""", (project_id,)).fetchone()
    baseline_data = dict(baseline) if baseline else None
    if baseline_data is not None:
        baseline_data["has_answered"] = bool(baseline_data["has_answered"])
    return {"metal": {"tiered_percentage": metal[0] if metal else None}, "baseline": baseline_data}
