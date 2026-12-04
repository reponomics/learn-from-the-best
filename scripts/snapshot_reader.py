"""Stream and validate the downloader JSON layout without loading the app catalog."""

import json


def parse_project_line(value):
    has_comma = value.endswith(",")
    record = json.loads(value[:-1] if has_comma else value)
    if not isinstance(record, dict):
        raise ValueError("Expected project object")
    return record, has_comma


def finish_array(stream, expecting_record, has_records):
    if expecting_record and has_records:
        raise ValueError("Trailing comma after final project")
    if any(tail.strip() for tail in stream):
        raise ValueError("Unexpected data after array")


def read_snapshot(path):
    """Stream this snapshot's one-project-per-line JSON array, checking framing."""
    with path.open(encoding="utf-8") as stream:
        if next(stream, "").strip() != "[":
            raise ValueError("Expected downloader's JSON array layout")
        expecting_record, has_records = True, False
        for line in stream:
            value = line.strip()
            if value == "]":
                finish_array(stream, expecting_record, has_records)
                return
            if not expecting_record:
                raise ValueError("Missing comma between projects")
            record, expecting_record = parse_project_line(value)
            has_records = True
            yield record
    raise ValueError("Unterminated project array")


