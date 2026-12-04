"""Conservative project reference matching with separately labelled name candidates."""

import re
from collections import defaultdict
from urllib.parse import unquote, urlsplit

URL = re.compile(r"https?://[^\s<>\[\]\"'`]+", re.IGNORECASE)
WORD = re.compile(r"\w+", re.UNICODE)
HOSTING = {"github.com", "gitlab.com", "bitbucket.org"}
GENERIC = {"test", "tests", "testing", "project", "projects", "example", "examples", "sample", "samples", "demo", "docs",
           "documentation", "license", "security", "build", "code", "src", "main", "master", "release", "releases", "tools",
           "tool", "scripts", "script", "server", "client", "library", "framework", "application", "app", "data", "api",
           "website", "portfolio", "plugins", "plugin", "skills", "skill", "spec", "specs", "types", "python", "linux",
           "repository", "standard", "configuration", "workflows", "typescript", "rust", "root", "verify", "images", "support",
           "usage", "hash", "pipeline", "toolchain", "templates", "standards", "database", "modules", "identity", "form", "apis",
           "slsa", "failure", "makes", "compose", "proxy", "flow", "result", "open-source", "kernel", "ecosystem", "randomness",
           "ssrf", "fleet", "fetch", "package manager", "cluster", "signer", "integrations", "formatter", "buildx", "concurrency",
           "resolve", "taken", "curve", "para", "sense", "pairing", "asserting", "expressions", "cvss", "recording", "smtp",
           "diagrams", "checkers", "regions", "presence", "hybrid", "summarize", "audio"}


def url_identity(value):
    """Normalize scheme/host and repository suffix; preserve non-hosting path case."""
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").casefold().removeprefix("www.")
        if parts.scheme.casefold() not in {"http", "https"} or not host or parts.username or parts.password:
            return None
        port = parts.port
    except ValueError:
        return None
    if port not in (None, 80, 443):
        host += f":{port}"
    path = unquote(parts.path).rstrip("/").removesuffix(".git")
    return host, path.casefold() if host == "github.com" else path


def useful_identity(identity):
    if identity is None:
        return False
    host, path = identity
    if host in HOSTING:
        return len([piece for piece in path.split("/") if piece]) >= 2
    return host not in {"google.com", "example.com", "localhost", "bestpractices.dev", "bestpractices.coreinfrastructure.org"}


def build_url_index(targets):
    aliases = defaultdict(set)
    for target in targets:
        for field in ("repo_url", "homepage_url"):
            identity = url_identity(target.get(field) or "")
            if useful_identity(identity):
                aliases[identity].add(target["id"])
        for host in ("bestpractices.dev", "bestpractices.coreinfrastructure.org"):
            for prefix in ("/projects/", "/en/projects/"):
                aliases[(host, prefix + str(target["id"]))].add(target["id"])
    return dict(aliases)


def resolve_url(value, aliases):
    identity = url_identity(value)
    if identity is None:
        return None
    host, path = identity
    # Prefer the longest recorded path. Shared identities stay ambiguous; never fall back to their parent.
    pieces = path.split("/")
    for length in range(len(pieces), 0, -1):
        candidates = aliases.get((host, "/".join(pieces[:length])))
        if candidates:
            return next(iter(candidates)) if len(candidates) == 1 else None
    return None


def name_policy(target, name_owners, reviewed):
    name = (target.get("name") or "").strip()
    entry = reviewed.get(target["id"])
    if entry:
        if target.get("repo_url") != entry["repo_url"]:
            raise ValueError("Reviewed mention identity no longer matches the recorded repository")
        return {"status": "reviewed_candidate", "reason": entry["reason"], "aliases": entry["aliases"]}
    if not name or len(re.sub(r"\W", "", name)) < 4:
        return {"status": "excluded", "reason": "Missing or unreviewed name shorter than four word characters.", "aliases": []}
    if name.casefold() in GENERIC:
        return {"status": "excluded", "reason": "Generic name or broad label reserved for a reviewed identity.", "aliases": []}
    if len(name_owners[name.casefold()]) > 1:
        return {"status": "excluded", "reason": "The same name belongs to multiple assessments in this export.", "aliases": []}
    return {"status": "candidate", "reason": "Exact recorded name; uniqueness in this export does not prove identity in prose.", "aliases": [name]}


def build_name_index(targets):
    index = defaultdict(list)
    owners: dict[str, int] = {}
    for target in targets:
        for alias in target["name_policy"]["aliases"]:
            owner = owners.setdefault(alias.casefold(), target["id"])
            if owner != target["id"]:
                raise ValueError("A mention name alias belongs to multiple targets; review its identity before refreshing")
            first = WORD.search(alias)
            if first is None:
                continue
            pattern = re.compile(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", re.IGNORECASE)
            index[first.group().casefold()].append((target["id"], first.start(), pattern))
    return dict(index)


def url_spans(text):
    for match in URL.finditer(text):
        value = match.group().rstrip(".,;:)}")
        yield match.start(), match.start() + len(value), value


def inside_url(start, end, spans):
    return any(start < right and end > left for left, right, _ in spans)


def name_matches(text, index, spans):
    found = set()
    for token in WORD.finditer(text):
        for target, offset, pattern in index.get(token.group().casefold(), ()):
            start = token.start() - offset
            match = pattern.match(text, max(start, 0))
            if match and not inside_url(match.start(), match.end(), spans):
                found.add((target, match.start(), match.end()))
    # Nested aliases for one target (Linux within Linux Kernel) are one occurrence.
    kept: list[tuple[int, int, int]] = []
    for item in sorted(found, key=lambda item: (item[0], item[1], -item[2])):
        if kept and item[0] == kept[-1][0] and item[1] < kept[-1][2]:
            continue
        kept.append(item)
    return kept


def find_mentions(text, url_index, name_index):
    spans = list(url_spans(text))
    result = defaultdict(list)
    for start, end, value in spans:
        target = resolve_url(value, url_index)
        if target is not None:
            result[target].append({"kind": "url", "start": start, "end": end, "value": text[start:end]})
    for target, start, end in name_matches(text, name_index, spans):
        result[target].append({"kind": "name", "start": start, "end": end, "value": text[start:end]})
    return [{"target": target, "spans": sorted(matches, key=lambda match: (match["start"], match["end"], match["kind"]))}
            for target, matches in sorted(result.items())]
