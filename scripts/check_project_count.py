"""Compare an acquired export with the public count and explain only evidenced additions.

This is a count consistency check, not an incremental downloader or a proof of
snapshot completeness. A bounded update feed cannot establish deletions.
"""

import argparse
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from snapshot_reader import read_snapshot

PROJECTS_URL = "https://www.bestpractices.dev/en/projects"
FEED_URL = "https://www.bestpractices.dev/en/feed"
SOURCE_URL = "https://www.bestpractices.dev/projects.json"
ATOM = "{http://www.w3.org/2005/Atom}"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_ATTEMPTS = 3
COUNT_HEADING = re.compile(r"([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?: [0-9]{3})+) Projects")
PROJECT_ID = re.compile(r"tag:www\.bestpractices\.dev,2005:Project/([1-9][0-9]*)\Z")


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Missing or invalid timestamp")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def retry_delay(error: HTTPError, attempt: int) -> float:
    header = error.headers.get("Retry-After")
    delay = float(2 ** attempt)
    if header:
        requested = (float(header) if header.isdecimal() else
                     (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds())
        delay = max(delay, requested)
    if delay > 30:
        raise ValueError("Retry-After exceeds 30 seconds; check again later") from error
    return delay


def fetch_bytes(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "best-practices-data/1.0 (public count check)"})
    for attempt in range(MAX_ATTEMPTS):
        try:
            with urlopen(request, timeout=30) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError("Public count/feed response exceeds size limit")
            return body
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == MAX_ATTEMPTS - 1:
                raise
            delay = retry_delay(error, attempt)
        except (URLError, TimeoutError, ConnectionError, IncompleteRead):
            if attempt == MAX_ATTEMPTS - 1:
                raise
            delay = float(2 ** attempt)
        time.sleep(delay)
    raise RuntimeError("No request attempts configured")


class CountParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.active = False
        self.parts: list[str] = []
        self.headings: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "h2":
            if self.active:
                raise ValueError("Nested project-count headings")
            self.active = True
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2" and self.active:
            self.headings.append(" ".join("".join(self.parts).split()))
            self.active = False


def parse_public_count(body: bytes) -> int:
    parser = CountParser()
    parser.feed(body.decode("utf-8"))
    parser.close()
    matches = [match for heading in parser.headings if (match := COUNT_HEADING.fullmatch(heading))]
    if parser.active or len(matches) != 1:
        raise ValueError("Expected exactly one public project-count heading")
    count = int(matches[0][1].replace(",", "").replace(" ", ""))
    if count < 1:
        raise ValueError("Public project count must be positive")
    return count


def observe_public_count() -> dict[str, object]:
    count = parse_public_count(fetch_bytes(PROJECTS_URL))
    return {"url": PROJECTS_URL, "count": count, "observed_at": timestamp()}


@dataclass
class Snapshot:
    ids: set[int]
    newest_updated_at: datetime
    started_at: datetime
    completed_at: datetime
    sha256: str
    public_count_before: object = None


def snapshot_records(snapshot: Path) -> tuple[set[int], datetime]:
    ids: set[int] = set()
    newest = datetime.min.replace(tzinfo=timezone.utc)
    for record in read_snapshot(snapshot):
        identifier = record.get("id")
        if type(identifier) is not int or not 0 < identifier < 2 ** 63:
            raise ValueError("Snapshot project ID must be a positive SQLite-range integer")
        if identifier in ids:
            raise ValueError("Duplicate project ID in snapshot")
        ids.add(identifier)
        newest = max(newest, parse_time(record.get("updated_at")))
    if not ids:
        raise ValueError("Snapshot contains no projects")
    return ids, newest


def load_snapshot(snapshot: Path) -> Snapshot:
    acquisition = json.loads(snapshot.with_name("acquisition.json").read_text(encoding="utf-8"))
    if acquisition["source"] != SOURCE_URL:
        raise ValueError("Acquisition source does not match the public count source")
    started = parse_time(acquisition["started_at"])
    completed = parse_time(acquisition["completed_at"])
    if started > completed:
        raise ValueError("Acquisition completion precedes its start")
    with snapshot.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != acquisition["sha256"]:
        raise ValueError("Snapshot checksum does not match acquisition")
    ids, newest = snapshot_records(snapshot)
    if type(acquisition["projects"]) is not int or len(ids) != acquisition["projects"]:
        raise ValueError("Snapshot project count does not match acquisition")
    if newest > completed:
        raise ValueError("Snapshot update timestamp is later than acquisition completion")
    return Snapshot(ids, newest, started, completed, digest, acquisition.get("public_count_before"))


@dataclass
class FeedEntry:
    identifier: int
    title: str
    published: datetime
    updated: datetime

    def as_dict(self) -> dict[str, object]:
        return {"id": self.identifier, "title": self.title,
                "published": self.published.isoformat(), "updated": self.updated.isoformat()}


def parse_entry(element: ET.Element) -> FeedEntry:
    identifier = PROJECT_ID.fullmatch(element.findtext(ATOM + "id", ""))
    if identifier is None:
        raise ValueError("Invalid feed project identifier")
    published = parse_time(element.findtext(ATOM + "published"))
    updated = parse_time(element.findtext(ATOM + "updated"))
    if published > updated:
        raise ValueError("Feed publication timestamp is later than update")
    return FeedEntry(int(identifier[1]), element.findtext(ATOM + "title", ""), published, updated)


def parse_feed(body: bytes) -> list[FeedEntry]:
    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("Feed must not contain XML document/entity declarations")
    root = ET.fromstring(body)
    if root.tag != ATOM + "feed":
        raise ValueError("Expected an Atom feed")
    entries = [parse_entry(element) for element in root.findall(ATOM + "entry")]
    if not entries:
        raise ValueError("Feed contains no entries")
    ids = [entry.identifier for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate project ID in feed")
    updates = [entry.updated for entry in entries]
    if updates != sorted(updates, reverse=True):
        raise ValueError("Feed entries are not ordered by descending update time")
    return entries


def reconcile(entries: list[FeedEntry], snapshot: Snapshot, report: dict[str, object]) -> list[FeedEntry]:
    # Atom timestamps lose the subsecond precision retained in the JSON export.
    boundary = snapshot.newest_updated_at.replace(microsecond=0)
    covered = any(entry.updated <= boundary for entry in entries)
    report["feed_covers_boundary"] = covered
    if not covered:
        raise ValueError("Feed history does not reach the newest local update; cannot reconcile")
    additions = []
    for entry in entries:
        if entry.updated <= boundary:
            break
        if entry.identifier in snapshot.ids:
            continue
        if entry.published <= snapshot.newest_updated_at or entry.published < snapshot.started_at:
            raise ValueError(f"Missing project {entry.identifier} was not demonstrably created after the boundary")
        additions.append(entry)
    report["explained_additions"] = [entry.as_dict() for entry in additions]
    return additions


def compare(snapshot: Snapshot, report: dict[str, object]) -> None:
    # This command can immediately follow the downloader in another process.
    time.sleep(1)
    first = observe_public_count()
    report["public_count"] = first
    difference = int(str(first["count"])) - len(snapshot.ids)
    report["difference"] = difference
    if difference == 0:
        report.update(status="matched", reason="Downloaded and public project counts match")
        return
    if difference < 0:
        raise ValueError("Public count is lower than the export; the update feed cannot establish deletions")
    time.sleep(1)
    entries = parse_feed(fetch_bytes(FEED_URL))
    report["feed"] = {"url": FEED_URL, "observed_at": timestamp(), "entries": len(entries)}
    additions = reconcile(entries, snapshot, report)
    time.sleep(1)
    second = observe_public_count()
    report["public_count_after_feed"] = second
    if second["count"] != first["count"]:
        raise ValueError("Public count changed during reconciliation; check again")
    if len(additions) != difference:
        raise ValueError("Feed additions do not exactly explain the count difference")
    report.update(status="reconciled", reason="Count difference is explained by new projects absent from the export")


def check(snapshot: Path) -> dict[str, object]:
    report: dict[str, object] = {
        "status": "failed", "checked_at": timestamp(), "snapshot": str(snapshot),
        "limitation": "Count consistency only; feed reconciliation does not update data or prove completeness.",
    }
    try:
        identity = load_snapshot(snapshot)
        report.update(snapshot_sha256=identity.sha256, downloaded_projects=len(identity.ids),
                      newest_updated_at=identity.newest_updated_at.isoformat(),
                      acquisition_started_at=identity.started_at.isoformat(),
                      acquisition_completed_at=identity.completed_at.isoformat())
        if identity.public_count_before is not None:
            report["public_count_before"] = identity.public_count_before
        compare(identity, report)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError, IncompleteRead) as error:
        report.update(status="failed", reason=str(error))
    report["finished_at"] = timestamp()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    destination = args.report or args.snapshot.with_name("count-check.json")
    protected = {args.snapshot.resolve(), args.snapshot.with_name("acquisition.json").resolve()}
    if destination.resolve() in protected or destination.with_suffix(destination.suffix + ".partial").resolve() in protected:
        parser.error("Report must not overwrite the snapshot or acquisition manifest")
    report = check(args.snapshot)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    partial.replace(destination)
    print(json.dumps(report, indent=2))
    return 1 if report["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
