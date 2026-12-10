"""Run the shared search application on a loopback-only development server."""

import argparse
from contextlib import closing
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import IO, cast
from wsgiref.simple_server import ServerHandler, WSGIRequestHandler, WSGIServer

from baseline_findings import BASELINE_FINDINGS_PATH
from coupling_findings import COUPLING_FINDINGS_PATH
from findings import FINDINGS_PATH
from language_findings import LANGUAGE_FINDINGS_PATH
from mapping_findings import MAPPING_FINDINGS_PATH
from mention_findings import MENTION_FINDINGS_PATH
from missing_url_findings import MISSING_URL_FINDINGS_PATH
from search_core import connect_database

# Retain direct helper imports for existing callers; HTTP requests use SearchApplication.
from search_requests import count_response as count_response
from search_requests import load_criterion_options as load_criterion_options
from search_requests import parse_cursor as parse_cursor
from search_requests import parse_project_filter as parse_project_filter
from search_requests import parse_project_query as parse_project_query
from search_requests import parse_search as parse_search
from search_requests import parse_tiered_filter as parse_tiered_filter
from search_requests import project_count_response as project_count_response
from search_requests import query_length_limit as query_length_limit
from search_requests import suggest_criteria as suggest_criteria
from service import SearchApplication


class SearchServer(ThreadingMixIn, WSGIServer):
    """Local transport only; routing, policy and caches belong to the shared app."""

    daemon_threads = True
    application: SearchApplication

    def __init__(self, database: Path, port: int, findings_path: Path = FINDINGS_PATH,
                 language_findings_path: Path = LANGUAGE_FINDINGS_PATH, mapping_findings_path: Path = MAPPING_FINDINGS_PATH,
                 coupling_findings_path: Path = COUPLING_FINDINGS_PATH, mention_findings_path: Path = MENTION_FINDINGS_PATH,
                 missing_url_findings_path: Path = MISSING_URL_FINDINGS_PATH, baseline_findings_path: Path = BASELINE_FINDINGS_PATH):
        self.application = SearchApplication(
            database, findings_path=findings_path, language_findings_path=language_findings_path,
            mapping_findings_path=mapping_findings_path, coupling_findings_path=coupling_findings_path,
            mention_findings_path=mention_findings_path, missing_url_findings_path=missing_url_findings_path,
            baseline_findings_path=baseline_findings_path)
        super().__init__(("127.0.0.1", port), SearchHandler)
        self.set_app(self.application)


class LocalServerHandler(ServerHandler):
    request_handler: WSGIRequestHandler


class SearchHandler(WSGIRequestHandler):
    server: SearchServer

    def log_message(self, format: str, *args: object) -> None:
        """Keep per-keystroke requests out of terminal output."""

    def handle(self) -> None:
        try:
            self.handle_request()
        except (BrokenPipeError, ConnectionResetError):
            pass  # A new keystroke can cancel an obsolete browser request.

    def handle_request(self) -> None:
        """Adapt one HTTP request to WSGI, marking this transport as threaded."""
        self.raw_requestline = self.rfile.readline(65537)
        if len(self.raw_requestline) > 65536:
            self.requestline = self.request_version = self.command = ""
            self.send_error(414)
            return
        if not self.parse_request():
            return
        handler = LocalServerHandler(self.rfile, cast(IO[bytes], self.wfile), self.get_stderr(), self.get_environ(), multithread=True)
        handler.request_handler = self
        handler.run(self.server.application)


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
