"""Literal, Unicode-casefolded substring search over an immutable snapshot."""

import json
import re
import sqlite3
import time
from pathlib import Path

from advanced_filters import (
    criterion_properties_predicate,
    filter_advanced_rows,
    justification_predicate,
    needs_populated_responses,
    validate_advanced_filters,
)
from assessment_tracks import (
    TRACK_SCHEMA,
    baseline_predicate,
    matches_scope,
    project_in_baseline,
    project_progress,
    scope_predicate,
    validate_baseline_filters,
    validate_scope,
)
from criterion_catalog import category_predicate, filter_category_rows, initialized_catalog_schema, validate_category
from criterion_text import display_metadata
from default_counts import (
    DEFAULT_COUNTS_SCHEMA,
    POPULATE_CRITERION_COUNTS_SQL,
    POPULATE_DEFAULT_COUNTS_SQL,
    prepared_scope_count,
)
from project_attribution import ATTRIBUTION_SCHEMA, attribute_rows
from project_dates import DATE_SCHEMA, date_metadata, date_predicate, project_in_dates, validate_date_filter
from project_languages import (
    LANGUAGE_SCHEMA,
    language_predicate,
    project_in_language,
    project_language_metadata,
    validate_language,
)
from project_query import STATUS_SCHEMA
from response_features import FEATURE_SCHEMA
from response_statuses import matches_status, status_predicate, validate_statuses

SCHEMA = """
CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT, repo_url TEXT);
CREATE TABLE justifications (
    id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
    criterion TEXT NOT NULL, status TEXT, text TEXT NOT NULL, search_text TEXT NOT NULL
);
CREATE INDEX justifications_criterion ON justifications(criterion, id);
CREATE INDEX justifications_project ON justifications(project_id, id);
CREATE TABLE project_assessments (project_id INTEGER PRIMARY KEY, statuses TEXT NOT NULL);
CREATE TABLE project_progress (project_id INTEGER PRIMARY KEY, tiered_percentage INTEGER);
CREATE INDEX project_progress_percentage ON project_progress(tiered_percentage, project_id);
"""
SCHEMA += initialized_catalog_schema()
SCHEMA += TRACK_SCHEMA
SCHEMA += DATE_SCHEMA
SCHEMA += STATUS_SCHEMA
SCHEMA += LANGUAGE_SCHEMA
SCHEMA += ATTRIBUTION_SCHEMA
SCHEMA += DEFAULT_COUNTS_SCHEMA
SCHEMA += FEATURE_SCHEMA
INDEX_SCHEMA = """
CREATE VIRTUAL TABLE substrings USING fts5(
    search_text, content='justifications', content_rowid='id',
    tokenize='trigram case_sensitive 1', detail=none, columnsize=0
);
INSERT INTO substrings(substrings) VALUES ('rebuild');
INSERT INTO substrings(substrings) VALUES ('optimize');
"""
INDEX_SCHEMA += POPULATE_DEFAULT_COUNTS_SQL + POPULATE_CRITERION_COUNTS_SQL


def connect_database(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA cache_size=-8192")
    connection.execute("PRAGMA query_only=ON")
    return connection


def text_predicate(query: str, indexed: bool = True) -> tuple[str, str, list, str]:
    """Use a safe literal GLOB segment as candidates; instr enforces exactness."""
    normalized = query.casefold()
    if not normalized or "\x00" in normalized:
        raise ValueError("Enter a nonempty query")
    literal = max(re.split(r"[\*?\[\]]", normalized), key=len)
    if indexed and len(literal) >= 3:
        return (
            # Preserve the trigram candidate order; letting project filters drive this
            # join can repeatedly probe FTS and sort the entire filtered corpus.
            "substrings CROSS JOIN justifications j ON j.id=substrings.rowid",
            "substrings.search_text GLOB ? AND instr(j.search_text, ?) > 0",
            ["*" + literal + "*", normalized],
            "trigram",
        )
    return "justifications j", "instr(j.search_text, ?) > 0", [normalized], "scan"


def predicate(query: str, indexed: bool = True, criterion=None):
    validate_project_query(query, criterion)
    if criterion:
        # The criterion index restricts work to this small cohort, even when the
        # substring is very common across the full corpus. Empty substrings
        # match every nonempty justification in the selected cohort.
        values = facet_values(criterion)
        placeholders = ",".join("?" for _ in values)
        condition = f"j.criterion IN ({placeholders})"
        parameters = list(values)
        if query:
            condition += " AND instr(j.search_text, ?) > 0"
            parameters.append(query.casefold())
        return "justifications j", condition, parameters, "criterion"
    return text_predicate(query, indexed)


def validate_tiered_range(tiered_range):
    if tiered_range is None:
        return
    if not isinstance(tiered_range, tuple) or len(tiered_range) != 2:
        raise ValueError("Provide a lower and upper tiered percentage.")
    lower, upper = tiered_range
    if type(lower) is not int or type(upper) is not int:
        raise ValueError("Tiered percentages must be integers.")
    if not 0 <= lower <= upper <= 300:
        raise ValueError("Use 0 <= lower <= upper <= 300 for the tiered percentage range.")


def search_source(query, indexed, criterion):
    if query == "" and criterion is None:
        return "justifications j", "1=1", [], "browse"
    return predicate(query, indexed, criterion)


def filtered_predicate(query, indexed=True, criterion=None, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, project_id=None, include_empty=False, category=None, statuses=None, project_group=None, advanced=None):
    validate_project_filter(project_id, include_empty)
    validate_tiered_range(tiered_range)
    validate_date_filter(date_filter)
    validate_scope(track, level, series_levels)
    validate_baseline_filters(baseline_range, baseline_answered)
    validate_language(language)
    validate_category(category)
    validate_statuses(statuses)
    validate_project_group(project_group)
    source, condition, parameters, strategy = search_source(query, indexed, criterion)
    if include_empty and not query and not needs_populated_responses(advanced):
        source = assessment_source()
        strategy = "assessments"
    if project_id is not None:
        projects = facet_values(project_id)
        condition += " AND j.project_id IN (" + ",".join("?" for _ in projects) + ")"
        parameters.extend(projects)
    if project_group is not None:
        condition += " AND j.project_id IN (" + ",".join("?" for _ in project_group) + ")" if project_group else " AND 0=1"
        parameters.extend(project_group)
    if tiered_range is not None:
        condition += " AND j.project_id IN (SELECT project_id FROM project_progress WHERE tiered_percentage BETWEEN ? AND ?)"
        parameters = [*parameters, *tiered_range]
    if date_filter is not None:
        dates_condition, dates_parameters = date_predicate(date_filter)
        condition += f" AND j.project_id IN (SELECT project_id FROM project_dates WHERE {dates_condition})"
        parameters.extend(dates_parameters)
    scope, scope_values = scope_predicate(track, level, series_levels=series_levels)
    baseline, baseline_values = baseline_predicate(baseline_range, baseline_answered)
    languages, language_values = language_predicate(language)
    categories, category_values = category_predicate(category)
    status, status_values = status_predicate(statuses)
    condition += f" AND {scope} AND {baseline} AND {languages} AND {categories} AND {status}"
    parameters.extend([*scope_values, *baseline_values, *language_values, *category_values, *status_values])
    properties, property_values = criterion_properties_predicate(advanced, track, level, series_levels)
    justification, justification_values = justification_predicate(advanced)
    condition += f" AND {properties} AND {justification}"
    parameters.extend([*property_values, *justification_values])
    return source, condition, parameters, strategy


def range_metadata(tiered_range):
    return {"gteq": tiered_range[0], "lteq": tiered_range[1]} if tiered_range is not None else {}


def result_sql(query: str, indexed: bool = True, criterion=None, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, project_id=None, include_empty=False, category=None, statuses=None, project_group=None, advanced=None):
    source, condition, parameters, strategy = filtered_predicate(query, indexed, criterion, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, project_id=project_id, include_empty=include_empty, statuses=statuses, project_group=project_group, advanced=advanced)
    if strategy == "assessments":
        _source, project_condition, project_parameters, _strategy = filtered_predicate(
            "", project_id=project_id, tiered_range=tiered_range, date_filter=date_filter,
            baseline_range=baseline_range, baseline_answered=baseline_answered, language=language, project_group=project_group)
        return assessment_result_sql(source, condition, project_condition), [*parameters, *project_parameters, *parameters, *parameters], strategy
    cursor_column = "substrings.rowid" if strategy == "trigram" else "j.id"
    project_join = "CROSS JOIN" if strategy == "trigram" else "JOIN"
    paging = f"AND {cursor_column} > ? ORDER BY {cursor_column} LIMIT ?"
    sql = f"""SELECT j.id, j.project_id, p.name AS project_name, p.repo_url,
        j.criterion, j.status, j.text FROM {source}
        {project_join} projects p ON p.id=j.project_id
        WHERE {condition} {paging}"""
    return sql, parameters, strategy


def search(connection, query: str, limit: int = 30, after: int = 0, indexed=True,
           criterion: str | tuple[str, ...] | None = None, project_id: int | tuple[int, ...] | None = None, include_empty=False, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, category=None, statuses=None, project_group=None, advanced=None):
    validate_advanced_filters(advanced)
    if not 1 <= limit <= 100 or after < 0:
        raise ValueError("Invalid limit or cursor")
    validate_project_filter(project_id, include_empty)
    validate_tiered_range(tiered_range)
    validate_date_filter(date_filter)
    validate_scope(track, level, series_levels)
    validate_baseline_filters(baseline_range, baseline_answered)
    validate_language(language)
    validate_category(category)
    validate_statuses(statuses)
    validate_project_group(project_group)
    if type(project_id) is int:
        return search_project(connection, query, limit, after, criterion, project_id, include_empty, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, statuses=statuses, project_group=project_group, advanced=advanced)
    sql, parameters, strategy = result_sql(query, indexed, criterion, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, project_id=project_id, include_empty=include_empty, statuses=statuses, project_group=project_group, advanced=advanced)
    started = time.perf_counter()
    if strategy == "assessments":
        rows = assessment_page(connection, sql, parameters, after, limit)
    else:
        rows = connection.execute(sql, [*parameters, after, limit + 1]).fetchall()
    visible = attribute_rows(connection, rows[:limit])
    elapsed = (time.perf_counter() - started) * 1000
    return {
        "query": query, "criterion": criterion, "normalized_query": query.casefold(), "strategy": strategy,
        "query_ms": elapsed, "rows": [decorate_response(row) for row in visible],
        "has_more": len(rows) > limit,
        "next_after": after + len(visible) if strategy == "assessments" else visible[-1]["id"] if visible else after,
        **range_metadata(tiered_range), **date_metadata(date_filter),
    }


def matching_ids(connection, query: str, indexed=True, criterion: str | tuple[str, ...] | None = None, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, category=None, statuses=None, project_group=None, advanced=None):
    validate_advanced_filters(advanced)
    source, condition, parameters, _ = filtered_predicate(query, indexed, criterion, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, statuses=statuses, project_group=project_group, advanced=advanced)
    return [row[0] for row in connection.execute(
        f"SELECT j.id FROM {source} WHERE {condition} ORDER BY j.id", parameters
    )]


def count_matches(connection, query: str, distinct_projects=False, criterion: str | tuple[str, ...] | None = None,
                  project_id: int | tuple[int, ...] | None = None, include_empty=False, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, category=None, statuses=None, project_group=None, advanced=None):
    validate_advanced_filters(advanced)
    validate_project_filter(project_id, include_empty)
    validate_tiered_range(tiered_range)
    validate_date_filter(date_filter)
    validate_scope(track, level, series_levels)
    validate_baseline_filters(baseline_range, baseline_answered)
    validate_language(language)
    validate_category(category)
    validate_statuses(statuses)
    validate_project_group(project_group)
    if type(project_id) is int:
        total = len(project_rows(connection, query, criterion, project_id, include_empty, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, statuses=statuses, project_group=project_group, advanced=advanced))
        return int(total > 0) if distinct_projects else total
    source, condition, parameters, strategy = filtered_predicate(query, criterion=criterion, tiered_range=tiered_range, date_filter=date_filter, track=track, level=level, baseline_range=baseline_range, baseline_answered=baseline_answered, language=language, series_levels=series_levels, category=category, project_id=project_id, include_empty=include_empty, statuses=statuses, project_group=project_group, advanced=advanced)
    if strategy == "assessments":
        return count_assessments(connection, condition, parameters, advanced, criterion)["projects_total" if distinct_projects else "total"]
    expression = "count(DISTINCT j.project_id)" if distinct_projects else "count(*)"
    return connection.execute(
        f"SELECT {expression} FROM {source} WHERE {condition}", parameters
    ).fetchone()[0]


def count_summary(connection, query: str, criterion: str | tuple[str, ...] | None = None,
                  project_id: int | tuple[int, ...] | None = None, include_empty=False, **filters):
    """Count responses and their distinct projects in the same filtered scan."""
    validate_advanced_filters(filters.get("advanced"))
    validate_project_filter(project_id, include_empty)
    if type(project_id) is int:
        total = count_matches(connection, query, criterion=criterion, project_id=project_id,
                              include_empty=include_empty, **filters)
        return {"total": total, "projects_total": int(total > 0)}
    source, condition, parameters, strategy = filtered_predicate(query, criterion=criterion, project_id=project_id, include_empty=include_empty, **filters)
    if can_use_prepared_scope_counts(query, criterion, project_id, include_empty, filters):
        prepared = prepared_scope_count(connection, condition, parameters, include_empty)
        if prepared is not None:
            return prepared
    if strategy == "assessments":
        return count_assessments(connection, condition, parameters, filters.get("advanced"), criterion)
    row = connection.execute(
        f"SELECT count(*), count(DISTINCT j.project_id) FROM {source} WHERE {condition}", parameters
    ).fetchone()
    return {"total": row[0], "projects_total": row[1]}


def can_use_prepared_scope_counts(query, criterion, project_id, include_empty, filters):
    """Only criterion-level predicates can be applied to prepared response totals."""
    if query or project_id is not None:
        return False
    # Populated criterion/category selections use the criterion index for both totals,
    # avoiding existence probes through every project's unrelated responses.
    if not include_empty and (criterion is not None or filters.get("category") is not None):
        return False
    if any(value is not None and key not in {"track", "level", "series_levels", "category"}
           for key, value in filters.items()):
        return False
    # Keep unrestricted counts as an independent source scan for offline validation.
    return criterion is not None or filters.get("track", "all") != "all" or any(
        filters.get(key) is not None for key in ("level", "series_levels", "category"))


def facet_values(value):
    """Keep scalar callers compatible while accepting immutable multi-selections."""
    return value if isinstance(value, tuple) else (value,)


def assessment_source():
    """Expand sorted criterion keys one project at a time, then hydrate its rows.

    CROSS JOIN and the existing project index keep this a bounded per-project
    operation. A global anti-join or automatic covering index would process the
    whole snapshot before returning even the first page.
    """
    return """(SELECT e.id,p.id AS project_id,keys.value AS criterion,
        CASE WHEN e.id IS NULL THEN s.status ELSE e.status END AS status,
        coalesce(e.text,'') AS text,coalesce(e.search_text,'') AS search_text
        FROM projects p CROSS JOIN json_each((SELECT json_group_array(criterion) FROM (
            SELECT criterion FROM criterion_statuses WHERE project_id=p.id
            UNION SELECT criterion FROM justifications WHERE project_id=p.id
            ORDER BY criterion))) keys
        LEFT JOIN justifications e INDEXED BY justifications_project
            ON e.project_id=p.id AND e.criterion=keys.value
        LEFT JOIN criterion_statuses s
            ON s.project_id=p.id AND s.criterion=keys.value) j"""


def assessment_result_sql(source, condition, project_condition):
    """Return one bounded row array per eligible project in explicit ID order."""
    # Do not let OR-connected language membership probes drive an unordered
    # project scan: SQLite would build every response array before sorting.
    project_condition = project_condition.replace("j.project_id", "+p.id")
    return f"""SELECT p.id,p.name,p.repo_url,
        (SELECT json_group_array(json_object('id',j.id,'project_id',j.project_id,
            'criterion',j.criterion,'status',j.status,'text',j.text))
         FROM {source} WHERE j.project_id=p.id AND {condition}) AS responses
        FROM projects p WHERE {project_condition} AND (
            EXISTS (SELECT 1 FROM criterion_statuses j WHERE j.project_id=p.id AND {condition})
            OR EXISTS (SELECT 1 FROM justifications j WHERE j.project_id=p.id AND {condition}))
        ORDER BY p.id"""


def assessment_page(connection, sql, parameters, after, limit):
    """Sort each bounded project array before applying the response offset.

    Sorting in Python guarantees criterion/ID tie order without depending on a
    virtual table's iteration order or sorting all assessments before LIMIT.
    """
    visible: list[dict] = []
    for project in connection.execute(sql, parameters):
        rows = sorted(json.loads(project["responses"]), key=lambda row: (row["criterion"], row["id"] or 0))
        if after >= len(rows):
            after -= len(rows)
            continue
        visible.extend({**row, "project_name": project["name"], "repo_url": project["repo_url"]}
                       for row in rows[after:after + limit + 1 - len(visible)])
        after = 0
        if len(visible) > limit:
            break
    return visible


def count_assessments(connection, condition, parameters, advanced=None, criterion=None):
    """Count recorded keys plus populated responses lacking a status record.

    The builder emits at most one justification per project/criterion. Looking
    for absent statuses scans the smaller response table and probes the status
    primary key, rather than anti-joining millions of status records.
    """
    if advanced is not None and advanced[7] is not None:
        return count_points_assessments(connection, condition, parameters, criterion)
    if advanced is not None and any(value is not None for value in advanced[4:7]):
        return count_negative_justifications(connection, condition, parameters, advanced)
    sql = f"""SELECT
        (SELECT count(*) FROM criterion_statuses j WHERE {condition}) +
        (SELECT count(*) FROM justifications j WHERE {condition} AND NOT EXISTS (
            SELECT 1 FROM criterion_statuses s
            WHERE s.project_id=j.project_id AND s.criterion=j.criterion)) AS total,
        (SELECT count(*) FROM projects p WHERE
            EXISTS (SELECT 1 FROM criterion_statuses j WHERE j.project_id=p.id AND {condition})
            OR EXISTS (SELECT 1 FROM justifications j WHERE j.project_id=p.id AND {condition})) AS projects_total"""
    return dict(connection.execute(sql, parameters * 4).fetchone())


def count_points_assessments(connection, condition, parameters, criterion):
    """Count points-filtered keys once, preserving locality on unrestricted scans."""
    # A criterion selection benefits from criterion_statuses_lookup. Broad scans
    # must visit projects in points-PK order instead of causing random probes.
    index = " INDEXED BY sqlite_autoindex_criterion_statuses_1" if criterion is None else ""
    sql = f"""WITH matches AS (
        SELECT j.project_id FROM criterion_statuses j{index}
            WHERE {condition}
        UNION ALL
        SELECT j.project_id FROM justifications j WHERE {condition} AND NOT EXISTS (
            SELECT 1 FROM criterion_statuses s WHERE s.project_id=j.project_id AND s.criterion=j.criterion)
    ) SELECT count(*) AS total,count(DISTINCT project_id) AS projects_total FROM matches"""
    return dict(connection.execute(sql, parameters * 2).fetchone())


def count_negative_justifications(connection, condition, parameters, advanced):
    """Subtract disqualified populated keys from per-project status totals.

    Negative text filters include empty answers. Counting the populated table
    separately avoids fetching justification text once for every status key.
    """
    hydrated, values = justification_predicate(advanced)
    base = condition.removesuffix(f" AND {hydrated}")
    base_values = parameters[:-len(values)]
    populated, populated_values = justification_predicate(advanced)
    has_status = "EXISTS (SELECT 1 FROM criterion_statuses s WHERE s.project_id=j.project_id AND s.criterion=j.criterion)"
    sql = f"""WITH counts AS (
        SELECT j.project_id,count(*) AS n FROM criterion_statuses j WHERE {base} GROUP BY j.project_id
        UNION ALL
        SELECT j.project_id,-count(*) AS n FROM justifications j
            WHERE {base} AND NOT ({populated}) AND {has_status} GROUP BY j.project_id
        UNION ALL
        SELECT j.project_id,count(*) AS n FROM justifications j
            WHERE {base} AND {populated} AND NOT {has_status} GROUP BY j.project_id
    ), totals AS (SELECT project_id,sum(n) AS n FROM counts GROUP BY project_id)
    SELECT coalesce(sum(n),0) AS total,coalesce(sum(n>0),0) AS projects_total FROM totals"""
    parameters = [*base_values, *base_values, *populated_values, *base_values, *populated_values]
    return dict(connection.execute(sql, parameters).fetchone())


def validate_project_filter(project_id, include_empty):
    if project_id is not None:
        values = facet_values(project_id)
        if not values or any(type(value) is not int or not 0 < value < 2**63 for value in values):
            raise ValueError("Invalid project ID.")
    if type(include_empty) is not bool:
        raise ValueError("Including empty justifications must be a boolean.")


def validate_project_group(project_group):
    if project_group is not None and (not isinstance(project_group, tuple)
            or any(type(value) is not int or not 0 < value < 2**63 for value in project_group)):
        raise ValueError("Invalid project group.")


def recorded_empty_rows(connection, project_id, present):
    record = connection.execute("SELECT statuses FROM project_assessments WHERE project_id=?",
                                (project_id,)).fetchone()
    if record is None:
        return []
    return [{"id": None, "project_id": project_id, "criterion": key, "status": value, "text": ""}
            for key, value in json.loads(record[0]).items() if key not in present]


def validate_project_query(query, criterion):
    if "\x00" in query:
        raise ValueError("Invalid query.")
    if criterion is not None:
        values = facet_values(criterion)
        if not values or any(not isinstance(value, str) or not value or len(value) > 100 or "\x00" in value for value in values):
            raise ValueError("Invalid criterion.")


def matches_project_row(row, normalized_query, criterion):
    return (criterion is None or row["criterion"] in facet_values(criterion)) and normalized_query in row["text"].casefold()


def project_in_range(connection, project_id, tiered_range):
    if tiered_range is None:
        return True
    return connection.execute("""SELECT 1 FROM project_progress
        WHERE project_id=? AND tiered_percentage BETWEEN ? AND ?""",
        (project_id, *tiered_range)).fetchone() is not None


def project_matches_filters(connection, project_id, tiered_range, date_filter, baseline_range, baseline_answered, language):
    return (project_in_range(connection, project_id, tiered_range)
            and project_in_baseline(connection, project_id, baseline_range, baseline_answered)
            and project_in_language(connection, project_id, language)
            and project_in_dates(connection, project_id, date_filter))


def project_rows(connection, query, criterion, project_id, include_empty, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, category=None, statuses=None, project_group=None, advanced=None):
    validate_project_query(query, criterion)
    validate_statuses(statuses)
    validate_project_group(project_group)
    if project_group is not None and project_id not in project_group:
        return []
    if not project_matches_filters(connection, project_id, tiered_range, date_filter, baseline_range, baseline_answered, language):
        return []
    rows = [dict(row) for row in connection.execute(
        "SELECT id,project_id,criterion,status,text FROM justifications WHERE project_id=?",
        (project_id,))]
    if include_empty and query == "":
        rows.extend(recorded_empty_rows(connection, project_id, {row["criterion"] for row in rows}))
    normalized = query.casefold()
    rows = filter_category_rows(connection, rows, category)
    rows = filter_advanced_rows(connection, rows, advanced, track, level, series_levels)
    return [row for row in rows if matches_project_row(row, normalized, criterion) and matches_scope(row["criterion"], track, level, series_levels) and matches_status(row["status"], statuses)]


def project_sort_key(row):
    return display_metadata(row["criterion"])["position"], row["criterion"], row["id"] or 0


def decorate_response(row):
    metadata = display_metadata(row["criterion"])
    return {**dict(row), "status_label": status_label(row["status"]),
            **{key: value for key, value in metadata.items() if key != "position"}}


def decorate_project_row(row, project):
    return {**decorate_response(row), "project_name": project["name"], "repo_url": project["repo_url"]}


def status_label(value):
    """Decode BadgeApp's criterion-status enum without changing the source value."""
    if value is None or value in ("", "None"):
        return "No status"
    return {"0": "?", "1": "Unmet", "2": "N/A", "3": "Met"}.get(str(value), str(value))


def search_project(connection, query, limit, after, criterion, project_id, include_empty, tiered_range=None, date_filter=None, track="all", level=None, baseline_range=None, baseline_answered=None, language=None, series_levels=None, category=None, statuses=None, project_group=None, advanced=None):
    started = time.perf_counter()
    project_row = connection.execute("SELECT id,name,repo_url FROM projects WHERE id=?", (project_id,)).fetchone()
    project = dict(project_row) if project_row is not None else None
    if project is not None:
        project["progress"] = project_progress(connection, project_id)
        project["implementation_languages"] = project_language_metadata(connection, project_id)
    rows = project_rows(connection, query, criterion, project_id, include_empty, tiered_range, date_filter, track, level, baseline_range, baseline_answered, language, series_levels=series_levels, category=category, statuses=statuses, project_group=project_group, advanced=advanced) if project else []
    rows.sort(key=project_sort_key)
    visible = attribute_rows(connection, [decorate_project_row(row, project) for row in rows[after:after + limit]])
    return {"query": query, "criterion": criterion, "normalized_query": query.casefold(),
            "strategy": "project", "order": "badge_criterion", "project": project,
            "project_id": project_id, "include_empty": include_empty,
            "query_ms": (time.perf_counter() - started) * 1000, "rows": visible,
            "has_more": after + limit < len(rows), "next_after": after + len(visible),
            **range_metadata(tiered_range), **date_metadata(date_filter)}
