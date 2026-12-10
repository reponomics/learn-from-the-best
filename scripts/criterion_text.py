"""Load plain and safely formatted reference wording from the local catalog."""

import json
from functools import lru_cache
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

CRITERIA_PAGE = "https://www.bestpractices.dev/en/criteria?details=true"
REFERENCE_TAGS = {"a", "p", "br", "ul", "ol", "li", "em", "strong", "code", "pre", "blockquote", "sup", "sub"}
REFERENCE_ALIASES = {"i": "em", "b": "strong", "tt": "code"}
HIDDEN_TAGS = {"script", "style", "iframe", "object", "template"}
RULE_FIELDS = ("requirement", "na_allowed", "na_justification_required", "met_justification_required", "met_url_required")


def criterion_rules(criterion):
    """Keep catalog rule values explicit; absent metadata remains unavailable."""
    return {key: criterion[key] for key in RULE_FIELDS if key in criterion}


def reference_url(value):
    """Resolve catalog-relative links at upstream; never permit active URL schemes."""
    if not value or any(ord(character) < 32 for character in value):
        return None
    try:
        url = urljoin(CRITERIA_PAGE, value.strip())
        parsed = urlsplit(url)
        return url if parsed.scheme in {"http", "https"} and parsed.hostname else None
    except ValueError:
        return None


class ReferenceHTML(HTMLParser):
    """Rebuild a limited HTML vocabulary, escaping text and dropping source attributes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN_TAGS:
            self.hidden.append(tag)
        if self.hidden:
            return
        tag = REFERENCE_ALIASES.get(tag, tag)
        if tag not in REFERENCE_TAGS:
            return
        attributes = ""
        if tag == "a":
            href = reference_url(dict(attrs).get("href"))
            if href:
                attributes = f' href="{escape(href, quote=True)}" target="_blank" rel="noopener noreferrer"'
        self.parts.append(f"<{tag}{attributes}>")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        tag = REFERENCE_ALIASES.get(tag, tag)
        if tag in REFERENCE_TAGS and tag != "br":
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(escape(data, quote=False))


def reference_html(value):
    parser = ReferenceHTML()
    parser.feed(value or "")
    parser.close()
    return "".join(parser.parts).strip()


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "div", "br", "ul", "ol", "li"):
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")
        if tag == "a":
            self.links.append(dict(attrs).get("href", ""))

    def handle_endtag(self, tag):
        if tag in ("p", "div", "li"):
            self.parts.append("\n")
        if tag == "a" and self.links:
            url = self.links.pop()
            if url:
                self.parts.append(f" ({url})")

    def handle_data(self, data):
        self.parts.append(data)


def plain_text(value):
    parser = PlainText()
    parser.feed(value or "")
    return "".join(parser.parts).strip()


def criterion_search_key(value):
    """Match either OSPS identifier spelling, including partially typed IDs."""
    key = value.strip().casefold()
    if key.startswith(("osps-", "osps_")):
        return key.replace("-", "_").replace(".", "_")
    return key


def load_criteria(directory=None):
    directory = directory or Path(__file__).resolve().parent.parent / "catalog"
    catalog = json.loads((directory / "criteria.json").read_text())
    source = json.loads((directory / "source.json").read_text())
    mapped: dict[str, list[dict[str, str | bool]]] = {}
    for criterion in catalog["criteria"]:
        variant: dict[str, str | bool] = {"level": criterion["level"],
                   "description": plain_text(criterion["description"]),
                   "details": plain_text(criterion["details"]),
                   "description_html": reference_html(criterion["description"]),
                   "details_html": reference_html(criterion["details"]), **criterion_rules(criterion)}
        for key in [criterion["criterion_id"], *criterion["aliases"]]:
            mapped.setdefault(key, []).append(variant)
    return mapped, source


LEVEL_LABELS = {"passing": "Passing", "silver": "Silver", "gold": "Gold",
                "baseline-1": "Baseline 1", "baseline-2": "Baseline 2", "baseline-3": "Baseline 3"}


@lru_cache(maxsize=1)
def criterion_order():
    """Catalog array order follows the upstream forms; shared answers appear once."""
    path = Path(__file__).resolve().parent.parent / "catalog/criteria.json"
    mapped = {}
    for position, criterion in enumerate(json.loads(path.read_text())["criteria"]):
        level = criterion["level"]
        label = LEVEL_LABELS.get(level, level)
        for key in [criterion["criterion_id"], *criterion["aliases"]]:
            if key not in mapped:
                mapped[key] = {"position": position, "level": level, "level_label": label,
                               "category": criterion["category"], "also_levels": [], "levels": [level],
                               "track": "baseline" if level.startswith("baseline-") else "metal",
                               "track_label": "Baseline" if level.startswith("baseline-") else "Metal"}
            elif label != mapped[key]["level_label"] and label not in mapped[key]["also_levels"]:
                mapped[key]["also_levels"].append(label)
                mapped[key]["levels"].append(level)
    return mapped


def display_metadata(key):
    track = "baseline" if key.lower().startswith(("osps-", "osps_")) else "metal"
    return criterion_order().get(key, {"position": 10_000, "level": "unknown",
                                      "level_label": "Other / retired criteria",
                                      "category": "", "also_levels": [], "levels": [],
                                      "track": track, "track_label": "Baseline" if track == "baseline" else "Metal"})
