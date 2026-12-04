"""Validate recorded acquisition and analysis times without inventing legacy dates."""

from datetime import datetime, timezone


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def parse_timestamp(value, label):
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a recorded timestamp")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"{label} must have a timezone")
    return parsed


def validate_interval(started, completed, label):
    start = parse_timestamp(started, f"{label} start")
    end = parse_timestamp(completed, f"{label} completion")
    if start > end:
        raise ValueError(f"{label} start is later than completion")


def acquisition_fields(acquisition):
    """Preserve recorded strings; completion is the historical acquired_at alias."""
    completed = acquisition["completed_at"]
    parse_timestamp(completed, "Acquisition completion")
    fields = {"acquired_at": completed, "acquisition_completed_at": completed}
    if acquisition.get("started_at") is not None:
        validate_interval(acquisition["started_at"], completed, "Acquisition")
        fields["acquisition_started_at"] = acquisition["started_at"]
    return fields


def analysis_fields(analysis):
    if analysis is None:
        return {}
    validate_interval(analysis["started_at"], analysis["completed_at"], "Analysis")
    return {"analysis_started_at": analysis["started_at"], "analysis_completed_at": analysis["completed_at"]}
