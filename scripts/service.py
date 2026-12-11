"""Bounded, read-only WSGI service for the fixed search snapshot."""

import json
import logging
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs

from advanced_filters import parse_advanced_filters
from assessment_tracks import parse_scope, parse_track_filters
from baseline_findings import BASELINE_FINDINGS_PATH, BaselineFindings
from coupling_findings import COUPLING_FINDINGS_PATH, CouplingFindings
from criterion_catalog import category_options, matching_category_keys, parse_category_filter, validate_catalog
from criterion_text import load_criteria
from dataset_metadata import read_dataset_metadata
from default_counts import read_default_counts
from findings import FINDINGS_PATH, Findings, FindingsUnavailable
from language_findings import LANGUAGE_FINDINGS_PATH, LanguageFindings
from mapping_findings import MAPPING_FINDINGS_PATH, MappingFindings
from mention_findings import MENTION_FINDINGS_PATH, MentionFindings
from missing_url_findings import MISSING_URL_FINDINGS_PATH, MissingUrlFindings
from origin_auth import OriginAuthentication, load_origin_secret
from project_dates import date_metadata, parse_date_filter
from project_finder import load_project_options, suggest_projects
from project_languages import load_language_options, parse_language_filter, suggest_languages
from project_query import project_count, project_search
from query_deadline import set_query_deadline
from response_features import validate_response_features
from response_groups import resolve_response_group
from response_statuses import parse_response_statuses
from search_core import connect_database, count_summary, range_metadata, search
from search_requests import (
    load_criterion_options,
    parse_project_filter,
    parse_project_query,
    parse_search,
    parse_tiered_filter,
    query_length_limit,
    suggest_criteria,
)
from web_assets import WebAsset, WebAssets, content_policy


class CountBusy(Exception):
    """A count is already using the service's single count execution slot."""


class SearchApplication:
    def __init__(self, database, count_cache_size=128, findings_path=FINDINGS_PATH, language_findings_path=LANGUAGE_FINDINGS_PATH,
                 mapping_findings_path=MAPPING_FINDINGS_PATH, coupling_findings_path=COUPLING_FINDINGS_PATH,
                 mention_findings_path=MENTION_FINDINGS_PATH, missing_url_findings_path=MISSING_URL_FINDINGS_PATH,
                 baseline_findings_path=BASELINE_FINDINGS_PATH):
        self.database = Path(database).resolve()
        self.assets = WebAssets()
        self.policy = content_policy()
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
        self.count_cache_size = count_cache_size
        self.count_cache = OrderedDict()
        self.cache_lock = threading.Lock()
        self.count_slot = threading.BoundedSemaphore(1)
        self.routes = {
            "/api/search": self.search_response,
            "/api/count": self.count_response,
            "/api/criterion": self.criterion_response,
            "/api/criteria": self.criteria_response,
            "/api/categories": self.categories_response,
            "/api/projects": self.projects_response,
            "/api/languages": self.languages_response,
            "/api/project-search": self.project_search_response,
            "/api/project-count": self.project_count_response,
            "/api/dataset": lambda _query_string: self.dataset_metadata,
            "/api/findings": self.findings.summary,
            "/api/finding-projects": self.findings.projects,
            "/api/baseline-findings": self.baseline_findings.summary,
            "/api/baseline-finding-projects": self.baseline_findings.projects,
            "/api/language-findings": self.language_findings.summary,
            "/api/language-finding-projects": self.language_findings.projects,
            "/api/mapping-findings": self.mapping_findings.summary,
            "/api/mapping-pair": self.mapping_findings.detail,
            "/api/mapping-finding-projects": self.mapping_findings.projects,
            "/api/coupling-findings": self.coupling_findings.summary,
            "/api/coupling-pair": self.coupling_findings.detail,
            "/api/coupling-finding-projects": self.coupling_findings.projects,
            "/api/mention-findings": self.mention_findings.summary,
            "/api/missing-url-findings": self.missing_url_findings.summary,
            "/api/mention-project": self.mention_findings.detail,
            "/api/mention-finding-responses": self.mention_findings.responses,
            "/healthz": self.health_response,
        }
        with closing(self.connection()) as connection:
            validate_catalog(connection)
            validate_response_features(connection)
        self.health_response("")  # Fail startup if the artifact is missing or incompatible.
        self.default_count_cache = self.load_default_counts()

    def load_default_counts(self):
        """Pin prepared browse totals without executing aggregate queries at startup."""
        with closing(self.connection()) as connection:
            prepared = read_default_counts(connection)
        counts = {}
        for include_empty, total in prepared.items():
            # Both spellings select all badge levels and have identical totals.
            for series_levels in (None, ("all", "all")):
                key = ("", None, None, include_empty, None, None, "all", None, None,
                       None, None, series_levels, None, None, None, None)
                counts[key] = total
        return counts

    def connection(self):
        connection = connect_database(self.database)
        set_query_deadline(connection)
        return connection

    def health_response(self, _query_string):
        with closing(self.connection()) as connection:
            connection.execute("SELECT id FROM justifications LIMIT 1").fetchone()
            connection.execute("SELECT project_entry_attribution FROM project_attributions LIMIT 1").fetchone()
            connection.execute("SELECT rowid FROM substrings LIMIT 1").fetchone()
            connection.execute("SELECT project_id FROM criterion_statuses LIMIT 1").fetchone()
            connection.execute("SELECT project_id FROM baseline_progress LIMIT 1").fetchone()
            connection.execute("SELECT project_id FROM project_language_records LIMIT 1").fetchone()
            connection.execute("SELECT project_id FROM project_languages LIMIT 1").fetchone()
            connection.execute("SELECT criterion_id FROM catalog_levels LIMIT 1").fetchone()
        return {"status": "ok"}

    def search_response(self, query_string):
        query, after, criterion = parse_search(query_string)
        project_id, include_empty = parse_project_filter(query_string)
        tiered_range = parse_tiered_filter(query_string)
        date_filter = parse_date_filter(query_string)
        track_filters = parse_track_filters(query_string)
        language = parse_language_filter(query_string)
        category = parse_category_filter(query_string)
        statuses = parse_response_statuses(query_string)
        advanced = parse_advanced_filters(query_string)
        project_group = resolve_response_group(query_string, self.findings, self.dataset_metadata.get("snapshot_sha256"))
        with closing(self.connection()) as connection:
            return search(connection, query, limit=30, after=after, criterion=criterion,
                          project_id=project_id, include_empty=include_empty, tiered_range=tiered_range, date_filter=date_filter, language=language, category=category, statuses=statuses, project_group=project_group, advanced=advanced, **track_filters)

    def cached_count(self, key):
        if key in self.default_count_cache:
            return self.default_count_cache[key]
        with self.cache_lock:
            value = self.count_cache.get(key)
            if value is not None:
                self.count_cache.move_to_end(key)
            return value

    def compute_count(self, key):
        def compute(connection):
            return count_summary(connection, key[0], criterion=key[1], project_id=key[2],
                                 include_empty=key[3], tiered_range=key[4], date_filter=key[5],
                                 track=key[6], level=key[7], baseline_range=key[8], baseline_answered=key[9], language=key[10], series_levels=key[11], category=key[12], statuses=key[13], project_group=key[14], advanced=key[15])
        return self.compute_cached_count(key, compute)

    def compute_cached_count(self, key, compute):
        if not self.count_slot.acquire(blocking=False):
            raise CountBusy
        try:
            # Another request may have completed this key before slot acquisition.
            total = self.cached_count(key)
            if total is None:
                with closing(self.connection()) as connection:
                    total = compute(connection)
                with self.cache_lock:
                    self.count_cache[key] = total
                    if len(self.count_cache) > self.count_cache_size:
                        self.count_cache.popitem(last=False)
            return total
        finally:
            self.count_slot.release()

    def count_response(self, query_string):
        query, _after, criterion = parse_search(query_string)
        project_id, include_empty = parse_project_filter(query_string)
        tiered_range = parse_tiered_filter(query_string)
        date_filter = parse_date_filter(query_string)
        track_filters = parse_track_filters(query_string)
        language = parse_language_filter(query_string)
        category = parse_category_filter(query_string)
        statuses = parse_response_statuses(query_string)
        advanced = parse_advanced_filters(query_string)
        project_group = resolve_response_group(query_string, self.findings, self.dataset_metadata.get("snapshot_sha256"))
        started = time.perf_counter()
        key = (query.casefold(), criterion, project_id, include_empty, tiered_range, date_filter,
               track_filters["track"], track_filters["level"], track_filters["baseline_range"], track_filters["baseline_answered"], language, track_filters["series_levels"], category, statuses, project_group, advanced)
        counts = self.cached_count(key)
        if counts is None:
            counts = self.compute_count(key)
        result = {"query": query, "criterion": criterion, **counts,
                "count_ms": (time.perf_counter() - started) * 1000, **range_metadata(tiered_range), **date_metadata(date_filter)}
        if project_id is not None:
            result.update(project_id=project_id, include_empty=include_empty)
        return result

    def project_search_response(self, query_string):
        conditions, after, filters = parse_project_query(query_string)
        with closing(self.connection()) as connection:
            return project_search(connection, conditions, after=after, limit=10, **filters)

    def project_count_response(self, query_string):
        conditions, _after, filters = parse_project_query(query_string)
        normalized = tuple((criterion, status, text.casefold()) for criterion, status, text in conditions)
        key = ("project-query", normalized, filters["project_id"], filters["tiered_range"], filters["date_filter"],
               filters["baseline_range"], filters["baseline_answered"], filters["language"])
        started = time.perf_counter()
        total = self.cached_count(key)
        if total is None:
            total = self.compute_cached_count(key, lambda connection: project_count(connection, conditions, **filters))
        return {"total": total, "count_ms": (time.perf_counter() - started) * 1000}

    def criterion_response(self, query_string):
        key = parse_qs(query_string).get("id", [""])[0]
        if len(key) > 100 or "\x00" in key:
            raise ValueError("Invalid criterion.")
        return {"criterion": key, "variants": self.criteria.get(key, []),
                "source": self.criterion_source}

    def criteria_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        category = parse_category_filter(query_string)
        with closing(self.connection()) as connection:
            keys = matching_category_keys(connection, category) if category is not None else None
        return suggest_criteria(self.criterion_options, query, **parse_scope(query_string), category_keys=keys)

    def categories_response(self, _query_string):
        with closing(self.connection()) as connection:
            return category_options(connection)

    def languages_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        return suggest_languages(self.language_options, query)

    def projects_response(self, query_string):
        query = parse_qs(query_string).get("q", [""])[0]
        return suggest_projects(self.project_options, query)

    def dispatch(self, environ):
        method = environ.get("REQUEST_METHOD", "GET")
        if method not in ("GET", "HEAD"):
            return 405, {"error": "Only GET and HEAD are supported."}, [("Allow", "GET, HEAD")]
        query_string = environ.get("QUERY_STRING", "")
        path = environ.get("PATH_INFO", "/")
        if len(query_string) > query_length_limit(path):
            return 414, {"error": "Request URL is too long."}, []
        asset = self.assets.get(path)
        if asset is not None:
            return 200, asset, []
        handler = self.routes.get(path)
        if handler is None:
            return 404, {"error": "Not found."}, []
        return 200, handler(query_string), []

    def safe_dispatch(self, environ):
        try:
            return self.dispatch(environ)
        except ValueError as error:
            return 400, {"error": str(error)}, []
        except CountBusy:
            return 503, {"error": "Another count is running. Please retry shortly.", "code": "count_busy"}, [("Retry-After", "1")]
        except FindingsUnavailable as error:
            return 503, {"error": str(error)}, [("Retry-After", "1")]
        except sqlite3.Error:
            return 503, {"error": "Search could not complete. Try a more specific substring."}, [("Retry-After", "1")]
        except Exception as error:
            # Avoid logging query text, SQL parameters, or local file paths.
            logging.error("Search service error: %s", type(error).__name__)
            return 500, {"error": "The service could not complete this request."}, []

    def __call__(self, environ, start_response):
        status, result, extra_headers = self.safe_dispatch(environ)
        is_asset = isinstance(result, WebAsset)
        body = result.body if is_asset else json.dumps(result, ensure_ascii=False).encode()
        content_type = result.content_type if is_asset else "application/json; charset=utf-8"
        headers = [
            ("Content-Type", content_type), ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", self.policy),
            *extra_headers,
        ]
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [] if environ.get("REQUEST_METHOD") == "HEAD" else [body]


def main():
    from waitress import serve

    secret = load_origin_secret(os.environ)
    application = OriginAuthentication(SearchApplication(os.environ.get("DATABASE", "data/search.sqlite")), secret)
    serve(application, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")),
          threads=4, connection_limit=32, backlog=32, channel_timeout=15,
          cleanup_interval=5, max_request_header_size=32768, max_request_body_size=1024,
          outbuf_overflow=262144, outbuf_high_watermark=1048576,
          log_socket_errors=False, expose_tracebacks=False)


if __name__ == "__main__":
    main()
