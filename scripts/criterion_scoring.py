"""BadgeApp criterion scoring shared by findings and the response index."""

import re

URL_PATTERN = re.compile(r"https?://[^/. ]+\.[^ ]")


def good_justification(text):
    # Upstream counts characters without stripping and rejects generated hints.
    return text is not None and not text.startswith("// ") and len(text) >= 5


def contains_url(text):
    return text is not None and not text.startswith("// ") and URL_PATTERN.search(text) is not None


def met_failure(criterion, text):
    if criterion["met_url_required"] and not contains_url(text):
        return "met_missing_url"
    if criterion["met_justification_required"] and not good_justification(text):
        return "met_missing_justification"
    return None


def unmet_failure(criterion, text):
    if criterion["requirement"] == "SUGGESTED":
        return None
    if criterion["requirement"] == "SHOULD":
        return None if good_justification(text) else "unmet_missing_justification"
    return "unmet_required"


def failure_reason(criterion, record):
    status = record.get(criterion["status_field"])
    text = record.get(criterion["justification_field"])
    if text is not None and not isinstance(text, str):
        raise ValueError("Justification must be text or null")
    if status == "Met":
        return met_failure(criterion, text)
    if status == "Unmet":
        return unmet_failure(criterion, text)
    if status == "N/A":
        # Upstream scoring does not recheck na_allowed; input validation does.
        required = criterion["na_justification_required"]
        return "na_missing_justification" if required and not good_justification(text) else None
    if status in (None, "?"):
        return "unanswered"
    raise ValueError(f"Unexpected Metal status: {status!r}")
