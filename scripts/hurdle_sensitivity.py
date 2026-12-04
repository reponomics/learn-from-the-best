"""Exploratory cohort-composition checks for the first Silver hurdle finding."""

from collections import Counter
from datetime import datetime
from urllib.parse import urlsplit


def creation_year(project):
    value = project.get("created_at")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).year if value else None


def repository_group(project):
    url = urlsplit(project.get("repo_url") or "")
    host = (url.hostname or "").casefold()
    path = url.path.strip("/").split("/")
    if host in {"github.com", "gitlab.com", "codeberg.org", "bitbucket.org"} and path[0]:
        return host + "/" + path[0].casefold()
    # Do not collapse unrelated repositories at other hosts or missing URLs.
    return f"project:{project['project_id']}"


def summarize(label, projects):
    counts: Counter[str] = Counter()
    sole: Counter[str] = Counter()
    for project in projects:
        counts.update(project["failures"].keys())
        if len(project["failures"]) == 1:
            sole.update(project["failures"].keys())
    ranking = [{"criterion": key, "projects": count, "sole_remaining": sole[key]}
               for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    return {"label": label, "projects": len(projects), "project_ids": sorted(p["project_id"] for p in projects),
            "access_continuity": counts["access_continuity"],
            "access_continuity_sole": sole["access_continuity"], "ranking": ranking}


def year_profiles(projects, split_year):
    years = [(project, creation_year(project)) for project in projects]
    return [summarize(f"Created before {split_year}", [p for p, y in years if y is not None and y < split_year]),
            summarize(f"Created in/after {split_year}", [p for p, y in years if y is not None and y >= split_year]),
            summarize("Unknown creation date", [p for p, y in years if y is None])]


def exclusion_profiles(projects, groups):
    ordered = sorted(groups, key=lambda group: (-groups[group], group))
    profiles = []
    for count in (1, 4):
        excluded = ordered[:count]
        profile = summarize(f"Exclude largest {count} repository group(s)",
                            [p for p in projects if repository_group(p) not in excluded])
        profile["excluded_groups"] = excluded
        profiles.append(profile)
    return profiles


def composition_sensitivity(cohorts, split_year=2026):
    cohort = next(c for c in cohorts if c["level"] == "silver" and c["minimum_percentage"] == 95)
    projects = cohort["projects"]
    groups = Counter(repository_group(project) for project in projects)
    profiles = [summarize("All", projects), *year_profiles(projects, split_year), *exclusion_profiles(projects, groups)]
    return {"split_year": split_year, "repository_groups": len(groups), "profiles": profiles}
