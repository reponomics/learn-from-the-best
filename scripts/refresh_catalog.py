"""Fetch one upstream production revision and publish a generated criterion catalog."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "ossf/best-practices-badge"
UPSTREAM_URL = f"https://github.com/{UPSTREAM}"
SOURCE_FILES = ("criteria/criteria.yml", "criteria/baseline_criteria.yml", "config/locales/en.yml", "LICENSE")
OUTPUT_FILES = ("criteria.json", "source.json", "LICENSE.txt")
LEVELS = {"passing", "silver", "gold", "baseline-1", "baseline-2", "baseline-3"}
REQUEST_ATTEMPTS = 3
REQUEST_BUDGET = 90
RETRYABLE_HTTP = {429, 500, 502, 503, 504}


def retry_delay(error, attempt):
    value = error.headers.get("Retry-After", "")
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = parsedate_to_datetime(value).timestamp() - time.time()
        except (AttributeError, TypeError, ValueError, OverflowError):
            delay = 0
    return max(2 ** attempt, delay)


def retry_http_error(error, url, attempt, deadline):
    message = f"HTTP {error.code}: {error.reason} fetching {url} (attempt {attempt}/{REQUEST_ATTEMPTS})"
    if error.code not in RETRYABLE_HTTP or attempt == REQUEST_ATTEMPTS:
        raise RuntimeError(message) from error
    delay = retry_delay(error, attempt)
    if time.monotonic() + delay + 0.5 >= deadline:
        raise RuntimeError(f"{message}; retry delay exceeds the remaining {REQUEST_BUDGET}s request budget") from error
    print(f"Catalog request retry: {message}; retrying in {delay:g}s", file=sys.stderr)
    time.sleep(delay)


def read_response(request, timeout):
    with urlopen(request, timeout=timeout) as response:
        if response.headers.get("X-RateLimit-Remaining") == "0":
            raise RuntimeError("GitHub API rate limit exhausted; retry after reset "
                               + response.headers.get("X-RateLimit-Reset", "(see GitHub)"))
        content = response.read(5_000_001)
    if len(content) > 5_000_000:
        raise ValueError("Upstream response exceeded 5 MB")
    return content


def commit_sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Expected a full upstream commit SHA")
    return value


class GitHub:
    """Bounded, paced reads; credentials are restricted to the GitHub API."""

    def __init__(self, token=""):
        self.token = token

    def request(self, url):
        headers = {"User-Agent": "learn-from-the-best-catalog-refresh"}
        if url.startswith("https://api.github.com/"):
            headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
        request = Request(url, headers=headers)
        deadline = time.monotonic() + REQUEST_BUDGET
        for attempt in range(1, REQUEST_ATTEMPTS + 1):
            time.sleep(0.5)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"Request budget exhausted fetching {url}")
            try:
                return read_response(request, min(30, remaining))
            except HTTPError as error:
                error.close()
                retry_http_error(error, url, attempt, deadline)
            except (URLError, TimeoutError) as error:
                raise RuntimeError(f"Network error fetching {url}: {error}") from error
        raise AssertionError("Catalog retry limit did not stop the request")

    def production_revision(self):
        ref = json.loads(self.request(f"https://api.github.com/repos/{UPSTREAM}/git/ref/heads/production"))
        if ref["ref"] != "refs/heads/production" or ref["object"]["type"] != "commit":
            raise ValueError("Unexpected upstream production reference")
        return commit_sha(ref["object"]["sha"])

    def source_file(self, revision, name):
        return self.request(f"https://raw.githubusercontent.com/{UPSTREAM}/{revision}/{name}")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def check_catalog(directory):
    """Check the generated deployment artifact without fetching upstream data."""
    try:
        contents = {name: (directory / name).read_bytes() for name in OUTPUT_FILES}
    except FileNotFoundError as exc:
        raise ValueError("Catalog is missing; run make catalog-refresh first") from exc
    catalog = json.loads(contents["criteria.json"])
    source = json.loads(contents["source.json"])
    commit_sha(source["revision"])
    if source["repository"] != UPSTREAM_URL:
        raise ValueError("Unexpected catalog source repository")
    if source["catalog_sha256"] != digest(contents["criteria.json"]):
        raise ValueError("Catalog checksum mismatch; run make catalog-refresh")
    if source["files"]["LICENSE"] != digest(contents["LICENSE.txt"]):
        raise ValueError("Catalog license checksum mismatch; run make catalog-refresh")
    if not catalog.get("criteria") or {item["level"] for item in catalog["criteria"]} != LEVELS:
        raise ValueError("Catalog must contain criteria for all six levels")
    return source


def generate_snapshot(client, revision, directory, checked_at):
    # Keep offline checks usable without installing generation-only dependencies.
    from generate_catalog import catalog_content, encoded

    hashes = {}
    for name in SOURCE_FILES:
        content = client.source_file(revision, name)
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        hashes[name] = digest(content)
    manifest = {"repository": UPSTREAM_URL, "revision": revision, "checked_at": checked_at, "files": hashes}
    (directory / "source.json").write_bytes(encoded(manifest))
    return catalog_content(directory)


def publish_catalog(contents, output_dir):
    if set(contents) != set(OUTPUT_FILES):
        raise ValueError("Unexpected generated catalog files")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".catalog-", dir=output_dir.parent) as temporary:
        staged = Path(temporary)
        for name, content in contents.items():
            (staged / name).write_bytes(content)
        source = check_catalog(staged)
        output_dir.mkdir(exist_ok=True)
        for name in OUTPUT_FILES:
            destination = output_dir / name
            if not destination.exists() or destination.read_bytes() != contents[name]:
                (staged / name).replace(destination)
    return source


def refresh_catalog(output_dir, client=None, revision=None, checked_at=None):
    client = client or GitHub(os.environ.get("GITHUB_TOKEN", ""))
    revision = commit_sha(revision) if revision is not None else client.production_revision()
    checked_at = checked_at or datetime.now(UTC).isoformat()
    with tempfile.TemporaryDirectory(prefix="catalog-inputs-") as temporary:
        contents = generate_snapshot(client, revision, Path(temporary), checked_at)
    return publish_catalog(contents, output_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "catalog")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--revision", help="Use a full source commit SHA instead of resolving production")
    mode.add_argument("--check", action="store_true", help="Validate the existing catalog offline")
    args = parser.parse_args(argv)
    try:
        source = check_catalog(args.output_dir) if args.check else refresh_catalog(args.output_dir, revision=args.revision)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Catalog refresh failed: {exc}", file=sys.stderr)
        return 1
    print(f"Catalog {'verified' if args.check else 'refreshed'} at {source['revision']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
