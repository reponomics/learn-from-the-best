"""Serve the local substring-search experiment; not a production web server."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from advanced_filters import parse_advanced_filters
from assessment_tracks import (
    BASELINE_PARAMETERS,
    matches_scope,
    parse_baseline_filters,
    parse_scope,
    parse_track_filters,
    validate_scope,
)
from baseline_findings import BASELINE_FINDINGS_PATH, BaselineFindings
from coupling_findings import COUPLING_FINDINGS_PATH, CouplingFindings
from criterion_catalog import category_options, matching_category_keys, parse_category_filter, validate_catalog
from criterion_text import criterion_search_key, display_metadata, load_criteria
from dataset_metadata import read_dataset_metadata
from findings import FINDINGS_PATH, Findings, FindingsUnavailable
from language_findings import LANGUAGE_FINDINGS_PATH, LanguageFindings
from mapping_findings import MAPPING_FINDINGS_PATH, MappingFindings
from mention_findings import MENTION_FINDINGS_PATH, MentionFindings
from missing_url_findings import MISSING_URL_FINDINGS_PATH, MissingUrlFindings
from project_dates import date_metadata, parse_date_filter
from project_finder import load_project_options, suggest_projects
from project_languages import load_language_options, parse_language_filter, suggest_languages
from project_query import parse_conditions, project_count, project_search, validate_project_selection
from query_deadline import set_query_deadline
from response_groups import resolve_response_group
from response_statuses import parse_response_statuses
from search_core import (
    connect_database,
    count_summary,
    range_metadata,
    search,
    validate_project_query,
    validate_tiered_range,
)
from web_assets import WebAssets, content_policy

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
    started = time.perf_counter()
    total = project_count(connection, conditions, **filters)
    return {"total": total, "count_ms": (time.perf_counter() - started) * 1000}


def count_response(connection, query, criterion=None, project_id=None, include_empty=False, tiered_range=None, date_filter=None, **track_filters):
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


class SearchServer(ThreadingHTTPServer):
    def __init__(self, database: Path, port: int, findings_path: Path = FINDINGS_PATH,
                 language_findings_path: Path = LANGUAGE_FINDINGS_PATH, mapping_findings_path: Path = MAPPING_FINDINGS_PATH,
                 coupling_findings_path: Path = COUPLING_FINDINGS_PATH, mention_findings_path: Path = MENTION_FINDINGS_PATH,
                 missing_url_findings_path: Path = MISSING_URL_FINDINGS_PATH, baseline_findings_path: Path = BASELINE_FINDINGS_PATH):
        self.database = database.resolve()
        with closing(connect_database(self.database)) as connection:
            validate_catalog(connection)
        self.assets = WebAssets()
        self.criteria, self.criterion_source = load_criteria()
        self.criterion_options = load_criterion_options(self.database, self.criteria)
        self.project_options = load_project_options(self.database)
        self.language_options = load_language_options(self.database)
        self.dataset_metadata = read_dataset_metadata(self.database)
        self.findings = Findings(findings_path)
        self.baseline_findings = BaselineFindings(baseline_findings_path)
        self.language_findings = LanguageFindings(language_findings_path)
        self.mapping_findings = MappingFindings(mapping_findings_path)
        self.coupling_findings = CouplingFindings(coupling_findings_path)
        self.mention_findings = MentionFindings(mention_findings_path)
        self.missing_url_findings = MissingUrlFindings(missing_url_findings_path)
        super().__init__(("127.0.0.1", port), SearchHandler)


class SearchHandler(BaseHTTPRequestHandler):
    server: SearchServer

    def log_message(self, format: str, *args: object) -> None:
        """Keep per-keystroke requests out of terminal output."""

    def respond(self, status: int, content: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", content_policy())
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass  # A new keystroke can cancel an obsolete browser request.

    def respond_json(self, status: int, value: dict) -> None:
        self.respond(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if len(url.query) > query_length_limit(url.path):
            self.respond_json(414, {"error": "Request URL is too long."})
            return
        asset = self.server.assets.get(url.path)
        if asset is not None:
            self.respond(200, asset.body, asset.content_type)
        elif url.path in ("/api/search", "/api/count"):
            self.search_response(url.query, count_only=url.path == "/api/count")
        elif url.path == "/api/criterion":
            self.criterion_response(url.query)
        elif url.path == "/api/criteria":
            self.criteria_response(url.query)
        elif url.path == "/api/categories":
            with closing(connect_database(self.server.database)) as connection:
                self.respond_json(200, category_options(connection))
        elif url.path == "/api/languages":
            self.languages_response(url.query)
        elif url.path == "/api/projects":
            self.projects_response(url.query)
        elif url.path == "/api/dataset":
            self.respond_json(200, self.server.dataset_metadata)
        elif url.path in {"/api/baseline-findings", "/api/baseline-finding-projects", "/api/findings", "/api/finding-projects", "/api/language-findings", "/api/language-finding-projects",
                          "/api/mapping-findings", "/api/mapping-pair", "/api/mapping-finding-projects",
                          "/api/coupling-findings", "/api/coupling-pair", "/api/coupling-finding-projects",
                          "/api/mention-findings", "/api/mention-project", "/api/mention-finding-responses", "/api/missing-url-findings"}:
            self.findings_response(url.path, url.query)
        elif url.path in PROJECT_QUERY_PATHS:
            self.project_query_response(url.query, count_only=url.path == "/api/project-count")
        else:
            self.respond_json(404, {"error": "Not found."})

    def findings_response(self, path, query_string):
        try:
            handler = {"/api/findings": self.server.findings.summary,
                       "/api/finding-projects": self.server.findings.projects,
                       "/api/baseline-findings": self.server.baseline_findings.summary,
                       "/api/baseline-finding-projects": self.server.baseline_findings.projects,
                       "/api/language-findings": self.server.language_findings.summary,
                       "/api/language-finding-projects": self.server.language_findings.projects,
                       "/api/mapping-findings": self.server.mapping_findings.summary,
                       "/api/mapping-pair": self.server.mapping_findings.detail,
                       "/api/mapping-finding-projects": self.server.mapping_findings.projects,
                       "/api/coupling-findings": self.server.coupling_findings.summary,
                       "/api/coupling-pair": self.server.coupling_findings.detail,
                       "/api/coupling-finding-projects": self.server.coupling_findings.projects,
                       "/api/mention-findings": self.server.mention_findings.summary,
                       "/api/missing-url-findings": self.server.missing_url_findings.summary,
                       "/api/mention-project": self.server.mention_findings.detail,
                       "/api/mention-finding-responses": self.server.mention_findings.responses}[path]
            result = handler(query_string)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        except FindingsUnavailable as error:
            self.respond_json(503, {"error": str(error)})
            return
        self.respond_json(200, result)

    def criterion_response(self, query_string):
        key = parse_qs(query_string).get("id", [""])[0]
        variants = self.server.criteria.get(key, [])
        self.respond_json(200, {"criterion": key, "variants": variants,
                                "source": self.server.criterion_source})

    def criteria_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        try:
            category = parse_category_filter(query_string)
            with closing(connect_database(self.server.database)) as connection:
                keys = matching_category_keys(connection, category) if category is not None else None
            result = suggest_criteria(self.server.criterion_options, query, **parse_scope(query_string), category_keys=keys)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        self.respond_json(200, result)

    def languages_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        try:
            result = suggest_languages(self.server.language_options, query)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        self.respond_json(200, result)

    def projects_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        try:
            result = suggest_projects(self.server.project_options, query)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        self.respond_json(200, result)

    def search_response(self, query_string: str, count_only=False) -> None:
        try:
            query, after, criterion = parse_search(query_string)
            project_id, include_empty = parse_project_filter(query_string)
            tiered_range = parse_tiered_filter(query_string)
            date_filter = parse_date_filter(query_string)
            track_filters = parse_track_filters(query_string)
            track_filters["language"] = parse_language_filter(query_string)
            track_filters["category"] = parse_category_filter(query_string)
            track_filters["statuses"] = parse_response_statuses(query_string)
            track_filters["advanced"] = parse_advanced_filters(query_string)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        try:
            track_filters["project_group"] = resolve_response_group(query_string, self.server.findings, self.server.dataset_metadata.get("snapshot_sha256"))
            with closing(connect_database(self.server.database)) as connection:
                set_query_deadline(connection)
                if count_only:
                    result = count_response(connection, query, criterion, project_id, include_empty, tiered_range, date_filter, **track_filters)
                else:
                    result = search(connection, query, limit=30, after=after, criterion=criterion,
                                    project_id=project_id, include_empty=include_empty, tiered_range=tiered_range, date_filter=date_filter, **track_filters)
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        except FindingsUnavailable as error:
            self.respond_json(503, {"error": str(error)})
            return
        except sqlite3.Error:
            self.respond_json(503, {"error": "Search could not complete. Try a more specific substring."})
            return
        self.respond_json(200, result)

    def project_query_response(self, query_string, count_only=False):
        try:
            conditions, after, filters = parse_project_query(query_string)
            with closing(connect_database(self.server.database)) as connection:
                set_query_deadline(connection)
                result = (project_count_response(connection, conditions, filters) if count_only else
                          project_search(connection, conditions, after=after, limit=10, **filters))
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        except sqlite3.Error:
            self.respond_json(503, {"error": "Project query could not complete. Try narrower conditions."})
            return
        self.respond_json(200, result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with closing(connect_database(args.database)) as connection:
        connection.execute("SELECT id FROM justifications LIMIT 1")
    with SearchServer(args.database, args.port) as server:
        print(f"Local search: http://127.0.0.1:{server.server_port} (Ctrl-C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
