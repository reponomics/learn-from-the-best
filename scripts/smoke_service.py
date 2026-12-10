"""Check a running release against its local search and Findings artifacts."""

import argparse
import json
import re
import time
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from criterion_text import load_criteria
from dataset_metadata import read_dataset_metadata
from findings_store import read_manifest, snapshot_identity
from provenance import analysis_fields
from search_core import connect_database, count_summary, search

USER_AGENT = "LearnFromTheBest-Smoke/1.0 (+https://github.com/reponomics/learn-from-the-best)"


def fetch(base_url, path):
    request = Request(base_url.rstrip("/") + path, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=15) as response:
        return response.read(), response.headers.get_content_type()


def fetch_json(base_url, path):
    body, content_type = fetch(base_url, path)
    if content_type != "application/json":
        raise ValueError(f"Expected JSON at {path}")
    return json.loads(body)


def wait_for_health(base_url, attempts):
    for attempt in range(attempts):
        try:
            if fetch_json(base_url, "/healthz") == {"status": "ok"}:
                return
        except (URLError, OSError, ValueError):
            pass
        if attempt + 1 < attempts:
            time.sleep(2)
    raise ValueError("Service did not become healthy")


def check_assets(base_url):
    body, content_type = fetch(base_url, "/")
    if content_type != "text/html":
        raise ValueError("Application page did not return HTML")
    assets = re.findall(r'(?:src|href)="(/assets/[^"?]+\.(?:js|css))"', body.decode())
    if not any(path.endswith(".js") for path in assets):
        raise ValueError("Application page has no compiled JavaScript")
    for path in assets:
        content, mime = fetch(base_url, path)
        expected = "text/css" if path.endswith(".css") else "text/javascript"
        if not content or mime != expected:
            raise ValueError(f"Invalid compiled asset: {path}")
    return assets


def require_forbidden(url, headers):
    try:
        with urlopen(Request(url, headers={**headers, "User-Agent": USER_AGENT}), timeout=15):
            pass
    except HTTPError as error:
        error.close()
        if error.code == 403:
            return
        raise ValueError(f"Origin restriction returned HTTP {error.code}, expected 403") from error
    raise ValueError("Origin permits unauthenticated application access")


def check_origin_access(origin_url, public_url, assets, attempts=30):
    """Health remains public; application routes must reject even a spoofed Host."""
    wait_for_health(origin_url, attempts)
    paths = ("/", "/index.html", "/api/dataset", "/api/search?q=sanitizer", "/api/findings",
             "/licenses/best-practices/LICENSE.txt", *assets)
    for headers in ({}, {"Host": urlsplit(public_url).netloc}):
        for path in paths:
            require_forbidden(origin_url.rstrip("/") + path, headers)


def check_catalog(base_url):
    criteria, source = load_criteria()
    key = next(iter(criteria))
    actual = fetch_json(base_url, "/api/criterion?" + urlencode({"id": key}))
    if actual.get("source") != source or actual.get("variants") != criteria[key]:
        raise ValueError("Running service does not have the expected criterion catalog")


def check_findings(base_url):
    manifest_path = Path(__file__).resolve().parents[1] / "analysis/published/current.json"
    expected = read_manifest(manifest_path)
    # Findings retain their own acquisition when the search database refreshes daily.
    for endpoint in ("/api/findings", "/api/baseline-findings", "/api/language-findings", "/api/mapping-findings",
                    "/api/coupling-findings", "/api/mention-findings", "/api/missing-url-findings"):
        snapshot = fetch_json(base_url, endpoint).get("snapshot", {})
        if snapshot.get("generation") != expected["generation"]:
            raise ValueError(f"Unexpected Findings generation at {endpoint}")
        if snapshot_identity(snapshot) != expected["snapshot"]:
            raise ValueError(f"Unexpected Findings snapshot at {endpoint}")
        for field, value in analysis_fields(expected.get("analysis")).items():
            if snapshot.get(field) != value:
                raise ValueError(f"Unexpected Findings analysis time at {endpoint}")


def smoke(base_url, database, attempts=30, origin_url=None):
    expected = read_dataset_metadata(database)
    if not expected.get("snapshot_sha256"):
        raise ValueError("Expected database has no dataset identity; run make refresh first")
    wait_for_health(base_url, attempts)
    actual = fetch_json(base_url, "/api/dataset")
    if actual != expected:
        raise ValueError("Running service does not have the expected dataset identity")
    assets = check_assets(base_url)
    check_catalog(base_url)
    check_findings(base_url)
    with closing(connect_database(database)) as connection:
        expected_rows = search(connection, "sanitizer", limit=30)["rows"]
        expected_count = count_summary(connection, "sanitizer")
    rows = fetch_json(base_url, "/api/search?q=sanitizer")["rows"]
    count = fetch_json(base_url, "/api/count?q=sanitizer")
    if rows != expected_rows or any(count.get(key) != value for key, value in expected_count.items()):
        raise ValueError("Search/count results differ from the built database")
    for path, key in (("/api/projects?q=linux", "projects"), ("/api/languages?q=python", "languages")):
        if not isinstance(fetch_json(base_url, path)[key], list):
            raise ValueError(f"Invalid lookup response: {path}")
    if origin_url:
        check_origin_access(origin_url, base_url, assets, attempts)
        print("Verified direct origin health and rejection of unauthenticated application requests")
    print(f"Verified assets, dataset {expected['snapshot_sha256']}, criterion catalog, all Findings studies, search, count and lookups at {base_url}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--attempts", type=int, default=30)
    parser.add_argument("--origin-url", help="Also verify direct origin health and application access restrictions")
    args = parser.parse_args()
    smoke(args.base_url, args.database, args.attempts, args.origin_url)
