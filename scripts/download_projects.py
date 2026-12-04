"""Download the public BadgeApp export into a fresh directory.

Follow upstream's paginated download procedure and retain acquisition times:
https://github.com/ossf/best-practices-badge/blob/main/docs/api.md#downloading-the-database
The export is not an atomic snapshot of the changing upstream database. Failed
runs retain a partial file for diagnosis and must restart in a fresh directory.
"""

import argparse
import gzip
import hashlib
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from pathlib import Path
from typing import TextIO, TypeAlias, cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from check_project_count import observe_public_count

JSONValue: TypeAlias = None | bool | int | float | str | list["JSONValue"] | dict[str, "JSONValue"]
ProjectRecord: TypeAlias = dict[str, JSONValue]


BASE_URL = "https://www.bestpractices.dev/projects.json"
MAX_PAGES = 10000
MAX_ATTEMPTS = 4
MAX_RETRY_DELAY = 120
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
NETWORK_ERRORS = (URLError, TimeoutError, ConnectionError, IncompleteRead)


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def retry_delay(error: Exception, attempt: int) -> float:
    """Honor Retry-After without allowing an unbounded unattended wait."""
    delay: float = 2 ** attempt
    requested: float
    header = error.headers.get("Retry-After") if isinstance(error, HTTPError) else None
    if header:
        if header.isdecimal():
            requested = int(header)
        else:
            requested = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
        delay = max(delay, requested)
    if delay > MAX_RETRY_DELAY:
        raise ValueError(f"Retry-After exceeds {MAX_RETRY_DELAY} seconds; restart later") from error
    return delay


def read_page(page: int, raw_directory: Path | None = None) -> list[ProjectRecord]:
    request = Request(f"{BASE_URL}?page={page}", headers={
        "User-Agent": "best-practices-data/1.0 (weekly public-data export)",
    })
    with urlopen(request, timeout=60) as response:
        body = response.read()
    if raw_directory is not None:
        # Preserve the exact response bytes before parsing or normalizing records.
        (raw_directory / f"page-{page:05d}.json.gz").write_bytes(gzip.compress(body, mtime=0))
    records = json.loads(body)
    if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
        raise ValueError(f"Page {page} is not an array of project objects")
    return cast(list[ProjectRecord], records)


def fetch_page(page: int, raw_directory: Path | None = None) -> list[ProjectRecord]:
    """Retry only transient HTTP/network failures, at a bounded request rate."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            return read_page(page, raw_directory)
        except HTTPError as error:
            if error.code not in RETRYABLE_STATUS or attempt == MAX_ATTEMPTS - 1:
                raise
            delay = retry_delay(error, attempt)
        except NETWORK_ERRORS as error:
            if attempt == MAX_ATTEMPTS - 1:
                raise
            delay = retry_delay(error, attempt)
        time.sleep(delay)
    raise RuntimeError("No download attempts configured")


def validate_ids(records: list[ProjectRecord], seen: set[int]) -> None:
    for record in records:
        identifier = record.get("id")
        if type(identifier) is not int or not 0 < identifier < 2 ** 63:
            raise ValueError("Project ID must be a positive SQLite-range integer")
        if identifier in seen:
            raise ValueError(f"Duplicate project ID: {identifier}")
        seen.add(identifier)


def write_export(output: TextIO, raw_directory: Path | None = None) -> tuple[int, int]:
    """Hold only one page and the set of IDs in memory."""
    seen: set[int] = set()
    count = 0
    output.write("[\n")
    for page in range(1, MAX_PAGES + 1):
        #don Includes the boundary after the initial public-count request.
        time.sleep(1)
        records = fetch_page(page, raw_directory)
        validate_ids(records, seen)
        if not records:
            if not count:
                raise ValueError("Upstream returned an empty export")
            output.write("\n]\n")
            return count, page - 1
        for record in records:
            if count:
                output.write(",\n")
            json.dump(record, output, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
            count += 1
        output.flush()
        print(f"Page {page}: {len(records)} projects ({count} total)", flush=True)
    raise ValueError(f"Export exceeded {MAX_PAGES} pages without a terminal empty page")


def write_manifest(path: Path, metadata: dict[str, JSONValue]) -> None:
    partial = path.with_suffix(".json.partial")
    partial.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)


def download(directory: Path) -> dict[str, JSONValue]:
    """Return acquisition metadata; publish projects.json only on full success."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    metadata: dict[str, JSONValue] = {
        "source": BASE_URL,
        "attribution": "OpenSSF Best Practices badge contributors",
        "license_note": (
            "Source assessment data: CDLA-Permissive-2.0 for content updated on/after 2024-08-23T12:00:00Z; "
            "older content CC-BY-3.0 or CC-BY-3.0+. Upstream API license fields can retain older CC labels; "
            "preserve supplied rights and attribution. See https://www.bestpractices.dev/en and "
            "https://github.com/ossf/best-practices-badge#license."
        ),
        "started_at": timestamp(),
        "completed_at": None,
        "limitation": "Paginated acquisition, not an atomic upstream database snapshot.",
    }
    manifest = directory / "acquisition.json"
    write_manifest(manifest, metadata)
    metadata["public_count_before"] = cast(dict[str, JSONValue], observe_public_count())
    write_manifest(manifest, metadata)
    raw_directory = directory / "pages"
    raw_directory.mkdir()
    partial = directory / "projects.json.partial"
    with partial.open("x", encoding="utf-8", newline="\n") as output:
        count, pages = write_export(output, raw_directory)
    with partial.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    metadata.update(completed_at=timestamp(), projects=count, pages=pages,
                    bytes=partial.stat().st_size, sha256=digest)
    metadata["raw_pages"] = [
        {"file": f"pages/{page.name}", "sha256": hashlib.sha256(page.read_bytes()).hexdigest()}
        for page in sorted(raw_directory.glob("page-*.json.gz"))
    ]
    write_manifest(manifest, metadata)
    partial.replace(directory / "projects.json")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path, help="New directory for the export")
    args = parser.parse_args()
    result = download(args.output_dir)
    print(f"Saved {result['projects']} projects to {args.output_dir / 'projects.json'}")


if __name__ == "__main__":
    main()
